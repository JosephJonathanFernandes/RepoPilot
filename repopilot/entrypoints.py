"""Entry-point detection — locates the true starting points of an application."""

from __future__ import annotations

import ast
import json
import re
import warnings
from pathlib import Path
from typing import Any

from repopilot.metadata import extract_project_metadata
from repopilot.models import (
    EntryPoint,
    ProjectMetadata,
    RepositoryFacts,
    RepositoryInventory,
)
from repopilot.utils import CONFIDENCE_ORDER, ensure_posix, load_toml

_PYTHON_MAIN_RE = re.compile(r"""if\s+__name__\s*==\s*(['"])__main__\1\s*:""")
_CPP_MAIN_RE = re.compile(r"\bint\s+main\s*\(")
_JS_CONVENTIONAL_ENTRIES = {
    "index.js",
    "index.ts",
    "index.jsx",
    "index.tsx",
    "index.mjs",
    "index.cjs",
    "app.js",
    "server.js",
    "src/index.js",
    "src/index.ts",
    "src/index.jsx",
    "src/index.tsx",
    "src/index.mjs",
    "src/index.cjs",
    "src/main.js",
    "src/main.mjs",
    "src/main.cjs",
    "src/main.jsx",
    "src/main.ts",
    "src/main.tsx",
    "src/App.jsx",
    "src/App.tsx",
}


def _is_test_or_example(path_str: str) -> bool:
    """Return True if the path implies a test, example, vendored, or docs location."""
    normalized = path_str.lower().replace("\\", "/")
    parts = normalized.split("/")
    strict_skip = {
        ".git",
        ".venv",
        "venv",
        "node_modules",
        "vendor",
        "deps",
        "third_party",
        "third-party",
        "external",
        "extern",
        "subprojects",
        "__tests__",
        "__test__",
    }
    # These auxiliary/support directory names are safe to skip at any depth.
    any_depth_skip = {
        "examples",
        "benches",
        "benchmarks",
        "benchmark",
        "fuzz",
        "fuzzers",
        "stress-test",
        "stress-tests",
        "stress_test",
        "stress_tests",
        "fixtures",
        "testdata",
        "test-data",
        "cmake",
        "docs_src",
        "doctests",
        "metrics",
    }
    top_level_tooling = parts[0] in {"tools", "scripts", "ci"} and len(parts) > 1
    if (
        any(part in strict_skip for part in parts)
        or any(part in any_depth_skip for part in parts[:-1])
        or any(part.endswith("-samples") for part in parts[:-1])
        or top_level_tooling
    ):
        return True
    for part in parts[:-1]:
        if part in {"test", "tests", "testing"}:
            return True
        # Hyphenated support directories are unambiguous (for example ``examples-demo``).
        # Underscore prefixes are intentionally not skipped because Python packages commonly
        # use names such as ``demo_lib``.
        if part.startswith(
            (
                "test-",
                "tests-",
                "docs-",
                "example-",
                "examples-",
                "demo-",
                "demos-",
                "tutorial-",
                "tutorials-",
            )
        ):
            return True

    file_name = parts[-1]
    stem = file_name.rsplit(".", 1)[0] if "." in file_name else file_name
    if (
        stem in {"test", "tests", "example", "examples", "demo", "sample"}
        or stem.startswith(("test_", "test-", "example_", "example-"))
        or stem.endswith(("_test", "-test", "_spec", "-spec", "benchmark"))
        or ".test." in file_name
        or ".spec." in file_name
    ):
        return True

    example_dirs = {
        "example",
        "examples",
        "sample",
        "samples",
        "demo",
        "demos",
        "doc",
        "docs",
        "tutorial",
        "tutorials",
    }
    # Only treat example/demo/documentation folders at the repository root as non-application
    # code. Package directories legitimately use names like ``demo`` or ``examples`` (for
    # example ``src/demo/__init__.py`` or ``com/example/demo/Application.java``).
    return parts[0] in example_dirs


