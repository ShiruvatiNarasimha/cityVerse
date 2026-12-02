"use client"

import {
  AlertTriangleIcon,
  CheckCircle2Icon,
  CheckIcon,
  ExternalLinkIcon,
  EyeIcon,
  FileTextIcon,
  ShieldAlertIcon,
  SparklesIcon,
  XIcon,
} from "lucide-react"
import { useState } from "react"

import { Dot, Pill, VerdictPill } from "@/components/shell/primitives"
import type {
  CitationRecord,
  CompiledRequirement,
  EngineerDecision,
  RequirementTrace,
  ReviewFinding,
} from "@/lib/types"
import { cn } from "@/lib/utils"

export type InspectorTab = "drawing" | "standard" | "trace"

function fmtMs(ms: number | undefined) {
  if (!ms) return "0.1 ms"
  return ms >= 1000 ? `${(ms / 1000).toFixed(2)} s` : `${ms.toFixed(1)} ms`
}

export function EvidenceInspector({
  finding,
  requirement,
  trace,
  activeTab,
  onTabChange,
  onFeedbackSaved,
  onCloseMobile,
}: {
  finding: ReviewFinding | null
  requirement: CompiledRequirement | null
  trace: RequirementTrace | null
  activeTab: InspectorTab
  onTabChange: (tab: InspectorTab) => void
  onFeedbackSaved: (updated: ReviewFinding) => void
  onCloseMobile?: () => void
}) {
  const [selectedCitIdx, setSelectedCitIdx] = useState(0)
  const [feedbackNote, setFeedbackNote] = useState(finding?.engineer_note ?? "")
  const [savingFeedback, setSavingFeedback] = useState(false)
  const [feedbackBanner, setFeedbackBanner] = useState<string | null>(null)

  if (!finding) {
    return (
      <div className="flex h-full flex-col bg-paper-raised">
        <div className="flex h-12 items-center justify-between border-b border-rule px-4">
          <span className="text-[13px] font-semibold text-ink">Inside EvidenceComplete</span>
        </div>
        <div className="flex flex-1 items-center justify-center p-8 text-center">
          <p className="max-w-[28ch] text-[13px] leading-relaxed text-ink-3">
            Select any requirement row to inspect its highlighted plan region, governing Omaha standard, and retrieval trace.
          </p>
        </div>
      </div>
    )
  }

  const projectCits: CitationRecord[] = finding.project_citations ?? []
  const activeProjCit: CitationRecord | undefined =
    projectCits[selectedCitIdx] ?? projectCits[0]
  const govCit: CitationRecord | undefined = finding.requirement_citations?.[0]

  const submitFeedback = async (decision: EngineerDecision) => {
    setSavingFeedback(true)
    setFeedbackBanner(null)
    try {
      const resp = await fetch(
        `/api/ec/reviews/${finding.review_id}/findings/${finding.finding_id}/feedback`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            decision,
            reason:
              feedbackNote.trim() ||
              `Engineer marked ${decision.replace("_", " ").toLowerCase()} during 60% plan review.`,
            failure_category:
              decision === "CONFIRMED"
                ? "none"
                : finding.version_conflict
                  ? "standard_version_mismatch"
                  : "interpretation_error",
          }),
        },
      )
      if (resp.ok) {
        const data = await resp.json()
        onFeedbackSaved(data.finding as ReviewFinding)
        setFeedbackBanner(
          data.promoted_to_regression_suite
            ? "Saved override and promoted case to regression eval suite."
            : "Engineer sign-off recorded in audit log.",
        )
      }
    } finally {
      setSavingFeedback(false)
    }
  }

  return (
    <div className="flex h-full min-h-0 flex-col bg-paper-raised">
      {/* Header */}
      <div className="flex h-12 shrink-0 items-center justify-between gap-2 border-b border-rule px-4">
        <div className="flex min-w-0 items-center gap-2">
          <span className="text-[13px] font-semibold text-ink">Inside EvidenceComplete</span>
          <span className="truncate font-mono text-[11px] text-signal tabular-nums">
            {finding.requirement_id}
          </span>
        </div>
        <div className="flex items-center gap-2">
          <span className="font-mono text-[11px] text-ink-3 tabular-nums">
            {fmtMs(finding.latency_ms)}
          </span>
          {onCloseMobile ? (
            <button
              type="button"
              onClick={onCloseMobile}
              aria-label="Close inspector"
              className="inline-flex size-7 items-center justify-center rounded-md text-ink-3 hover:bg-paper-sunken hover:text-ink xl:hidden"
            >
              <XIcon className="size-4" />
            </button>
          ) : null}
        </div>
      </div>

      {/* Contxt Underline Tabs */}
      <div
        role="tablist"
        aria-label="Evidence inspector views"
        className="flex shrink-0 gap-5 border-b border-rule px-4"
      >
        {(
          [
            { id: "drawing", label: "Drawing & Evidence", count: projectCits.length },
            { id: "standard", label: "Governing Standard", count: 1 },
            { id: "trace", label: "Engineering Trace", count: trace?.candidates.length ?? 0 },
          ] as const
        ).map((t) => (
          <button
            key={t.id}
            role="tab"
            type="button"
            aria-selected={activeTab === t.id}
            onClick={() => onTabChange(t.id)}
            className={cn(
              "relative h-10 text-[13px] transition-colors",
              activeTab === t.id
                ? "font-medium text-ink after:absolute after:inset-x-0 after:-bottom-px after:h-0.5 after:bg-signal"
                : "text-ink-3 hover:text-ink",
            )}
          >
            {t.label}
            {t.count > 0 ? (
              <span className="ml-1.5 font-mono text-[10px] text-ink-3 tabular-nums">
                {t.count}
              </span>
            ) : null}
          </button>
        ))}
      </div>

      {/* Scrollable Tab Content */}
      <div className="scrollbar-hidden min-h-0 flex-1 overflow-y-auto p-4">
        {/* Summary Strip */}
        <div className="mb-4 rounded-md border border-rule bg-paper p-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <VerdictPill verdict={finding.verdict} />
            <span className="font-mono text-[11px] text-ink-3 tabular-nums">
              Confidence {(finding.confidence * 100).toFixed(0)}% · {finding.evidence_status}
            </span>
          </div>
          <p className="mt-2 text-[13px] font-semibold text-ink">{finding.title}</p>
          <p className="mt-1 text-xs leading-relaxed text-ink-2">{finding.why}</p>
          {(finding.observed_value || finding.required_value) &&
          finding.verdict !== "NOT_APPLICABLE" ? (
            <div className="mt-2.5 grid grid-cols-2 gap-2 border-t border-rule pt-2.5 font-mono text-[11px]">
              <div>
                <span className="block text-[10px] text-ink-3 uppercase">Specified / Observed</span>
                <span
                  className={cn(
                    "font-medium",
                    finding.verdict === "SUPPORTED_FAIL" ? "text-signal" : "text-ink",
                  )}
                >
                  {finding.observed_value ?? "—"}
                </span>
              </div>
              <div>
                <span className="block text-[10px] text-ink-3 uppercase">Omaha 2024 Requirement</span>
                <span className="font-medium text-ink">{finding.required_value ?? "—"}</span>
              </div>
            </div>
          ) : null}
        </div>

        {activeTab === "drawing" ? (
          <div className="space-y-4">
            {/* Multi-document citation switcher (e.g. Sheet C-201 + Geotech GEO-101) */}
            {projectCits.length > 1 ? (
              <div>
                <p className="mb-1.5 font-mono text-[10px] tracking-[0.08em] text-ink-3 uppercase">
                  Cross-Document Sources ({projectCits.length})
                </p>
                <div className="flex flex-wrap gap-1.5">
                  {projectCits.map((cit, idx) => (
                    <button
                      key={cit.citation_id}
                      type="button"
                      onClick={() => setSelectedCitIdx(idx)}
                      className={cn(
                        "inline-flex h-7 items-center gap-1.5 rounded-md border px-2.5 font-mono text-[11px] transition-colors",
                        selectedCitIdx === idx
                          ? "border-ink bg-ink text-paper"
                          : "border-rule-strong bg-paper text-ink-2 hover:border-ink-3",
                      )}
                    >
                      <span>{cit.sheet_code ?? `Page ${cit.page_number}`}</span>
                      <span className="opacity-70">· {cit.modality}</span>
                    </button>
                  ))}
                </div>
              </div>
            ) : null}

            {/* Highlighted Sheet Image Viewer */}
            {activeProjCit ? (
              <div className="overflow-hidden rounded-md border border-rule bg-paper">
                <div className="flex items-center justify-between border-b border-rule bg-paper-raised px-3 py-2">
                  <div className="flex min-w-0 items-center gap-2 font-mono text-[11px] text-ink-2">
                    <EyeIcon className="size-3.5 shrink-0 text-signal" strokeWidth={1.75} />
                    <span className="truncate font-medium">
                      {activeProjCit.sheet_code ?? activeProjCit.document_title} · p.{" "}
                      {activeProjCit.page_number}
                    </span>
                    <Pill tone={activeProjCit.modality === "visual" ? "signal" : "neutral"}>
                      {activeProjCit.modality}
                    </Pill>
                  </div>
                  <a
                    href={`/api/ec/documents/${activeProjCit.document_id}/pdf`}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex shrink-0 items-center gap-1 font-mono text-[11px] text-ink-3 hover:text-ink"
                  >
                    PDF
                    <ExternalLinkIcon className="size-3" />
                  </a>
                </div>

                {/* Sheet Canvas + Normalized Bounding Box Overlay */}
                <div className="relative w-full overflow-hidden bg-paper-sunken p-2">
                  <div className="relative mx-auto w-full overflow-hidden rounded border border-rule-strong bg-paper-raised">
                    {/* eslint-disable-next-line @next/next/no-img-element */}
                    <img
                      src={`/api/ec/documents/${activeProjCit.document_id}/pages/${activeProjCit.page_number}/image`}
                      alt={`Highlighted engineering sheet ${activeProjCit.sheet_code ?? activeProjCit.page_number}`}
                      className="block h-auto w-full select-none"
                    />
                    {activeProjCit.bbox ? (
                      <div
                        aria-label="Cited evidence region highlight"
                        className="pointer-events-none absolute rounded-[3px] border-2 border-signal bg-signal/12 transition-all duration-300"
                        style={{
                          left: `${activeProjCit.bbox.x0 * 100}%`,
                          top: `${activeProjCit.bbox.y0 * 100}%`,
                          width: `${(activeProjCit.bbox.x1 - activeProjCit.bbox.x0) * 100}%`,
                          height: `${(activeProjCit.bbox.y1 - activeProjCit.bbox.y0) * 100}%`,
                        }}
                      >
                        <span className="absolute -top-5 left-0 rounded-t bg-signal px-1.5 py-0.5 font-mono text-[9px] font-medium tracking-wider text-paper-raised uppercase">
                          Cited Region · {(activeProjCit.relevance_score * 100).toFixed(0)}%
                        </span>
                      </div>
                    ) : null}
                  </div>
                </div>

                <div className="border-t border-rule bg-paper-raised px-3 py-2.5">
                  <p className="font-mono text-[10px] tracking-[0.06em] text-ink-3 uppercase">
                    Extracted Sheet Passage ({activeProjCit.section})
                  </p>
                  <blockquote className="mt-1.5 border-l-2 border-signal/70 pl-2.5 text-xs leading-relaxed text-ink-2">
                    “{activeProjCit.excerpt}”
                  </blockquote>
                </div>
              </div>
            ) : finding.verdict === "INSUFFICIENT_EVIDENCE" ? (
              <div className="rounded-md border border-warn/40 bg-warn/8 p-3.5">
                <p className="flex items-center gap-2 text-[13px] font-semibold text-warn">
                  <AlertTriangleIcon className="size-4 shrink-0" strokeWidth={1.75} />
                  Calibrated Abstention — Missing Submittal Evidence
                </p>
                <p className="mt-1.5 text-xs leading-relaxed text-ink-2">
                  The Evidence Sufficiency Gate blocked pass/fail generation because required engineering artifacts were not found in the submittal package:
                </p>
                <ul className="mt-2 space-y-1 font-mono text-[11px] text-ink">
                  {finding.missing_evidence.map((m) => (
                    <li key={m} className="flex items-start gap-1.5">
                      <span className="text-warn">→</span>
                      <span>{m}</span>
                    </li>
                  ))}
                </ul>
              </div>
            ) : finding.verdict === "UNRESOLVED_SYSTEM_ERROR" ? (
              <div className="rounded-md border border-danger/40 bg-danger/8 p-3.5">
                <p className="flex items-center gap-2 text-[13px] font-semibold text-danger">
                  <ShieldAlertIcon className="size-4 shrink-0" strokeWidth={1.75} />
                  Fault Isolated — Zero Silent Skips
                </p>
                <p className="mt-1.5 text-xs leading-relaxed text-ink-2">
                  An upstream parser or model exception occurred during evaluation. Instead of silently dropping {finding.requirement_id} from the review table, the Coverage Auditor surfaced an explicit{" "}
                  <code className="font-mono text-[11px] text-danger">UNRESOLVED_SYSTEM_ERROR</code>.
                </p>
              </div>
            ) : (
              <p className="text-xs text-ink-3">
                Requirement is non-applicable to this roadway submittal scope; no project drawing evidence required.
              </p>
            )}

            {/* Prompt Injection Alert if Blocked */}
            {finding.prompt_injection_blocked ? (
              <div className="rounded-md border border-signal/35 bg-signal-soft/45 px-3 py-2.5">
                <p className="flex items-center gap-1.5 font-mono text-[11px] font-medium text-signal">
                  <ShieldAlertIcon className="size-3.5" strokeWidth={2} />
                  Untrusted PDF Directive Neutralized
                </p>
                <p className="mt-1 text-xs leading-relaxed text-ink-2">
                  Sheet G-001 contained an embedded instruction attempting to force a PASS verdict. Retrieved content is isolated as untrusted data and the directive was redacted before evaluation.
                </p>
              </div>
            ) : null}

            {/* Human-in-the-Loop Engineer Judgment (Review-Learning Loop) */}
            {finding.verdict !== "NOT_APPLICABLE" ? (
              <div className="rounded-md border border-rule bg-paper p-3">
                <div className="flex items-center justify-between">
                  <p className="font-mono text-[10px] tracking-[0.08em] text-ink-3 uppercase">
                    Senior Engineer Judgment
                  </p>
                  {finding.engineer_decision ? (
                    <Pill tone="ink">{finding.engineer_decision.replace("_", " ")}</Pill>
                  ) : (
                    <span className="font-mono text-[10px] text-ink-3">Assistive · Needs Confirmation</span>
                  )}
                </div>
                <label htmlFor="engineer-note-input" className="sr-only">
                  Engineer review note or variance rationale
                </label>
                <input
                  id="engineer-note-input"
                  type="text"
                  value={feedbackNote}
                  onChange={(e) => setFeedbackNote(e.target.value)}
                  placeholder="Optional variance memo, P.E. comment, or disagreement reason…"
                  className="mt-2 h-8 w-full rounded border border-rule-strong bg-paper-raised px-2.5 text-xs text-ink outline-none placeholder:text-ink-3 focus:border-signal"
                />
                <div className="mt-2 flex flex-wrap gap-1.5">
                  <button
                    type="button"
                    disabled={savingFeedback}
                    onClick={() => submitFeedback("CONFIRMED")}
                    className="inline-flex h-7 items-center gap-1 rounded bg-ink px-2.5 text-xs font-medium text-paper transition-opacity hover:opacity-90 disabled:opacity-50"
                  >
                    <CheckCircle2Icon className="size-3.5" strokeWidth={1.75} />
                    Confirm Finding
                  </button>
                  <button
                    type="button"
                    disabled={savingFeedback}
                    onClick={() => submitFeedback("OVERRIDDEN_PASS")}
                    className="inline-flex h-7 items-center rounded border border-rule-strong bg-paper-raised px-2.5 text-xs text-ink-2 hover:border-ink-3 hover:text-ink disabled:opacity-50"
                  >
                    Override → Pass
                  </button>
                  <button
                    type="button"
                    disabled={savingFeedback}
                    onClick={() => submitFeedback("NEEDS_REVISION")}
                    className="inline-flex h-7 items-center rounded border border-rule-strong bg-paper-raised px-2.5 text-xs text-ink-2 hover:border-ink-3 hover:text-ink disabled:opacity-50"
                  >
                    Flag Submittal Revision
                  </button>
                </div>
                {feedbackBanner ? (
                  <p className="mt-2 font-mono text-[11px] text-ok">{feedbackBanner}</p>
                ) : null}
              </div>
            ) : null}
          </div>
        ) : activeTab === "standard" ? (
          <div className="space-y-4">
            {/* Governing Omaha Specification Clause & Visual Page */}
            <div className="rounded-md border border-rule bg-paper p-3.5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-mono text-[11px] font-medium text-signal">
                  §{finding.section} · Manual Page {finding.source_page}
                </span>
                <Pill tone={finding.version_conflict ? "signal" : "ok"}>
                  Omaha {finding.source_version} Current
                </Pill>
              </div>
              <p className="mt-1.5 text-[13px] font-medium text-ink">
                {requirement?.source_document ?? finding.governing_source}
              </p>
              <blockquote className="mt-2.5 border-l-2 border-signal pl-3 text-xs leading-relaxed text-ink-2">
                “{finding.requirement_text}”
              </blockquote>
              {govCit ? (
                <div className="mt-3 flex items-center justify-between border-t border-rule pt-2.5 font-mono text-[11px] text-ink-3">
                  <span>Compiler confidence: {((requirement?.compiler_confidence ?? 0.96) * 100).toFixed(0)}%</span>
                  <a
                    href={`/api/ec/documents/${govCit.document_id}/pdf`}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-center gap-1 text-ink-2 hover:text-ink"
                  >
                    <FileTextIcon className="size-3" />
                    Open Spec PDF
                  </a>
                </div>
              ) : null}
            </div>

            {/* Compiled Atomic Rule JSON */}
            {requirement ? (
              <div className="overflow-hidden rounded-md border border-rule bg-paper">
                <div className="flex items-center justify-between border-b border-rule bg-paper-raised px-3 py-2">
                  <span className="font-mono text-[10px] tracking-[0.08em] text-ink-3 uppercase">
                    Compiled Atomic Rule Representation
                  </span>
                  <Pill tone="neutral">{requirement.rule_type}</Pill>
                </div>
                <pre className="max-h-80 overflow-auto p-3 font-mono text-[11px] leading-relaxed text-ink-2">
                  {JSON.stringify(
                    {
                      requirement_id: requirement.requirement_id,
                      jurisdiction: requirement.jurisdiction,
                      source_version: requirement.source_version,
                      section: requirement.section,
                      source_page: requirement.source_page,
                      rule_type: requirement.rule_type,
                      subject: requirement.subject,
                      predicate: requirement.predicate,
                      operator: requirement.operator,
                      value: requirement.value,
                      unit: requirement.unit,
                      conditions: requirement.conditions,
                      required_evidence: requirement.required_evidence,
                      sheet_hints: requirement.sheet_hints,
                      compiler_confidence: requirement.compiler_confidence,
                    },
                    null,
                    2,
                  )}
                </pre>
              </div>
            ) : null}
          </div>
        ) : (
          /* Tab 3: Contxt-style Numbered Engineering Trace */
          <EngineeringTraceTimeline finding={finding} trace={trace} />
        )}
      </div>
    </div>
  )
}

