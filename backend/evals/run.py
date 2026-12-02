from __future__ import annotations

import argparse
import json
import sys

from evals.benchmark import run_evaluation_suite


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run the reproducible EvidenceComplete municipal compliance evaluation suite."
    )
    parser.add_argument(
        "--suite",
        default="omaha_demo_v1",
        help="Benchmark suite identifier (default: omaha_demo_v1)",
    )
    args = parser.parse_args()

    result = run_evaluation_suite(suite=args.suite)
    print(f"\n=== EvidenceComplete Evaluation Complete ({result.suite}) ===")
    print(f"Eval ID       : {result.eval_id}")
    print(f"Artifacts Dir : {result.artifacts_dir}")
    print("-" * 86)
    print(
        f"{'System':<30} {'Cov%':>7} {'Rec@10':>8} {'ViolF1':>8} {'ViolFNR':>8} {'Unsup%':>8} {'ECE':>7}"
    )
    print("-" * 86)
    for b in result.baselines:
        print(
            f"{b.system_label:<30} "
            f"{b.review_coverage * 100:>6.1f}% "
            f"{b.evidence_retrieval_recall_at_10 * 100:>7.1f}% "
            f"{b.verdict_f1 * 100:>7.1f}% "
            f"{b.violation_false_negative_rate * 100:>7.1f}% "
            f"{b.unsupported_confident_verdict_rate * 100:>7.1f}% "
            f"{b.calibration_ece:>7.3f}"
        )
    print("-" * 86)
    all_met = all(item["met"] for item in result.target_checks.values())
    print(f"MVP Acceptance Targets Met: {'YES (8/8)' if all_met else 'PARTIAL'}")
    print(json.dumps(result.target_checks, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
