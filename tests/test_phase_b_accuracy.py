from __future__ import annotations

from pathlib import Path

from repopilot.architecture import detect_architecture
from repopilot.entrypoints import detect_entrypoints
from repopilot.facts import extract_facts
from repopilot.run_instructions import detect_run_instructions
from repopilot.scanner import scan_repository


def _analyze_repo(root: Path):
    inv = scan_repository(str(root))
    facts = extract_facts(inv)
    eps = detect_entrypoints(inv, facts)
    runs = detect_run_instructions(inv, facts, eps)
    arch = detect_architecture(inv, facts, eps, runs)
    return inv, facts, eps, runs, arch


def test_library_with_nested_main_guard_is_not_cli(tmp_path: Path) -> None:
    """A __main__ guard in a nested module must not classify a src-layout package as CLI."""
    pkg = tmp_path / "src" / "mylib"
    pkg.mkdir(parents=True)
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "mylib"\nversion = "0.1.0"\ndependencies = ["urllib3>=2.0"]\n',
        encoding="utf-8",
    )
    (pkg / "__init__.py").write_text("__version__ = '0.1.0'\n", encoding="utf-8")
    (pkg / "certs.py").write_text(
        "if __name__ == '__main__':\n    print('certs')\n",
        encoding="utf-8",
    )

    _, _, eps, runs, arch = _analyze_repo(tmp_path)
    patterns = [p.name for p in arch.patterns]
    assert "LIBRARY" in patterns
    assert "CLI_SCRIPT" not in patterns
    assert eps[0].path == "src/mylib/__init__.py"
    assert eps[0].type == "library_entry"
    assert runs.run == []


def test_declared_cli_script_is_cli(tmp_path: Path) -> None:
    """Declared [project.scripts] or __main__.py classifies as CLI_SCRIPT."""
    pkg = tmp_path / "src" / "mytool"
    pkg.mkdir(parents=True)
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "mytool"\nversion = "0.1.0"\n'
        '[project.scripts]\nmytool = "mytool.__main__:main"\n',
        encoding="utf-8",
    )
    (pkg / "__init__.py").write_text("", encoding="utf-8")
    (pkg / "__main__.py").write_text(
        "def main(): pass\nif __name__ == '__main__':\n    main()\n",
        encoding="utf-8",
    )

    _, _, eps, runs, arch = _analyze_repo(tmp_path)
    patterns = [p.name for p in arch.patterns]
    assert "CLI_SCRIPT" in patterns
    assert eps[0].path == "src/mytool/__main__.py"
    assert any(r.command == "mytool" for r in runs.run)


def test_setup_py_static_parsing_and_dev_separation(tmp_path: Path) -> None:
    """setup.py install_requires is parsed statically and separated from dev deps."""
    marker = tmp_path / "should_not_exist.marker"
    (tmp_path / "setup.py").write_text(
        "from setuptools import setup\n"
        f"open({str(marker)!r}, 'w').write('ran')\n"
        "setup(\n"
        "    name='mylib',\n"
        "    install_requires=['urllib3>=1.21.1,<3', 'certifi>=2017.4.17'],\n"
        "    tests_require=['pytest>=8.0'],\n"
        "    extras_require={'socks': ['PySocks>=1.5.6']},\n"
        ")\n",
        encoding="utf-8",
    )
    (tmp_path / "requirements-dev.txt").write_text("mypy>=1.10\n", encoding="utf-8")

    _, facts, _, _, _ = _analyze_repo(tmp_path)
    runtime_names = {d.name for d in facts.dependencies}
    dev_names = {d.name for d in facts.dev_dependencies}
    assert not marker.exists()
    assert {"urllib3", "certifi"} <= runtime_names
    assert {"pytest", "pysocks", "mypy"} <= dev_names
    assert "pytest" not in runtime_names
    assert "mypy" not in runtime_names
    assert facts.frameworks == []


