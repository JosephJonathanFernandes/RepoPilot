"""Repository scanner — builds a structured file inventory from a repository root."""

from __future__ import annotations

import fnmatch
import os
from pathlib import Path

from repopilot.models import FileInfo, RepositoryInventory

DEFAULT_IGNORED_DIRS = {
    ".git",
    "__pycache__",
    "node_modules",
    ".venv",
    "venv",
    ".env",
    ".clean_venv",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    ".hypothesis",
    ".tox",
    ".nox",
    ".eggs",
    ".cache",
    ".next",
    ".nuxt",
    ".direnv",
    "__pypackages__",
    "dist",
    "build",
    "coverage",
    ".idea",
    ".vscode",
    "benchmark_corpus",
}

DEFAULT_IGNORED_FILES = {
    ".DS_Store",
    "Thumbs.db",
    "*.pyc",
    "*.pyo",
    "*.pyd",
}

IMPORTANT_FILES = {
    "README.md",
    "README.rst",
    "README.txt",
    "CONTRIBUTING.md",
    "LICENSE",
    "LICENSE.txt",
    "requirements.txt",
    "requirements-dev.txt",
    "pyproject.toml",
    "package.json",
    "package-lock.json",
    "Dockerfile",
    "docker-compose.yml",
    "compose.yml",
    ".env.example",
    "Makefile",
    "CMakeLists.txt",
    "Cargo.toml",
    "go.mod",
    "pom.xml",
    "setup.py",
    "setup.cfg",
    "Pipfile",
    "poetry.lock",
    "uv.lock",
    "yarn.lock",
    "pnpm-lock.yaml",
    "bun.lockb",
}

SOURCE_EXTENSIONS = {
    ".py",
    ".js",
    ".ts",
    ".jsx",
    ".tsx",
    ".mjs",
    ".cjs",
    ".go",
    ".rs",
    ".cpp",
    ".c",
    ".h",
    ".hpp",
    ".java",
    ".rb",
    ".php",
    ".cs",
    ".kt",
    ".swift",
}

CONFIG_EXTENSIONS = {".json", ".yaml", ".yml", ".toml", ".ini", ".xml", ".cfg"}

TEST_DIR_NAMES = {"test", "tests", "testing", "__tests__", "__test__"}

_READ_CHUNK_SIZE = 65536


def _matches_ignore_pattern(name: str, patterns: set[str]) -> bool:
    """Check a filename against glob-style ignore patterns (suffix or exact match)."""
    for pat in patterns:
        if pat.startswith("*") and name.endswith(pat[1:]):
            return True
        if name == pat:
            return True
    return False


def count_lines(filepath: Path) -> int | None:
    """Count physical lines in a text file. Returns None for binary/unreadable files."""
    try:
        if filepath.is_symlink() or not filepath.is_file():
            return None

        # Stream the file in chunks so large files never have to fit in memory.
        newline_count = 0
        last_byte = b""
        saw_data = False
        with open(filepath, "rb") as f:
            while True:
                chunk = f.read(_READ_CHUNK_SIZE)
                if not chunk:
                    break
                if b"\x00" in chunk:
                    return None
                saw_data = True
                newline_count += chunk.count(b"\n")
                last_byte = chunk[-1:]

        if not saw_data:
            return 0
        if last_byte != b"\n":
            newline_count += 1
        return newline_count
    except (OSError, ValueError):
        return None


def _load_gitignore_patterns(root: Path) -> list[tuple[str, bool]]:
    """Read simple root .gitignore patterns as (normalized pattern, dir_only)."""
    gitignore = root / ".gitignore"
    if not gitignore.is_file():
        return []
    try:
        lines = gitignore.read_text(encoding="utf-8", errors="ignore").splitlines()
    except OSError:
        return []

    patterns: list[tuple[str, bool]] = []
    for raw_line in lines:
        line = raw_line.strip()
        if not line or line.startswith("#") or line.startswith("!"):
            continue
        dir_only = line.endswith("/")
        pattern = line.rstrip("/")
        if not pattern:
            continue
        if pattern.startswith("/"):
            # Keep leading slash to mark the pattern as root-anchored.
            pattern = "/" + pattern.lstrip("/")
        patterns.append((pattern, dir_only))
    return patterns


def _matches_gitignore_pattern(rel_path: str, pattern: str) -> bool:
    if pattern.startswith("/"):
        anchored = pattern[1:]
        if anchored.endswith("/**"):
            prefix = anchored[:-3]
            return rel_path == prefix or rel_path.startswith(prefix + "/")
        return fnmatch.fnmatch(rel_path, anchored)
    if "/" in pattern:
        if pattern.endswith("/**"):
            prefix = pattern[:-3]
            if rel_path == prefix or rel_path.startswith(prefix + "/"):
                return True
        return fnmatch.fnmatch(rel_path, pattern)
    return any(fnmatch.fnmatch(part, pattern) for part in rel_path.split("/"))


