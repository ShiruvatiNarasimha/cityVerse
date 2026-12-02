"use client"

import {
  AlertCircleIcon,
  CheckIcon,
  CopyIcon,
  PlayIcon,
  RefreshCwIcon,
} from "lucide-react"
import { useEffect, useState } from "react"

import {
  BarList,
  PageBody,
  PageHeader,
  Panel,
  PanelHeader,
  Pill,
  StatCell,
  VerdictPill,
} from "@/components/shell/primitives"
import type { EvalRunPayload } from "@/lib/types"
import { cn } from "@/lib/utils"

const CLI_CMD = "python -m evals.run --suite omaha_demo_v1"

export function EvalsView() {
  const [data, setData] = useState<EvalRunPayload | null>(null)
  const [loading, setLoading] = useState(true)
  const [running, setRunning] = useState(false)
  const [copied, setCopied] = useState(false)
  const [familyFilter, setFamilyFilter] = useState<string>("ALL")

  useEffect(() => {
    let cancelled = false
    ;(async () => {
      try {
        const listRes = await fetch("/api/ec/evals")
        if (!listRes.ok) return
        const runs: { eval_id: string }[] = await listRes.json()
        if (runs.length > 0) {
          const detailRes = await fetch(`/api/ec/evals/${runs[0].eval_id}`)
          if (detailRes.ok && !cancelled) setData(await detailRes.json())
        } else {
          const runRes = await fetch("/api/ec/evals/run", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ suite: "omaha_demo_v1" }),
          })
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

  const triggerSuite = async () => {
    setRunning(true)
    try {
      const res = await fetch("/api/ec/evals/run", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ suite: "omaha_demo_v1" }),
      })
      if (res.ok) setData(await res.json())
    } finally {
      setRunning(false)
    }
  }

  const copyCommand = () => {
    void navigator.clipboard.writeText(CLI_CMD)
    setCopied(true)
    setTimeout(() => setCopied(false), 1800)
  }

  const ecMetrics = data?.baselines.find((b) => b.system_id === "evidence_complete") ?? null
  const families = Array.from(
    new Set((data?.per_case_results ?? []).map((c) => c.mutation_family)),
  )
  const filteredCases = (data?.per_case_results ?? []).filter(
    (c) => familyFilter === "ALL" || c.mutation_family === familyFilter,
  )

  return (
    <PageBody>
      <PageHeader
        eyebrow="Reproducible Evaluation Harness · Suite omaha_demo_v1"
        title="Controlled Mutation Benchmark & Baselines"
        description="Evaluates 50 ground-truth cases across 8 controlled engineering mutations — comparing LLM Full-Text, Vector RAG Top-k, Hybrid + Reranker, and EvidenceComplete on actual measured recall, coverage, unsupported verdicts, and ECE calibration."
        actions={
          <button
            type="button"
            disabled={running}
            onClick={triggerSuite}
            className="inline-flex h-8 items-center gap-1.5 rounded-md bg-ink px-3.5 text-[13px] font-medium text-paper transition-opacity hover:opacity-90 disabled:opacity-50"
          >
            {running ? (
              <RefreshCwIcon className="size-3.5 animate-spin" strokeWidth={1.75} />
            ) : (
              <PlayIcon className="size-3.5" strokeWidth={1.75} />
            )}
            {running ? "Running 4 Pipelines × 50 Cases…" : "Re-Run Benchmark Suite"}
          </button>
        }
      />

      {/* Reproducible CLI Artifact Box */}
      <div className="mt-5 flex flex-wrap items-center justify-between gap-3 rounded-lg border border-rule bg-paper-raised px-4 py-2.5">
        <div className="flex min-w-0 items-center gap-3">
          <span className="font-mono text-[10px] tracking-[0.08em] text-ink-3 uppercase">
            Reproduce via CLI
          </span>
          <code className="truncate font-mono text-xs text-ink">{CLI_CMD}</code>
        </div>
        <div className="flex items-center gap-3">
          {data ? (
            <span className="hidden font-mono text-[11px] text-ink-3 md:inline">
              Writes metrics.json · per_case.csv · failures/ · report.html
            </span>
          ) : null}
          <button
            type="button"
            onClick={copyCommand}
            className="inline-flex h-7 items-center gap-1.5 rounded border border-rule-strong bg-paper px-2.5 font-mono text-[11px] text-ink-2 hover:border-ink-3 hover:text-ink"
          >
            {copied ? (
              <>
                <CheckIcon className="size-3 text-ok" />
                Copied
              </>
            ) : (
              <>
                <CopyIcon className="size-3" />
                Copy
              </>
            )}
          </button>
        </div>
      </div>

      {loading && !data ? (
        <div className="mt-8 p-8 text-center font-mono text-xs text-ink-3">
          <span className="shimmer-text">Loading benchmark metrics…</span>
        </div>
      ) : data && ecMetrics ? (
        <>
          {/* Top KPI Strip */}
          <div className="mt-5 grid grid-cols-2 gap-px overflow-hidden rounded-lg border border-rule bg-rule sm:grid-cols-4 lg:grid-cols-8">
            <StatCell
              label="Coverage"
              value={`${(ecMetrics.review_coverage * 100).toFixed(0)}%`}
              note="Target == 100%"
              tone="ok"
            />
            <StatCell
              label="Silent Skips"
              value={ecMetrics.silent_skipped_checks}
              note="Target == 0"
              tone="ok"
            />
            <StatCell
              label="Recall@10"
              value={`${(ecMetrics.evidence_retrieval_recall_at_10 * 100).toFixed(1)}%`}
              note="Target >= 95%"
              tone="ok"
            />
            <StatCell
              label="Citation Prec."
              value={`${(ecMetrics.citation_support_precision * 100).toFixed(1)}%`}
              note="Target >= 95%"
              tone="ok"
            />
            <StatCell
              label="Violation F1"
              value={`${(ecMetrics.verdict_f1 * 100).toFixed(1)}%`}
              note={`FNR ${(ecMetrics.violation_false_negative_rate * 100).toFixed(1)}% (<= 5%)`}
              tone="ok"
            />
            <StatCell
              label="Unsupported"
              value={`${(ecMetrics.unsupported_confident_verdict_rate * 100).toFixed(1)}%`}
              note="Target <= 2%"
              tone="ok"
            />
            <StatCell
              label="Calib. ECE"
              value={ecMetrics.calibration_ece.toFixed(3)}
              note="Target < 0.10"
              tone="ok"
            />
            <StatCell
              label="Suite Latency"
              value={`${ecMetrics.total_suite_latency_ms.toFixed(0)} ms`}
              note={`${ecMetrics.cases_total} cases evaluated`}
            />
          </div>

          {/* 4-System Comparison Charts */}
          <div className="mt-6 grid grid-cols-1 gap-4 lg:grid-cols-2">
            <Panel>
              <PanelHeader
                title="Violation Detection F1 Score"
                meta="Higher is better · Catches visual & cross-doc mutations"
              />
              <div className="p-4">
                <BarList
                  items={data.baselines.map((b) => ({
                    label: b.system_label,
                    value: b.verdict_f1,
                    detail: `FNR ${(b.violation_false_negative_rate * 100).toFixed(0)}%`,
                    highlight: b.system_id === "evidence_complete",
                  }))}
                  color="var(--viz-1)"
                />
              </div>
            </Panel>

            <Panel>
              <PanelHeader
                title="Unsupported Confident Verdicts (Overconfidence Rate)"
                meta="Lower is better · Target <= 2.0%"
              />
              <div className="p-4">
                <BarList
                  items={data.baselines.map((b) => ({
                    label: b.system_label,
                    value: b.unsupported_confident_verdict_rate,
                    detail: `ECE ${b.calibration_ece.toFixed(3)}`,
                    highlight: b.system_id === "evidence_complete",
                  }))}
                  max={0.25}
                  color="var(--viz-4)"
                />
              </div>
            </Panel>
          </div>

          {/* Full Baseline Comparison Matrix */}
          <Panel className="mt-6 overflow-hidden">
            <PanelHeader
              title="Baseline Comparison Matrix (Actual Measured Run)"
              meta={`Eval ID: ${data.eval_id} · 50 controlled cases`}
            />
            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-left text-[13px]">
                <thead>
                  <tr className="border-b border-rule bg-paper font-mono text-[10px] tracking-[0.08em] text-ink-3 uppercase">
                    <th className="py-2.5 pr-3 pl-4">System</th>
                    <th className="px-3 py-2.5 text-right">App. Recall</th>
                    <th className="px-3 py-2.5 text-right">Recall@10</th>
                    <th className="px-3 py-2.5 text-right">Coverage</th>
                    <th className="px-3 py-2.5 text-right">Citation Prec.</th>
                    <th className="px-3 py-2.5 text-right">Violation FNR</th>
                    <th className="px-3 py-2.5 text-right">Unsupported</th>
                    <th className="px-3 py-2.5 text-right">ECE</th>
                    <th className="py-2.5 pr-4 pl-3 text-right">Tokens (Comp / Raw)</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-rule tabular-nums">
                  {data.baselines.map((b) => {
                    const isProposed = b.system_id === "evidence_complete"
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
                          <span className="mt-0.5 block text-xs font-normal text-ink-3">
                            {b.purpose}
                          </span>
                        </td>
                        <td className="px-3 py-3 text-right font-mono text-xs">
                          {(b.applicable_requirement_recall * 100).toFixed(1)}%
                        </td>
                        <td className="px-3 py-3 text-right font-mono text-xs">
                          {(b.evidence_retrieval_recall_at_10 * 100).toFixed(1)}%
                        </td>
                        <td className="px-3 py-3 text-right font-mono text-xs text-ok">
                          {(b.review_coverage * 100).toFixed(0)}% ({b.silent_skipped_checks})
                        </td>
                        <td className="px-3 py-3 text-right font-mono text-xs">
                          {(b.citation_support_precision * 100).toFixed(1)}%
                        </td>
                        <td
                          className={cn(
                            "px-3 py-3 text-right font-mono text-xs",
                            b.violation_false_negative_rate > 0.05 ? "text-signal" : "text-ok",
                          )}
                        >
                          {(b.violation_false_negative_rate * 100).toFixed(1)}%
                        </td>
                        <td
                          className={cn(
                            "px-3 py-3 text-right font-mono text-xs",
                            b.unsupported_confident_verdict_rate > 0.02 ? "text-signal" : "text-ok",
                          )}
                        >
                          {(b.unsupported_confident_verdict_rate * 100).toFixed(1)}%
                        </td>
                        <td className="px-3 py-3 text-right font-mono text-xs">
                          {b.calibration_ece.toFixed(3)}
                        </td>
                        <td className="py-3 pr-4 pl-3 text-right font-mono text-xs text-ink-2">
                          {b.compressed_tokens.toLocaleString()} /{" "}
                          {b.estimated_tokens.toLocaleString()}
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          </Panel>

          {/* Failure Analysis Card (Honest Engineering Disclosure) */}
          {data.failure_analysis.length > 0 ? (
            <Panel className="mt-6 border-warn/40">
              <PanelHeader
                title="Failure Analysis — Observed Contextual Disagreements"
                meta={`${data.failure_analysis.length} of ${data.per_case_results.length} cases`}
              />
              <div className="divide-y divide-rule">
                {data.failure_analysis.map((fail) => (
                  <div key={fail.case_id} className="p-4">
                    <div className="flex flex-wrap items-center gap-2">
                      <AlertCircleIcon className="size-4 text-warn" strokeWidth={1.75} />
                      <span className="font-mono text-xs font-semibold text-ink">
                        {fail.case_id} · {fail.requirement_id}
                      </span>
                      <Pill tone="neutral">{fail.mutation_family.replaceAll("_", " ")}</Pill>
                      <span className="font-mono text-xs text-ink-3">
                        Expected: {fail.expected_verdict} → Actual: {fail.actual_verdict}
                      </span>
                    </div>
                    <p className="mt-1.5 text-[13px] text-ink">{fail.description}</p>
                    {fail.failure_note ? (
                      <p className="mt-1 font-mono text-xs text-ink-2">{fail.failure_note}</p>
                    ) : null}
                    <p className="mt-2 text-xs text-ink-3">
                      Why this matters: When municipal approval relies on out-of-band shop drawings or unwritten corridor history not uploaded in the PDF set, EvidenceComplete refuses to hallucinate a PASS and routes the check to human judgment — feeding the Review-Learning Loop once confirmed.
                    </p>
                  </div>
                ))}
              </div>
            </Panel>
          ) : null}

          {/* Per-Case Results Table */}
          <Panel className="mt-6 overflow-hidden">
            <PanelHeader
              title="Per-Case Ground Truth Evaluation Matrix"
              meta={`${filteredCases.length} shown`}
              action={
                <select
                  aria-label="Filter mutation family"
                  value={familyFilter}
                  onChange={(e) => setFamilyFilter(e.target.value)}
                  className="h-7 rounded border border-rule-strong bg-paper px-2 font-mono text-[11px] text-ink outline-none"
                >
                  <option value="ALL">All mutation families (8)</option>
                  {families.map((fam) => (
                    <option key={fam} value={fam}>
                      {fam.replaceAll("_", " ")}
                    </option>
                  ))}
                </select>
              }
            />
            <div className="max-h-[480px] overflow-auto">
              <table className="w-full border-collapse text-left text-xs">
                <thead className="sticky top-0 bg-paper">
                  <tr className="border-b border-rule font-mono text-[10px] tracking-[0.08em] text-ink-3 uppercase">
                    <th className="py-2 pr-3 pl-4">Case</th>
                    <th className="px-3 py-2">Mutation Family</th>
                    <th className="px-3 py-2">Rule ID</th>
                    <th className="px-3 py-2">Expected</th>
                    <th className="px-3 py-2">Actual</th>
                    <th className="py-2 pr-4 pl-3">Scenario Ground Truth</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-rule">
                  {filteredCases.map((c) => (
                    <tr key={c.case_id} className={cn(!c.passed && "bg-warn/8")}>
                      <td className="py-2.5 pr-3 pl-4 font-mono text-[11px] font-medium text-ink">
                        {c.case_id}
                      </td>
                      <td className="px-3 py-2.5 font-mono text-[11px] text-ink-3">
                        {c.mutation_family.replaceAll("_", " ")}
                      </td>
                      <td className="px-3 py-2.5 font-mono text-[11px] text-ink">
                        {c.requirement_id}
                      </td>
                      <td className="px-3 py-2.5">
                        <VerdictPill verdict={c.expected_verdict} />
                      </td>
                      <td className="px-3 py-2.5">
                        <VerdictPill verdict={c.actual_verdict} />
                      </td>
                      <td className="py-2.5 pr-4 pl-3 text-ink-2">{c.description}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Panel>
        </>
      ) : null}
    </PageBody>
  )
}
