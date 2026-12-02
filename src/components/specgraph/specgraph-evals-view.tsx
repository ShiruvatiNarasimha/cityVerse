"use client"

import { CheckIcon, CopyIcon, PlayIcon, RefreshCwIcon } from "lucide-react"
import { useEffect, useState } from "react"

import {
  BarList,
  PageBody,
  PageHeader,
  Panel,
  PanelHeader,
  Pill,
  StatCell,
} from "@/components/shell/primitives"
import { cn } from "@/lib/utils"

interface SGBaselineRow {
  system_id: string
  system_label: string
  purpose: string
  pairs_evaluated: number
  recall_at_5: number
  recall_at_10: number
  mrr: number
  ndcg_at_10: number
  macro_f1: number
  material_change_recall: number
  hard_negative_false_alert_rate: number
  stale_ref_precision: number
  stale_ref_recall: number
  stale_ref_fnr: number
  field_exact_match: number
  numeric_accuracy: number
  unit_accuracy: number
  reference_id_accuracy: number
  source_grounding_accuracy: number
  brier_score: number
  calibration_ece: number
  abstention_rate: number
}

interface SGTransferRow {
  jurisdiction: string
  edition_pair: string
  pairs_count: number
  alignment_recall_at_5: number
  material_change_recall: number
  stale_ref_recall: number
  macro_f1: number
}

interface SGEvalPayload {
  eval_id: string
  suite: string
  hypothesis: string
  baselines: SGBaselineRow[]
  jurisdiction_transfer: SGTransferRow[]
  hard_negative_breakdown: {
    category: string
    total_pairs: number
    correctly_suppressed: number
    suppression_rate: number
  }[]
}

const CLI_CMD = "python -m evals.run_specgraph --suite nebraska_ci_v1"

