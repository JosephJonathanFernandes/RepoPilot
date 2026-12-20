"""Fact extraction — derives languages, manifests, package managers, frameworks,
and dependencies from a repository inventory."""

from __future__ import annotations

import configparser
import json
import re
from pathlib import Path
from typing import Any

from repopilot.models import Dependency, RepositoryFacts, RepositoryInventory
from repopilot.utils import load_toml

# Manifest files whose basenames are meaningful anywhere in the repository
# (e.g. workspace package.json files inside a monorepo).
MANIFEST_FILENAMES = {
    "requirements.txt",
    "requirements-dev.txt",
    "pyproject.toml",
    "setup.py",
    "setup.cfg",
    "Pipfile",
    "poetry.lock",
    "uv.lock",
    "package.json",
    "package-lock.json",
    "yarn.lock",
    "pnpm-lock.yaml",
    "bun.lockb",
    "go.mod",
    "Cargo.toml",
    "pom.xml",
    "CMakeLists.txt",
}

FRAMEWORK_MAPPING = {
    "fastapi": "FastAPI",
    "django": "Django",
    "flask": "Flask",
    "click": "Click",
    "pytest": "pytest",
    "starlette": "Starlette",
    "react": "React",
    "express": "Express",
    "next": "Next.js",
    "nuxt": "Nuxt",
    "vue": "Vue.js",
    "@angular/core": "Angular",
    "svelte": "Svelte",
    "fastify": "Fastify",
    "koa": "Koa",
    "@nestjs/core": "NestJS",
    "gin": "Gin",
    "cobra": "Cobra",
    "spring-boot": "Spring Boot",
    "tokio": "Tokio",
}


def _parse_version_spec(version_raw: Any) -> str:
    """Normalize a version specifier from various manifest formats."""
    if version_raw is None:
        return ""
    if isinstance(version_raw, dict):
        return str(version_raw.get("version", ""))
    return str(version_raw).strip()


def _register_framework(name: str, frameworks: set[str]) -> None:
    """Map a dependency name to a known framework when applicable."""
    fw = FRAMEWORK_MAPPING.get(name.lower())
    if fw:
        frameworks.add(fw)


def _parse_requirement_line(line: str) -> tuple[str, str] | None:
    """Parse a single requirement line into (name, version-spec)."""
    cleaned = line.split("#", 1)[0].strip()
    if not cleaned or cleaned.startswith("-"):
        return None
    lower = cleaned.lower()
    if lower.startswith(("git+", "http://", "https://", "file://")):
        return None
    if "://" in cleaned and " @ " not in cleaned:
        # Direct URL requirements without a package name are not useful facts.
        return None
    match = re.match(r"^([A-Za-z0-9][A-Za-z0-9._-]*)", cleaned)
    if not match:
        return None
    raw_name = match.group(1)
    version_part = cleaned[len(raw_name) :].strip()
    return raw_name.lower(), version_part


def _add_requirement(line: str, dependencies: list[Dependency], frameworks: set[str]) -> None:
    parsed = _parse_requirement_line(line)
    if not parsed:
        return
    name, version = parsed
    dependencies.append(Dependency(name=name, version=version))
    _register_framework(name, frameworks)


def _parse_requirements_txt(
    filepath: Path, dependencies: list[Dependency], frameworks: set[str]
) -> None:
    """Parse a pip requirements.txt file."""
    try:
        content = filepath.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return
    for raw_line in content.splitlines():
        stripped = raw_line.strip()
        if not stripped or stripped.startswith(("-r", "--requirement", "-c", "--constraint")):
            continue
        _add_requirement(stripped, dependencies, frameworks)


