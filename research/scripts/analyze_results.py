"""Analyzes raw benchmark results and prints a Markdown summary report."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from research.grading import is_unknown

PROJECT_ROOT = Path(__file__).resolve().parents[2]

ARCH_TAXONOMY = {
    "backend": "BACKEND_API",
    "api": "BACKEND_API",
    "backend/api": "BACKEND_API",
    "web backend": "BACKEND_API",
    "cli": "CLI_SCRIPT",
    "script": "CLI_SCRIPT",
    "cli / script": "CLI_SCRIPT",
    "library": "LIBRARY",
    "package": "LIBRARY",
    "frontend": "FRONTEND",
    "spa": "FRONTEND",
    "ui": "FRONTEND",
    "frontend application": "FRONTEND",
    "monorepo": "MONOREPO",
}

FRAMEWORK_ALIASES = ("spring", "react", "click", "express", "starlette", "gin")


def normalize_architecture(raw: str | None) -> str:  # noqa: PLR0911
    if not raw:
        return "AMBIGUOUS"
    raw_lower = raw.lower().strip()
    if raw_lower in ARCH_TAXONOMY:
        return ARCH_TAXONOMY[raw_lower]
    if "monorepo" in raw_lower:
        return "MONOREPO"
    if "backend" in raw_lower or "api" in raw_lower:
        return "BACKEND_API"
    if "cli" in raw_lower or "script" in raw_lower:
        return "CLI_SCRIPT"
    if "library" in raw_lower or "package" in raw_lower:
        return "LIBRARY"
    if "frontend" in raw_lower or "spa" in raw_lower or "ui" in raw_lower:
        return "FRONTEND"
    return "AMBIGUOUS"


def normalize_path(path_str: str | None) -> str | None:  # noqa: PLR0911
    if not path_str:
        return None
    normalized = str(path_str).replace("\\", "/")
    while normalized.startswith("./"):
        normalized = normalized[2:]
    return normalized.strip("/")


def normalize_command(cmd_str: str | None) -> str | None:
    if not cmd_str:
        return None
    return str(cmd_str).strip().replace(" ./", " .")


def is_equivalent(actual: Any, expected: Any, mode: str = "exact") -> bool:  # noqa: PLR0911
    if expected is None:
        return actual is None
    if actual is None:
        return False

    actual_str = str(actual).lower().strip()
    expected_str = str(expected).lower().strip()

    if mode == "path":
        return normalize_path(actual_str) == normalize_path(expected_str)

    if mode == "command":
        actual_cmd = normalize_command(actual_str)
        expected_cmd = normalize_command(expected_str)
        if actual_cmd == expected_cmd:
            return True
        return {actual_cmd, expected_cmd} == {"make all", "make"}

    if mode == "framework":
        if actual_str == expected_str:
            return True
        return any(alias in actual_str and alias in expected_str for alias in FRAMEWORK_ALIASES)

    return actual_str == expected_str


def get_answer(system_output: Any, field: str) -> Any:
    if not isinstance(system_output, dict):
        return None
    if field == "entry_point":
        entry_points = system_output.get("entry_points")
        if entry_points and isinstance(entry_points, list):
            first = entry_points[0]
            if isinstance(first, dict):
                return first.get("file") or first.get("path")
    return system_output.get(field)


def evaluate_claim(
    actual: Any,
    expected: Any,
    correct: bool,
    evidence_required: bool,
    evidence_correct: bool,
) -> str:
    if is_unknown(expected):
        return "UNKNOWN"
    if actual is None:
        return "ABSTAINED"
    if expected is None:
        return "UNVERIFIABLE"
    if not correct:
        return "CONTRADICTED"
    if evidence_required and not evidence_correct:
        return "UNSUPPORTED"
    return "SUPPORTED"


def analyze(raw_file: Path) -> str:
    if not raw_file.exists():
        return "Raw results not found."

    data = json.loads(raw_file.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        return "Raw results must be a JSON list."
    denominator = len(data)
    if denominator == 0:
        return "Raw results are empty."

    systems = ["repopilot_d", "repopilot_d_llm", "gemini_direct"]
    metrics: dict[str, dict[str, Any]] = {
        system: {
            "completed": 0,
            "failed": 0,
            "latency_sum": 0.0,
            "ep_corr": 0,
            "ep_denom": 0,
            "cmd_corr": 0,
            "cmd_denom": 0,
            "arch_corr": 0,
            "arch_denom": 0,
            "framework_corr": 0,
            "framework_denom": 0,
            "claims": {
                "SUPPORTED": 0,
                "UNSUPPORTED": 0,
                "CONTRADICTED": 0,
                "UNVERIFIABLE": 0,
                "ABSTAINED": 0,
            },
            "evidence_requires": 0,
            "evidence_correct": 0,
        }
        for system in systems
    }

    for item in data:
        gt = item["ground_truth"]
        gt_entry = gt.get("entry_point") or {}
        gt_ep = gt_entry.get("answer")
        gt_evid = gt_entry.get("evidence")
        gt_cmd = gt.get("run_command")
        gt_arch_raw = gt.get("architecture")
        gt_arch = normalize_architecture(gt_arch_raw)
        gt_fw = gt.get("framework")

        for system in systems:
            sys_node = item.get(system, {})
            sys_data = sys_node.get("results", {})
            latency = float(sys_node.get("latency", 0.0))

            if not sys_data or "error" in sys_data:
                metrics[system]["failed"] += 1
                continue

            metrics[system]["completed"] += 1
            metrics[system]["latency_sum"] += latency

            actual_ep = get_answer(sys_data, "entry_point")
            actual_cmd = get_answer(sys_data, "run_command")
            actual_arch = normalize_architecture(get_answer(sys_data, "architecture"))
            actual_fw = get_answer(sys_data, "framework")
            actual_evid = get_answer(sys_data, "primary_evidence_file")

            ep_known = not is_unknown(gt_ep)
            cmd_known = not is_unknown(gt_cmd)
            arch_known = not is_unknown(gt_arch_raw)
            fw_known = not is_unknown(gt_fw)

            ep_correct = ep_known and is_equivalent(actual_ep, gt_ep, "path")
            cmd_correct = cmd_known and is_equivalent(actual_cmd, gt_cmd, "command")
            arch_correct = arch_known and actual_arch == gt_arch and gt_arch != "AMBIGUOUS"
            fw_correct = fw_known and is_equivalent(actual_fw, gt_fw, "framework")
            evid_correct = (not is_unknown(gt_evid)) and is_equivalent(actual_evid, gt_evid, "path")

            if ep_known:
                metrics[system]["ep_denom"] += 1
                if ep_correct and gt_ep:
                    metrics[system]["ep_corr"] += 1
            if cmd_known:
                metrics[system]["cmd_denom"] += 1
                if cmd_correct and gt_cmd:
                    metrics[system]["cmd_corr"] += 1
            if arch_known:
                metrics[system]["arch_denom"] += 1
                if arch_correct:
                    metrics[system]["arch_corr"] += 1
            if fw_known:
                metrics[system]["framework_denom"] += 1
                if fw_correct and gt_fw:
                    metrics[system]["framework_corr"] += 1

            if actual_ep and gt_evid and not is_unknown(gt_evid):
                metrics[system]["evidence_requires"] += 1
                if evid_correct:
                    metrics[system]["evidence_correct"] += 1

            claims = metrics[system]["claims"]
            for outcome in (
                evaluate_claim(
                    actual_ep,
                    gt_ep,
                    ep_correct,
                    gt_evid is not None and not is_unknown(gt_evid),
                    evid_correct,
                ),
                evaluate_claim(actual_cmd, gt_cmd, cmd_correct, False, False),
                evaluate_claim(
                    actual_arch,
                    gt_arch_raw
                    if is_unknown(gt_arch_raw)
                    else (gt_arch if gt_arch != "AMBIGUOUS" else None),
                    arch_correct,
                    False,
                    False,
                ),
            ):
                if outcome != "UNKNOWN":
                    claims[outcome] += 1

    lines: list[str] = []
    lines.append("### A. Completion")
    lines.append("| System | Completed | Failed | Avg Latency |")
    lines.append("|---|---|---|---|")
    for system in systems:
        item = metrics[system]
        avg_latency = item["latency_sum"] / max(1, item["completed"])
        lines.append(
            f"| {system} | {item['completed']}/{denominator} | "
            f"{item['failed']} | {avg_latency:.2f}s |"
        )

    lines.append("")
    lines.append(f"### B. Orientation — end-to-end (Denominator {denominator})")
    lines.append("| System | Entry | Run | Architecture | Framework |")
    lines.append("|---|---|---|---|---|")
    for system in systems:
        item = metrics[system]
        ep_d = item["ep_denom"] or denominator
        cmd_d = item["cmd_denom"] or denominator
        arch_d = item["arch_denom"] or denominator
        fw_d = item["framework_denom"] or denominator
        lines.append(
            f"| {system} | {item['ep_corr']}/{ep_d} | "
            f"{item['cmd_corr']}/{cmd_d} | {item['arch_corr']}/{arch_d} | "
            f"{item['framework_corr']}/{fw_d} |"
        )

    lines.append("")
    lines.append("### C. Conditional accuracy (Denominator = Completed runs)")
    lines.append("| System | Entry | Run | Architecture | Framework |")
    lines.append("|---|---|---|---|---|")
    for system in systems:
        item = metrics[system]
        completed = item["completed"]
        if completed == 0:
            continue
        lines.append(
            f"| {system} | {item['ep_corr']}/{completed} | "
            f"{item['cmd_corr']}/{completed} | {item['arch_corr']}/{completed} | "
            f"{item['framework_corr']}/{completed} |"
        )

    lines.append("")
    lines.append("### D. Reliability (Claim Level)")
    lines.append("| System | Supported | Unsupported | Contradicted | Abstained | Unverifiable |")
    lines.append("|---|---|---|---|---|---|")
    for system in systems:
        c = metrics[system]["claims"]
        lines.append(
            f"| {system} | {c['SUPPORTED']} | {c['UNSUPPORTED']} | "
            f"{c['CONTRADICTED']} | {c['ABSTAINED']} | {c['UNVERIFIABLE']} |"
        )

    lines.append("")
    lines.append("### E. Evidence attribution (EAA)")
    lines.append("| System | EAA |")
    lines.append("|---|---|")
    for system in systems:
        required = metrics[system]["evidence_requires"]
        correct = metrics[system]["evidence_correct"]
        pct = (correct / required * 100) if required > 0 else 0.0
        lines.append(f"| {system} | {correct}/{required} ({pct:.1f}%) |")

    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Analyze benchmark results.")
    parser.add_argument(
        "--input",
        default="research/results/raw/results_v0.2.0.json",
        help="Raw results JSON (relative to project root unless absolute).",
    )
    parser.add_argument("--output", help="Optional path to write the report.")
    args = parser.parse_args()

    raw_path = Path(args.input)
    if not raw_path.is_absolute():
        raw_path = PROJECT_ROOT / raw_path
    report = analyze(raw_path)
    print(report)
    if args.output:
        out_path = Path(args.output)
        if not out_path.is_absolute():
            out_path = PROJECT_ROOT / out_path
        out_path.write_text(report + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