def _is_gitignored(rel_path: str, is_dir: bool, patterns: list[tuple[str, bool]]) -> bool:
    """Best-effort evaluation of root .gitignore patterns."""
    rel_path = rel_path.replace("\\", "/")
    parts = rel_path.split("/")
    ancestor_paths = ["/".join(parts[:i]) for i in range(1, len(parts))]

    for pattern, dir_only in patterns:
        if dir_only:
            if is_dir and _matches_gitignore_pattern(rel_path, pattern):
                return True
            if any(_matches_gitignore_pattern(prefix, pattern) for prefix in ancestor_paths):
                return True
        else:
            if _matches_gitignore_pattern(rel_path, pattern):
                return True
            if any(_matches_gitignore_pattern(prefix, pattern) for prefix in ancestor_paths):
                return True
    return False


def _is_test_path(name: str, rel_path: str) -> bool:
    name_lower = name.lower()
    if (
        name_lower.startswith("test_")
        or name_lower.endswith("_test.py")
        or ".test." in name_lower
        or ".spec." in name_lower
        or name_lower.endswith("_test.go")
    ):
        return True
    parts = Path(rel_path).parts
    return any(part.lower() in TEST_DIR_NAMES for part in parts)


def scan_repository(
    root_path: str,
    ignored_dirs: set[str] | None = None,
    ignored_files: set[str] | None = None,
    respect_gitignore: bool = True,
) -> RepositoryInventory:
    """Scan a repository and return a structured inventory.

    Parameters
    ----------
    root_path:
        Path to the repository root.
    ignored_dirs:
        Directory names to skip (default: DEFAULT_IGNORED_DIRS).
    ignored_files:
        File names / glob patterns to skip (default: DEFAULT_IGNORED_FILES).
    respect_gitignore:
        Honor simple patterns from the root ``.gitignore`` file (default: True).
    """
    if ignored_dirs is None:
        ignored_dirs = DEFAULT_IGNORED_DIRS
    if ignored_files is None:
        ignored_files = DEFAULT_IGNORED_FILES

    root = Path(root_path).resolve()
    gitignore_patterns = _load_gitignore_patterns(root) if respect_gitignore else []

    all_files: list[Path] = []
    all_dirs: list[Path] = []

    for dirpath, dirnames, filenames in os.walk(root):
        dp = Path(dirpath)
        kept_dirs = []
        for dirname in sorted(dirnames):
            if dirname in ignored_dirs:
                continue
            rel_dir = (dp / dirname).relative_to(root).as_posix()
            if gitignore_patterns and _is_gitignored(rel_dir, True, gitignore_patterns):
                continue
            kept_dirs.append(dirname)
        # Prune ignored directories in-place so os.walk does not descend into them.
        dirnames[:] = kept_dirs

        if dp != root:
            all_dirs.append(dp)

        for filename in filenames:
            if _matches_ignore_pattern(filename, ignored_files):
                continue
            if gitignore_patterns:
                rel_file = (dp / filename).relative_to(root).as_posix()
                if _is_gitignored(rel_file, False, gitignore_patterns):
                    continue
            all_files.append(dp / filename)

    # Deterministic ordering.
    all_dirs.sort()
    all_files.sort()

    dirs_rel = [d.relative_to(root).as_posix() for d in all_dirs]

    file_infos: list[FileInfo] = []
    stats: dict[str, int] = {}
    important_files: list[str] = []
    source_files: list[str] = []
    test_files: list[str] = []
    config_files: list[str] = []

    for file_path in all_files:
        rel_path_obj = file_path.relative_to(root)
        rel_path_str = rel_path_obj.as_posix()

        ext = file_path.suffix.lower()
        stats[ext] = stats.get(ext, 0) + 1

        name = file_path.name
        is_important = name in IMPORTANT_FILES
        is_source = ext in SOURCE_EXTENSIONS
        is_config = ext in CONFIG_EXTENSIONS
        is_test = _is_test_path(name, rel_path_str)

        line_count = count_lines(file_path)

        file_info = FileInfo(
            path=rel_path_str,
            extension=ext,
            is_source=is_source,
            is_test=is_test,
            is_config=is_config,
            is_important=is_important,
            line_count=line_count,
        )

        file_infos.append(file_info)

        if is_important:
            important_files.append(rel_path_str)
        if is_source:
            source_files.append(rel_path_str)
        if is_test:
            test_files.append(rel_path_str)
        if is_config:
            config_files.append(rel_path_str)

    return RepositoryInventory(
        root=str(root),
        files=file_infos,
        directories=dirs_rel,
        file_statistics=stats,
        important_files=important_files,
        source_files=source_files,
        test_files=test_files,
        config_files=config_files,
    )