def _parse_pyproject_toml(
    filepath: Path,
    dependencies: list[Dependency],
    frameworks: set[str],
    package_managers: set[str],
) -> None:
    """Parse a pyproject.toml file (PEP 621, PEP 735 + Poetry)."""
    data = load_toml(filepath)
    if not data:
        return

    tool = data.get("tool", {})
    poetry: dict[str, Any] | None = None
    if isinstance(tool, dict) and isinstance(tool.get("poetry"), dict):
        poetry = tool["poetry"]

    if poetry is not None:
        package_managers.add("poetry")
        for section_name in ("dependencies", "dev-dependencies"):
            deps = poetry.get(section_name, {})
            if not isinstance(deps, dict):
                continue
            for name, version in deps.items():
                if name.lower() == "python":
                    continue
                dependencies.append(
                    Dependency(name=name.lower(), version=_parse_version_spec(version))
                )
                _register_framework(name, frameworks)
        groups = poetry.get("group", {})
        if isinstance(groups, dict):
            for group in groups.values():
                if not isinstance(group, dict):
                    continue
                deps = group.get("dependencies", {})
                if not isinstance(deps, dict):
                    continue
                for name, version in deps.items():
                    dependencies.append(
                        Dependency(name=name.lower(), version=_parse_version_spec(version))
                    )
                    _register_framework(name, frameworks)

    if poetry is None:
        package_managers.add("pip")

    # PEP 621 project.dependencies.
    project = data.get("project", {})
    if isinstance(project, dict):
        deps = project.get("dependencies", [])
        if isinstance(deps, list):
            for dep_str in deps:
                if isinstance(dep_str, str):
                    _add_requirement(dep_str, dependencies, frameworks)

        # PEP 621 optional-dependencies.
        optional = project.get("optional-dependencies", {})
        if isinstance(optional, dict):
            for group_deps in optional.values():
                if isinstance(group_deps, list):
                    for dep_str in group_deps:
                        if isinstance(dep_str, str):
                            _add_requirement(dep_str, dependencies, frameworks)

    # PEP 735 dependency-groups (e.g. [dependency-groups] dev = ["pytest"]).
    dep_groups = data.get("dependency-groups", {})
    if isinstance(dep_groups, dict):
        for group_deps in dep_groups.values():
            if isinstance(group_deps, list):
                for dep_str in group_deps:
                    if isinstance(dep_str, str):
                        _add_requirement(dep_str, dependencies, frameworks)


def _parse_package_json(
    filepath: Path, dependencies: list[Dependency], frameworks: set[str]
) -> None:
    """Parse a package.json file."""
    try:
        content = filepath.read_text(encoding="utf-8", errors="ignore")
        data = json.loads(content)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return
    if not isinstance(data, dict):
        return

    all_deps: dict[str, str] = {}
    for section in ("dependencies", "devDependencies", "peerDependencies", "optionalDependencies"):
        section_deps = data.get(section, {})
        if isinstance(section_deps, dict):
            all_deps.update(section_deps)

    for name, version in all_deps.items():
        name_lower = name.lower()
        dependencies.append(Dependency(name=name_lower, version=str(version)))
        _register_framework(name_lower, frameworks)


def _parse_cargo_toml(filepath: Path, dependencies: list[Dependency], frameworks: set[str]) -> None:
    """Parse a Cargo.toml file."""
    frameworks.add("Rust/Cargo")
    data = load_toml(filepath)
    if not data:
        return
    for section in ("dependencies", "dev-dependencies", "build-dependencies"):
        deps = data.get(section, {})
        if isinstance(deps, dict):
            for name, version in deps.items():
                dependencies.append(
                    Dependency(name=name.lower(), version=_parse_version_spec(version))
                )
                _register_framework(name, frameworks)


def _parse_go_mod(filepath: Path, dependencies: list[Dependency], frameworks: set[str]) -> None:
    """Parse a go.mod file (module name + require directives)."""
    try:
        content = filepath.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return

    frameworks.add("Go modules")
    require_block = re.compile(r"require\s*\((.*?)\)", re.DOTALL)
    single_require = re.compile(r"^require\s+([^\s(]+)\s+([^\s]+)", re.MULTILINE)

    entries: list[tuple[str, str]] = []
    for block in require_block.finditer(content):
        for raw_line in block.group(1).splitlines():
            line = raw_line.strip()
            match = re.match(r"^([^\s]+)\s+([^\s]+)", line)
            if match:
                entries.append((match.group(1), match.group(2)))
    for match in single_require.finditer(content):
        entries.append((match.group(1), match.group(2)))

    for module_name, version in entries:
        dependencies.append(Dependency(name=module_name.lower(), version=version))
        lower = module_name.lower()
        if "gin-gonic/gin" in lower:
            frameworks.add("Gin")
        elif "spf13/cobra" in lower:
            frameworks.add("Cobra")
        elif "labstack/echo" in lower:
            frameworks.add("Echo")
        elif "gofiber/fiber" in lower:
            frameworks.add("Fiber")


def _parse_pipfile(
    filepath: Path,
    dependencies: list[Dependency],
    frameworks: set[str],
    package_managers: set[str],
) -> None:
    """Parse a Pipfile (pipenv)."""
    data = load_toml(filepath)
    if not data:
        return
    package_managers.add("pipenv")
    for section in ("packages", "dev-packages"):
        deps = data.get(section, {})
        if isinstance(deps, dict):
            for name, version in deps.items():
                dependencies.append(
                    Dependency(name=name.lower(), version=_parse_version_spec(version))
                )
                _register_framework(name, frameworks)


def _parse_setup_cfg(filepath: Path, dependencies: list[Dependency], frameworks: set[str]) -> None:
    """Parse setup.cfg for install_requires (best effort via ini-style parsing)."""
    try:
        parser = configparser.ConfigParser()
        parser.read(filepath, encoding="utf-8")
        if parser.has_option("options", "install_requires"):
            raw = parser.get("options", "install_requires")
            for line in raw.splitlines():
                _add_requirement(line, dependencies, frameworks)
    except (configparser.Error, OSError):
        pass


