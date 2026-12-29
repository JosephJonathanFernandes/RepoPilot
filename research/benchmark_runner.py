"""Benchmark runner comparing RepoPilot (deterministic / +LLM) to direct Gemini."""

from __future__ import annotations

import argparse
import dataclasses
import json
import os
import subprocess
import time
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

from repopilot.architecture import detect_architecture
from repopilot.entrypoints import detect_entrypoints
from repopilot.evidence import create_evidence_pack, format_evidence_markdown
from repopilot.facts import extract_facts
from repopilot.llm import GeminiProvider
from repopilot.run_instructions import detect_run_instructions
from repopilot.scanner import scan_repository
from repopilot.workspaces import detect_workspaces

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SKIPPED_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build"}
KEY_FILES = [
    "README.md",
    "package.json",
    "pyproject.toml",
    "go.mod",
    "pom.xml",
    "Cargo.toml",
    "Makefile",
    "CMakeLists.txt",
]
EVIDENCE_MARKERS = (
    "pyproject.toml",
    "package.json",
    "Dockerfile",
    "go.mod",
    "pom.xml",
    "Cargo.toml",
    "setup.py",
    "setup.cfg",
)


def _parse_json_response(response_text: str) -> dict[str, Any]:
    text = response_text.strip()
    if text.startswith("```"):
        text = text[3:]
        if text[:4].lower() == "json":
            text = text[4:]
        text = text.lstrip()
        if text.endswith("```"):
            text = text[:-3]
    data = json.loads(text.strip())
    if not isinstance(data, dict):
        raise ValueError("Expected a JSON object response")
    return data


def get_repo_tree(repo_path: str | Path, max_depth: int = 3, max_lines: int = 1000) -> str:
    """Generate a compact deterministic tree representation of the repository."""
    root = Path(repo_path)
    lines: list[str] = []

    def walk(directory: Path, depth: int) -> None:
        if depth > max_depth or len(lines) >= max_lines:
            return
        try:
            entries = sorted(directory.iterdir(), key=lambda entry: entry.name)
        except OSError:
            return
        for entry in entries:
            if len(lines) >= max_lines:
                return
            if entry.name in SKIPPED_DIRS:
                continue
            rel = entry.relative_to(root).as_posix()
            if entry.is_dir():
                lines.append(f"{rel}/")
                walk(entry, depth + 1)
            else:
                lines.append(rel)

    walk(root, 0)
    return "\n".join(lines) if lines else "Tree too large or failed"


def get_key_files(repo_path: str | Path) -> str:
    """Read contents of key manifest/docs files (truncated per file)."""
    content = ""
    for key_file in KEY_FILES:
        path = Path(repo_path) / key_file
        if path.is_file():
            try:
                with open(path, encoding="utf-8", errors="ignore") as handle:
                    content += f"\n--- {key_file} ---\n"
                    content += handle.read()[:2000]
            except OSError:
                pass
    return content


def run_gemini_direct(repo_path: str | Path, api_key: str) -> tuple[dict[str, Any], float]:
    tree = get_repo_tree(repo_path)
    files = get_key_files(repo_path)

    prompt_path = PROJECT_ROOT / "research" / "prompts" / "direct_baseline.txt"
    prompt_template = prompt_path.read_text(encoding="utf-8")
    prompt = prompt_template.replace("{repo_tree}", tree).replace("{file_contents}", files)

    start_time = time.time()
    try:
        provider = GeminiProvider(api_key=api_key)
        response_text = provider.generate(prompt)
        data = _parse_json_response(response_text)
        latency = time.time() - start_time
        return data, latency
    except Exception as exc:  # noqa: BLE001
        latency = time.time() - start_time
        return {"error": str(exc)}, latency


def run_repopilot_d(repo_path: str | Path) -> tuple[dict[str, Any], float]:
    start_time = time.time()
    inventory = scan_repository(str(repo_path))
    facts = extract_facts(inventory)
    workspaces = detect_workspaces(inventory)
    entrypoints = detect_entrypoints(inventory, facts)
    run_instructions = detect_run_instructions(inventory, facts, entrypoints)
    architecture = detect_architecture(
        inventory, facts, entrypoints, run_instructions, workspaces=workspaces
    )
    pack = create_evidence_pack(
        inventory,
        facts,
        entrypoints,
        run_instructions,
        architecture,
        workspaces=workspaces,
    )
    latency = time.time() - start_time
    return dataclasses.asdict(pack), latency


def run_repopilot_d_llm(pack: dict[str, Any], api_key: str) -> tuple[dict[str, Any], float]:
    prompt_path = PROJECT_ROOT / "research" / "prompts" / "repopilot_explanation.txt"
    prompt_template = prompt_path.read_text(encoding="utf-8")
    pack_md = format_evidence_markdown(pack)
    prompt = prompt_template.replace("{evidence_pack}", pack_md)

    start_time = time.time()
    try:
        provider = GeminiProvider(api_key=api_key)
        response_text = provider.generate(prompt)
        data = _parse_json_response(response_text)
        latency = time.time() - start_time
        return data, latency
    except Exception as exc:  # noqa: BLE001
        latency = time.time() - start_time
        return {"error": str(exc)}, latency


def _entrypoint_evidence(entry: dict[str, Any]) -> str | None:
    reason = str(entry.get("reason", ""))
    for marker in EVIDENCE_MARKERS:
        if marker in reason:
            return marker
    path = entry.get("path")
    return str(path) if path else None


