"use client"

import {
  ArrowRightIcon,
  CheckCircle2Icon,
  FileUpIcon,
  GitCompareArrowsIcon,
  LayersIcon,
  PlayIcon,
  RefreshCwIcon,
  ShieldAlertIcon,
} from "lucide-react"
import Link from "next/link"
import { useEffect, useMemo, useState } from "react"

import {
  PageBody,
  PageHeader,
  Panel,
  PanelHeader,
  Pill,
  StatCell,
  type PillTone,
} from "@/components/shell/primitives"
import { cn } from "@/lib/utils"

interface SGReqNode {
  id: string
  jurisdiction: string
  authority: string
  document_family: string
  document_title: string
  document_version: string
  effective_from: string
  source_url: string
  source_sha256: string
  page: number
  bbox: { x0: number; y0: number; x1: number; y1: number }
  section_path: string
  section_id: string
  title: string
  requirement_text: string
  comparator: string | null
  expected_value: string | null
  references: string[]
}

interface SGChangeEvent {
  id: string
  run_id: string
  jurisdiction: string
  domain: string
  section_id: string
  title: string
  change_type: string
  material: boolean
  decision: string
  confidence: number
  old_requirement: SGReqNode | null
  new_requirement: SGReqNode | null
  structured_diff: {
    summary: string
    previous_dependency?: string
    current_dependency?: string
    previous_expression?: string | null
    current_expression?: string | null
    match_stage?: string
    alignment_score?: number
    deterministic_checks?: string[]
  }
  impact: {
    dependent_requirement_nodes_count: number
    dependent_requirement_ids: string[]
    automated_checks_impacted_count: number
    automated_checks: { check_id: string; title: string; sheet: string }[]
    stale_templates_count: number
    stale_templates: string[]
    governed_projects_impacted: string[]
    evidence_completeness: string
    graph_edges: { from: string; relation: string; to: string }[]
  }
  precedence_chain: { tier: number; layer: string; status: string }[]
  review_state: string
  reviewer_ruling: string | null
  reviewer_notes: string | null
}

interface SGDiffPayload {
  run_id: string
  jurisdiction: string
  from_edition: string
  to_edition: string
  from_hash: string
  to_hash: string
  summary: {
    jurisdiction_name: string
    from_edition: string
    to_edition: string
    seal_disclaimer: string
    total_pairs_analyzed: number
    material_changes: number
    new_requirements: number
    removed_requirements: number
    reference_migrations: number
    threshold_changes: number
    non_material_filtered: number
    unresolved_ambiguous: number
    project_checks_impacted: number
  }
  cost_telemetry: {
    pages_processed: number
    llm_tokens: number
    compressed_tokens: number
    vision_pages: number
    embedding_count: number
    reranking_count: number
    cost_per_changed_requirement_usd: number
    ingestion_latency_ms: number
  }
  changes: SGChangeEvent[]
}

interface RegressionPayload {
  regression_id: string
  project_id: string
  project_name: string
  from_edition: string
  to_edition: string
  total_checks_requiring_rerun: number
  sheets_affected: string[]
  impacted_checks: {
    change_type: string
    section_id: string
    rule_title: string
    transition: string
    affected_check_id: string
    affected_sheet: string
    plan_observed_value: string
    prior_verdict_status: string
    action_required: string
  }[]
}

function taxonomyTone(changeType: string): PillTone {
  if (changeType === "REFERENCE_RETARGETED" || changeType === "REFERENCE_DELETED") return "signal"
  if (changeType === "AMBIGUOUS") return "warn"
  if (changeType === "UNCHANGED" || changeType === "WORDING_ONLY") return "muted"
  if (changeType === "EXCEPTION_ADDED" || changeType === "PLATE_GEOMETRY_CHANGED") return "ink"
  return "ok"
}