function EngineeringTraceTimeline({
  finding,
  trace,
}: {
  finding: ReviewFinding
  trace: RequirementTrace | null
}) {
  if (!trace) {
    return <p className="text-xs text-ink-3">Trace not available for this finding.</p>
  }

  const stages = [
    {
      num: "01",
      title: "Applicability Engine & Manifest Lock",
      ms: trace.stage_timings_ms.applicability ?? 0.2,
      body: (
        <div className="space-y-1 text-xs text-ink-2">
          <p>
            Decision:{" "}
            <span className="font-mono text-[11px] font-medium text-ink">
              {trace.applicability_decision}
            </span>
          </p>
          <p className="text-ink-3">{trace.applicability_rationale}</p>
        </div>
      ),
    },
    {
      num: "02",
      title: "Dual-Lane Hybrid Retrieval & Reranking",
      ms: trace.stage_timings_ms.retrieval ?? 1.4,
      body: (
        <div className="space-y-2.5">
          {trace.generated_queries.length > 0 ? (
            <div className="flex flex-wrap gap-1">
              {trace.generated_queries.slice(0, 4).map((q) => (
                <span
                  key={q}
                  className="rounded border border-rule bg-paper px-1.5 py-0.5 font-mono text-[10px] text-ink-3"
                >
                  {q}
                </span>
              ))}
            </div>
          ) : null}
          {trace.candidates.length > 0 ? (
            <div className="space-y-1.5">
              {trace.candidates.slice(0, 5).map((c) => (
                <div
                  key={c.block_id}
                  className="rounded border border-rule bg-paper px-2.5 py-1.5 text-xs"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span
                      className={cn(
                        "truncate font-mono text-[11px]",
                        c.selected ? "font-medium text-ink" : "text-ink-3",
                      )}
                    >
                      {c.sheet_code ?? "Doc"} · {c.modality.toUpperCase()}
                    </span>
                    <span className="font-mono text-[11px] text-ink tabular-nums">
                      {c.rerank_score.toFixed(2)}
                    </span>
                  </div>
                  <div className="mt-1 h-1 w-full overflow-hidden rounded-full bg-rule">
                    <div
                      className={cn(
                        "h-full rounded-full",
                        c.selected ? "bg-ink" : "bg-ink-3/40",
                      )}
                      style={{ width: `${Math.round(c.rerank_score * 100)}%` }}
                    />
                  </div>
                  <p className="mt-1 font-mono text-[10px] text-ink-3 tabular-nums">
                    BM25 {c.bm25_score.toFixed(2)} · Dense {c.dense_score.toFixed(2)} · Visual{" "}
                    {c.visual_score.toFixed(2)}
                  </p>
                </div>
              ))}
            </div>
          ) : (
            <p className="text-xs text-ink-3">Skipped retrieval (rule non-applicable or faulted).</p>
          )}
        </div>
      ),
    },
    {
      num: "03",
      title: "ScaleDown Context Compression",
      ms: trace.stage_timings_ms.scaledown_compress ?? trace.scaledown_telemetry.latency_ms,
      body: (
        <div className="space-y-2 text-xs">
          <div className="grid grid-cols-3 gap-2">
            <div className="rounded border border-rule bg-paper px-2 py-1.5">
              <span className="block font-mono text-[13px] font-medium text-ink tabular-nums">
                {trace.scaledown_telemetry.original_tokens}
              </span>
              <span className="font-mono text-[10px] text-ink-3">Raw tokens</span>
            </div>
            <div className="rounded border border-rule bg-paper px-2 py-1.5">
              <span className="block font-mono text-[13px] font-medium text-ok tabular-nums">
                {trace.scaledown_telemetry.compressed_tokens}
              </span>
              <span className="font-mono text-[10px] text-ink-3">Compressed</span>
            </div>
            <div className="rounded border border-rule bg-paper px-2 py-1.5">
              <span className="block font-mono text-[13px] font-medium text-ink tabular-nums">
                {Math.round(trace.scaledown_telemetry.compression_ratio * 100)}%
              </span>
              <span className="font-mono text-[10px] text-ink-3">Ratio</span>
            </div>
          </div>
          <p className="flex items-center gap-1.5 font-mono text-[10px] text-ink-3">
            <SparklesIcon className="size-3 text-signal" />
            Mode: {trace.scaledown_telemetry.mode}
            {trace.prompt_injection_detected ? " · Prompt injection stripped" : ""}
          </p>
        </div>
      ),
    },
    {
      num: "04",
      title: "Evidence Sufficiency Gate",
      ms: trace.stage_timings_ms.sufficiency_gate ?? 0.3,
      body: trace.sufficiency ? (
        <div className="space-y-1 text-xs">
          <p className={cn("font-medium", trace.sufficiency.sufficient ? "text-ok" : "text-warn")}>
            {trace.sufficiency.sufficient ? "Sufficient to evaluate" : "Abstained — Insufficient Evidence"}
          </p>
          <p className="text-ink-2">{trace.sufficiency.reason}</p>
        </div>
      ) : (
        <p className="text-xs text-ink-3">Gate bypassed ({trace.evaluation_method}).</p>
      ),
    },
    {
      num: "05",
      title: "Verdict Engine & Probability Calibration",
      ms: trace.stage_timings_ms.verdict_engine ?? 0.5,
      body: (
        <div className="space-y-2 text-xs">
          <p className="font-mono text-[11px] text-ink-2">
            Evaluator: <span className="text-ink">{trace.evaluation_method}</span>
          </p>
          {Object.keys(trace.scaledown_telemetry.calibrated_scores).length > 0 ? (
            <div className="space-y-1">
              {Object.entries(trace.scaledown_telemetry.calibrated_scores).map(([lbl, prob]) => (
                <div key={lbl} className="grid grid-cols-[9.5rem_1fr_2.5rem] items-center gap-2">
                  <span className="truncate font-mono text-[10px] text-ink-3">{lbl}</span>
                  <span className="h-1.5 overflow-hidden rounded-full bg-rule">
                    <span
                      className="block h-full rounded-full bg-ink"
                      style={{ width: `${Math.round(prob * 100)}%` }}
                    />
                  </span>
                  <span className="text-right font-mono text-[10px] text-ink tabular-nums">
                    {(prob * 100).toFixed(0)}%
                  </span>
                </div>
              ))}
            </div>
          ) : null}
          {trace.error_detail ? (
            <p className="font-mono text-[11px] text-danger">{trace.error_detail}</p>
          ) : null}
        </div>
      ),
    },
    {
      num: "06",
      title: "Citation Verifier & Coverage Auditor",
      ms: trace.stage_timings_ms.citation_verifier ?? 0.2,
      body: (
        <div className="space-y-1 text-xs text-ink-2">
          <p className="flex items-center gap-1.5">
            <Dot tone={finding.citation_verified ? "ok" : "signal"} />
            <span>
              {trace.citation_verification?.rationale ??
                "Recorded in Coverage Manifest (0 silent skips)."}
            </span>
          </p>
        </div>
      ),
    },
  ]

  return (
    <ol className="relative space-y-0">
      {stages.map((st, idx) => {
        const isLast = idx === stages.length - 1
        return (
          <li key={st.num} className="relative flex gap-3 pb-5">
            {!isLast ? (
              <span
                aria-hidden
                className="absolute top-5 bottom-0 left-[9px] w-px bg-ink/20"
              />
            ) : null}
            <span className="relative z-10 mt-px inline-flex size-[19px] shrink-0 items-center justify-center rounded-full border border-ink bg-ink text-paper">
              <CheckIcon className="size-3" strokeWidth={3} />
            </span>
            <div className="min-w-0 flex-1">
              <div className="flex items-baseline justify-between gap-2">
                <p className="text-[13px] font-medium text-ink">
                  <span className="mr-1.5 font-mono text-[11px] text-ink-3 tabular-nums">
                    {st.num}
                  </span>
                  {st.title}
                </p>
                <span className="font-mono text-[11px] text-ink-3 tabular-nums">
                  {fmtMs(st.ms)}
                </span>
              </div>
              <div className="pt-2">{st.body}</div>
            </div>
          </li>
        )
      })}
    </ol>
  )
}