def test_key_components_include_src_and_separate_supporting_dirs(tmp_path: Path) -> None:
    """src/ is in components while .github, docs, examples, tests are supporting_directories."""
    (tmp_path / "src" / "pkg").mkdir(parents=True)
    (tmp_path / "src" / "pkg" / "__init__.py").write_text("x = 1\n", encoding="utf-8")
    for d in (".github", "docs", "examples", "tests"):
        (tmp_path / d).mkdir()
        (tmp_path / d / "file.txt").write_text("info\n", encoding="utf-8")

    _, _, _, _, arch = _analyze_repo(tmp_path)
    component_paths = {c.path for c in arch.components}
    assert "src/" in component_paths
    for d in (".github/", "docs/", "examples/", "tests/"):
        assert d not in component_paths
        assert d in arch.supporting_directories


def test_framework_detection_rules(tmp_path: Path) -> None:
    """Each framework rule detects its framework from runtime manifests or config files."""
    cases = [
        ("flask_case", {"requirements.txt": "flask>=3.0\n"}, "Flask"),
        (
            "django_case",
            {"manage.py": "import django\n", "app.py": "x = 1\n"},
            "Django",
        ),
        ("fastapi_case", {"requirements.txt": "fastapi>=0.110\n"}, "FastAPI"),
        ("express_case", {"package.json": '{"dependencies": {"express": "^4.18.0"}}'}, "Express"),
        ("react_case", {"package.json": '{"dependencies": {"react": "^18.2.0"}}'}, "React"),
        ("nextjs_case", {"next.config.ts": "export default {}\n", "package.json": "{}"}, "Next.js"),
        (
            "spring_case",
            {
                "pom.xml": (
                    "<project><dependencies><dependency>"
                    "<groupId>org.springframework.boot</groupId>"
                    "<artifactId>spring-boot-starter-web</artifactId>"
                    "</dependency></dependencies></project>"
                )
            },
            "Spring Boot",
        ),
    ]
    for name, files, expected_fw in cases:
        case_dir = tmp_path / name
        case_dir.mkdir()
        for rel, content in files.items():
            (case_dir / rel).write_text(content, encoding="utf-8")
        _, facts, _, _, _ = _analyze_repo(case_dir)
        assert expected_fw in facts.frameworks, f"{name} missed {expected_fw}: {facts.frameworks}"


def test_app_run_commands_not_suppressed_by_library_abstention(tmp_path: Path) -> None:
    """App types (Django, FastAPI, Next.js, Spring Boot, Go main, Docker Compose) keep run cmds."""
    # 1. Django app
    django_dir = tmp_path / "django_app"
    django_dir.mkdir()
    (django_dir / "requirements.txt").write_text("django>=5.0\n", encoding="utf-8")
    (django_dir / "manage.py").write_text(
        "#!/usr/bin/env python\nimport django\n", encoding="utf-8"
    )
    _, _, _, runs, _ = _analyze_repo(django_dir)
    assert any("manage.py runserver" in r.command for r in runs.run)

    # 2. FastAPI app
    fastapi_dir = tmp_path / "fastapi_app"
    (fastapi_dir / "app").mkdir(parents=True)
    (fastapi_dir / "requirements.txt").write_text("fastapi>=0.110\nuvicorn\n", encoding="utf-8")
    (fastapi_dir / "README.md").write_text(
        "# App\n## Run\n```bash\nuvicorn app.main:app --reload\n```\n", encoding="utf-8"
    )
    (fastapi_dir / "app" / "main.py").write_text("app = object()\n", encoding="utf-8")
    _, _, _, runs, _ = _analyze_repo(fastapi_dir)
    assert any("uvicorn app.main:app --reload" in r.command for r in runs.run)

    # 3. Next.js app
    next_dir = tmp_path / "nextjs_app"
    next_dir.mkdir()
    (next_dir / "package.json").write_text(
        '{"dependencies": {"next": "15.0.0", "react": "19.0.0"}, '
        '"scripts": {"dev": "next dev", "build": "next build"}}',
        encoding="utf-8",
    )
    (next_dir / "next.config.ts").write_text("export default {}\n", encoding="utf-8")
    _, _, _, runs, _ = _analyze_repo(next_dir)
    assert any(r.command == "npm run dev" for r in runs.run)

    # 4. Spring Boot app
    spring_dir = tmp_path / "spring_app"
    spring_dir.mkdir()
    (spring_dir / "pom.xml").write_text(
        "<project><dependencies><dependency>"
        "<groupId>org.springframework.boot</groupId>"
        "<artifactId>spring-boot-starter-web</artifactId>"
        "</dependency></dependencies></project>",
        encoding="utf-8",
    )
    _, _, _, runs, _ = _analyze_repo(spring_dir)
    assert any(r.command == "mvn spring-boot:run" for r in runs.run)

    # 5. Go main package
    go_dir = tmp_path / "go_app"
    go_dir.mkdir()
    (go_dir / "go.mod").write_text("module example.com/app\n\ngo 1.22\n", encoding="utf-8")
    (go_dir / "main.go").write_text("package main\nfunc main() {}\n", encoding="utf-8")
    _, _, _, runs, _ = _analyze_repo(go_dir)
    assert any(r.command == "go run ." for r in runs.run)

    # 6. Docker Compose project
    compose_dir = tmp_path / "compose_app"
    compose_dir.mkdir()
    (compose_dir / "compose.yml").write_text("services:\n  web:\n    build: .\n", encoding="utf-8")
    _, _, _, runs, _ = _analyze_repo(compose_dir)
    assert any(r.command == "docker compose up" for r in runs.run)