export function SpecGraphView() {
  const [preset, setPreset] = useState<"omaha" | "lincoln">("omaha")
  const [diff, setDiff] = useState<SGDiffPayload | null>(null)
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [filterMode, setFilterMode] = useState<"ALL" | "MATERIAL" | "REFS" | "HARD_NEG">("ALL")
  const [loading, setLoading] = useState(true)
  const [running, setRunning] = useState(false)
  const [regression, setRegression] = useState<RegressionPayload | null>(null)
  const [runningReg, setRunningReg] = useState(false)
  const [rulingNote, setRulingNote] = useState("")
  const [uploadOpen, setUploadOpen] = useState(false)
  const [uploading, setUploading] = useState(false)

  const fetchOrRunPreset = async (target: "omaha" | "lincoln", forceRun = false) => {
    const jur = target === "omaha" ? "omaha-ne" : "lincoln-ne"
    const fromEd = "2020"
    const toEd = target === "omaha" ? "2024" : "2026"

    if (!forceRun) {
      const listRes = await fetch("/api/ec/diffs")
      if (listRes.ok) {
        const list: { run_id: string; jurisdiction: string; to_edition: string }[] =
          await listRes.json()
        const match = list.find((r) => r.jurisdiction === jur && r.to_edition === toEd)
        if (match) {
          const dRes = await fetch(`/api/ec/diffs/${match.run_id}`)
          if (dRes.ok) {
            const payload: SGDiffPayload = await dRes.json()
            setDiff(payload)
            setSelectedId(payload.changes[0]?.id ?? null)
            return
          }
        }
      }
    }

    const compRes = await fetch("/api/ec/editions/compare", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        jurisdiction: jur,
        from_edition: fromEd,
        to_edition: toEd,
        document_families: ["standard_specifications", "standard_plates", "special_provisions"],
        use_scaledown_live: true,
      }),
    })
    if (compRes.ok) {
      const payload: SGDiffPayload = await compRes.json()
      setDiff(payload)
      setSelectedId(payload.changes[0]?.id ?? null)
    }
  }

  useEffect(() => {
    let cancelled = false
    ;(async () => {
      try {
        const listRes = await fetch("/api/ec/diffs")
        if (!listRes.ok) return
        const list: { run_id: string; jurisdiction: string }[] = await listRes.json()
        const omahaRun = list.find((r) => r.jurisdiction === "omaha-ne") ?? list[0]
        if (omahaRun) {
          const dRes = await fetch(`/api/ec/diffs/${omahaRun.run_id}`)
          if (dRes.ok && !cancelled) {
            const payload: SGDiffPayload = await dRes.json()
            setDiff(payload)
            setSelectedId(payload.changes[0]?.id ?? null)
          }
        }
      } finally {
        if (!cancelled) setLoading(false)
      }
    })()
    return () => {
      cancelled = true
    }
  }, [])

  const visibleChanges = useMemo(() => {
    const list = diff?.changes ?? []
    return list.filter((c) => {
      if (filterMode === "MATERIAL") return c.material
      if (filterMode === "REFS") {
        return (
          c.change_type === "REFERENCE_RETARGETED" ||
          c.change_type === "REFERENCE_DELETED" ||
          c.change_type === "PLATE_GEOMETRY_CHANGED"
        )
      }
      if (filterMode === "HARD_NEG") return !c.material
      return true
    })
  }, [diff?.changes, filterMode])

  const selected = useMemo(
    () =>
      diff?.changes.find((c) => c.id === selectedId) ??
      visibleChanges[0] ??
      diff?.changes[0] ??
      null,
    [diff?.changes, selectedId, visibleChanges],
  )

  const submitRuling = async (
    ruling: "CONFIRMED_MIGRATION" | "MAPPED_MANUALLY" | "REJECTED_NOT_EQUIVALENT" | "NEEDS_SME",
  ) => {
    if (!selected) return
    const res = await fetch(`/api/ec/changes/${selected.id}/review`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        ruling,
        notes: rulingNote.trim() || `Reviewer recorded ${ruling.toLowerCase()} on ${selected.section_id}.`,
      }),
    })
    if (res.ok) {
      const updated: SGChangeEvent = await res.json()
      setDiff((prev) =>
        prev
          ? {
              ...prev,
              changes: prev.changes.map((c) => (c.id === updated.id ? updated : c)),
            }
          : null,
      )
      setRulingNote("")
    }
  }

  const triggerPlanRegression = async () => {
    if (!diff) return
    setRunningReg(true)
    try {
      const res = await fetch("/api/ec/projects/proj-omaha-mutated/regression", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ diff_run_id: diff.run_id }),
      })
      if (res.ok) setRegression(await res.json())
    } finally {
      setRunningReg(false)
    }
  }

  const handleUploadCorpusAddendum = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    const form = e.currentTarget
    const fileInput = form.elements.namedItem("edition_pdf") as HTMLInputElement | null
    const titleInput = form.elements.namedItem("edition_title") as HTMLInputElement | null
    const targetCorpus =
      preset === "omaha" ? "corpus-omaha-2024" : "corpus-lincoln-2026"
    const file = fileInput?.files?.[0]
    if (!file) return

    setUploading(true)
    try {
      const fd = new FormData()
      fd.append("file", file)
      fd.append("title", titleInput?.value || file.name)
      fd.append("document_family", "special_provisions")

      const upRes = await fetch(`/api/ec/corpora/${targetCorpus}/documents`, {
        method: "POST",
        body: fd,
      })
      if (upRes.ok) {
        setUploadOpen(false)
        await fetchOrRunPreset(preset, true)
      }
    } finally {
      setUploading(false)
    }
  }

  return (
    <PageBody>
      <PageHeader
        eyebrow="SpecGraph Regression Lab · Continuous Integration for Municipal Standards"
        title="Version-Aware Standards Drift & Dependency Impact"
        description="Detects materially changed requirements, broken Standard Plate cross-references (Omaha 700-23 → 700-02), and Special Provision overrides across municipal editions — and identifies which project checks require re-validation."
        actions={
          <>
            <button
              type="button"
              onClick={() => setUploadOpen(true)}
              className="inline-flex h-8 items-center gap-1.5 rounded-md border border-rule-strong bg-paper-raised px-3 text-[13px] text-ink-2 hover:border-ink-3 hover:text-ink"
            >
              <FileUpIcon className="size-3.5" strokeWidth={1.75} />
              Upload Edition / Special Provision PDF
            </button>
            <Link
              href="/specgraph/evals"
              className="inline-flex h-8 items-center gap-1.5 rounded-md border border-rule-strong bg-paper-raised px-3 text-[13px] text-ink-2 hover:border-ink-3 hover:text-ink"
            >
              80-Pair Benchmark
            </Link>
            <button
              type="button"
              disabled={running}
              onClick={async () => {
                setRunning(true)
                setRegression(null)
                try {
                  await fetchOrRunPreset(preset, true)
                } finally {
                  setRunning(false)
                }
              }}
              className="inline-flex h-8 items-center gap-1.5 rounded-md bg-ink px-3.5 text-[13px] font-medium text-paper hover:opacity-90 disabled:opacity-50"
            >
              {running ? (
                <RefreshCwIcon className="size-3.5 animate-spin" strokeWidth={1.75} />
              ) : (
                <PlayIcon className="size-3.5" strokeWidth={1.75} />
              )}
              {running ? "Running Cascade Diff…" : "Re-Run Edition Diff"}
            </button>
          </>
        }
      />

      {/* Jurisdiction Switcher Banner (Omaha 2020->2024 vs Lincoln 2020->2026 Generalization!) */}
      <div className="mt-5 flex flex-wrap items-center justify-between gap-3 rounded-lg border border-rule bg-paper-raised p-3">
        <div className="flex flex-wrap items-center gap-2">
          <span className="font-mono text-[10px] tracking-[0.08em] text-ink-3 uppercase">
            Municipality Corpus
          </span>
          <button
            type="button"
            onClick={() => {
              setPreset("omaha")
              setRegression(null)
              void fetchOrRunPreset("omaha")
            }}
            className={cn(
              "inline-flex h-8 items-center gap-2 rounded-md border px-3 text-[13px] font-medium transition-colors",
              preset === "omaha"
                ? "border-ink bg-ink text-paper"
                : "border-rule-strong bg-paper text-ink-2 hover:border-ink-3",
            )}
          >
            <span>City of Omaha Public Works</span>
            <span className="font-mono text-[11px] opacity-80">2020 → 2024</span>
          </button>

          <button
            type="button"
            onClick={() => {
              setPreset("lincoln")
              setRegression(null)
              void fetchOrRunPreset("lincoln")
            }}
            className={cn(
              "inline-flex h-8 items-center gap-2 rounded-md border px-3 text-[13px] font-medium transition-colors",
              preset === "lincoln"
                ? "border-ink bg-ink text-paper"
                : "border-rule-strong bg-paper text-ink-2 hover:border-ink-3",
            )}
          >
            <span>City of Lincoln LTU (Zero-Schema Transfer)</span>
            <span className="font-mono text-[11px] opacity-80">2020 → 2026 + SP-14</span>
          </button>
        </div>

        {diff ? (
          <div className="flex items-center gap-2 font-mono text-[11px] text-ink-3">
            <span>SHA-256 {diff.from_hash.slice(0, 8)}… → {diff.to_hash.slice(0, 8)}…</span>
            {preset === "omaha" ? (
              <button
                type="button"
                disabled={runningReg}
                onClick={triggerPlanRegression}
                className="inline-flex h-7 items-center gap-1.5 rounded bg-signal px-2.5 font-sans text-xs font-medium text-paper-raised hover:opacity-90"
              >
                <GitCompareArrowsIcon className="size-3.5" />
                {runningReg ? "Scanning Plans…" : "Run Plan-Set Impact"}
              </button>
            ) : null}
          </div>
        ) : null}
      </div>

      {loading && !diff ? (
        <div className="mt-8 p-8 text-center font-mono text-xs text-ink-3">
          <span className="shimmer-text">Building typed requirement graph across editions…</span>
        </div>
      ) : diff ? (
        <>
          {/* Standards-Change Summary Strip (Exact Page 13 Wireframe) */}
          <div className="mt-4 grid grid-cols-2 gap-px overflow-hidden rounded-lg border border-rule bg-rule sm:grid-cols-3 lg:grid-cols-6">
            <StatCell
              label="Material Changes"
              value={diff.summary.material_changes}
              note={`${diff.summary.non_material_filtered} hard-negatives suppressed`}
              tone="signal"
            />
            <StatCell
              label="Reference Migrations"
              value={diff.summary.reference_migrations}
              note={preset === "omaha" ? "Incl. Plate 700-23 → 700-02" : "Incl. LSP-312 → LSP-315"}
              tone="signal"
            />
            <StatCell
              label="New / Removed"
              value={`+${diff.summary.new_requirements} / -${diff.summary.removed_requirements}`}
              note="Lifecycle requirement delta"
            />
            <StatCell
              label="Needs SME Review"
              value={diff.summary.unresolved_ambiguous}
              note="Explicit abstention policy"
              tone={diff.summary.unresolved_ambiguous > 0 ? "warn" : "default"}
            />
            <StatCell
              label="Checks Impacted"
              value={diff.summary.project_checks_impacted}
              note="Require regression re-run"
              tone="ok"
            />
            <StatCell
              label="CI Cost Telemetry"
              value={`${diff.cost_telemetry.pages_processed} pp`}
              note={`${diff.cost_telemetry.compressed_tokens} tok · ${diff.cost_telemetry.ingestion_latency_ms.toFixed(0)} ms`}
            />
          </div>

          {/* Authority & Licensing Provenance Note */}
          <p className="mt-2.5 font-mono text-[10px] text-ink-3">
            {diff.summary.seal_disclaimer}
          </p>

          {/* Optional Phase D Multimodal Plan-Set Regression Impact Drawer */}
          {regression ? (
            <Panel className="mt-5 border-signal/40">
              <PanelHeader
                title={`Multimodal Plan-Set Impact — ${regression.project_name}`}
                meta={`${regression.total_checks_requiring_rerun} checks invalidated across Sheets ${regression.sheets_affected.join(", ")}`}
              />
              <div className="overflow-x-auto">
                <table className="w-full border-collapse text-left text-xs">
                  <thead>
                    <tr className="border-b border-rule bg-paper font-mono text-[10px] text-ink-3 uppercase">
                      <th className="py-2 pr-3 pl-4">Changed Section</th>
                      <th className="px-3 py-2">Standards Drift</th>
                      <th className="px-3 py-2">Affected Check</th>
                      <th className="px-3 py-2">Plan Sheet & Evidence</th>
                      <th className="py-2 pr-4 pl-3">Required Action</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-rule">
                    {regression.impacted_checks.map((ic) => (
                      <tr key={`${ic.affected_check_id}-${ic.section_id}`}>
                        <td className="py-2.5 pr-3 pl-4 font-mono font-medium text-ink">
                          §{ic.section_id}
                        </td>
                        <td className="px-3 py-2.5 text-ink-2">{ic.transition}</td>
                        <td className="px-3 py-2.5 font-mono text-signal">
                          {ic.affected_check_id}
                        </td>
                        <td className="px-3 py-2.5 font-mono text-ink">
                          {ic.affected_sheet} · {ic.plan_observed_value}
                        </td>
                        <td className="py-2.5 pr-4 pl-3">
                          <Pill tone="signal">{ic.action_required.replaceAll("_", " ")}</Pill>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Panel>
          ) : null}

          {/* Change Event Selector Strip */}
          <Panel className="mt-6 overflow-hidden">
            <PanelHeader
              title={`${diff.summary.jurisdiction_name} (${diff.from_edition} → ${diff.to_edition}) — Detected Change Events`}
              meta={`${visibleChanges.length} shown`}
              action={
                <div className="flex gap-1">
                  {(
                    [
                      { id: "ALL", label: "All" },
                      { id: "MATERIAL", label: "Material Only" },
                      { id: "REFS", label: "Stale Plates / Refs" },
                      { id: "HARD_NEG", label: "Hard Negatives" },
                    ] as const
                  ).map((f) => (
                    <button
                      key={f.id}
                      type="button"
                      onClick={() => setFilterMode(f.id)}
                      className={cn(
                        "h-7 rounded px-2.5 text-xs transition-colors",
                        filterMode === f.id
                          ? "bg-ink font-medium text-paper"
                          : "text-ink-3 hover:bg-paper-sunken hover:text-ink",
                      )}
                    >
                      {f.label}
                    </button>
                  ))}
                </div>
              }
            />
            <div className="grid max-h-60 grid-cols-1 divide-y divide-rule overflow-y-auto md:grid-cols-2 md:divide-x">
              {visibleChanges.map((chg) => {
                const active = selected?.id === chg.id
                return (
                  <button
                    key={chg.id}
                    type="button"
                    onClick={() => setSelectedId(chg.id)}
                    className={cn(
                      "flex items-start justify-between gap-3 px-4 py-2.5 text-left transition-colors",
                      active ? "bg-paper-sunken" : "hover:bg-paper",
                    )}
                  >
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="font-mono text-xs font-semibold text-ink">
                          §{chg.section_id}
                        </span>
                        <Pill tone={taxonomyTone(chg.change_type)}>
                          {chg.change_type.replaceAll("_", " ")}
                        </Pill>
                        {chg.review_state !== "unreviewed" ? (
                          <Pill tone="ink">{chg.review_state}</Pill>
                        ) : null}
                      </div>
                      <p className="mt-1 truncate text-[13px] font-medium text-ink">
                        {chg.title}
                      </p>
                      <p className="mt-0.5 truncate text-xs text-ink-3">
                        {chg.structured_diff.summary}
                      </p>
                    </div>
                    <span className="shrink-0 font-mono text-[11px] text-ink-3 tabular-nums">
                      {(chg.confidence * 100).toFixed(0)}%
                    </span>
                  </button>
                )
              })}
            </div>
          </Panel>

          {/* THREE-PANE COMPARISON: OLD SOURCE | STRUCTURED CHANGE & GRAPH | NEW SOURCE (Exact Page 13!) */}
          {selected ? (
            <>
              <div className="mt-6 grid grid-cols-1 gap-4 lg:grid-cols-3">
                {/* PANE 1: OLD SOURCE */}
                <Panel className="flex flex-col overflow-hidden">
                  <PanelHeader
                    title={`Old Source (${diff.from_edition} Edition)`}
                    meta={
                      selected.old_requirement
                        ? `§${selected.old_requirement.section_id} · p. ${selected.old_requirement.page}`
                        : "Not in prior edition"
                    }
                  />
                  <div className="flex-1 p-3.5">
                    {selected.old_requirement ? (
                      <div className="space-y-3">
                        <div className="relative overflow-hidden rounded border border-rule-strong bg-paper">
                          {/* eslint-disable-next-line @next/next/no-img-element */}
                          <img
                            src={`/api/ec/specgraph/requirements/${encodeURIComponent(selected.old_requirement.id)}/image`}
                            alt={`Historical ${diff.from_edition} page ${selected.old_requirement.page}`}
                            className="block h-auto w-full"
                          />
                          <div
                            className="pointer-events-none absolute border-2 border-signal bg-signal/10"
                            style={{
                              left: `${selected.old_requirement.bbox.x0 * 100}%`,
                              top: `${selected.old_requirement.bbox.y0 * 100}%`,
                              width: `${(selected.old_requirement.bbox.x1 - selected.old_requirement.bbox.x0) * 100}%`,
                              height: `${(selected.old_requirement.bbox.y1 - selected.old_requirement.bbox.y0) * 100}%`,
                            }}
                          />
                        </div>
                        <blockquote className="border-l-2 border-rule-strong pl-2.5 text-xs leading-relaxed text-ink-2">
                          “{selected.old_requirement.requirement_text}”
                        </blockquote>
                        <p className="font-mono text-[10px] text-ink-3">
                          SHA-256: {selected.old_requirement.source_sha256.slice(0, 16)}… · Eff.{" "}
                          {selected.old_requirement.effective_from}
                        </p>
                      </div>
                    ) : (
                      <div className="flex h-48 items-center justify-center rounded border border-dashed border-rule text-xs text-ink-3">
                        No historical counterpart — added in {diff.to_edition} edition.
                      </div>
                    )}
                  </div>
                </Panel>

                {/* PANE 2: STRUCTURED CHANGE, TYPED DIFF & GRAPH */}
                <Panel className="flex flex-col overflow-hidden">
                  <PanelHeader
                    title="Structured Change & Dependency Graph"
                    meta={`Conf ${(selected.confidence * 100).toFixed(0)}%`}
                  />
                  <div className="flex-1 space-y-4 p-4">
                    <div className="rounded-md border border-rule bg-paper p-3">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <Pill tone={taxonomyTone(selected.change_type)}>
                          {selected.change_type.replaceAll("_", " ")}
                        </Pill>
                        <span className="font-mono text-[10px] text-ink-3 uppercase">
                          {selected.decision === "NEEDS_ENGINEER_REVIEW"
                            ? "NEEDS ENGINEER REVIEW"
                            : selected.material
                              ? "MATERIAL DRIFT"
                              : "NON-MATERIAL"}
                        </span>
                      </div>
                      <p className="mt-2 text-[13px] font-semibold text-ink">
                        {selected.structured_diff.summary}
                      </p>

                      {(selected.structured_diff.previous_dependency ||
                        selected.structured_diff.previous_expression) ? (
                        <div className="mt-3 flex items-center gap-2 rounded border border-rule bg-paper-raised px-3 py-2 font-mono text-xs">
                          <span className="text-ink-3 line-through decoration-signal">
                            {selected.structured_diff.previous_dependency ??
                              selected.structured_diff.previous_expression ??
                              "—"}
                          </span>
                          <ArrowRightIcon className="size-3.5 shrink-0 text-signal" />
                          <span className="font-semibold text-ink">
                            {selected.structured_diff.current_dependency ??
                              selected.structured_diff.current_expression ??
                              "WITHDRAWN"}
                          </span>
                        </div>
                      ) : null}

                      <p className="mt-2 font-mono text-[10px] text-ink-3">
                        Cascade stage: {selected.structured_diff.match_stage} · Evidence{" "}
                        {selected.impact.evidence_completeness}
                      </p>
                    </div>

                    {/* Typed Graph Relationships */}
                    <div>
                      <p className="mb-1.5 font-mono text-[10px] tracking-[0.08em] text-ink-3 uppercase">
                        Typed Knowledge Graph Edges
                      </p>
                      <ul className="space-y-1 font-mono text-[10px]">
                        {selected.impact.graph_edges.length > 0 ? (
                          selected.impact.graph_edges.slice(0, 6).map((edge, i) => (
                            <li
                              key={`${edge.from}-${edge.to}-${i}`}
                              className="truncate rounded border border-rule bg-paper px-2 py-1 text-ink-2"
                            >
                              {edge.from.split(":").slice(-1)[0]}{" "}
                              <span className="text-signal">→ {edge.relation} →</span>{" "}
                              {edge.to.split(":").slice(-1)[0]}
                            </li>
                          ))
                        ) : (
                          <li className="text-ink-3">Standalone normative requirement node</li>
                        )}
                      </ul>
                    </div>

                    {/* Contract Authority Precedence Stack */}
                    <div>
                      <p className="mb-1.5 font-mono text-[10px] tracking-[0.08em] text-ink-3 uppercase">
                        Derived Contract Authority Precedence
                      </p>
                      <ol className="space-y-1 text-xs">
                        {selected.precedence_chain.map((p) => (
                          <li
                            key={p.tier}
                            className="flex items-center justify-between gap-2 rounded border border-rule bg-paper px-2.5 py-1.5"
                          >
                            <span className="flex items-center gap-1.5 font-medium text-ink">
                              <LayersIcon className="size-3 text-ink-3" />
                              {p.layer}
                            </span>
                            <span className="truncate font-mono text-[10px] text-ink-3">
                              {p.status}
                            </span>
                          </li>
                        ))}
                      </ol>
                    </div>
                  </div>
                </Panel>

                {/* PANE 3: NEW SOURCE */}
                <Panel className="flex flex-col overflow-hidden">
                  <PanelHeader
                    title={`New Source (${diff.to_edition} Edition)`}
                    meta={
                      selected.new_requirement
                        ? `§${selected.new_requirement.section_id} · p. ${selected.new_requirement.page}`
                        : "Withdrawn in target edition"
                    }
                  />
                  <div className="flex-1 p-3.5">
                    {selected.new_requirement ? (
                      <div className="space-y-3">
                        <div className="relative overflow-hidden rounded border border-rule-strong bg-paper">
                          {/* eslint-disable-next-line @next/next/no-img-element */}
                          <img
                            src={`/api/ec/specgraph/requirements/${encodeURIComponent(selected.new_requirement.id)}/image`}
                            alt={`Current ${diff.to_edition} page ${selected.new_requirement.page}`}
                            className="block h-auto w-full"
                          />
                          <div
                            className="pointer-events-none absolute border-2 border-ok bg-ok/10"
                            style={{
                              left: `${selected.new_requirement.bbox.x0 * 100}%`,
                              top: `${selected.new_requirement.bbox.y0 * 100}%`,
                              width: `${(selected.new_requirement.bbox.x1 - selected.new_requirement.bbox.x0) * 100}%`,
                              height: `${(selected.new_requirement.bbox.y1 - selected.new_requirement.bbox.y0) * 100}%`,
                            }}
                          />
                        </div>
                        <blockquote className="border-l-2 border-ok pl-2.5 text-xs leading-relaxed text-ink-2">
                          “{selected.new_requirement.requirement_text}”
                        </blockquote>
                        <p className="font-mono text-[10px] text-ink-3">
                          SHA-256: {selected.new_requirement.source_sha256.slice(0, 16)}… · Eff.{" "}
                          {selected.new_requirement.effective_from}
                        </p>
                      </div>
                    ) : (
                      <div className="flex h-48 items-center justify-center rounded border border-dashed border-rule text-xs text-ink-3">
                        Clause withdrawn in {diff.to_edition} edition without direct replacement.
                      </div>
                    )}
                  </div>
                </Panel>
              </div>

              {/* Bottom Blast-Radius & Human-in-the-Loop Migration Ruling Bar (Exact Page 7 & 13!) */}
              <Panel className="mt-4 p-4">
                <div className="grid grid-cols-1 gap-4 lg:grid-cols-[1fr_auto]">
                  <div className="space-y-2">
                    <p className="font-mono text-[10px] tracking-[0.08em] text-ink-3 uppercase">
                      Discovered Graph Blast Radius (Computed from Relational Dependencies)
                    </p>
                    <div className="flex flex-wrap gap-3 text-[13px] text-ink">
                      <span>
                        <strong className="font-mono text-signal">
                          {selected.impact.dependent_requirement_nodes_count}
                        </strong>{" "}
                        requirement node(s) affected
                      </span>
                      <span>·</span>
                      <span>
                        <strong className="font-mono text-signal">
                          {selected.impact.automated_checks_impacted_count}
                        </strong>{" "}
                        automated check(s) require re-validation
                      </span>
                      <span>·</span>
                      <span>
                        <strong className="font-mono text-ink">
                          {selected.impact.stale_templates_count}
                        </strong>{" "}
                        specification template(s) with stale reference
                      </span>
                    </div>
                    {selected.impact.automated_checks.length > 0 ? (
                      <div className="flex flex-wrap gap-1.5 pt-1">
                        {selected.impact.automated_checks.map((chk) => (
                          <span
                            key={chk.check_id}
                            className="rounded border border-rule bg-paper px-2 py-0.5 font-mono text-[11px] text-ink-2"
                          >
                            {chk.check_id} ({chk.sheet}) — {chk.title}
                          </span>
                        ))}
                      </div>
                    ) : null}
                  </div>

                  <div className="flex flex-col justify-end gap-2">
                    <input
                      type="text"
                      value={rulingNote}
                      onChange={(e) => setRulingNote(e.target.value)}
                      placeholder="Optional engineer migration ruling note…"
                      aria-label="Reviewer migration note"
                      className="h-8 rounded border border-rule-strong bg-paper px-2.5 text-xs text-ink outline-none focus:border-signal"
                    />
                    <div className="flex flex-wrap gap-1.5">
                      <button
                        type="button"
                        onClick={() => void submitRuling("CONFIRMED_MIGRATION")}
                        className="inline-flex h-8 items-center gap-1.5 rounded-md bg-ink px-3 text-xs font-medium text-paper hover:opacity-90"
                      >
                        <CheckCircle2Icon className="size-3.5" />
                        Confirm Migration
                      </button>
                      <button
                        type="button"
                        onClick={() => void submitRuling("MAPPED_MANUALLY")}
                        className="inline-flex h-8 items-center rounded-md border border-rule-strong bg-paper px-3 text-xs text-ink-2 hover:border-ink-3 hover:text-ink"
                      >
                        Map Manually
                      </button>
                      <button
                        type="button"
                        onClick={() => void submitRuling("NEEDS_SME")}
                        className="inline-flex h-8 items-center gap-1 rounded-md border border-warn/40 bg-warn/10 px-3 text-xs font-medium text-warn hover:opacity-90"
                      >
                        <ShieldAlertIcon className="size-3.5" />
                        Needs SME
                      </button>
                    </div>
                  </div>
                </div>
              </Panel>
            </>
          ) : null}
        </>
      ) : null}

      {/* Upload Edition / Special Provision PDF Modal */}
      {uploadOpen ? (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Upload edition PDF"
          className="fixed inset-0 z-50 flex items-center justify-center bg-ink/40 p-4"
          onClick={() => setUploadOpen(false)}
        >
          <Panel
            className="w-full max-w-md p-5"
            onClick={(e) => e.stopPropagation()}
          >
            <h2 className="font-serif text-xl text-ink">
              Upload Edition or Approved Special Provision PDF
            </h2>
            <p className="mt-1 text-xs leading-relaxed text-ink-2">
              Computes SHA-256 provenance, renders 126-DPI reference pages, extracts normative requirements, and re-runs the 7-stage edition diff.
            </p>
            <form onSubmit={handleUploadCorpusAddendum} className="mt-4 space-y-3">
              <div>
                <label htmlFor="ed-title" className="block font-mono text-[10px] text-ink-3 uppercase">
                  Document Title
                </label>
                <input
                  id="ed-title"
                  name="edition_title"
                  type="text"
                  required
                  placeholder="e.g. Approved Special Provision SP-2026-19"
                  className="mt-1 h-8 w-full rounded border border-rule-strong bg-paper px-2.5 text-xs text-ink outline-none focus:border-signal"
                />
              </div>
              <div>
                <label htmlFor="ed-pdf" className="block font-mono text-[10px] text-ink-3 uppercase">
                  PDF File
                </label>
                <input
                  id="ed-pdf"
                  name="edition_pdf"
                  type="file"
                  accept="application/pdf"
                  required
                  className="mt-1 block w-full text-xs text-ink-2 file:mr-3 file:rounded file:border-0 file:bg-ink file:px-2.5 file:py-1.5 file:text-xs file:font-medium file:text-paper"
                />
              </div>
              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setUploadOpen(false)}
                  className="h-8 rounded-md px-3 text-xs text-ink-3 hover:bg-paper-sunken hover:text-ink"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={uploading}
                  className="h-8 rounded-md bg-ink px-3.5 text-xs font-medium text-paper hover:opacity-90 disabled:opacity-50"
                >
                  {uploading ? "Hashing & Diffing…" : "Ingest & Re-Run Diff"}
                </button>
              </div>
            </form>
          </Panel>
        </div>
      ) : null}
    </PageBody>
  )
}
