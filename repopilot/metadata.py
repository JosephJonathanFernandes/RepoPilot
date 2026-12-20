"""Project metadata extraction — identity, licensing, health signals, and code size."""

from __future__ import annotations

import configparser
import json
import re
from pathlib import Path
from typing import Any

from repopilot.facts import LANGUAGE_BY_EXTENSION
from repopilot.models import ProjectMetadata, RepositoryInventory
from repopilot.utils import load_toml

GITHUB_WORKFLOWS_PREFIX = ".github/workflows/"
CI_ROOT_FILES = {
    ".gitlab-ci.yml",
    ".travis.yml",
    "appveyor.yml",
    "azure-pipelines.yml",
    "bitbucket-pipelines.yml",
    "cirrus.yml",
    "Jenkinsfile",
}
DOCKER_FILES = {
    "Dockerfile",
    "docker-compose.yml",
    "docker-compose.yaml",
    "compose.yml",
    "compose.yaml",
}
TEST_DIR_NAMES = {"test", "tests", "testing", "__tests__"}


def _clean_str(value: Any) -> str:
    if isinstance(value, str):
        return value.strip()
    return ""


def _license_value(value: Any) -> str:
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, dict):
        for key in ("text", "file", "type"):
            candidate = _clean_str(value.get(key))
            if candidate:
                return candidate
    return ""


def _clean_repository_url(value: str) -> str:
    url = value.strip()
    if url.startswith("git+"):
        url = url[4:]
    if url.startswith("git@github.com:"):
        url = "https://github.com/" + url[len("git@github.com:") :]
    return url


def _find_url(mapping: dict[str, Any], preferred: tuple[str, ...]) -> str:
    lowered = {str(key).lower(): value for key, value in mapping.items()}
    for key in preferred:
        candidate = _clean_str(lowered.get(key))
        if candidate:
            return candidate
    return ""


def _extract_pyproject(root: Path, metadata: ProjectMetadata) -> None:
    data = load_toml(root / "pyproject.toml")
    if not data:
        return

    project = data.get("project")
    if isinstance(project, dict):
        metadata.name = metadata.name or _clean_str(project.get("name"))
        metadata.version = metadata.version or _clean_str(project.get("version"))
        metadata.description = metadata.description or _clean_str(project.get("description"))
        metadata.license = metadata.license or _license_value(project.get("license"))
        urls = project.get("urls")
        if isinstance(urls, dict):
            metadata.homepage = metadata.homepage or _find_url(
                urls, ("homepage", "docs", "documentation")
            )
            metadata.repository_url = metadata.repository_url or _find_url(
                urls, ("repository", "source", "code", "github")
            )

    tool = data.get("tool")
    poetry = tool.get("poetry") if isinstance(tool, dict) else None
    if isinstance(poetry, dict):
        metadata.name = metadata.name or _clean_str(poetry.get("name"))
        metadata.version = metadata.version or _clean_str(poetry.get("version"))
        metadata.description = metadata.description or _clean_str(poetry.get("description"))
        metadata.license = metadata.license or _clean_str(poetry.get("license"))
        metadata.homepage = metadata.homepage or _clean_str(poetry.get("homepage"))
        metadata.repository_url = metadata.repository_url or _clean_str(poetry.get("repository"))


def _extract_setup_cfg(root: Path, metadata: ProjectMetadata) -> None:
    path = root / "setup.cfg"
    if not path.is_file():
        return
    parser = configparser.ConfigParser(interpolation=None)
    try:
        parser.read(path, encoding="utf-8")
    except (configparser.Error, OSError):
        return
    if not parser.has_section("metadata"):
        return
    section = parser["metadata"]
    metadata.name = metadata.name or section.get("name", "").strip()
    metadata.version = metadata.version or section.get("version", "").strip()
    metadata.description = metadata.description or section.get("description", "").strip()
    metadata.license = metadata.license or section.get("license", "").strip()
    metadata.homepage = metadata.homepage or section.get("url", "").strip()


