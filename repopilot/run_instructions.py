"""Run-instruction detection — derives install/build/run/test commands."""

from __future__ import annotations

import json
import re
from pathlib import Path

from repopilot.models import (
    EntryPoint,
    RepositoryFacts,
    RepositoryInventory,
    RunInstruction,
    RunInstructions,
)
from repopilot.utils import CONFIDENCE_ORDER, load_toml

INSTALL_KEYWORDS = ["install", "setup", "getting started"]
RUN_KEYWORDS = ["run", "usage", "quick start"]
TEST_KEYWORDS = ["test"]
BUILD_KEYWORDS = ["build"]

README_FILENAMES = ("README.md", "README.rst", "README.txt")
GO_CMD_MIN_PARTS = 3
_RST_UNDERLINE_RE = re.compile(r"^[=\-~^\"']{3,}$")
_PROMPT_PREFIXES = ("$ ", "> ")
_LONE_PROMPTS = frozenset({"$", ">"})
_OUTPUT_BANNER_RE = re.compile(r"^[=\-*_~]{3,}")
_SENTENCE_END_RE = re.compile(r"[A-Za-z0-9][.!?]$")
_DRIVE_PATH_RE = re.compile(r"^[A-Za-z]:[\\/]")
_FENCE_PREFIXES = ("```", "~~~")
_SHELL_FENCE_LANGUAGES = frozenset(
    {
        "",
        "bash",
        "sh",
        "shell",
        "zsh",
        "fish",
        "console",
        "shell-session",
        "terminal",
        "command",
        "cmd",
        "bat",
        "batch",
        "powershell",
        "ps",
        "ps1",
        "text",
        "txt",
        "plain",
        "plaintext",
    }
)


def _language_allowed(info: str) -> bool:
    if not info:
        return True
    language = info.split(maxsplit=1)[0].strip("{}").lower()
    return language in _SHELL_FENCE_LANGUAGES


def _classify_readme_heading(header_text: str) -> str | None:
    """Map a README section heading to a command category, if any."""
    lower = header_text.lower()
    if any(keyword in lower for keyword in INSTALL_KEYWORDS):
        return "install"
    if any(keyword in lower for keyword in TEST_KEYWORDS):
        return "test"
    if any(keyword in lower for keyword in RUN_KEYWORDS):
        return "run"
    if any(keyword in lower for keyword in BUILD_KEYWORDS):
        return "build"
    return None


def _is_env_assignment(command: str) -> bool:
    """Return True for standalone ``export VAR=...`` lines without chained commands."""
    if not re.match(r"^export\s+[A-Za-z_][A-Za-z0-9_]*=", command):
        return False
    return "&&" not in command and ";" not in command


def _is_prompt_line(stripped: str) -> bool:
    """Return True for shell-transcript lines prefixed by a command prompt."""
    return stripped in _LONE_PROMPTS or stripped.startswith(_PROMPT_PREFIXES)


def _has_unquoted_colon_space(line: str) -> bool:
    quote = ""
    escaped = False
    for idx, char in enumerate(line):
        if quote:
            if escaped:
                escaped = False
            elif char == "\\" and quote == '"':
                escaped = True
            elif char == quote:
                quote = ""
            continue
        if char in ("'", '"'):
            quote = char
        elif char == ":" and idx + 1 < len(line) and line[idx + 1].isspace():
            return True
    return False


def _first_token_has_colon(command: str) -> bool:
    first = command.split(maxsplit=1)[0]
    if ":" not in first or "=" in first or first[:1] in ("'", '"'):
        return False
    return not _DRIVE_PATH_RE.match(first)


def _looks_like_command(command: str) -> bool:
    """Reject command-output and prose lines captured from fenced blocks."""
    if command in _LONE_PROMPTS or not any(char.isalnum() for char in command):
        return False
    if _OUTPUT_BANNER_RE.match(command):
        return False
    if _has_unquoted_colon_space(command) or _first_token_has_colon(command):
        return False
    return not (" " in command and _SENTENCE_END_RE.search(command))


_NON_RUN_PREFIXES = (
    "git clone ",
    "cd ",
    "mkdir ",
    "pip install ",
    "npm install",
    "pnpm install",
    "yarn install",
    "mvn clean ",
    "mvn test",
)


