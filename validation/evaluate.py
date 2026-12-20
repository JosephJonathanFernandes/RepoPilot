"""Runs a live LLM evaluation for a single repository (requires GEMINI_API_KEY)."""

from __future__ import annotations

import argparse
import os
from pathlib import Path

from dotenv import load_dotenv

from repopilot.architecture import detect_architecture
from repopilot.entrypoints import detect_entrypoints
from repopilot.evidence import create_evidence_pack
from repopilot.facts import extract_facts
from repopilot.llm import GeminiProvider, generate_explanation
from repopilot.run_instructions import detect_run_instructions
from repopilot.scanner import scan_repository
from repopilot.workspaces import detect_workspaces


def evaluate(repo: str) -> None:
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        print("Live LLM evaluation skipped.")
        print("GEMINI_API_KEY is not configured.")
        return

    print(f"Running deterministic scan on {repo}...")
    inventory = scan_repository(str(Path(repo)))
    facts = extract_facts(inventory)
    workspaces = detect_workspaces(inventory)
    entrypoints = detect_entrypoints(inventory, facts)
    run_instructions = detect_run_instructions(inventory, facts, entrypoints)
    architecture = detect_architecture(
        inventory, facts, entrypoints, run_instructions, workspaces=workspaces
    )
    evidence = create_evidence_pack(
        inventory,
        facts,
        entrypoints,
        run_instructions,
        architecture,
        workspaces=workspaces,
    )

    print("Sending evidence to LLM...")
    provider = GeminiProvider(api_key=api_key)

    try:
        response = generate_explanation(evidence, provider)
    except Exception as exc:  # noqa: BLE001
        print(f"LLM Evaluation Failed: {exc}")
        return

    print("\nLLM Evaluation Results:")
    print("=======================")
    print(f"Overview Present: {bool(response.overview)}")
    print(f"Architecture Present: {bool(response.architecture)}")
    print(f"Entry Points Count: {len(response.entry_points)}")
    print(f"Caveats Count: {len(response.caveats)}")
    print("\nLLM Output snippet:")
    print(response.overview[:200] + "...")


def main() -> None:
    load_dotenv()
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", required=True, help="Path to repository")
    args = parser.parse_args()
    evaluate(args.repo)


if __name__ == "__main__":
    main()