def _parse_pom_xml(filepath: Path, dependencies: list[Dependency], frameworks: set[str]) -> None:
    """Parse a Maven pom.xml for dependency coordinates and Spring Boot."""
    try:
        content = filepath.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return
    if "spring-boot" in content.lower():
        frameworks.add("Spring Boot")
    for match in re.finditer(
        r"<dependency>.*?<groupId>\s*([^<\s]+)\s*</groupId>.*?"
        r"<artifactId>\s*([^<\s]+)\s*</artifactId>(?:.*?<version>\s*([^<\s]+)\s*</version>)?",
        content,
        re.DOTALL,
    ):
        group_id, artifact_id, version = match.group(1), match.group(2), match.group(3) or ""
        dependencies.append(
            Dependency(name=f"{group_id}:{artifact_id}".lower(), version=version.strip())
        )
        _register_framework(artifact_id.lower(), frameworks)


def extract_facts(inventory: RepositoryInventory) -> RepositoryFacts:
    """Extract ground-truth facts from a repository inventory."""
    languages: dict[str, int] = {}
    manifests: list[str] = []
    package_managers: set[str] = set()
    frameworks: set[str] = set()
    dependencies: list[Dependency] = []

    # --- 1. Languages ---
    lang_map = {
        ".py": "Python",
        ".js": "JavaScript",
        ".jsx": "JavaScript",
        ".mjs": "JavaScript",
        ".cjs": "JavaScript",
        ".ts": "TypeScript",
        ".tsx": "TypeScript",
        ".java": "Java",
        ".c": "C",
        ".cpp": "C++",
        ".cc": "C++",
        ".cxx": "C++",
        ".h": "C/C++",
        ".hpp": "C/C++",
        ".cs": "C#",
        ".go": "Go",
        ".rs": "Rust",
        ".rb": "Ruby",
        ".php": "PHP",
        ".kt": "Kotlin",
        ".swift": "Swift",
    }

    for ext, count in inventory.file_statistics.items():
        if ext in lang_map:
            lang = lang_map[ext]
            languages[lang] = languages.get(lang, 0) + count

    # --- 2. Manifests & package managers ---
    root_path = Path(inventory.root)
    root_files = {f.path for f in inventory.files if "/" not in f.path}

    # Discover manifests anywhere in the tree (e.g. workspace packages) for the
    # manifest inventory, while only parsing root manifests for authoritative facts.
    manifests = sorted(
        f.path for f in inventory.files if f.path.rsplit("/", 1)[-1] in MANIFEST_FILENAMES
    )

    # Python.
    if "requirements.txt" in root_files:
        package_managers.add("pip")
        _parse_requirements_txt(root_path / "requirements.txt", dependencies, frameworks)
    if "requirements-dev.txt" in root_files:
        package_managers.add("pip")
        _parse_requirements_txt(root_path / "requirements-dev.txt", dependencies, frameworks)
    if "pyproject.toml" in root_files:
        _parse_pyproject_toml(
            root_path / "pyproject.toml", dependencies, frameworks, package_managers
        )
    if "setup.py" in root_files:
        package_managers.add("pip")
    if "setup.cfg" in root_files:
        package_managers.add("pip")
        _parse_setup_cfg(root_path / "setup.cfg", dependencies, frameworks)
    if "Pipfile" in root_files:
        _parse_pipfile(root_path / "Pipfile", dependencies, frameworks, package_managers)
    if "poetry.lock" in root_files:
        package_managers.add("poetry")
    if "uv.lock" in root_files:
        package_managers.add("uv")

    # JavaScript / TypeScript.
    if "package.json" in root_files:
        package_managers.add("npm")
        _parse_package_json(root_path / "package.json", dependencies, frameworks)
    if "package-lock.json" in root_files:
        package_managers.add("npm")
    if "yarn.lock" in root_files:
        package_managers.add("yarn")
    if "pnpm-lock.yaml" in root_files:
        package_managers.add("pnpm")
    if "bun.lockb" in root_files:
        package_managers.add("bun")

    # Go.
    if "go.mod" in root_files:
        package_managers.add("go modules")
        _parse_go_mod(root_path / "go.mod", dependencies, frameworks)

    # Rust.
    if "Cargo.toml" in root_files:
        package_managers.add("cargo")
        _parse_cargo_toml(root_path / "Cargo.toml", dependencies, frameworks)

    # Java / Maven.
    if "pom.xml" in root_files:
        package_managers.add("maven")
        _parse_pom_xml(root_path / "pom.xml", dependencies, frameworks)

    return RepositoryFacts(
        languages=languages,
        manifests=manifests,
        package_managers=sorted(package_managers),
        frameworks=sorted(frameworks),
        dependencies=dependencies,
    )