def format_rp_d_output(pack: dict[str, Any]) -> dict[str, Any]:
    """Extract standard benchmark fields from deterministic output."""
    entrypoints = pack.get("entrypoints", [])
    entry = entrypoints[0] if entrypoints else None

    run_command = None
    run_instructions = pack.get("run_instructions", {})
    if run_instructions.get("run"):
        run_command = run_instructions["run"][0]["command"]
    elif run_instructions.get("build"):
        run_command = run_instructions["build"][0]["command"]

    frameworks = pack.get("facts", {}).get("frameworks", [])
    framework = frameworks[0] if frameworks else None

    patterns = pack.get("architecture", {}).get("patterns", [])
    architecture = patterns[0]["name"] if patterns else None

    return {
        "entry_point": entry["path"] if entry else None,
        "run_command": run_command,
        "framework": framework,
        "architecture": architecture,
        "primary_evidence_file": _entrypoint_evidence(entry) if entry else None,
    }


def _resolve_local_path(local_path: str) -> Path:
    candidate = Path(local_path)
    if candidate.is_absolute():
        return candidate
    return PROJECT_ROOT / candidate


def _ensure_pinned_sha(repo_path: Path, sha: str | None) -> None:
    """Check out the exact pinned commit SHA when available."""
    if not sha or not (repo_path / ".git").exists():
        return
    head = subprocess.run(
        ["git", "-C", str(repo_path), "rev-parse", "HEAD"],
        capture_output=True,
        text=True,
        check=False,
    )
    if head.returncode == 0 and head.stdout.strip() == sha:
        return
    checkout = subprocess.run(
        ["git", "-C", str(repo_path), "checkout", "--quiet", sha],
        capture_output=True,
        text=True,
        check=False,
    )
    if checkout.returncode != 0:
        raise RuntimeError(
            f"Failed to check out pinned SHA {sha} in {repo_path}: {checkout.stderr.strip()}"
        )


def main() -> None:
    load_dotenv()

    parser = argparse.ArgumentParser(description="Run the RepoPilot research benchmark.")
    parser.add_argument(
        "--corpus",
        default="research/corpus.json",
        help="Path to corpus JSON (relative to project root unless absolute).",
    )
    parser.add_argument(
        "--ground-truth",
        default="research/ground_truth.json",
        help="Path to ground-truth JSON (relative to project root unless absolute).",
    )
    parser.add_argument(
        "--output",
        default="research/results/raw/results_v0.2.0.json",
        help="Path for raw JSON results (relative to project root by default).",
    )
    parser.add_argument(
        "--no-llm",
        action="store_true",
        help="Skip the LLM systems and only run the deterministic benchmark.",
    )
    parser.add_argument("--limit", type=int, default=0, help="Limit number of repos.")
    args = parser.parse_args()

    corpus_path = _resolve_local_path(args.corpus)
    gt_path = _resolve_local_path(args.ground_truth)
    corpus = json.loads(corpus_path.read_text(encoding="utf-8"))
    ground_truth_list = json.loads(gt_path.read_text(encoding="utf-8"))
    ground_truth = {item["repository"]: item for item in ground_truth_list}

    api_key = os.environ.get("GEMINI_API_KEY", "")
    use_llm = not args.no_llm and bool(api_key)
    if not args.no_llm and not api_key:
        print("GEMINI_API_KEY not configured; skipping LLM systems.")

    results: list[dict[str, Any]] = []
    corpus_items = corpus[: args.limit] if args.limit > 0 else corpus

    for index, repo in enumerate(corpus_items):
        repo_name = repo["owner_name"]
        repo_path = _resolve_local_path(repo["local_path"])
        _ensure_pinned_sha(repo_path, repo.get("sha"))
        print(f"[{index + 1}/{len(corpus_items)}] Analyzing {repo_name}...")

        gt = ground_truth.get(repo_name)
        if not gt:
            print(f"Missing GT for {repo_name}, skipping.")
            continue

        pack, rp_d_latency = run_repopilot_d(repo_path)
        rp_d_result = format_rp_d_output(pack)

        if use_llm:
            rp_llm_result, rp_llm_latency = run_repopilot_d_llm(pack, api_key)
            gemini_result, gemini_latency = run_gemini_direct(repo_path, api_key)
            rp_llm_entry = {
                "results": rp_llm_result,
                "latency": rp_llm_latency + rp_d_latency,
            }
            gemini_entry = {"results": gemini_result, "latency": gemini_latency}
        else:
            reason = "LLM disabled (--no-llm)" if args.no_llm else "GEMINI_API_KEY not configured"
            rp_llm_entry = {"results": {"error": reason}, "latency": 0.0}
            gemini_entry = {"results": {"error": reason}, "latency": 0.0}

        results.append(
            {
                "repository": repo_name,
                "ground_truth": gt,
                "repopilot_d": {"results": rp_d_result, "latency": rp_d_latency},
                "repopilot_d_llm": rp_llm_entry,
                "gemini_direct": gemini_entry,
            }
        )

    output_path = Path(args.output)
    if not output_path.is_absolute():
        output_path = PROJECT_ROOT / output_path
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"Benchmark complete. Raw results saved to {output_path}")


if __name__ == "__main__":
    main()
