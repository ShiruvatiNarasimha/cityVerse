from __future__ import annotations

import argparse
import sys

from evals.specgraph_benchmark import run_specgraph_evaluation


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run SpecGraph Regression Lab multi-jurisdiction benchmark (Omaha + Lincoln)."
    )
    parser.add_argument("--suite", default="nebraska_ci_v1")
    args = parser.parse_args()

    res = run_specgraph_evaluation(suite=args.suite)
    print(f"\n=== SpecGraph Regression Lab Benchmark ({res.suite}) ===")
    print(f"Eval ID       : {res.eval_id}  |  Pairs: 80 (52 Omaha + 28 Lincoln)")
    print("-" * 96)
    print(
        f"{'System':<28} {'Rec@5':>7} {'MRR':>7} {'MacroF1':>8} {'MatRec':>8} {'StaleRec':>9} {'HN-FA%':>8} {'ECE':>7}"
    )
    print("-" * 96)
    for b in res.baselines:
        print(
            f"{b.system_label:<28} "
            f"{b.recall_at_5 * 100:>6.1f}% "
            f"{b.mrr:>7.3f} "
            f"{b.macro_f1 * 100:>7.1f}% "
            f"{b.material_change_recall * 100:>7.1f}% "
            f"{b.stale_ref_recall * 100:>8.1f}% "
            f"{b.hard_negative_false_alert_rate * 100:>7.1f}% "
            f"{b.calibration_ece:>7.3f}"
        )
    print("-" * 96)
    for tr in res.jurisdiction_transfer:
        print(
            f"Transfer [{tr.jurisdiction} {tr.edition_pair}] ({tr.pairs_count} pairs): "
            f"Rec@5={tr.alignment_recall_at_5 * 100:.1f}%, MatRec={tr.material_change_recall * 100:.1f}%, "
            f"StaleRec={tr.stale_ref_recall * 100:.1f}%, MacroF1={tr.macro_f1 * 100:.1f}%"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
