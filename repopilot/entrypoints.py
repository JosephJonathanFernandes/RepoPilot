"""Entry-point detection — locates the true starting points of an application."""

from __future__ import annotations

import ast
import json
import re
import warnings
from pathlib import Path

from repopilot.models import EntryPoint, RepositoryFacts, RepositoryInventory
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
    """Return True if the path implies a test, example, or docs directory/file."""
    parts = path_str.lower().split("/")
    strict_skip = {
        "test",
        "tests",
        "testing",
        "__tests__",
        "__test__",
        "node_modules",
        ".venv",
        "venv",
    }
    if any(p in strict_skip for p in parts):
        return True
    example_dirs = {"example", "examples", "demo", "demos", "doc", "docs", "tutorial", "tutorials"}
    if parts[0] in example_dirs:
        return True
    # Java/Kotlin package names commonly contain `example` or `demo`
    # (e.g. src/main/java/com/example/demo/Application.java).
    normalized = "/".join(parts)
    java_main = "src/main/java/" in normalized or "src/main/kotlin/" in normalized
    return not java_main and any(p in example_dirs for p in parts)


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

    if _is_test_or_example(path_str):
        return eps

    name = filepath.name

    if name in ("main.py", "app.py", "run.py", "cli.py", "__main__.py"):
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

    if _has_main_guard(content, path_str):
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
    if "package main" in content and "func main(" in content:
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
    if _CPP_MAIN_RE.search(content):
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
    if "public static void main(" in content:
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
    if "static void Main(" in content or "static int Main(" in content:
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
    if _is_test_or_example(path_str):
        return []
    try:
        content = filepath.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return []
    if "fn main(" in content:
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

    if isinstance(data.get("main"), str):
        _add_pkg_entry(data["main"], "package_entry", 'package.json specifies "main" entry point')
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


def detect_entrypoints(inventory: RepositoryInventory, facts: RepositoryFacts) -> list[EntryPoint]:
    entrypoints: list[EntryPoint] = []
    root_path = Path(inventory.root)

    # --- 1. Manifest-based entry points ---
    if "package.json" in facts.manifests:
        _detect_package_json_entrypoints(inventory, root_path, entrypoints)

    if "pyproject.toml" in facts.manifests:
        _detect_pyproject_entrypoints(inventory, root_path, entrypoints)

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

    # --- Deduplicate by path, preferring HIGH confidence ---
    final_eps: dict[str, EntryPoint] = {}
    for ep in entrypoints:
        existing = final_eps.get(ep.path)
        if existing is None or CONFIDENCE_ORDER.get(ep.confidence, 0) > CONFIDENCE_ORDER.get(
            existing.confidence, 0
        ):
            final_eps[ep.path] = ep

    return sorted(final_eps.values(), key=_entry_sort_key)


def _entry_sort_key(ep: EntryPoint) -> tuple[int, int, str, str]:
    """Order entry points by confidence, then by how authoritative the source is."""
    manifest_declared = ep.reason.startswith(
        (
            "Resolved pyproject.toml script pointer",
            "package.json specifies",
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
    return (
        -CONFIDENCE_ORDER.get(ep.confidence, 0),
        priority,
        ep.path,
        ep.type,
    )