def _record_readme_command(commands: dict[str, list[str]], category: str, stripped: str) -> None:
    if not stripped or stripped.startswith("#"):
        return
    command = stripped
    if command.startswith(_PROMPT_PREFIXES):
        command = command[2:].strip()
    if not command or command in _LONE_PROMPTS:
        return
    if command.startswith(("git clone ", "cd ")):
        return
    if category == "run" and command.startswith(_NON_RUN_PREFIXES):
        return
    if _is_env_assignment(command):
        return
    if not _looks_like_command(command):
        return
    commands[category].append(command)


def _extract_readme_commands(filepath: Path) -> dict[str, list[str]]:
    commands: dict[str, list[str]] = {"install": [], "build": [], "run": [], "test": []}
    try:
        content = filepath.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return commands

    lines = content.splitlines()
    current_cat: str | None = None
    in_code_block = False
    code_block_allowed = True
    in_rst_code_block = False
    rst_code_allowed = True
    in_prompt_transcript = False
    index = 0

    while index < len(lines):
        raw_line = lines[index]
        stripped = raw_line.strip()

        if in_code_block:
            if stripped.startswith(_FENCE_PREFIXES):
                in_code_block = False
                code_block_allowed = True
                in_prompt_transcript = False
            elif current_cat and code_block_allowed:
                if _is_prompt_line(stripped):
                    in_prompt_transcript = True
                if not in_prompt_transcript or _is_prompt_line(stripped):
                    _record_readme_command(commands, current_cat, stripped)
            index += 1
            continue

        if in_rst_code_block:
            if not stripped:
                index += 1
                continue
            if raw_line[:1] in (" ", "\t"):
                if current_cat and rst_code_allowed:
                    if _is_prompt_line(stripped):
                        in_prompt_transcript = True
                    if not in_prompt_transcript or _is_prompt_line(stripped):
                        _record_readme_command(commands, current_cat, stripped)
                index += 1
                continue
            in_rst_code_block = False
            rst_code_allowed = True
            in_prompt_transcript = False

        if stripped.startswith(_FENCE_PREFIXES):
            in_code_block = True
            code_block_allowed = _language_allowed(stripped.lstrip("`~"))
            in_prompt_transcript = False
            index += 1
            continue

        if stripped.startswith((".. code-block::", ".. code::")) or (
            current_cat and stripped.endswith("::")
        ):
            in_rst_code_block = True
            in_prompt_transcript = False
            rst_info = ""
            for directive in (".. code-block::", ".. code::"):
                if stripped.startswith(directive):
                    rst_info = stripped[len(directive) :].strip()
                    break
            rst_code_allowed = _language_allowed(rst_info)
            index += 1
            continue

        # RST and Markdown setext headings: title followed by an underline.
        if (
            stripped
            and not stripped.startswith("#")
            and index + 1 < len(lines)
            and _RST_UNDERLINE_RE.match(lines[index + 1].strip())
        ):
            current_cat = _classify_readme_heading(stripped)
            index += 2
            continue

        if stripped.startswith("#"):
            header_text = stripped.lstrip("#").strip()
            current_cat = _classify_readme_heading(header_text)
            index += 1
            continue

        index += 1

    return commands


def _extract_pyproject_scripts(filepath: Path) -> list[str]:
    """Return console-script command names declared in pyproject.toml."""
    data = load_toml(filepath)
    if not data:
        return []
    names: list[str] = []

    project = data.get("project", {})
    if isinstance(project, dict):
        scripts = project.get("scripts", {})
        if isinstance(scripts, dict):
            names.extend(str(name) for name in scripts)

    tool = data.get("tool", {})
    if isinstance(tool, dict):
        poetry = tool.get("poetry", {})
        if isinstance(poetry, dict):
            scripts = poetry.get("scripts", {})
            if isinstance(scripts, dict):
                names.extend(str(name) for name in scripts)

    deduped: list[str] = []
    for name in names:
        if name not in deduped:
            deduped.append(name)
    return deduped


def _python_module_command(path_str: str) -> str:
    """Build a ``python -m module`` command for __main__/__init__ files."""
    normalized = path_str
    if normalized.startswith("src/"):
        normalized = normalized[len("src/") :]
    base = normalized.rsplit("/", 1)[0] if "/" in normalized else ""
    if base:
        return f"python -m {base.replace('/', '.')}"
    return "python ."


