"""Architecture detection — classifies repository structure, components, and relations."""

from __future__ import annotations

import ast
import re
import warnings
from collections import defaultdict
from pathlib import Path

from repopilot.models import (
    Architecture,
    ArchitecturePattern,
    Component,
    DirectoryInfo,
    EntryPoint,
    ModuleRelation,
    RepositoryFacts,
    RepositoryInventory,
    RunInstructions,
    Workspace,
)

PURPOSE_MAP = {
    "tests": "tests",
    "test": "tests",
    "docs": "documentation",
    "doc": "documentation",
    "services": "service",
    "service": "service",
    "api": "api",
    "routes": "routing",
    "controllers": "controller",
    "models": "model",
    "views": "view",
    "repositories": "repository",
    "utils": "utility",
    "config": "configuration",
    "components": "component",
    "pages": "page",
    "middleware": "middleware",
    "schemas": "schema",
    "database": "database",
    "db": "database",
    "store": "store",
    "hooks": "hook",
    "packages": "package",
    "apps": "app",
    "examples": "example",
    "example": "example",
    "scripts": "script",
    "script": "script",
    "tools": "tool",
    "tool": "tool",
    "benchmarks": "benchmark",
    "benchmark": "benchmark",
    ".github": "ci_config",
    "src": "source",
    "lib": "source",
    "core": "source",
}

SUPPORTING_DIR_NAMES = frozenset(
    {
        "tests",
        "test",
        "testing",
        "docs",
        "doc",
        "examples",
        "example",
        "scripts",
        "script",
        "tools",
        "tool",
        "benchmarks",
        "benchmark",
        ".github",
    }
)

MAX_FILE_SIZE_BYTES = 200 * 1024
MAX_COMPONENT_DEPTH = 2
MIN_MONOREPO_WORKSPACE_PACKAGES = 2
CLI_ENTRY_TYPES = (
    "cli_entry",
    "python_script",
    "python_module",
    "go_main",
    "cpp_main",
    "java_main",
    "csharp_main",
    "rust_main",
    "javascript_entry",
    "typescript_entry",
)
RUNNABLE_BACKEND_FRAMEWORKS = {
    "Spring Boot",
    "Django",
    "Gin",
    "Echo",
    "Fiber",
    "Express",
    "Fastify",
    "Koa",
    "NestJS",
}


def _parse_python_imports(path_str: str, content: str) -> list[ModuleRelation]:
    relations: list[ModuleRelation] = []
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", SyntaxWarning)
            tree = ast.parse(content, filename=path_str)
    except (SyntaxError, ValueError):
        return relations

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                relations.append(
                    ModuleRelation(
                        source=path_str,
                        target=alias.name,
                        relation="imports",
                        evidence=f"import {alias.name}",
                    )
                )
        elif isinstance(node, ast.ImportFrom):
            module_parts: list[str] = []
            if node.level > 0:
                source_dir_parts = list(Path(path_str).parent.parts)
                drop = node.level - 1
                if drop > len(source_dir_parts):
                    continue
                if drop:
                    source_dir_parts = source_dir_parts[: len(source_dir_parts) - drop]
                module_parts.extend(source_dir_parts)
            if node.module:
                module_parts.extend(node.module.split("."))
            if not module_parts:
                continue
            target = ".".join(module_parts)
            evidence = f"from {'.' * node.level}{node.module or ''} import ..."
            relations.append(
                ModuleRelation(
                    source=path_str,
                    target=target,
                    relation="imports",
                    evidence=evidence,
                )
            )
    return relations


def _resolve_relative_file(
    root: Path,
    source_path: str,
    target: str,
    path_map: dict[str, str],
    path_stem_map: dict[str, str],
) -> str | None:
    try:
        src_dir = root / Path(source_path).parent
        resolved = (src_dir / target).resolve()
        rel = resolved.relative_to(root.resolve()).as_posix()
    except ValueError:
        return None
    if rel in path_stem_map:
        return path_stem_map[rel]
    for suffix in (
        ".js",
        ".ts",
        ".jsx",
        ".tsx",
        ".mjs",
        ".cjs",
        ".py",
        "/index.js",
        "/index.ts",
        "/index.jsx",
        "/index.tsx",
    ):
        candidate = f"{rel}{suffix}"
        if candidate in path_map:
            return candidate
    return None