def _strip_c_like_noise(content: str) -> str:
    """Remove comments and string literals from C-like source for structural checks."""
    out: list[str] = []
    index = 0
    length = len(content)
    while index < length:
        char = content[index]
        nxt = content[index + 1] if index + 1 < length else ""
        if char == "/" and nxt == "/":
            index += 2
            while index < length and content[index] != "\n":
                index += 1
            continue
        if char == "/" and nxt == "*":
            index += 2
            while index < length:
                if content[index] == "\n":
                    out.append("\n")
                if content[index] == "*" and index + 1 < length and content[index + 1] == "/":
                    index += 2
                    break
                index += 1
            continue
        if char == "`":
            index += 1
            while index < length:
                if content[index] == "\n":
                    out.append("\n")
                if content[index] == "`":
                    index += 1
                    break
                index += 1
            out.append('""')
            continue
        if char == '"':
            index += 1
            while index < length:
                if content[index] == "\\":
                    index += 2
                    continue
                if content[index] == "\n":
                    out.append("\n")
                if content[index] == '"':
                    index += 1
                    break
                index += 1
            out.append('""')
            continue
        if (
            char == "r"
            and (index == 0 or not (content[index - 1].isalnum() or content[index - 1] == "_"))
            and index + 1 < length
            and content[index + 1] in ('"', "#")
        ):
            cursor = index + 1
            hashes = 0
            while cursor < length and content[cursor] == "#":
                hashes += 1
                cursor += 1
            if cursor < length and content[cursor] == '"':
                closing = '"' + "#" * hashes
                end = content.find(closing, cursor + 1)
                if end == -1:
                    break
                out.append("\n" * content[cursor + 1 : end].count("\n"))
                index = end + len(closing)
                out.append('""')
                continue
        out.append(char)
        index += 1
    return "".join(out)


def _has_go_main(content: str) -> bool:
    cleaned = _strip_c_like_noise(content)
    has_package = bool(re.search(r"(?m)^\s*package\s+main\b", cleaned))
    has_func = bool(re.search(r"(?m)^\s*func\s+main\s*\(", cleaned))
    return has_package and has_func


def _has_rust_main(content: str) -> bool:
    cleaned = _strip_c_like_noise(content)
    return bool(re.search(r"(?m)^\s*(?:pub\s+)?(?:async\s+)?fn\s+main\s*\(\s*\)", cleaned))


def _resolve_python_module(module_str: str, inventory: RepositoryInventory) -> str | None:
    """Attempt to resolve a Python module string (e.g. 'black', 'black.cli:main') to a file."""
    if not module_str:
        return None

    target = module_str.split(":", 1)[0].strip()
    if not target:
        return None

    parts = [part for part in target.split(".") if part]
    if not parts:
        return None

    inventory_paths = {f.path for f in inventory.files}
    candidates: list[str] = []
    for prefix in ("", "src/"):
        base = "/".join(parts)
        candidates.extend(
            [
                f"{prefix}{base}.py",
                f"{prefix}{base}/__init__.py",
                f"{prefix}{base}/__main__.py",
            ]
        )

    # Fall back to the top-level package if a submodule path is not present
    # (e.g. a console script pointing at an attribute re-exported by a package).
    if len(parts) > 1:
        first = parts[0]
        candidates.extend(
            [
                f"src/{first}/__init__.py",
                f"src/{first}.py",
                f"{first}/__init__.py",
                f"{first}.py",
            ]
        )

    for cand in candidates:
        if cand in inventory_paths:
            return cand
    return None