def _extract_package_json(root: Path, metadata: ProjectMetadata) -> None:
    path = root / "package.json"
    if not path.is_file():
        return
    try:
        data = json.loads(path.read_text(encoding="utf-8", errors="ignore"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return
    if not isinstance(data, dict):
        return

    metadata.name = metadata.name or _clean_str(data.get("name"))
    metadata.version = metadata.version or _clean_str(data.get("version"))
    metadata.description = metadata.description or _clean_str(data.get("description"))
    metadata.license = metadata.license or _license_value(data.get("license"))
    metadata.homepage = metadata.homepage or _clean_str(data.get("homepage"))

    repository = data.get("repository")
    if isinstance(repository, str):
        metadata.repository_url = metadata.repository_url or _clean_repository_url(repository)
    elif isinstance(repository, dict):
        metadata.repository_url = metadata.repository_url or _clean_repository_url(
            _clean_str(repository.get("url"))
        )


def _extract_cargo(root: Path, metadata: ProjectMetadata) -> None:
    data = load_toml(root / "Cargo.toml")
    if not data:
        return
    package = data.get("package")
    if not isinstance(package, dict):
        workspace = data.get("workspace")
        package = workspace.get("package") if isinstance(workspace, dict) else None
    if not isinstance(package, dict):
        return
    metadata.name = metadata.name or _clean_str(package.get("name"))
    metadata.version = metadata.version or _clean_str(package.get("version"))
    metadata.description = metadata.description or _clean_str(package.get("description"))
    metadata.license = metadata.license or _clean_str(package.get("license"))
    metadata.homepage = metadata.homepage or _clean_str(package.get("homepage"))
    metadata.repository_url = metadata.repository_url or _clean_str(package.get("repository"))


def _extract_go_mod(root: Path, metadata: ProjectMetadata) -> None:
    path = root / "go.mod"
    if not path.is_file():
        return
    try:
        content = path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return
    match = re.search(r"(?m)^\s*module\s+(\S+)", content)
    if not match:
        return
    module = match.group(1).strip().strip('"')
    parts = [part for part in module.split("/") if part]
    while len(parts) > 1 and re.fullmatch(r"v\d+", parts[-1]):
        parts.pop()
    metadata.name = metadata.name or (parts[-1] if parts else "")
    if parts and "." in parts[0]:
        base_module = "/".join(parts)
        metadata.repository_url = metadata.repository_url or f"https://{base_module}"


def _xml_value(content: str, tag: str) -> str:
    match = re.search(rf"<{tag}(?:\s[^>]*)?>(.*?)</{tag}>", content, re.DOTALL)
    if not match:
        return ""
    value = re.sub(r"<[^>]+>", "", match.group(1))
    return " ".join(value.split())


def _extract_pom(root: Path, metadata: ProjectMetadata) -> None:
    path = root / "pom.xml"
    if not path.is_file():
        return
    try:
        content = path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return
    # Remove the parent block first so project identity fields are not taken from the parent POM.
    scoped = re.sub(r"<parent\b[^>]*>.*?</parent>", "", content, flags=re.DOTALL | re.IGNORECASE)
    metadata.name = metadata.name or _xml_value(scoped, "artifactId")
    metadata.version = metadata.version or _xml_value(scoped, "version")
    metadata.description = metadata.description or _xml_value(scoped, "description")
    metadata.homepage = metadata.homepage or _xml_value(scoped, "url")
    licenses_match = re.search(
        r"<licenses\b[^>]*>(.*?)</licenses>", content, flags=re.DOTALL | re.IGNORECASE
    )
    if licenses_match:
        metadata.license = metadata.license or _xml_value(licenses_match.group(1), "name")


def _extract_cmake(root: Path, metadata: ProjectMetadata) -> None:
    path = root / "CMakeLists.txt"
    if not path.is_file():
        return
    try:
        content = path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return
    match = re.search(r"(?im)^\s*project\s*\(\s*([A-Za-z0-9_.+-]+)([^)]*)\)", content)
    if not match:
        return
    metadata.name = metadata.name or match.group(1).strip()
    rest = match.group(2)
    version = re.search(r"(?i)\bVERSION\s+([0-9][^\s)]*)", rest)
    if version:
        metadata.version = metadata.version or version.group(1)
    description = re.search(r'(?i)\bDESCRIPTION\s+"([^"]+)"', rest)
    if description:
        metadata.description = metadata.description or description.group(1).strip()
    homepage = re.search(r'(?i)\bHOMEPAGE_URL\s+"([^"]+)"', rest)
    if homepage:
        metadata.homepage = metadata.homepage or homepage.group(1).strip()


def _clean_markdown_title(raw_title: str) -> str:
    title = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", raw_title)
    title = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", title)
    title = re.sub(r"<[^>]+>", "", title)
    title = (
        title.replace("&middot;", "·")
        .replace("&nbsp;", " ")
        .replace("&amp;", "&")
        .replace("&mdash;", "—")
        .replace("&ndash;", "–")
    )
    title = re.split(r"\s+[·|]\s+", title, maxsplit=1)[0]
    return " ".join(title.split())[:120]


def _readme_title(root: Path) -> str:
    for name in ("README.md", "README.rst", "README.txt"):
        path = root / name
        if not path.is_file():
            continue
        try:
            lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()
        except OSError:
            continue
        for index, raw_line in enumerate(lines[:20]):
            stripped = raw_line.strip()
            if not stripped:
                continue
            if stripped.startswith("#"):
                title = _clean_markdown_title(stripped.lstrip("#").strip())
                if title:
                    return title
                continue
            if index + 1 < len(lines) and re.match(r"^[=\-~^\"']{3,}$", lines[index + 1].strip()):
                title = _clean_markdown_title(stripped)
                if title:
                    return title
                continue
            if stripped.startswith(("![", "[![", "<")) or "shields.io" in stripped:
                continue
            break
        return ""
    return ""


def _is_ci_file(path_str: str) -> bool:
    if path_str.startswith(GITHUB_WORKFLOWS_PREFIX) and len(path_str) > len(
        GITHUB_WORKFLOWS_PREFIX
    ):
        return True
    if path_str.startswith(".circleci/") and path_str.rsplit("/", 1)[-1] in (
        "config.yml",
        "config.yaml",
    ):
        return True
    return "/" not in path_str and path_str in CI_ROOT_FILES


def _is_license_file(path_str: str) -> bool:
    if "/" in path_str:
        return False
    lower = path_str.lower()
    return lower in {"license", "licence", "copying", "copying.txt"} or lower.startswith(
        ("license.", "licence.", "copying.")
    )


def extract_project_metadata(inventory: RepositoryInventory) -> ProjectMetadata:
    """Extract identity and repository-health metadata from root manifests and files."""
    root = Path(inventory.root)
    metadata = ProjectMetadata()

    _extract_pyproject(root, metadata)
    _extract_setup_cfg(root, metadata)
    _extract_package_json(root, metadata)
    _extract_cargo(root, metadata)
    _extract_go_mod(root, metadata)
    _extract_pom(root, metadata)
    _extract_cmake(root, metadata)

    if not metadata.name:
        metadata.name = _readme_title(root)

    root_files = {info.path for info in inventory.files if "/" not in info.path}
    if not metadata.license and any(_is_license_file(path) for path in root_files):
        license_path = min(path for path in root_files if _is_license_file(path))
        metadata.license = f"see {license_path}"

    metadata.license_files = sorted(
        info.path for info in inventory.files if _is_license_file(info.path)
    )
    metadata.ci_files = sorted(info.path for info in inventory.files if _is_ci_file(info.path))
    metadata.has_tests = bool(inventory.test_files) or any(
        directory.rsplit("/", 1)[-1].lower() in TEST_DIR_NAMES
        for directory in inventory.directories
    )
    metadata.has_docker = any(
        info.path.rsplit("/", 1)[-1] in DOCKER_FILES for info in inventory.files
    )

    lines_by_language: dict[str, int] = {}
    for info in inventory.files:
        language = LANGUAGE_BY_EXTENSION.get(info.extension)
        if language and info.line_count is not None:
            lines_by_language[language] = lines_by_language.get(language, 0) + info.line_count
    metadata.lines_by_language = dict(sorted(lines_by_language.items()))

    return metadata
