"""Workspace discovery — detects monorepo declarations and their packages."""

from __future__ import annotations

import configparser
import fnmatch
import json
import re
from pathlib import Path
from typing import Any

from repopilot.models import RepositoryInventory, Workspace, WorkspacePackage
from repopilot.utils import ensure_posix, load_toml

_MODULE_VERSION_RE = re.compile(r"^v\d+$")
_POM_MODULES_RE = re.compile(r"<modules\b[^>]*>(.*?)</modules>", re.DOTALL | re.IGNORECASE)
_POM_MODULE_RE = re.compile(r"<module>\s*([^<\s]+)\s*</module>", re.IGNORECASE)
_GO_WORK_USE_RE = re.compile(r"^\s*use\s+(.+?)\s*$")
_GO_WORK_BLOCK_START_RE = re.compile(r"^\s*use\s*\(\s*(.*?)\s*\)?\s*$")


def _read_json(path: Path) -> dict[str, Any] | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8", errors="ignore"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) else None


def _clean_str(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


def _file_map(inventory: RepositoryInventory) -> dict[str, dict[str, str]]:
    files_by_dir: dict[str, dict[str, str]] = {}
    for info in inventory.files:
        directory = info.path.rsplit("/", 1)[0] if "/" in info.path else ""
        filename = info.path.rsplit("/", 1)[-1]
        files_by_dir.setdefault(directory, {})[filename] = info.path
    return files_by_dir


def _match_parts(path_parts: tuple[str, ...], pattern_parts: tuple[str, ...]) -> bool:
    if not pattern_parts:
        return not path_parts
    head = pattern_parts[0]
    if head == "**":
        if _match_parts(path_parts, pattern_parts[1:]):
            return True
        return bool(path_parts) and _match_parts(path_parts[1:], pattern_parts)
    if not path_parts:
        return False
    return fnmatch.fnmatchcase(path_parts[0], head) and _match_parts(
        path_parts[1:], pattern_parts[1:]
    )


def _normalize_pattern(raw: str) -> str:
    pattern = ensure_posix(raw.strip()).strip()
    while pattern.startswith("./"):
        pattern = pattern[2:]
    return pattern.strip("/")


def _expand_member_dirs(patterns: list[Any], directories: set[str]) -> list[str]:
    selected: set[str] = set()
    known_dirs = sorted(directory for directory in directories if directory)
    for raw in patterns:
        if not isinstance(raw, str):
            continue
        pattern = _normalize_pattern(raw)
        if not pattern:
            continue
        exclude = pattern.startswith("!")
        if exclude:
            pattern = _normalize_pattern(pattern[1:])
            if not pattern:
                continue
        pattern_parts = tuple(part for part in pattern.split("/") if part and part != ".")
        matched = {
            directory
            for directory in known_dirs
            if _match_parts(tuple(directory.split("/")), pattern_parts)
        }
        if exclude:
            selected -= matched
        else:
            selected |= matched
    return sorted(selected)


def _js_package(root: Path, directory: str, ecosystem: str) -> WorkspacePackage | None:
    manifest = f"{directory}/package.json"
    data = _read_json(root / manifest)
    if data is None:
        return None
    name = _clean_str(data.get("name")) or directory.rsplit("/", 1)[-1]
    return WorkspacePackage(
        path=directory,
        name=name,
        ecosystem=ecosystem,
        manifest=manifest,
        version=_clean_str(data.get("version")),
        description=_clean_str(data.get("description")),
    )


def _parse_pnpm_workspace(path: Path) -> list[str]:
    try:
        lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()
    except OSError:
        return []
    patterns: list[str] = []
    in_packages = False
    for raw_line in lines:
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if not raw_line[:1].isspace() and not stripped.startswith("-"):
            in_packages = stripped.split(":", 1)[0].strip() == "packages"
            if in_packages and ":" in stripped:
                inline = stripped.split(":", 1)[1].strip()
                if inline.startswith("[") and inline.endswith("]"):
                    body = inline[1:-1]
                    for item in body.split(","):
                        cleaned = item.strip().strip("'\"").strip()
                        if cleaned:
                            patterns.append(cleaned)
            continue
        if not in_packages or not stripped.startswith("-"):
            continue
        value = stripped[1:].strip()
        if value and value[0] in ("'", '"'):
            quote = value[0]
            end = value.find(quote, 1)
            if end == -1:
                continue
            value = value[1:end]
        else:
            value = value.split(" #", 1)[0].strip()
        # Unbalanced flow collections indicate malformed YAML; skip the entry.
        if value and value[0] in ("[", "{") and value[-1] != {"[": "]", "{": "}"}[value[0]]:
            continue
        if value:
            patterns.append(value)
    return patterns


def _detect_js_workspace(
    root: Path, files_by_dir: dict[str, dict[str, str]], directories: set[str]
) -> Workspace | None:
    root_files = files_by_dir.get("", {})
    declaration = ""
    ecosystem = ""
    patterns: list[str] = []

    if "pnpm-workspace.yaml" in root_files:
        patterns = _parse_pnpm_workspace(root / "pnpm-workspace.yaml")
        if patterns:
            declaration, ecosystem = "pnpm-workspace.yaml", "pnpm"

    if not patterns and "package.json" in root_files:
        data = _read_json(root / "package.json") or {}
        workspaces = data.get("workspaces")
        raw_patterns: list[Any] = []
        if isinstance(workspaces, list):
            raw_patterns = workspaces
        elif isinstance(workspaces, dict) and isinstance(workspaces.get("packages"), list):
            raw_patterns = workspaces["packages"]
        patterns = [str(item) for item in raw_patterns if isinstance(item, str)]
        if patterns:
            declaration = "package.json"
            if "yarn.lock" in root_files:
                ecosystem = "yarn"
            elif "bun.lockb" in root_files:
                ecosystem = "bun"
            else:
                ecosystem = "npm"

    if not patterns and "lerna.json" in root_files:
        data = _read_json(root / "lerna.json") or {}
        raw = data.get("packages")
        if isinstance(raw, list):
            patterns = [str(item) for item in raw if isinstance(item, str)]
            if patterns:
                declaration, ecosystem = "lerna.json", "lerna"

    if not declaration:
        return None

    packages: list[WorkspacePackage] = []
    for directory in _expand_member_dirs(patterns, directories):
        package = _js_package(root, directory, ecosystem)
        if package is not None:
            packages.append(package)
    return Workspace(
        declaration=declaration,
        ecosystem=ecosystem,
        patterns=[_normalize_pattern(pattern) for pattern in patterns],
        packages=packages,
    )


def _cargo_field(package: dict[str, Any], defaults: dict[str, Any], key: str) -> str:
    value = package.get(key)
    if isinstance(value, dict) and value.get("workspace") is True:
        return _clean_str(defaults.get(key))
    return _clean_str(value)


def _detect_cargo_workspace(
    root: Path, files_by_dir: dict[str, dict[str, str]], directories: set[str]
) -> Workspace | None:
    if "Cargo.toml" not in files_by_dir.get("", {}):
        return None
    data = load_toml(root / "Cargo.toml") or {}
    workspace = data.get("workspace")
    if not isinstance(workspace, dict):
        return None
    members = workspace.get("members")
    if not isinstance(members, list) or not members:
        return None
    excludes = workspace.get("exclude")
    patterns = [str(item) for item in members if isinstance(item, str)]
    if isinstance(excludes, list):
        patterns.extend(f"!{item}" for item in excludes if isinstance(item, str))
    defaults = workspace.get("package")
    default_fields = defaults if isinstance(defaults, dict) else {}

    packages: list[WorkspacePackage] = []
    for directory in _expand_member_dirs(patterns, directories):
        manifest = f"{directory}/Cargo.toml"
        if "Cargo.toml" not in files_by_dir.get(directory, {}):
            continue
        member_data = load_toml(root / manifest) or {}
        package = member_data.get("package")
        if not isinstance(package, dict):
            continue
        name = _cargo_field(package, default_fields, "name") or directory.rsplit("/", 1)[-1]
        packages.append(
            WorkspacePackage(
                path=directory,
                name=name,
                ecosystem="cargo",
                manifest=manifest,
                version=_cargo_field(package, default_fields, "version"),
                description=_cargo_field(package, default_fields, "description"),
            )
        )
    return Workspace(
        declaration="Cargo.toml",
        ecosystem="cargo",
        patterns=[_normalize_pattern(pattern.lstrip("!")) for pattern in patterns],
        packages=packages,
    )


def _parse_go_work(path: Path) -> list[str]:
    try:
        lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()
    except OSError:
        return []
    paths: list[str] = []
    in_block = False
    for raw_line in lines:
        line = raw_line.split("//", 1)[0].strip()
        if not line:
            continue
        if in_block:
            if line.startswith(")"):
                in_block = False
                continue
            tokens = line.split()
        else:
            block_match = _GO_WORK_BLOCK_START_RE.match(line)
            if block_match and "(" in line:
                in_block = True
                remainder = block_match.group(1).strip()
                tokens = remainder.split() if remainder else []
            else:
                single_match = _GO_WORK_USE_RE.match(line)
                if not single_match:
                    continue
                tokens = single_match.group(1).split()
        for token in tokens:
            cleaned = token.strip().strip('"').strip("'")
            if not cleaned or cleaned in ("(", ")"):
                continue
            paths.append(cleaned)
    return paths


def _go_package_name(go_mod_path: Path) -> str:
    try:
        content = go_mod_path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return ""
    match = re.search(r"(?m)^\s*module\s+(\S+)", content)
    if not match:
        return ""
    module = match.group(1).strip().strip('"')
    parts = [part for part in module.split("/") if part]
    while len(parts) > 1 and _MODULE_VERSION_RE.match(parts[-1]):
        parts.pop()
    return parts[-1] if parts else ""


def _detect_go_workspace(root: Path, files_by_dir: dict[str, dict[str, str]]) -> Workspace | None:
    if "go.work" not in files_by_dir.get("", {}):
        return None
    raw_paths = _parse_go_work(root / "go.work")
    if not raw_paths:
        return None
    packages: list[WorkspacePackage] = []
    seen: set[str] = set()
    for raw_path in raw_paths:
        directory = _normalize_pattern(raw_path)
        if not directory or directory == "." or directory in seen:
            continue
        seen.add(directory)
        manifest = f"{directory}/go.mod"
        if "go.mod" not in files_by_dir.get(directory, {}):
            continue
        name = _go_package_name(root / manifest) or directory.rsplit("/", 1)[-1]
        packages.append(
            WorkspacePackage(
                path=directory,
                name=name,
                ecosystem="go",
                manifest=manifest,
            )
        )
    return Workspace(
        declaration="go.work",
        ecosystem="go",
        patterns=[_normalize_pattern(path) for path in raw_paths],
        packages=packages,
    )


def _xml_project_field(content: str, tag: str) -> str:
    scoped = re.sub(r"<parent\b[^>]*>.*?</parent>", "", content, flags=re.DOTALL | re.IGNORECASE)
    scoped = re.sub(
        r"<(?:dependencies|dependencyManagement|build|profiles)\b[^>]*>.*?</(?:dependencies|dependencyManagement|build|profiles)>",
        "",
        scoped,
        flags=re.DOTALL | re.IGNORECASE,
    )
    match = re.search(rf"<{tag}(?:\s[^>]*)?>(.*?)</{tag}>", scoped, re.DOTALL)
    if not match:
        return ""
    value = re.sub(r"<[^>]+>", "", match.group(1))
    return " ".join(value.split())


def _detect_maven_workspace(
    root: Path, files_by_dir: dict[str, dict[str, str]], directories: set[str]
) -> Workspace | None:
    if "pom.xml" not in files_by_dir.get("", {}):
        return None
    try:
        content = (root / "pom.xml").read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return None
    modules_block = _POM_MODULES_RE.search(content)
    if not modules_block:
        return None
    modules = _POM_MODULE_RE.findall(modules_block.group(1))
    if not modules:
        return None
    patterns = [module for module in modules if not module.startswith("..")]
    packages: list[WorkspacePackage] = []
    for directory in _expand_member_dirs(patterns, directories):
        manifest = f"{directory}/pom.xml"
        if "pom.xml" not in files_by_dir.get(directory, {}):
            continue
        try:
            member_content = (root / manifest).read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        name = _xml_project_field(member_content, "artifactId") or directory.rsplit("/", 1)[-1]
        packages.append(
            WorkspacePackage(
                path=directory,
                name=name,
                ecosystem="maven",
                manifest=manifest,
                version=_xml_project_field(member_content, "version"),
                description=_xml_project_field(member_content, "description"),
            )
        )
    return Workspace(
        declaration="pom.xml",
        ecosystem="maven",
        patterns=[_normalize_pattern(pattern) for pattern in modules],
        packages=packages,
    )


def _python_package(root: Path, directory: str, manifest: str) -> WorkspacePackage | None:
    name = ""
    version = ""
    description = ""
    manifest_path = root / manifest
    if manifest.endswith("pyproject.toml"):
        data = load_toml(manifest_path) or {}
        project = data.get("project")
        if isinstance(project, dict):
            name = _clean_str(project.get("name"))
            version = _clean_str(project.get("version"))
            description = _clean_str(project.get("description"))
        tool = data.get("tool")
        poetry = tool.get("poetry") if isinstance(tool, dict) else None
        if isinstance(poetry, dict):
            name = name or _clean_str(poetry.get("name"))
            version = version or _clean_str(poetry.get("version"))
            description = description or _clean_str(poetry.get("description"))
    elif manifest.endswith("setup.cfg"):
        parser = configparser.ConfigParser(interpolation=None)
        try:
            parser.read(manifest_path, encoding="utf-8")
        except (configparser.Error, OSError):
            parser = configparser.ConfigParser(interpolation=None)
        if parser.has_section("metadata"):
            section = parser["metadata"]
            name = section.get("name", "").strip()
            version = section.get("version", "").strip()
            description = section.get("description", "").strip()
    if not manifest.endswith(("pyproject.toml", "setup.cfg")):
        return None
    return WorkspacePackage(
        path=directory,
        name=name or directory.rsplit("/", 1)[-1],
        ecosystem="uv",
        manifest=manifest,
        version=version,
        description=description,
    )


def _detect_uv_workspace(
    root: Path, files_by_dir: dict[str, dict[str, str]], directories: set[str]
) -> Workspace | None:
    if "pyproject.toml" not in files_by_dir.get("", {}):
        return None
    data = load_toml(root / "pyproject.toml") or {}
    tool = data.get("tool")
    uv = tool.get("uv") if isinstance(tool, dict) else None
    workspace = uv.get("workspace") if isinstance(uv, dict) else None
    if not isinstance(workspace, dict):
        return None
    members = workspace.get("members")
    if not isinstance(members, list) or not members:
        return None
    excludes = workspace.get("exclude")
    patterns = [str(item) for item in members if isinstance(item, str)]
    if isinstance(excludes, list):
        patterns.extend(f"!{item}" for item in excludes if isinstance(item, str))

    packages: list[WorkspacePackage] = []
    for directory in _expand_member_dirs(patterns, directories):
        member_files = files_by_dir.get(directory, {})
        manifest = ""
        if "pyproject.toml" in member_files:
            manifest = f"{directory}/pyproject.toml"
        elif "setup.cfg" in member_files:
            manifest = f"{directory}/setup.cfg"
        if not manifest:
            continue
        package = _python_package(root, directory, manifest)
        if package is not None:
            packages.append(package)
    return Workspace(
        declaration="pyproject.toml",
        ecosystem="uv",
        patterns=[_normalize_pattern(pattern.lstrip("!")) for pattern in patterns],
        packages=packages,
    )


def detect_workspaces(inventory: RepositoryInventory) -> list[Workspace]:
    """Detect declared workspaces and their member packages."""
    root = Path(inventory.root)
    files_by_dir = _file_map(inventory)
    directories = set(files_by_dir) | set(inventory.directories)
    directories.discard("")

    workspaces: list[Workspace] = []
    js_workspace = _detect_js_workspace(root, files_by_dir, directories)
    if js_workspace is not None:
        workspaces.append(js_workspace)
    cargo_workspace = _detect_cargo_workspace(root, files_by_dir, directories)
    if cargo_workspace is not None:
        workspaces.append(cargo_workspace)
    go_workspace = _detect_go_workspace(root, files_by_dir)
    if go_workspace is not None:
        workspaces.append(go_workspace)
    maven_workspace = _detect_maven_workspace(root, files_by_dir, directories)
    if maven_workspace is not None:
        workspaces.append(maven_workspace)
    uv_workspace = _detect_uv_workspace(root, files_by_dir, directories)
    if uv_workspace is not None:
        workspaces.append(uv_workspace)
    return workspaces