def detect_architecture(
    inventory: RepositoryInventory,
    facts: RepositoryFacts,
    entrypoints: list[EntryPoint],
    run_insts: RunInstructions,
    *,
    workspaces: list[Workspace] | None = None,
) -> Architecture:
    root = Path(inventory.root)
    source_file_set = set(inventory.source_files)

    # --- 1. Directory structure analysis ---
    dir_files: dict[str, list] = defaultdict(list)
    dir_source_files: dict[str, list] = defaultdict(list)

    for f in inventory.files:
        dirname = str(Path(f.path).parent).replace("\\", "/")
        if dirname == ".":
            continue
        parts = dirname.split("/")
        current = ""
        for part in parts:
            current = f"{current}/{part}" if current else part
            dir_files[current].append(f)
            if f.path in source_file_set:
                dir_source_files[current].append(f)

    directories_info: list[DirectoryInfo] = []
    for dpath, files in dir_files.items():
        basename = dpath.split("/")[-1].lower()
        purpose = PURPOSE_MAP.get(basename, "")
        directories_info.append(
            DirectoryInfo(
                path=dpath + "/",
                file_count=len(files),
                source_file_count=len(dir_source_files[dpath]),
                purpose_hint=purpose,
            )
        )

    # --- 2 & 3. Module analysis and import graph ---
    relations: list[ModuleRelation] = []

    for path_str in inventory.source_files:
        filepath = root / path_str
        try:
            stat = filepath.stat()
            if stat.st_size > MAX_FILE_SIZE_BYTES:
                continue
            content = filepath.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue

        ext = filepath.suffix

        if ext == ".py":
            relations.extend(_parse_python_imports(path_str, content))

        elif ext in (".js", ".ts", ".jsx", ".tsx", ".mjs", ".cjs"):
            import_re = re.compile(r"import\s+.*?from\s+([\"'])(.*?)\1")
            require_re = re.compile(r"require\(([\"'])(.*?)\1\)")
            for match in import_re.finditer(content):
                relations.append(
                    ModuleRelation(
                        source=path_str,
                        target=match.group(2),
                        relation="imports",
                        evidence=match.group(0).strip(),
                    )
                )
            for match in require_re.finditer(content):
                relations.append(
                    ModuleRelation(
                        source=path_str,
                        target=match.group(2),
                        relation="requires",
                        evidence=match.group(0).strip(),
                    )
                )

        elif ext == ".go":
            import_block = re.compile(r"import\s+\((.*?)\)", re.DOTALL)
            single_import = re.compile(r'import\s+"([^"]+)"')
            for match in import_block.finditer(content):
                for raw_line in match.group(1).splitlines():
                    line = raw_line.strip().strip('"')
                    if line:
                        relations.append(
                            ModuleRelation(
                                source=path_str,
                                target=line,
                                relation="imports",
                                evidence=f'import "{line}"',
                            )
                        )
            for match in single_import.finditer(content):
                relations.append(
                    ModuleRelation(
                        source=path_str,
                        target=match.group(1),
                        relation="imports",
                        evidence=match.group(0).strip(),
                    )
                )

    # Map import targets to physical file paths.
    path_map = {f.path: f.path for f in inventory.files}
    path_stem_map: dict[str, str] = {}
    for f in inventory.files:
        stem = f.path[: -len(f.extension)] if f.extension else f.path
        dotted = stem.replace("/", ".")
        path_stem_map[dotted] = f.path
        path_stem_map[stem] = f.path
        if dotted.startswith("src."):
            path_stem_map[dotted[len("src.") :]] = f.path
        if stem.endswith("/__init__"):
            package_stem = stem[: -len("/__init__")]
            path_stem_map[package_stem.replace("/", ".")] = f.path
            if package_stem.startswith("src/"):
                path_stem_map[package_stem[len("src/") :].replace("/", ".")] = f.path

    mapped_relations: list[ModuleRelation] = []
    for relation in relations:
        target_path: str | None = None
        if relation.target in path_stem_map:
            target_path = path_stem_map[relation.target]
        elif relation.target.startswith(("./", "../")):
            target_path = _resolve_relative_file(
                root, relation.source, relation.target, path_map, path_stem_map
            )

        if target_path and target_path in path_map:
            mapped_relations.append(
                ModuleRelation(
                    source=relation.source,
                    target=target_path,
                    relation=relation.relation,
                    evidence=relation.evidence,
                )
            )

    # --- 4. Component & supporting-directory identification ---
    components: list[Component] = []
    supporting_directories: list[str] = []
    categories_found: set[str] = set()

    for directory in directories_info:
        parts = directory.path.strip("/").split("/")
        if len(parts) <= MAX_COMPONENT_DEPTH:
            basename = parts[-1].lower()
            if basename in SUPPORTING_DIR_NAMES:
                supporting_directories.append(directory.path)
                categories_found.add(basename)
            elif basename in PURPOSE_MAP:
                purpose = PURPOSE_MAP[basename]
                components.append(
                    Component(
                        path=directory.path,
                        category=purpose,
                        confidence="MEDIUM",
                        evidence=f"Directory naming convention ('{basename}')",
                    )
                )
                categories_found.add(basename)
            elif directory.source_file_count > 0 and len(parts) == 1:
                components.append(
                    Component(
                        path=directory.path,
                        category="source",
                        confidence="MEDIUM",
                        evidence=f"Top-level package directory with {directory.source_file_count} source file(s)",
                    )
                )

    # --- 5. Architecture pattern detection ---
    patterns: list[ArchitecturePattern] = []

    declared_workspaces = list(workspaces or [])
    has_declared_packages = any(
        len(workspace.packages) >= MIN_MONOREPO_WORKSPACE_PACKAGES
        for workspace in declared_workspaces
    )
    declared_workspace_evidence: list[str] = []
    if has_declared_packages:
        package_count = sum(len(workspace.packages) for workspace in declared_workspaces)
        declarations = ", ".join(
            sorted({workspace.declaration for workspace in declared_workspaces})
        )
        declared_workspace_evidence.append(
            f"Declares {package_count} workspace packages via {declarations}"
        )
    is_monorepo = "packages" in categories_found or "apps" in categories_found
    if is_monorepo:
        monorepo_evidence = ["Contains packages/ or apps/ directories"]
        monorepo_evidence.extend(declared_workspace_evidence)
        patterns.append(
            ArchitecturePattern(
                name="MONOREPO",
                confidence="HIGH",
                evidence=monorepo_evidence,
            )
        )

    has_frontend_framework = any(
        fw in facts.frameworks for fw in ("React", "Vue.js", "Angular", "Svelte", "Next.js", "Nuxt")
    )
    has_frontend_dirs = "components" in categories_found or "pages" in categories_found
    frontend_extensions = {".jsx", ".tsx", ".vue", ".svelte"}
    has_frontend_files = any(
        Path(path).suffix.lower() in frontend_extensions for path in inventory.source_files
    )
    is_frontend = has_frontend_framework and (has_frontend_dirs or has_frontend_files)
    if is_frontend and not is_monorepo:
        patterns.append(
            ArchitecturePattern(
                name="FRONTEND",
                confidence="HIGH",
                evidence=["Contains frontend structure and/or framework"],
            )
        )

    backend_dirs = any(
        cat in categories_found
        for cat in ("api", "routes", "controllers", "services", "models", "repositories")
    )
    runnable_backend_framework = any(fw in RUNNABLE_BACKEND_FRAMEWORKS for fw in facts.frameworks)
    has_runnable_entry = any(
        ep.confidence in ("HIGH", "MEDIUM") and ep.type in CLI_ENTRY_TYPES for ep in entrypoints
    )
    is_backend = backend_dirs or (runnable_backend_framework and has_runnable_entry)
    if is_backend and not is_monorepo:
        backend_evidence: list[str] = []
        if backend_dirs:
            backend_evidence.append("Contains backend routing/service directories")
        if runnable_backend_framework:
            backend_evidence.append("Uses a backend application framework with an entry point")
        patterns.append(
            ArchitecturePattern(
                name="BACKEND_API",
                confidence="HIGH",
                evidence=backend_evidence,
            )
        )

    has_cli = (
        any(ep.confidence == "HIGH" and ep.type in CLI_ENTRY_TYPES for ep in entrypoints)
        and not is_backend
    )
    if has_cli:
        patterns.append(
            ArchitecturePattern(
                name="CLI_SCRIPT",
                confidence="HIGH",
                evidence=["Entry point analysis identified executable scripts or binaries"],
            )
        )

    has_lib_entry = any(
        ep.type
        in (
            "package_entry",
            "library_entry",
            "javascript_entry",
            "typescript_entry",
            "source_entry",
        )
        for ep in entrypoints
    )
    is_lib_manifest = any(
        manifest in facts.manifests
        for manifest in (
            "setup.py",
            "pyproject.toml",
            "Cargo.toml",
            "pom.xml",
            "CMakeLists.txt",
            "go.mod",
        )
    )
    is_app_pattern = any(pattern.name in ("BACKEND_API", "FRONTEND") for pattern in patterns)
    if (has_lib_entry or (is_lib_manifest and not has_cli)) and not is_app_pattern:
        patterns.append(
            ArchitecturePattern(
                name="LIBRARY",
                confidence="MEDIUM",
                evidence=["Contains library-oriented manifest or package entry"],
            )
        )

    if declared_workspace_evidence and not any(p.name == "MONOREPO" for p in patterns):
        patterns.append(
            ArchitecturePattern(
                name="MONOREPO",
                confidence="HIGH",
                evidence=declared_workspace_evidence,
            )
        )

    if not patterns:
        patterns.append(
            ArchitecturePattern(
                name="AMBIGUOUS",
                confidence="LOW",
                evidence=["No definitive architectural markers found"],
            )
        )

    return Architecture(
        directories=sorted(directories_info, key=lambda item: item.path),
        components=sorted(components, key=lambda item: item.path),
        relations=mapped_relations,
        patterns=patterns,
        supporting_directories=sorted(set(supporting_directories)),
    )