def _has_main_guard(content: str, path_str: str) -> bool:
    """Return True if Python source has a real ``if __name__ == '__main__'`` block."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", SyntaxWarning)
            tree = ast.parse(content, filename=path_str)
    except (SyntaxError, ValueError):
        return bool(_PYTHON_MAIN_RE.search(content))

    for node in ast.walk(tree):
        if not isinstance(node, ast.If):
            continue
        test = node.test
        if not isinstance(test, ast.Compare) or len(test.ops) != 1:
            continue
        if not isinstance(test.ops[0], ast.Eq):
            continue
        sides = [test.left, *test.comparators]
        names = [side for side in sides if isinstance(side, ast.Name) and side.id == "__name__"]
        constants = [
            side for side in sides if isinstance(side, ast.Constant) and side.value == "__main__"
        ]
        if names and constants:
            return True
    return False


def _inspect_python_file(path_str: str, filepath: Path) -> list[EntryPoint]:
    eps: list[EntryPoint] = []

    if _is_test_or_example(path_str) or filepath.name == "setup.py":
        return eps

    name = filepath.name

    if name == "__main__.py" or (
        name in ("main.py", "app.py", "run.py", "cli.py")
        and ("/" not in path_str or not (filepath.parent / "__init__.py").exists())
    ):
        eps.append(
            EntryPoint(
                path=path_str,
                type="python_script",
                confidence="MEDIUM",
                reason=f"Conventional Python entry-point filename ({name})",
            )
        )

    try:
        content = filepath.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return eps

    if _has_main_guard(content, path_str) and (name == "__main__.py" or "/" not in path_str):
        eps.append(
            EntryPoint(
                path=path_str,
                type="python_module",
                confidence="HIGH",
                reason="Contains __main__ execution entry point",
            )
        )

    return eps


def _inspect_go_file(path_str: str, filepath: Path) -> list[EntryPoint]:
    if _is_test_or_example(path_str):
        return []
    try:
        content = filepath.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return []
    if _has_go_main(content):
        return [
            EntryPoint(
                path=path_str,
                type="go_main",
                confidence="HIGH",
                reason="Go file with package main and func main()",
            )
        ]
    return []


def _inspect_c_cpp_file(path_str: str, filepath: Path) -> list[EntryPoint]:
    if _is_test_or_example(path_str):
        return []
    try:
        content = filepath.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return []
    if _CPP_MAIN_RE.search(_strip_c_like_noise(content)):
        return [
            EntryPoint(
                path=path_str,
                type="cpp_main",
                confidence="HIGH",
                reason="C/C++ file containing int main()",
            )
        ]
    return []


def _inspect_java_file(path_str: str, filepath: Path) -> list[EntryPoint]:
    if _is_test_or_example(path_str):
        return []
    try:
        content = filepath.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return []
    if "public static void main(" in _strip_c_like_noise(content):
        return [
            EntryPoint(
                path=path_str,
                type="java_main",
                confidence="HIGH",
                reason="Java file containing public static void main()",
            )
        ]
    return []


def _inspect_csharp_file(path_str: str, filepath: Path) -> list[EntryPoint]:
    if _is_test_or_example(path_str):
        return []
    try:
        content = filepath.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return []
    cleaned = _strip_c_like_noise(content)
    if "static void Main(" in cleaned or "static int Main(" in cleaned:
        return [
            EntryPoint(
                path=path_str,
                type="csharp_main",
                confidence="HIGH",
                reason="C# file containing Main()",
            )
        ]
    return []


def _inspect_rust_file(path_str: str, filepath: Path) -> list[EntryPoint]:
    if _is_test_or_example(path_str) or filepath.name == "build.rs":
        return []
    try:
        content = filepath.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return []
    if _has_rust_main(content):
        return [
            EntryPoint(
                path=path_str,
                type="rust_main",
                confidence="HIGH",
                reason="Rust file containing fn main()",
            )
        ]
    return []


def _detect_package_json_entrypoints(
    inventory: RepositoryInventory, root_path: Path, entrypoints: list[EntryPoint]
) -> None:
    pkg_path = root_path / "package.json"
    if not pkg_path.exists():
        return
    try:
        data = json.loads(pkg_path.read_text(encoding="utf-8", errors="ignore"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return
    if not isinstance(data, dict):
        return

    def _add_pkg_entry(rel_path: str, ep_type: str, reason: str) -> None:
        if rel_path.startswith("./"):
            rel_path = rel_path[2:]
        rel_path = ensure_posix(rel_path)
        is_observed = (root_path / rel_path).is_file()
        entrypoints.append(
            EntryPoint(
                path=rel_path,
                type=ep_type,
                confidence="HIGH",
                reason=reason,
                existence="OBSERVED" if is_observed else "REFERENCED",
            )
        )
        if not is_observed and any(rel_path.startswith(p) for p in ("dist/", "build/", "lib/")):
            base_name = rel_path.split("/")[-1]
            if base_name.endswith(".js"):
                base_no_ext = base_name[:-3]
                for src_cand in (f"src/{base_no_ext}.ts", f"src/{base_no_ext}.js"):
                    if (root_path / src_cand).is_file():
                        entrypoints.append(
                            EntryPoint(
                                path=src_cand,
                                type="source_entry",
                                confidence="HIGH",
                                reason=f"Resolved source file for built artifact {rel_path}",
                                existence="OBSERVED",
                            )
                        )
                        break

    def _collect_export_strings(value: Any) -> list[str]:
        if isinstance(value, str):
            return [value]
        if isinstance(value, list):
            for item in value:
                results = _collect_export_strings(item)
                if results:
                    return results
            return []
        if isinstance(value, dict):
            if "." in value:
                return _collect_export_strings(value["."])
            for key in ("import", "default", "require", "module", "browser", "node"):
                if key in value:
                    results = _collect_export_strings(value[key])
                    if results:
                        return results
        return []

    if isinstance(data.get("main"), str):
        _add_pkg_entry(data["main"], "package_entry", 'package.json specifies "main" entry point')
    if isinstance(data.get("module"), str):
        _add_pkg_entry(
            data["module"], "package_entry", 'package.json specifies "module" entry point'
        )
    if "exports" in data:
        for export_path in _collect_export_strings(data["exports"]):
            _add_pkg_entry(
                export_path,
                "package_entry",
                'package.json specifies "exports" entry point',
            )
    if "bin" in data:
        bin_data = data["bin"]
        if isinstance(bin_data, str):
            _add_pkg_entry(bin_data, "cli_entry", 'package.json specifies "bin" CLI entry point')
        elif isinstance(bin_data, dict):
            for bin_path in bin_data.values():
                if isinstance(bin_path, str):
                    _add_pkg_entry(
                        bin_path,
                        "cli_entry",
                        'package.json specifies "bin" CLI entry point',
                    )


def _detect_pyproject_entrypoints(
    inventory: RepositoryInventory, root_path: Path, entrypoints: list[EntryPoint]
) -> None:
    pyproj_path = root_path / "pyproject.toml"
    if not pyproj_path.exists():
        return
    data = load_toml(pyproj_path)
    if not data:
        return

    script_pointers: list[str] = []
    project = data.get("project", {})
    if isinstance(project, dict):
        scripts = project.get("scripts", {})
        if isinstance(scripts, dict):
            script_pointers.extend(str(v) for v in scripts.values())

    tool = data.get("tool", {})
    if isinstance(tool, dict):
        poetry = tool.get("poetry", {})
        if isinstance(poetry, dict):
            poetry_scripts = poetry.get("scripts", {})
            if isinstance(poetry_scripts, dict):
                script_pointers.extend(str(v) for v in poetry_scripts.values())

    if not script_pointers:
        return

    resolved_any = False
    for pointer in script_pointers:
        resolved_path = _resolve_python_module(pointer, inventory)
        if resolved_path:
            resolved_any = True
            entrypoints.append(
                EntryPoint(
                    path=resolved_path,
                    type="python_script",
                    confidence="HIGH",
                    reason=f"Resolved pyproject.toml script pointer ({pointer})",
                )
            )
    if not resolved_any:
        entrypoints.append(
            EntryPoint(
                path="pyproject.toml",
                type="cli_entry",
                confidence="HIGH",
                reason="pyproject.toml defines console scripts",
            )
        )


def _detect_cargo_bin_entrypoints(
    inventory: RepositoryInventory, root_path: Path, entrypoints: list[EntryPoint]
) -> None:
    cargo_path = root_path / "Cargo.toml"
    if not cargo_path.is_file():
        return
    data = load_toml(cargo_path)
    if not data:
        return
    bins = data.get("bin")
    if not isinstance(bins, list):
        return
    bin_entries = [entry for entry in bins if isinstance(entry, dict)]
    inventory_paths = {info.path for info in inventory.files}
    for bin_entry in bin_entries:
        raw_name = bin_entry.get("name")
        name = raw_name.strip() if isinstance(raw_name, str) else ""
        raw_path = bin_entry.get("path")
        explicit_path = ""
        if isinstance(raw_path, str) and raw_path.strip():
            explicit_path = ensure_posix(raw_path.strip())
            while explicit_path.startswith("./"):
                explicit_path = explicit_path[2:]
        if explicit_path:
            label = name or explicit_path
            entrypoints.append(
                EntryPoint(
                    path=explicit_path,
                    type="rust_main",
                    confidence="HIGH",
                    reason=f"Cargo.toml [[bin]] target '{label}'",
                    existence="OBSERVED" if explicit_path in inventory_paths else "REFERENCED",
                )
            )
            continue
        if not name:
            continue
        candidates = [f"src/bin/{name}/main.rs", f"src/bin/{name}.rs"]
        if len(bin_entries) == 1:
            candidates.append("src/main.rs")
        for candidate in candidates:
            if candidate in inventory_paths:
                entrypoints.append(
                    EntryPoint(
                        path=candidate,
                        type="rust_main",
                        confidence="HIGH",
                        reason=f"Cargo.toml [[bin]] target '{name}'",
                    )
                )
                break


_SRC_LAYOUT_DEPTH = 2


def _normalize_project_key(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower())


def _detect_python_library_entrypoints(
    inventory: RepositoryInventory,
    metadata: ProjectMetadata,
    entrypoints: list[EntryPoint],
) -> None:
    candidates: list[str] = []
    for info in inventory.files:
        path = info.path
        if path == "__init__.py" or not path.endswith("/__init__.py"):
            continue
        if _is_test_or_example(path):
            continue
        directories = path.split("/")[:-1]
        if len(directories) == 1 or (
            len(directories) == _SRC_LAYOUT_DEPTH and directories[0] == "src"
        ):
            candidates.append(path)
    if not candidates:
        return

    project_key = _normalize_project_key(metadata.name)
    matching = [
        path
        for path in candidates
        if project_key and _normalize_project_key(path.split("/")[-2]) == project_key
    ]
    selected = matching or (candidates if len(candidates) == 1 else [])
    for path in sorted(selected):
        package = path.split("/")[-2]
        entrypoints.append(
            EntryPoint(
                path=path,
                type="library_entry",
                confidence="MEDIUM",
                reason=f"Python package entry point for '{package}'",
            )
        )


def _cargo_lib_path(data: dict[str, Any], member_dir: str) -> str:
    lib = data.get("lib")
    if isinstance(lib, dict):
        lib_path = lib.get("path")
        if isinstance(lib_path, str) and lib_path.strip():
            candidate = ensure_posix(lib_path.strip())
            return f"{member_dir}/{candidate}" if member_dir else candidate
    return f"{member_dir}/src/lib.rs" if member_dir else "src/lib.rs"


def _workspace_member_dirs(root: Path, members: list[Any]) -> list[str]:
    result: list[str] = []
    for raw_member in members:
        if not isinstance(raw_member, str):
            continue
        member = ensure_posix(raw_member.strip().strip("/"))
        if not member:
            continue
        if any(char in member for char in "*?["):
            try:
                matched = sorted(
                    path.relative_to(root).as_posix() for path in root.glob(member) if path.is_dir()
                )
            except (OSError, ValueError):
                matched = []
            result.extend(matched)
        else:
            result.append(member)
    return result


def _detect_rust_library_entrypoints(
    inventory: RepositoryInventory,
    metadata: ProjectMetadata,
    entrypoints: list[EntryPoint],
) -> None:
    root = Path(inventory.root)
    cargo_path = root / "Cargo.toml"
    if not cargo_path.is_file():
        return
    data = load_toml(cargo_path)
    if not data:
        return
    inventory_paths = {info.path for info in inventory.files}
    selected: list[tuple[str, str]] = []

    package = data.get("package")
    if isinstance(package, dict):
        lib_path = _cargo_lib_path(data, "")
        if lib_path in inventory_paths:
            selected.append((lib_path, "Rust library crate root declared by Cargo.toml"))

    if not selected:
        workspace = data.get("workspace")
        members = workspace.get("members") if isinstance(workspace, dict) else None
        if isinstance(members, list):
            member_libs: list[tuple[str, str]] = []
            for member in _workspace_member_dirs(root, members):
                member_cargo = root / member / "Cargo.toml"
                if not member_cargo.is_file():
                    continue
                member_data = load_toml(member_cargo) or {}
                lib_path = _cargo_lib_path(member_data, member)
                if lib_path in inventory_paths:
                    member_libs.append((member, lib_path))
            if member_libs:
                keys = {
                    key
                    for key in (
                        _normalize_project_key(Path(inventory.root).name),
                        _normalize_project_key(metadata.name),
                    )
                    if key
                }
                matching = [
                    (member, lib_path)
                    for member, lib_path in member_libs
                    if _normalize_project_key(member.rsplit("/", 1)[-1]) in keys
                ]
                chosen = matching or (member_libs if len(member_libs) == 1 else [])
                for member, lib_path in chosen:
                    selected.append(
                        (
                            lib_path,
                            f"Rust library crate root for workspace member '{member}'",
                        )
                    )

    for path, reason in sorted(set(selected)):
        entrypoints.append(
            EntryPoint(
                path=path,
                type="library_entry",
                confidence="MEDIUM",
                reason=reason,
            )
        )


def _go_module_basename(content: str) -> str | None:
    match = re.search(r"(?m)^\s*module\s+(\S+)", content)
    if not match:
        return None
    module = match.group(1).strip().strip('"')
    parts = [part for part in module.split("/") if part]
    while len(parts) > 1 and re.fullmatch(r"v\d+", parts[-1]):
        parts.pop()
    if not parts:
        return None
    name = parts[-1]
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name):
        return None
    return name


def _detect_go_library_entrypoints(
    inventory: RepositoryInventory,
    metadata: ProjectMetadata,
    entrypoints: list[EntryPoint],
) -> None:
    del metadata
    root = Path(inventory.root)
    go_mod = root / "go.mod"
    if not go_mod.is_file():
        return
    try:
        module_content = go_mod.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return
    module_name = _go_module_basename(module_content)
    if not module_name:
        return
    candidate = f"{module_name}.go"
    inventory_paths = {info.path for info in inventory.files}
    if candidate not in inventory_paths or _is_test_or_example(candidate):
        return
    try:
        candidate_content = (root / candidate).read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return
    cleaned = _strip_c_like_noise(candidate_content)
    if re.search(rf"(?m)^\s*package\s+{re.escape(module_name)}\b", cleaned):
        entrypoints.append(
            EntryPoint(
                path=candidate,
                type="library_entry",
                confidence="MEDIUM",
                reason=f"Go library package root matching module name ('{module_name}')",
            )
        )


def _detect_cpp_library_entrypoints(
    inventory: RepositoryInventory,
    metadata: ProjectMetadata,
    entrypoints: list[EntryPoint],
) -> None:
    root_files = {info.path for info in inventory.files if "/" not in info.path}
    if "CMakeLists.txt" not in root_files:
        return
    keys = {
        _normalize_project_key(Path(inventory.root).name),
        _normalize_project_key(metadata.name),
    }
    keys.discard("")
    if not keys:
        return
    header_extensions = {".h", ".hpp", ".hh", ".hxx"}
    matches: list[str] = []
    for info in inventory.files:
        if not info.path.startswith("include/") or info.extension not in header_extensions:
            continue
        if _is_test_or_example(info.path):
            continue
        header_name = info.path.rsplit("/", 1)[-1]
        stem = header_name.rsplit(".", 1)[0] if "." in header_name else header_name
        if _normalize_project_key(stem) in keys:
            matches.append(info.path)
    for path in sorted(matches)[:1]:
        entrypoints.append(
            EntryPoint(
                path=path,
                type="library_entry",
                confidence="MEDIUM",
                reason=f"C/C++ public header matching project name ({path})",
            )
        )


def detect_entrypoints(
    inventory: RepositoryInventory,
    facts: RepositoryFacts,
    metadata: ProjectMetadata | None = None,
) -> list[EntryPoint]:
    entrypoints: list[EntryPoint] = []
    root_path = Path(inventory.root)
    if metadata is None:
        metadata = extract_project_metadata(inventory)

    # --- 1. Manifest-based entry points ---
    if "package.json" in facts.manifests:
        _detect_package_json_entrypoints(inventory, root_path, entrypoints)

    if "pyproject.toml" in facts.manifests:
        _detect_pyproject_entrypoints(inventory, root_path, entrypoints)

    if "Cargo.toml" in facts.manifests:
        _detect_cargo_bin_entrypoints(inventory, root_path, entrypoints)

    # --- 2. File-based entry points ---
    for file_info in inventory.files:
        path_str = file_info.path
        filepath = root_path / path_str
        ext = file_info.extension
        name = filepath.name

        if name == "Dockerfile":
            try:
                content = filepath.read_text(encoding="utf-8", errors="ignore")
                if "ENTRYPOINT" in content or "CMD" in content:
                    entrypoints.append(
                        EntryPoint(
                            path=path_str,
                            type="docker_entrypoint",
                            confidence="HIGH",
                            reason="Dockerfile contains ENTRYPOINT or CMD instruction",
                        )
                    )
            except OSError:
                pass

        elif ext == ".py":
            entrypoints.extend(_inspect_python_file(path_str, filepath))

        elif ext in (".js", ".ts", ".jsx", ".tsx", ".mjs", ".cjs"):
            if not _is_test_or_example(path_str) and path_str in _JS_CONVENTIONAL_ENTRIES:
                lang = "typescript" if ext in (".ts", ".tsx") else "javascript"
                entrypoints.append(
                    EntryPoint(
                        path=path_str,
                        type=f"{lang}_entry",
                        confidence="MEDIUM",
                        reason="Conventional JS/TS entry-point filename",
                    )
                )

        elif ext == ".go":
            entrypoints.extend(_inspect_go_file(path_str, filepath))

        elif ext == ".rs":
            entrypoints.extend(_inspect_rust_file(path_str, filepath))

        elif ext in (".c", ".cpp", ".cc", ".cxx"):
            entrypoints.extend(_inspect_c_cpp_file(path_str, filepath))

        elif ext == ".java":
            entrypoints.extend(_inspect_java_file(path_str, filepath))

        elif ext == ".cs":
            entrypoints.extend(_inspect_csharp_file(path_str, filepath))

    # --- 3. Library / package entry points ---
    _detect_python_library_entrypoints(inventory, metadata, entrypoints)
    _detect_rust_library_entrypoints(inventory, metadata, entrypoints)
    _detect_go_library_entrypoints(inventory, metadata, entrypoints)
    _detect_cpp_library_entrypoints(inventory, metadata, entrypoints)

    # --- Deduplicate by path, preferring HIGH confidence ---
    final_eps: dict[str, EntryPoint] = {}
    for ep in entrypoints:
        existing = final_eps.get(ep.path)
        if existing is None or CONFIDENCE_ORDER.get(ep.confidence, 0) > CONFIDENCE_ORDER.get(
            existing.confidence, 0
        ):
            final_eps[ep.path] = ep

    return sorted(final_eps.values(), key=_entry_sort_key)


def _entry_sort_key(ep: EntryPoint) -> tuple[int, int, int, int, int, str, str]:
    """Order entry points by source authority, confidence, and path significance."""
    manifest_declared = ep.reason.startswith(
        (
            "Resolved pyproject.toml script pointer",
            "package.json specifies",
            "Cargo.toml [[bin]] target",
        )
    )
    if manifest_declared:
        priority = 0
    elif ep.type in (
        "python_module",
        "go_main",
        "rust_main",
        "java_main",
        "csharp_main",
        "cpp_main",
    ):
        priority = 1
    elif ep.type in ("python_script", "javascript_entry", "typescript_entry"):
        priority = 2
    elif ep.type == "docker_entrypoint":
        priority = 4
    else:
        priority = 3
    is_docker = 1 if ep.type == "docker_entrypoint" else 0
    depth = ep.path.count("/")
    stem = Path(ep.path).stem.lower()
    stem_rank = 0 if stem in {"main", "server", "app", "cli", "index"} else 1
    return (
        is_docker,
        -CONFIDENCE_ORDER.get(ep.confidence, 0),
        priority,
        depth,
        stem_rank,
        ep.path,
        ep.type,
    )