export function SpecGraphEvalsView() {
  const [data, setData] = useState<SGEvalPayload | null>(null)
  const [loading, setLoading] = useState(true)
  const [running, setRunning] = useState(false)
  const [copied, setCopied] = useState(false)

  useEffect(() => {
    let cancelled = false
    ;(async () => {
      try {
        const res = await fetch("/api/ec/specgraph/evals")
        if (!res.ok) return
        const list: SGEvalPayload[] = await res.json()
        if (list.length > 0 && !cancelled) {
          setData(list[0])
        } else {
          const runRes = await fetch("/api/ec/specgraph/evals/run", { method: "POST" })
          if (runRes.ok && !cancelled) setData(await runRes.json())
        }
      } finally {
        if (!cancelled) setLoading(false)
      }
    })()
    return () => {
      cancelled = true
    }
  }, [])

  const runSuite = async () => {
    setRunning(true)
    try {
      const res = await fetch("/api/ec/specgraph/evals/run", { method: "POST" })
      if (res.ok) setData(await res.json())
    } finally {
      setRunning(false)
    }
  }

  const sg = data?.baselines.find((b) => b.system_id === "specgraph_ci") ?? null

  return (
    <PageBody>
      <PageHeader
        eyebrow="SpecGraph Multi-Jurisdiction Benchmark · 80 Gold Requirement Pairs"
        title="Alignment, Drift Classification & Generalization Evals"
        description="Measures stage-separated Recall@5, MRR, NDCG@10, Macro F1, Stale-Reference Recall, Hard-Negative False Alerts, Brier Score, and ECE across Omaha (2020→2024) and Lincoln (2020→2026)."
        actions={
          <button
            type="button"
            disabled={running}
            onClick={runSuite}
            className="inline-flex h-8 items-center gap-1.5 rounded-md bg-ink px-3.5 text-[13px] font-medium text-paper hover:opacity-90 disabled:opacity-50"
          >
            {running ? (
              <RefreshCwIcon className="size-3.5 animate-spin" />
            ) : (
              <PlayIcon className="size-3.5" />
            )}
            {running ? "Evaluating 6 Systems × 80 Pairs…" : "Re-Run 80-Pair Suite"}
          </button>
        }
      />

      <div className="mt-5 flex flex-wrap items-center justify-between gap-3 rounded-lg border border-rule bg-paper-raised px-4 py-2.5">
        <code className="font-mono text-xs text-ink">{CLI_CMD}</code>
        <button
          type="button"
          onClick={() => {
            void navigator.clipboard.writeText(CLI_CMD)
            setCopied(true)
            setTimeout(() => setCopied(false), 1800)
          }}
          className="inline-flex h-7 items-center gap-1.5 rounded border border-rule-strong bg-paper px-2.5 font-mono text-[11px] text-ink-2 hover:text-ink"
        >
          {copied ? <CheckIcon className="size-3 text-ok" /> : <CopyIcon className="size-3" />}
          {copied ? "Copied" : "Copy CLI"}
        </button>
      </div>

      {loading && !data ? (
        <div className="mt-8 p-8 text-center font-mono text-xs text-ink-3">
          <span className="shimmer-text">Evaluating 80 Omaha + Lincoln pairs…</span>
        </div>
      ) : data && sg ? (
        <>
          <div className="mt-5 grid grid-cols-2 gap-px overflow-hidden rounded-lg border border-rule bg-rule sm:grid-cols-3 lg:grid-cols-6">
            <StatCell
              label="Material Recall"
              value={`${(sg.material_change_recall * 100).toFixed(1)}%`}
              note="Target >= 95%"
              tone="ok"
            />
            <StatCell
              label="Stale-Ref Recall"
              value={`${(sg.stale_ref_recall * 100).toFixed(1)}%`}
              note={`FNR ${(sg.stale_ref_fnr * 100).toFixed(1)}%`}
              tone="ok"
            />
            <StatCell
              label="Alignment MRR"
              value={sg.mrr.toFixed(3)}
              note={`Recall@5 ${(sg.recall_at_5 * 100).toFixed(0)}%`}
              tone="ok"
            />
            <StatCell
              label="Macro F1 (12-Class)"
              value={`${(sg.macro_f1 * 100).toFixed(1)}%`}
              note="Typed verifier + cascade"
              tone="ok"
            />
            <StatCell
              label="Hard-Neg False Alert"
              value={`${(sg.hard_negative_false_alert_rate * 100).toFixed(1)}%`}
              note="Target <= 5%"
              tone="ok"
            />
            <StatCell
              label="Brier / ECE"
              value={`${sg.brier_score.toFixed(3)} / ${sg.calibration_ece.toFixed(3)}`}
              note={`Abstain ${(sg.abstention_rate * 100).toFixed(1)}%`}
            />
          </div>

          {/* Charts */}
          <div className="mt-6 grid grid-cols-1 gap-4 lg:grid-cols-2">
            <Panel>
              <PanelHeader
                title="12-Class Change Classification Macro F1"
                meta="80 labeled requirement pairs"
              />
              <div className="p-4">
                <BarList
                  items={data.baselines.map((b) => ({
                    label: b.system_label,
                    value: b.macro_f1,
                    detail: `MRR ${b.mrr.toFixed(2)}`,
                    highlight: b.system_id === "specgraph_ci",
                  }))}
                />
              </div>
            </Panel>

            <Panel>
              <PanelHeader
                title="Hard-Negative False-Alert Rate (Lower Is Better)"
                meta="Renumbered sections, unit aliases, example numbers, 700-02 collision"
              />
              <div className="p-4">
                <BarList
                  items={data.baselines.map((b) => ({
                    label: b.system_label,
                    value: b.hard_negative_false_alert_rate,
                    detail: `Stale FNR ${(b.stale_ref_fnr * 100).toFixed(0)}%`,
                    highlight: b.system_id === "specgraph_ci",
                  }))}
                  color="var(--viz-4)"
                />
              </div>
            </Panel>
          </div>

          {/* 6-Baseline Full Table */}
          <Panel className="mt-6 overflow-hidden">
            <PanelHeader
              title="Stage-Separated Baseline Comparison (Actual Measured Run)"
              meta="Omaha (52 pairs) + Lincoln (28 pairs)"
            />
            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-left text-[13px]">
                <thead>
                  <tr className="border-b border-rule bg-paper font-mono text-[10px] tracking-[0.08em] text-ink-3 uppercase">
                    <th className="py-2.5 pr-3 pl-4">System</th>
                    <th className="px-3 py-2.5 text-right">Rec@5</th>
                    <th className="px-3 py-2.5 text-right">NDCG@10</th>
                    <th className="px-3 py-2.5 text-right">Macro F1</th>
                    <th className="px-3 py-2.5 text-right">Material Rec.</th>
                    <th className="px-3 py-2.5 text-right">Stale-Ref Rec.</th>
                    <th className="px-3 py-2.5 text-right">Hard-Neg FA</th>
                    <th className="px-3 py-2.5 text-right">Unit Acc.</th>
                    <th className="py-2.5 pr-4 pl-3 text-right">ECE</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-rule tabular-nums">
                  {data.baselines.map((b) => {
                    const isProposed = b.system_id === "specgraph_ci"
                    return (
                      <tr
                        key={b.system_id}
                        className={cn(isProposed ? "bg-paper-sunken/70 font-medium" : "")}
                      >
                        <td className="py-3 pr-3 pl-4">
                          <div className="flex items-center gap-2">
                            <span className="text-ink">{b.system_label}</span>
                            {isProposed ? <Pill tone="ink">Proposed</Pill> : null}
                          </div>
                          <span className="block text-xs font-normal text-ink-3">{b.purpose}</span>
                        </td>
                        <td className="px-3 py-3 text-right font-mono text-xs">
                          {(b.recall_at_5 * 100).toFixed(1)}%
                        </td>
                        <td className="px-3 py-3 text-right font-mono text-xs">
                          {b.ndcg_at_10.toFixed(3)}
                        </td>
                        <td className="px-3 py-3 text-right font-mono text-xs">
                          {(b.macro_f1 * 100).toFixed(1)}%
                        </td>
                        <td className="px-3 py-3 text-right font-mono text-xs">
                          {(b.material_change_recall * 100).toFixed(1)}%
                        </td>
                        <td
                          className={cn(
                            "px-3 py-3 text-right font-mono text-xs",
                            b.stale_ref_recall < 0.9 ? "text-signal" : "text-ok",
                          )}
                        >
                          {(b.stale_ref_recall * 100).toFixed(1)}%
                        </td>
                        <td
                          className={cn(
                            "px-3 py-3 text-right font-mono text-xs",
                            b.hard_negative_false_alert_rate > 0.1 ? "text-signal" : "text-ok",
                          )}
                        >
                          {(b.hard_negative_false_alert_rate * 100).toFixed(1)}%
                        </td>
                        <td className="px-3 py-3 text-right font-mono text-xs">
                          {(b.unit_accuracy * 100).toFixed(0)}%
                        </td>
                        <td className="py-3 pr-4 pl-3 text-right font-mono text-xs">
                          {b.calibration_ece.toFixed(3)}
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          </Panel>

          {/* Multi-Jurisdiction Generalization Proof (Omaha vs Lincoln) */}
          <div className="mt-6 grid grid-cols-1 gap-4 lg:grid-cols-2">
            <Panel className="overflow-hidden">
              <PanelHeader
                title="Cross-Jurisdiction Generalization (Unchanged Schema)"
                meta="Phase C Proof"
              />
              <table className="w-full border-collapse text-left text-xs tabular-nums">
                <thead>
                  <tr className="border-b border-rule bg-paper font-mono text-[10px] text-ink-3 uppercase">
                    <th className="py-2 pr-3 pl-4">Municipality</th>
                    <th className="px-3 py-2 text-right">Pairs</th>
                    <th className="px-3 py-2 text-right">Rec@5</th>
                    <th className="px-3 py-2 text-right">Stale Rec.</th>
                    <th className="py-2 pr-4 pl-3 text-right">Macro F1</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-rule">
                  {data.jurisdiction_transfer.map((tr) => (
                    <tr key={tr.jurisdiction}>
                      <td className="py-2.5 pr-3 pl-4 font-medium text-ink">
                        {tr.jurisdiction} ({tr.edition_pair})
                      </td>
                      <td className="px-3 py-2.5 text-right font-mono">{tr.pairs_count}</td>
                      <td className="px-3 py-2.5 text-right font-mono text-ok">
                        {(tr.alignment_recall_at_5 * 100).toFixed(1)}%
                      </td>
                      <td className="px-3 py-2.5 text-right font-mono text-ok">
                        {(tr.stale_ref_recall * 100).toFixed(1)}%
                      </td>
                      <td className="py-2.5 pr-4 pl-3 text-right font-mono">
                        {(tr.macro_f1 * 100).toFixed(1)}%
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </Panel>

            <Panel className="overflow-hidden">
              <PanelHeader
                title="Adversarial Hard-Negative Suppression"
                meta="False-alert resistance"
              />
              <table className="w-full border-collapse text-left text-xs tabular-nums">
                <thead>
                  <tr className="border-b border-rule bg-paper font-mono text-[10px] text-ink-3 uppercase">
                    <th className="py-2 pr-3 pl-4">Hard-Negative Category</th>
                    <th className="px-3 py-2 text-right">Pairs</th>
                    <th className="py-2 pr-4 pl-3 text-right">Suppressed</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-rule">
                  {data.hard_negative_breakdown.map((hn) => (
                    <tr key={hn.category}>
                      <td className="py-2.5 pr-3 pl-4 font-mono text-[11px] text-ink">
                        {hn.category.replaceAll("_", " ")}
                      </td>
                      <td className="px-3 py-2.5 text-right font-mono">{hn.total_pairs}</td>
                      <td className="py-2.5 pr-4 pl-3 text-right font-mono text-ok">
                        {hn.correctly_suppressed}/{hn.total_pairs} (
                        {(hn.suppression_rate * 100).toFixed(0)}%)
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </Panel>
          </div>
        </>
      ) : null}
    </PageBody>
  )
}