def detect_run_instructions(
    inventory: RepositoryInventory,
    facts: RepositoryFacts,
    entrypoints: list[EntryPoint],
) -> RunInstructions:
    root = Path(inventory.root)
    root_files = {f.path for f in inventory.files if "/" not in f.path}

    install: list[RunInstruction] = []
    build: list[RunInstruction] = []
    run: list[RunInstruction] = []
    test: list[RunInstruction] = []

    def add(cat_list: list[RunInstruction], cmd: str, purp: str, conf: str, src: str) -> None:
        cat_list.append(RunInstruction(command=cmd, purpose=purp, confidence=conf, source=src))

    # --- 1. README extraction ---
    readme_name = next(
        (name for name in README_FILENAMES if name in root_files),
        None,
    )
    if readme_name:
        readme_path = root / readme_name
        readme_cmds = _extract_readme_commands(readme_path)
        for cat_list, cat_name in (
            (install, "install"),
            (build, "build"),
            (run, "run"),
            (test, "test"),
        ):
            for cmd in readme_cmds[cat_name]:
                add(
                    cat_list,
                    cmd,
                    f"Documented {cat_name} command",
                    "HIGH",
                    f"{readme_name} -> {cat_name.title()}",
                )

    # --- 2. Package.json scripts ---
    if "package.json" in root_files:
        pm = "npm"
        if "yarn" in facts.package_managers:
            pm = "yarn"
        elif "pnpm" in facts.package_managers:
            pm = "pnpm"
        elif "bun" in facts.package_managers:
            pm = "bun"

        add(install, f"{pm} install", "Install Node dependencies", "HIGH", "package.json")

        pkg_path = root / "package.json"
        try:
            data = json.loads(pkg_path.read_text(encoding="utf-8"))
            scripts = data.get("scripts", {}) if isinstance(data, dict) else {}
            if isinstance(scripts, dict):
                for script_name, script_cmd in scripts.items():
                    if not isinstance(script_cmd, str):
                        continue
                    if script_name in ("start", "test"):
                        cmd = f"{pm} {script_name}"
                    else:
                        cmd = f"{pm} run {script_name}"

                    if "test" in script_name:
                        cat = test
                    elif "build" in script_name:
                        cat = build
                    elif script_name in ("start", "dev", "serve") or script_name.startswith(
                        ("start:", "dev:", "serve:")
                    ):
                        cat = run
                    else:
                        continue

                    add(
                        cat,
                        cmd,
                        f"Run '{script_name}' script",
                        "HIGH",
                        f"package.json scripts -> {script_name}",
                    )
        except (OSError, json.JSONDecodeError):
            pass

    # --- 3. Python manifests ---
    python_manifests = [
        m
        for m in (
            "requirements.txt",
            "pyproject.toml",
            "Pipfile",
            "poetry.lock",
            "uv.lock",
            "setup.py",
        )
        if m in root_files
    ]
    if python_manifests:
        if "poetry.lock" in python_manifests:
            add(install, "poetry install", "Install dependencies via Poetry", "HIGH", "poetry.lock")
        elif "Pipfile" in python_manifests:
            add(install, "pipenv install", "Install dependencies via Pipenv", "HIGH", "Pipfile")
        elif "uv.lock" in python_manifests:
            add(install, "uv sync", "Install dependencies via uv", "HIGH", "uv.lock")
        elif "requirements.txt" in python_manifests:
            add(
                install,
                "pip install -r requirements.txt",
                "Install Python dependencies",
                "HIGH",
                "requirements.txt",
            )
        elif "pyproject.toml" in python_manifests or "setup.py" in python_manifests:
            add(
                install,
                "pip install .",
                "Install Python package",
                "HIGH",
                "pyproject.toml / setup.py",
            )

    # Console scripts declared in pyproject.toml.
    if "pyproject.toml" in root_files:
        for script_name in _extract_pyproject_scripts(root / "pyproject.toml"):
            add(
                run,
                script_name,
                f"Run console script '{script_name}'",
                "HIGH",
                f"pyproject.toml scripts -> {script_name}",
            )

    # Python entry points -> Run commands.
    for ep in entrypoints:
        if ep.type not in ("python_module", "python_script"):
            continue
        if ep.reason.startswith("Resolved pyproject.toml script pointer"):
            # A console-script command is emitted from the manifest above.
            continue
        if ep.path.endswith("__main__.py"):
            cmd = _python_module_command(ep.path)
        elif "/" not in ep.path or ep.type == "python_script":
            cmd = f"python {ep.path}"
        else:
            continue
        add(
            run,
            cmd,
            "Execute Python entry point",
            "MEDIUM",
            f"Detected Python entry point: {ep.path}",
        )

    # --- 4. Docker ---
    if "Dockerfile" in root_files:
        add(build, "docker build -t app .", "Build Docker image", "HIGH", "Dockerfile")
        add(run, "docker run app", "Run Docker image", "HIGH", "Dockerfile")

    for compose_name in ("docker-compose.yml", "compose.yml"):
        if compose_name in root_files:
            add(run, "docker compose up", "Start Docker compose services", "HIGH", compose_name)
            break

    # --- 5. Makefile ---
    for makefile_name in ("Makefile", "makefile"):
        if makefile_name in root_files:
            make_path = root / makefile_name
            try:
                content = make_path.read_text(encoding="utf-8", errors="ignore")
                targets: list[str] = []
                for line in content.splitlines():
                    if (
                        line.strip()
                        and not line.startswith("\t")
                        and not line.startswith("#")
                        and ":" in line
                    ):
                        target = line.split(":", 1)[0].strip()
                        if (
                            target
                            and " " not in target
                            and "=" not in target
                            and not target.startswith(".")
                            and "%" not in target
                            and "$" not in target
                        ):
                            targets.append(target)

                category_map = {
                    "install": install,
                    "build": build,
                    "run": run,
                    "test": test,
                    "dev": run,
                    "all": build,
                    "start": run,
                    "serve": run,
                }
                for target in targets:
                    if target in category_map:
                        cat = category_map[target]
                    elif any(k in target for k in ("install", "setup")):
                        cat = install
                    elif "test" in target:
                        cat = test
                    elif any(k in target for k in ("build", "compile")):
                        cat = build
                    elif any(k in target for k in ("run", "start", "serve", "dev")):
                        cat = run
                    else:
                        continue
                    add(
                        cat,
                        f"make {target}",
                        f"Make target '{target}'",
                        "HIGH",
                        f"Makefile -> {target}",
                    )
            except OSError:
                pass
            break

    # --- 5b. CMake ---
    if "CMakeLists.txt" in root_files:
        add(
            build,
            "cmake -S . -B build",
            "Configure CMake build",
            "MEDIUM",
            "CMakeLists.txt",
        )
        add(build, "cmake --build build", "Build CMake project", "MEDIUM", "CMakeLists.txt")

    # --- 6. Go & Rust ---
    if "go.mod" in root_files:
        add(install, "go mod download", "Download Go modules", "HIGH", "go.mod")
        add(test, "go test ./...", "Run Go tests", "HIGH", "go.mod")
        go_eps = [ep for ep in entrypoints if ep.type == "go_main"]
        for ep in go_eps:
            parts = ep.path.split("/")
            if len(parts) == 1:
                add(run, "go run .", "Run Go application", "MEDIUM", "go_main entry point in root")
            elif len(parts) >= GO_CMD_MIN_PARTS and parts[0] == "cmd":
                app_dir = "/".join(parts[1:-1])
                add(
                    run,
                    f"go run ./cmd/{app_dir}",
                    f"Run Go application ({app_dir})",
                    "MEDIUM",
                    f"go_main entry point in cmd/{app_dir}",
                )
            else:
                package_dir = "/".join(parts[:-1])
                add(
                    run,
                    f"go run ./{package_dir}",
                    f"Run Go application ({package_dir})",
                    "MEDIUM",
                    f"go_main entry point in {package_dir}",
                )

    if "Cargo.toml" in root_files:
        add(build, "cargo build", "Build Rust project", "HIGH", "Cargo.toml")
        add(test, "cargo test", "Run Rust tests", "HIGH", "Cargo.toml")
        cargo_data = load_toml(root / "Cargo.toml") or {}
        cargo_raw_bins = cargo_data.get("bin")
        cargo_bins: list[object] = cargo_raw_bins if isinstance(cargo_raw_bins, list) else []
        if len(cargo_bins) == 1:
            add(run, "cargo run", "Run Rust binary", "MEDIUM", "Cargo.toml [[bin]]")
        else:
            rust_eps = [ep for ep in entrypoints if ep.type == "rust_main"]
            for ep in rust_eps:
                if ep.path == "src/main.rs":
                    add(
                        run,
                        "cargo run",
                        "Run Rust binary",
                        "MEDIUM",
                        f"rust_main entry point {ep.path}",
                    )
                elif ep.path.startswith("src/bin/") and ep.path.endswith(".rs"):
                    rest = ep.path[len("src/bin/") : -len(".rs")]
                    bin_name = rest.split("/")[0]
                    add(
                        run,
                        f"cargo run --bin {bin_name}",
                        "Run Rust binary",
                        "MEDIUM",
                        f"rust_main entry point {ep.path}",
                    )
                elif ep.path.endswith("/src/main.rs"):
                    bin_name = ep.path.split("/")[-3]
                    add(
                        run,
                        f"cargo run --bin {bin_name}",
                        "Run Rust binary",
                        "MEDIUM",
                        f"rust_main entry point {ep.path}",
                    )
                elif ep.path.endswith("/main.rs"):
                    bin_name = ep.path.split("/")[-2]
                    add(
                        run,
                        f"cargo run --bin {bin_name}",
                        "Run Rust binary",
                        "MEDIUM",
                        f"rust_main entry point {ep.path}",
                    )
                else:
                    bin_name = ep.path.split("/")[-1].removesuffix(".rs")
                    add(
                        run,
                        f"cargo run --bin {bin_name}",
                        "Run Rust binary",
                        "MEDIUM",
                        f"rust_main entry point {ep.path}",
                    )

    # --- 7. Maven ---
    if "pom.xml" in root_files:
        maven = "./mvnw" if (root / "mvnw").exists() else "mvn"
        add(build, f"{maven} compile", "Build Java project (Maven)", "MEDIUM", "pom.xml")
        if "Spring Boot" in facts.frameworks:
            add(run, f"{maven} spring-boot:run", "Run Spring Boot application", "MEDIUM", "pom.xml")
        add(test, f"{maven} test", "Run Java tests (Maven)", "MEDIUM", "pom.xml")

    # --- 7b. Django manage.py ---
    if "manage.py" in root_files and "Django" in facts.frameworks:
        add(
            run,
            "python manage.py runserver",
            "Run Django development server",
            "MEDIUM",
            "manage.py + Django",
        )

    # --- 8. Test command fallback for Python ---
    dependency_names = {d.name for d in facts.dependencies} | {
        d.name for d in facts.dev_dependencies
    }
    if "pytest" in dependency_names:
        add(test, "pytest", "Run pytest", "MEDIUM", "dependencies -> pytest")
    elif python_manifests and not test:
        add(
            test,
            "python -m unittest discover",
            "Run unittest (inferred fallback)",
            "LOW",
            "repository structure",
        )

    # --- 9. Abstain on run commands for pure libraries ---
    app_frameworks = {
        "FastAPI",
        "Django",
        "Flask",
        "Starlette",
        "Express",
        "Fastify",
        "Koa",
        "NestJS",
        "Next.js",
        "Nuxt",
        "React",
        "Vue.js",
        "Angular",
        "Svelte",
        "Gin",
        "Echo",
        "Fiber",
        "Spring Boot",
    }
    executable_ep_types = {
        "cli_entry",
        "python_module",
        "python_script",
        "go_main",
        "rust_main",
        "java_main",
        "csharp_main",
        "cpp_main",
    }
    has_executable_ep = any(ep.type in executable_ep_types for ep in entrypoints)
    has_library_ep = any(ep.type == "library_entry" for ep in entrypoints)
    has_app_framework = any(fw in app_frameworks for fw in facts.frameworks)
    if has_library_ep and not has_executable_ep and not has_app_framework:
        run.clear()

    def dedup(lst: list[RunInstruction]) -> list[RunInstruction]:
        by_command: dict[str, RunInstruction] = {}
        order: list[str] = []
        for item in lst:
            existing = by_command.get(item.command)
            if existing is None:
                by_command[item.command] = item
                order.append(item.command)
            elif CONFIDENCE_ORDER.get(item.confidence, 0) > CONFIDENCE_ORDER.get(
                existing.confidence, 0
            ):
                by_command[item.command] = item
        return [by_command[command] for command in order]

    return RunInstructions(
        install=dedup(install),
        build=dedup(build),
        run=dedup(run),
        test=dedup(test),
    )