def test_posthoc_run_and_entrypoint_fixes(tmp_path: Path) -> None:
    """Post-hoc general rules: Cargo single [[bin]], pkg/main.py vs __init__.py, README noise."""
    # Cargo single [[bin]] with custom path emits 'cargo run'
    rust_dir = tmp_path / "rust_bin"
    (rust_dir / "crates" / "core").mkdir(parents=True)
    (rust_dir / "Cargo.toml").write_text(
        '[package]\nname = "demo"\nversion = "0.1.0"\n'
        '[[bin]]\nname = "rg"\npath = "crates/core/main.rs"\n',
        encoding="utf-8",
    )
    (rust_dir / "crates" / "core" / "main.rs").write_text("fn main() {}\n", encoding="utf-8")
    _, _, _, runs, _ = _analyze_repo(rust_dir)
    assert runs.run and runs.run[0].command == "cargo run"

    # Library with pkg/__init__.py + pkg/main.py prefers __init__.py and abstains on run
    py_lib = tmp_path / "py_lib"
    (py_lib / "mylib").mkdir(parents=True)
    (py_lib / "pyproject.toml").write_text('[project]\nname = "mylib"\n', encoding="utf-8")
    (py_lib / "mylib" / "__init__.py").write_text("x = 1\n", encoding="utf-8")
    (py_lib / "mylib" / "main.py").write_text("class Base: pass\n", encoding="utf-8")
    _, _, eps, runs, _ = _analyze_repo(py_lib)
    assert eps[0].path == "mylib/__init__.py"
    assert runs.run == []

    # README Run block with 'pnpm install' does not outrank package.json 'dev'
    next_dir = tmp_path / "next_readme"
    next_dir.mkdir()
    (next_dir / "pnpm-lock.yaml").write_text("lockfileVersion: '9.0'\n", encoding="utf-8")
    (next_dir / "README.md").write_text(
        "# App\n## Run\n```bash\npnpm install\n```\n", encoding="utf-8"
    )
    (next_dir / "package.json").write_text(
        '{"dependencies": {"next": "15.0.0"}, "scripts": {"dev": "next dev"}}',
        encoding="utf-8",
    )
    _, _, _, runs, _ = _analyze_repo(next_dir)
    assert runs.run and runs.run[0].command == "pnpm run dev"
