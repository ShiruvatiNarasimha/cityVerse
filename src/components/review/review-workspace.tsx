"use client"

import {
  BugPlayIcon,
  EyeIcon,
  FileUpIcon,
  PlayIcon,
  RefreshCwIcon,
  SearchIcon,
  ShieldAlertIcon,
  SplitIcon,
} from "lucide-react"
import { useCallback, useEffect, useMemo, useState } from "react"

import {
  EvidenceInspector,
  type InspectorTab,
} from "@/components/review/evidence-inspector"
import {
  PageHeader,
  Panel,
  Pill,
  StatCell,
  VerdictPill,
} from "@/components/shell/primitives"
import type {
  CompiledRequirement,
  PipelineMode,
  ProjectRecord,
  RequirementTrace,
  ReviewFinding,
  ReviewManifest,
  VerdictState,
} from "@/lib/types"
import { cn } from "@/lib/utils"

type FilterLens =
  | "ALL"
  | VerdictState
  | "CROSS_DOC"
  | "VISUAL"
  | "VERSION"

export function ReviewWorkspace() {
  const [projects, setProjects] = useState<ProjectRecord[]>([])
  const [selectedProjectId, setSelectedProjectId] = useState<string>("proj-omaha-mutated")
  const [pipelineMode, setPipelineMode] = useState<PipelineMode>("evidence_complete")
  const [manifest, setManifest] = useState<ReviewManifest | null>(null)
  const [findings, setFindings] = useState<ReviewFinding[]>([])
  const [requirements, setRequirements] = useState<Record<string, CompiledRequirement>>({})
  const [traces, setTraces] = useState<Record<string, RequirementTrace>>({})

  const [selectedReqId, setSelectedReqId] = useState<string | null>(null)
  const [inspectorTab, setInspectorTab] = useState<InspectorTab>("drawing")
  const [mobileInspectorOpen, setMobileInspectorOpen] = useState(false)

  const [lens, setLens] = useState<FilterLens>("ALL")
  const [search, setSearch] = useState("")
  const [loading, setLoading] = useState(true)
  const [runningReview, setRunningReview] = useState(false)
  const [faultInjected, setFaultInjected] = useState(false)
  const [uploadOpen, setUploadOpen] = useState(false)
  const [uploadMode, setUploadMode] = useState<"new_project" | "attach_existing">("new_project")
  const [newProjectName, setNewProjectName] = useState("")
  const [newRoadClass, setNewRoadClass] = useState<"arterial" | "local_residential">("arterial")
  const [newStage, setNewStage] = useState<"30-percent" | "60-percent" | "90-percent" | "final">("60-percent")
  const [queuedFiles, setQueuedFiles] = useState<{ file: File; category: string }[]>([])
  const [uploading, setUploading] = useState(false)
  const [errorMsg, setErrorMsg] = useState<string | null>(null)

  const loadReviewBundle = useCallback(async (reviewId: string) => {
    const [revRes, reqRes, trRes] = await Promise.all([
      fetch(`/api/ec/reviews/${reviewId}`),
      fetch(`/api/ec/reviews/${reviewId}/requirements`),
      fetch(`/api/ec/reviews/${reviewId}/trace`),
    ])
    if (!revRes.ok) throw new Error("Failed to load review details.")
    const revData = await revRes.json()
    const reqList: CompiledRequirement[] = reqRes.ok ? await reqRes.json() : []
    const trMap: Record<string, RequirementTrace> = trRes.ok ? await trRes.json() : {}

    const reqDict: Record<string, CompiledRequirement> = {}
    for (const r of reqList) reqDict[r.requirement_id] = r

    const loadedFindings: ReviewFinding[] = revData.findings ?? []
    setManifest(revData.manifest)
    setFindings(loadedFindings)
    setRequirements(reqDict)
    setTraces(trMap)
    if (loadedFindings.length > 0) {
      setSelectedReqId((prev) =>
        prev && loadedFindings.some((f) => f.requirement_id === prev)
          ? prev
          : loadedFindings[0].requirement_id,
      )
    }
  }, [])

  useEffect(() => {
    let cancelled = false
    ;(async () => {
      try {
        const pRes = await fetch("/api/ec/projects")
        if (!pRes.ok) {
          const body = await pRes.json().catch(() => ({}))
          throw new Error(body.detail ?? "Backend unavailable.")
        }
        const projList: ProjectRecord[] = await pRes.json()
        if (cancelled) return
        setProjects(projList)

        const targetProj =
          projList.find((p) => p.id === "proj-omaha-mutated") ?? projList[0]
        if (targetProj) {
          setSelectedProjectId(targetProj.id)
          if (targetProj.latest_review?.review_id) {
            await loadReviewBundle(targetProj.latest_review.review_id)
          } else {
            const runRes = await fetch(`/api/ec/projects/${targetProj.id}/review`, {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ pipeline_mode: "evidence_complete" }),
            })
            const runJson = await runRes.json()
            await loadReviewBundle(runJson.review_id)
          }
        }
      } catch (err) {
        if (!cancelled) {
          setErrorMsg(err instanceof Error ? err.message : String(err))
        }
      } finally {
        if (!cancelled) setLoading(false)
      }
    })()
    return () => {
      cancelled = true
    }
  }, [loadReviewBundle])

  const executeReview = async (opts?: {
    projectId?: string
    mode?: PipelineMode
    simulateFault?: boolean
  }) => {
    const pid = opts?.projectId ?? selectedProjectId
    const mode = opts?.mode ?? pipelineMode
    const simFault = opts?.simulateFault ?? faultInjected

    setRunningReview(true)
    setErrorMsg(null)
    try {
      const res = await fetch(`/api/ec/projects/${pid}/review`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          jurisdiction_version: "2024",
          review_stage: "60-percent",
          discipline: "roadway",
          pipeline_mode: mode,
          simulate_fault_on_requirement_id: simFault ? "OMAHA-GN-002" : null,
          use_scaledown_live: true,
        }),
      })
      if (!res.ok) throw new Error("Review execution failed.")
      const data = await res.json()
      await loadReviewBundle(data.review_id)
      if (simFault) {
        setSelectedReqId("OMAHA-GN-002")
        setInspectorTab("drawing")
      }
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : String(err))
    } finally {
      setRunningReview(false)
    }
  }

  const inferCategory = (filename: string): string => {
    const lower = filename.toLowerCase()
    if (lower.includes("geo") || lower.includes("soil") || lower.includes("boring")) {
      return "geotech_report"
    }
    if (lower.includes("hyd") || lower.includes("drain") || lower.includes("storm") || lower.includes("hgl")) {
      return "drainage_report"
    }
    if (lower.includes("spec") || lower.includes("prov")) {
      return "special_provisions"
    }
    return "plan_set"
  }

  const handleUploadPdf = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    if (queuedFiles.length === 0) return

    setUploading(true)
    setErrorMsg(null)
    try {
      let targetProjectId = selectedProjectId

      if (uploadMode === "new_project") {
        const createRes = await fetch("/api/ec/projects", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            name: newProjectName.trim() || `Uploaded Submittal — ${queuedFiles[0].file.name.replace(/\.pdf$/i, "")}`,
            description: `User-uploaded ${newStage} ${newRoadClass.replace("_", " ")} submittal (${queuedFiles.length} PDF file${queuedFiles.length > 1 ? "s" : ""}).`,
            jurisdiction_id: "omaha-ne",
            target_spec_version: "2024",
            review_stage: newStage,
            discipline: "roadway",
            road_class: newRoadClass,
            design_speed_mph: newRoadClass === "arterial" ? 40 : 25,
            has_ada_ramps: true,
            has_storm_drainage: true,
          }),
        })
        if (!createRes.ok) throw new Error("Failed to create new submittal project.")
        const createdProj: ProjectRecord = await createRes.json()
        targetProjectId = createdProj.id
      }

      for (const item of queuedFiles) {
        const fd = new FormData()
        fd.append("file", item.file)
        fd.append("title", item.file.name.replace(/\.pdf$/i, ""))
        fd.append("doc_category", item.category)

        const upRes = await fetch(`/api/ec/projects/${targetProjectId}/documents`, {
          method: "POST",
          body: fd,
        })
        if (!upRes.ok) throw new Error(`Failed to ingest ${item.file.name}.`)
      }

      setUploadOpen(false)
      setQueuedFiles([])
      setNewProjectName("")
      setSelectedProjectId(targetProjectId)

      await executeReview({ projectId: targetProjectId, simulateFault: false })
      const pRes = await fetch("/api/ec/projects")
      if (pRes.ok) setProjects(await pRes.json())
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : String(err))
    } finally {
      setUploading(false)
    }
  }

  const currentProject = useMemo(
    () => projects.find((p) => p.id === selectedProjectId) ?? null,
    [projects, selectedProjectId],
  )

  const filteredFindings = useMemo(() => {
    const q = search.trim().toLowerCase()
    return findings.filter((f) => {
      if (lens === "CROSS_DOC" && !f.cross_document) return false
      if (lens === "VISUAL" && !f.visual_evidence_used) return false
      if (lens === "VERSION" && !f.version_conflict) return false
      if (
        lens !== "ALL" &&
        lens !== "CROSS_DOC" &&
        lens !== "VISUAL" &&
        lens !== "VERSION" &&
        f.verdict !== lens
      ) {
        return false
      }
      if (!q) return true
      return (
        f.requirement_id.toLowerCase().includes(q) ||
        f.title.toLowerCase().includes(q) ||
        f.section.toLowerCase().includes(q) ||
        f.why.toLowerCase().includes(q)
      )
    })
  }, [findings, lens, search])

  const selectedFinding = useMemo(
    () => findings.find((f) => f.requirement_id === selectedReqId) ?? findings[0] ?? null,
    [findings, selectedReqId],
  )

  const openRow = (reqId: string, tab: InspectorTab) => {
    setSelectedReqId(reqId)
    setInspectorTab(tab)
    setMobileInspectorOpen(true)
  }

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      {/* Top Editorial Header & Submittal Controls */}
      <div className="border-b border-rule bg-paper px-4 py-5 sm:px-6 lg:px-8">
        <PageHeader
          eyebrow="City of Omaha Public Works · 2024 Governing Corpus"
          title="Auditable Municipal Plan Review Matrix"
          description="Compiles governing specifications into atomic rules, locks an applicability manifest before reading plans, retrieves multimodal drawing and report evidence, and proves zero silent skips."
          actions={
            <>
              <button
                type="button"
                onClick={() => {
                  setUploadMode("new_project")
                  setUploadOpen(true)
                }}
                className="inline-flex h-8 items-center gap-1.5 rounded-md bg-signal px-3.5 text-[13px] font-medium text-paper-raised transition-opacity hover:opacity-90"
              >
                <FileUpIcon className="size-3.5" strokeWidth={1.75} />
                New Submittal (Upload PDFs)
              </button>

              <button
                type="button"
                onClick={() => {
                  setUploadMode("attach_existing")
                  setUploadOpen(true)
                }}
                className="inline-flex h-8 items-center gap-1.5 rounded-md border border-rule-strong bg-paper-raised px-3 text-[13px] text-ink-2 transition-colors hover:border-ink-3 hover:text-ink"
              >
                <FileUpIcon className="size-3.5" strokeWidth={1.75} />
                Attach Addendum PDF
              </button>

              <button
                type="button"
                disabled={runningReview}
                onClick={() => {
                  const nextFault = !faultInjected
                  setFaultInjected(nextFault)
                  void executeReview({ simulateFault: nextFault })
                }}
                className={cn(
                  "inline-flex h-8 items-center gap-1.5 rounded-md border px-3 text-[13px] transition-colors",
                  faultInjected
                    ? "border-danger bg-danger/10 font-medium text-danger"
                    : "border-rule-strong bg-paper-raised text-ink-2 hover:border-ink-3 hover:text-ink",
                )}
              >
                <BugPlayIcon className="size-3.5" strokeWidth={1.75} />
                {faultInjected ? "Clear Simulated Fault" : "Simulate Parser Fault"}
              </button>

              <button
                type="button"
                disabled={runningReview}
                onClick={() => void executeReview()}
                className="inline-flex h-8 items-center gap-1.5 rounded-md bg-ink px-3.5 text-[13px] font-medium text-paper transition-opacity hover:opacity-90 disabled:opacity-50"
              >
                {runningReview ? (
                  <RefreshCwIcon className="size-3.5 animate-spin" strokeWidth={1.75} />
                ) : (
                  <PlayIcon className="size-3.5" strokeWidth={1.75} />
                )}
                {runningReview ? "Evaluating 36 Rules…" : "Run Review"}
              </button>
            </>
          }
        />

        {/* Submittal Package & Pipeline Selector Row */}
        <div className="mt-5 flex flex-col gap-3 rounded-lg border border-rule bg-paper-raised p-3 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex flex-1 flex-col gap-2 sm:flex-row sm:items-center">
            <label
              htmlFor="submittal-package-select"
              className="shrink-0 font-mono text-[10px] tracking-[0.08em] text-ink-3 uppercase"
            >
              Submittal Package
            </label>
            <select
              id="submittal-package-select"
              value={selectedProjectId}
              onChange={(e) => {
                const nextId = e.target.value
                setSelectedProjectId(nextId)
                setFaultInjected(false)
                const proj = projects.find((p) => p.id === nextId)
                if (proj?.latest_review?.review_id && pipelineMode === "evidence_complete") {
                  void loadReviewBundle(proj.latest_review.review_id)
                } else {
                  void executeReview({ projectId: nextId, simulateFault: false })
                }
              }}
              className="h-8 max-w-xl flex-1 rounded-md border border-rule-strong bg-paper px-2.5 text-[13px] font-medium text-ink outline-none focus:border-signal"
            >
              {projects.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>

            {currentProject ? (
              <div className="flex flex-wrap items-center gap-1.5">
                <Pill tone={currentProject.variant_label === "custom" ? "ok" : "muted"}>
                  {currentProject.variant_label === "custom"
                    ? "Live Uploaded PDFs"
                    : "Synthetic Benchmark Fixture"}
                </Pill>
                {currentProject.documents.map((doc) => (
                  <a
                    key={doc.id}
                    href={`/api/ec/documents/${doc.id}/pdf`}
                    target="_blank"
                    rel="noopener noreferrer"
                    title={doc.title}
                    className="inline-flex h-6 items-center gap-1 rounded border border-rule bg-paper px-2 font-mono text-[10px] text-ink-2 hover:border-ink-3 hover:text-ink"
                  >
                    {doc.sheet_code ?? doc.doc_category} ({doc.page_count}p)
                  </a>
                ))}
              </div>
            ) : null}
          </div>

          <div className="flex items-center gap-2">
            <label
              htmlFor="pipeline-mode-select"
              className="shrink-0 font-mono text-[10px] tracking-[0.08em] text-ink-3 uppercase"
            >
              Engine
            </label>
            <select
              id="pipeline-mode-select"
              value={pipelineMode}
              onChange={(e) => {
                const nextMode = e.target.value as PipelineMode
                setPipelineMode(nextMode)
                void executeReview({ mode: nextMode })
              }}
              className="h-8 rounded-md border border-rule-strong bg-paper px-2.5 font-mono text-xs text-ink outline-none focus:border-signal"
            >
              <option value="evidence_complete">EvidenceComplete (Proposed)</option>
              <option value="hybrid_rag_rerank">Baseline: Hybrid + Reranker</option>
              <option value="vector_rag_topk">Baseline: Vector RAG Top-k</option>
              <option value="naive_full_text">Baseline: LLM Full-Text</option>
            </select>
          </div>
        </div>

        {errorMsg ? (
          <div className="mt-3 rounded-md border border-danger/40 bg-danger/10 px-3.5 py-2.5 text-xs text-danger">
            {errorMsg}
          </div>
        ) : null}

        {/* Coverage Manifest Strip (Exact Page 14 Spec) */}
        {manifest ? (
          <div className="mt-4 grid grid-cols-2 gap-px overflow-hidden rounded-lg border border-rule bg-rule sm:grid-cols-3 lg:grid-cols-6">
            <StatCell
              label="Review Coverage"
              value={`${manifest.requirements_evaluated} / ${manifest.requirements_expected}`}
              note={`${manifest.total_registry_requirements} registry rules · ${manifest.silent_skips} silent skips`}
              tone="ok"
            />
            <StatCell
              label="Supported Fail"
              value={manifest.supported_fail}
              note="Cited code/plan violations"
              tone={manifest.supported_fail > 0 ? "signal" : "default"}
            />
            <StatCell
              label="Needs Evidence"
              value={manifest.insufficient_evidence}
              note="Calibrated abstentions"
              tone={manifest.insufficient_evidence > 0 ? "warn" : "default"}
            />
            <StatCell
              label="Supported Pass"
              value={manifest.supported_pass}
              note="Dual-citation verified"
              tone="ok"
            />
            <StatCell
              label="Not Applicable"
              value={manifest.not_applicable}
              note="Filtered with rationale"
            />
            <StatCell
              label="ScaleDown Tokens"
              value={`-${manifest.token_savings_pct.toFixed(0)}%`}
              note={`${manifest.total_compressed_tokens.toLocaleString()} / ${manifest.total_original_tokens.toLocaleString()} tok`}
            />
          </div>
        ) : null}
      </div>

      {/* Main Split Workspace: Left Review Matrix + Right Evidence Inspector */}
      <div className="grid min-h-0 flex-1 grid-cols-1 xl:grid-cols-[minmax(0,1fr)_460px]">
        {/* Left Column: Filter Bar + Auditable Review Matrix */}
        <div className="flex min-w-0 flex-col border-r border-rule">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-rule bg-paper-raised px-4 py-2.5 sm:px-6">
            <div className="flex flex-wrap items-center gap-1">
              {(
                [
                  { id: "ALL", label: `All (${findings.length})` },
                  {
                    id: "SUPPORTED_FAIL",
                    label: `Violations (${findings.filter((f) => f.verdict === "SUPPORTED_FAIL").length})`,
                  },
                  {
                    id: "INSUFFICIENT_EVIDENCE",
                    label: `Needs Evidence (${findings.filter((f) => f.verdict === "INSUFFICIENT_EVIDENCE").length})`,
                  },
                  {
                    id: "SUPPORTED_PASS",
                    label: `Pass (${findings.filter((f) => f.verdict === "SUPPORTED_PASS").length})`,
                  },
                  {
                    id: "NOT_APPLICABLE",
                    label: `N/A (${findings.filter((f) => f.verdict === "NOT_APPLICABLE").length})`,
                  },
                  ...(manifest && manifest.unresolved_system_error > 0
                    ? [
                        {
                          id: "UNRESOLVED_SYSTEM_ERROR" as FilterLens,
                          label: `System Error (${manifest.unresolved_system_error})`,
                        },
                      ]
                    : []),
                  { id: "CROSS_DOC", label: "Cross-Doc" },
                  { id: "VISUAL", label: "Visual Callout" },
                  { id: "VERSION", label: "Version Drift" },
                ] as { id: FilterLens; label: string }[]
              ).map((chip) => (
                <button
                  key={chip.id}
                  type="button"
                  onClick={() => setLens(chip.id)}
                  className={cn(
                    "h-7 rounded-md px-2.5 text-xs transition-colors",
                    lens === chip.id
                      ? "bg-ink font-medium text-paper"
                      : "text-ink-2 hover:bg-paper-sunken hover:text-ink",
                  )}
                >
                  {chip.label}
                </button>
              ))}
            </div>

            <div className="relative w-full sm:w-56">
              <SearchIcon className="pointer-events-none absolute top-2 left-2.5 size-3.5 text-ink-3" />
              <input
                type="search"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Filter rule ID, §section…"
                aria-label="Filter requirements"
                className="h-7 w-full rounded-md border border-rule bg-paper pr-2.5 pl-8 text-xs text-ink outline-none placeholder:text-ink-3 focus:border-signal"
              />
            </div>
          </div>

          {loading ? (
            <div className="p-8 text-center font-mono text-xs text-ink-3">
              <span className="shimmer-text">Compiling Omaha requirements and indexing sheets…</span>
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-left text-[13px]">
                <thead>
                  <tr className="border-b border-rule bg-paper font-mono text-[10px] tracking-[0.08em] text-ink-3 uppercase">
                    <th className="py-2.5 pr-3 pl-4 sm:pl-6">Requirement</th>
                    <th className="hidden px-3 py-2.5 md:table-cell">Governing Rule</th>
                    <th className="px-3 py-2.5">Project Evidence</th>
                    <th className="px-3 py-2.5">Verdict</th>
                    <th className="py-2.5 pr-4 pl-3 text-right sm:pr-6">Inspect</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-rule bg-paper-raised">
                  {filteredFindings.map((f) => {
                    const isSelected = selectedFinding?.requirement_id === f.requirement_id
                    const primarySheet =
                      f.project_citations[0]?.sheet_code ??
                      (f.verdict === "INSUFFICIENT_EVIDENCE"
                        ? "Missing artifact"
                        : f.verdict === "NOT_APPLICABLE"
                          ? "Scope excluded"
                          : "—")

                    return (
                      <tr
                        key={f.finding_id}
                        onClick={() => openRow(f.requirement_id, "drawing")}
                        className={cn(
                          "cursor-pointer transition-colors",
                          isSelected
                            ? "bg-paper-sunken/85"
                            : "hover:bg-paper/75",
                        )}
                      >
                        <td className="py-3 pr-3 pl-4 align-top sm:pl-6">
                          <div className="flex flex-wrap items-center gap-1.5">
                            <span className="font-mono text-[11px] font-medium text-ink tabular-nums">
                              {f.requirement_id}
                            </span>
                            <Pill tone="muted">{f.rule_type.replace("_", " ")}</Pill>
                            {f.visual_evidence_used ? (
                              <Pill tone="signal">
                                <EyeIcon className="size-2.5" />
                                Visual
                              </Pill>
                            ) : null}
                            {f.cross_document ? (
                              <Pill tone="neutral">
                                <SplitIcon className="size-2.5" />
                                Cross-Doc
                              </Pill>
                            ) : null}
                            {f.version_conflict ? (
                              <Pill tone="signal">2019 Obsolete</Pill>
                            ) : null}
                            {f.prompt_injection_blocked ? (
                              <Pill tone="signal">
                                <ShieldAlertIcon className="size-2.5" />
                                Injection Blocked
                              </Pill>
                            ) : null}
                            {f.engineer_decision ? (
                              <Pill tone="ink">{f.engineer_decision.replace("_", " ")}</Pill>
                            ) : null}
                          </div>
                          <p className="mt-1 font-medium text-ink">{f.title}</p>
                          <p className="mt-0.5 line-clamp-2 max-w-[56ch] text-xs text-ink-2">
                            {f.why}
                          </p>
                        </td>

                        <td className="hidden px-3 py-3 align-top md:table-cell">
                          <span className="block font-mono text-xs text-ink">
                            Omaha §{f.section}
                          </span>
                          <span className="mt-0.5 block font-mono text-[11px] text-ink-3 tabular-nums">
                            p. {f.source_page} · v{f.source_version}
                          </span>
                        </td>

                        <td className="px-3 py-3 align-top">
                          <span className="block font-mono text-xs font-medium text-ink">
                            {primarySheet}
                          </span>
                          {f.observed_value && f.verdict !== "NOT_APPLICABLE" ? (
                            <span className="mt-0.5 block font-mono text-[11px] text-ink-3">
                              {f.observed_value}
                            </span>
                          ) : null}
                        </td>

                        <td className="px-3 py-3 align-top">
                          <VerdictPill verdict={f.verdict} />
                          <span className="mt-1 block font-mono text-[10px] text-ink-3 tabular-nums">
                            conf {(f.confidence * 100).toFixed(0)}%
                            {!f.citation_verified && f.verdict === "SUPPORTED_PASS" ? (
                              <span className="ml-1 text-signal">· unverified</span>
                            ) : null}
                          </span>
                        </td>

                        <td
                          className="py-3 pr-4 pl-3 text-right align-top sm:pr-6"
                          onClick={(e) => e.stopPropagation()}
                        >
                          <div className="inline-flex flex-wrap justify-end gap-1">
                            <button
                              type="button"
                              onClick={() => openRow(f.requirement_id, "drawing")}
                              className="h-6 rounded border border-rule-strong bg-paper px-2 font-mono text-[10px] text-ink-2 hover:border-ink-3 hover:text-ink"
                            >
                              Drawing
                            </button>
                            <button
                              type="button"
                              onClick={() => openRow(f.requirement_id, "standard")}
                              className="h-6 rounded border border-rule-strong bg-paper px-2 font-mono text-[10px] text-ink-2 hover:border-ink-3 hover:text-ink"
                            >
                              Standard
                            </button>
                            <button
                              type="button"
                              onClick={() => openRow(f.requirement_id, "trace")}
                              className="h-6 rounded border border-rule-strong bg-paper px-2 font-mono text-[10px] text-ink-2 hover:border-ink-3 hover:text-ink"
                            >
                              Trace
                            </button>
                          </div>
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          )}
        </div>

        {/* Right Docked Inspector (Desktop Sticky + Mobile Slide-over) */}
        <div className="hidden xl:block">
          <div className="sticky top-12 h-[calc(100dvh-3rem)]">
            <EvidenceInspector
              key={selectedFinding?.finding_id ?? "empty-desktop"}
              finding={selectedFinding}
              requirement={
                selectedFinding
                  ? (requirements[selectedFinding.requirement_id] ?? null)
                  : null
              }
              trace={
                selectedFinding
                  ? (traces[selectedFinding.requirement_id] ?? null)
                  : null
              }
              activeTab={inspectorTab}
              onTabChange={setInspectorTab}
              onFeedbackSaved={(updated) => {
                setFindings((prev) =>
                  prev.map((item) =>
                    item.finding_id === updated.finding_id ? updated : item,
                  ),
                )
              }}
            />
          </div>
        </div>
      </div>

      {/* Mobile / Tablet Inspector Drawer */}
      {mobileInspectorOpen && selectedFinding ? (
        <div className="fixed inset-0 z-50 flex justify-end xl:hidden">
          <div
            className="fixed inset-0 bg-ink/40"
            onClick={() => setMobileInspectorOpen(false)}
            aria-hidden
          />
          <div className="relative z-10 h-full w-full max-w-lg border-l border-rule bg-paper-raised">
            <EvidenceInspector
              key={selectedFinding?.finding_id ?? "empty-desktop"}
              finding={selectedFinding}
              requirement={requirements[selectedFinding.requirement_id] ?? null}
              trace={traces[selectedFinding.requirement_id] ?? null}
              activeTab={inspectorTab}
              onTabChange={setInspectorTab}
              onCloseMobile={() => setMobileInspectorOpen(false)}
              onFeedbackSaved={(updated) => {
                setFindings((prev) =>
                  prev.map((item) =>
                    item.finding_id === updated.finding_id ? updated : item,
                  ),
                )
              }}
            />
          </div>
        </div>
      ) : null}

      {/* Multi-PDF Submittal Upload & New Project Modal */}
      {uploadOpen ? (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Upload submittal PDF package"
          className="fixed inset-0 z-50 flex items-center justify-center bg-ink/40 p-4"
          onClick={() => setUploadOpen(false)}
        >
          <Panel
            className="w-full max-w-lg p-5"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex gap-2 border-b border-rule pb-3">
              <button
                type="button"
                onClick={() => setUploadMode("new_project")}
                className={cn(
                  "h-7 rounded px-2.5 text-xs font-medium transition-colors",
                  uploadMode === "new_project"
                    ? "bg-ink text-paper"
                    : "text-ink-3 hover:bg-paper-sunken hover:text-ink",
                )}
              >
                New Submittal Package (Fresh Review)
              </button>
              <button
                type="button"
                onClick={() => setUploadMode("attach_existing")}
                className={cn(
                  "h-7 rounded px-2.5 text-xs font-medium transition-colors",
                  uploadMode === "attach_existing"
                    ? "bg-ink text-paper"
                    : "text-ink-3 hover:bg-paper-sunken hover:text-ink",
                )}
              >
                Attach Addendum to Active Package
              </button>
            </div>

            <h2 className="mt-3 font-serif text-xl text-ink">
              {uploadMode === "new_project"
                ? "Review Your Own Plan Set & Reports"
                : "Attach Submittal Addendum PDF"}
            </h2>
            <p className="mt-1 text-xs leading-relaxed text-ink-2">
              Upload real PDF plan sets, geotechnical reports, or drainage studies. PyMuPDF renders 144-DPI sheet images, extracts tables and bounding boxes, runs ScaleDown OCR/extraction, and evaluates every applicable Omaha rule from scratch.
            </p>

            <form onSubmit={handleUploadPdf} className="mt-4 space-y-3">
              {uploadMode === "new_project" ? (
                <>
                  <div>
                    <label htmlFor="new-proj-name" className="block font-mono text-[10px] text-ink-3 uppercase">
                      Project Name
                    </label>
                    <input
                      id="new-proj-name"
                      type="text"
                      required
                      value={newProjectName}
                      onChange={(e) => setNewProjectName(e.target.value)}
                      placeholder="e.g. West Dodge Rd Corridor — 60% Submittal"
                      className="mt-1 h-8 w-full rounded border border-rule-strong bg-paper px-2.5 text-xs text-ink outline-none focus:border-signal"
                    />
                  </div>
                  <div className="grid grid-cols-2 gap-2.5">
                    <div>
                      <label htmlFor="new-road-class" className="block font-mono text-[10px] text-ink-3 uppercase">
                        Roadway Classification
                      </label>
                      <select
                        id="new-road-class"
                        value={newRoadClass}
                        onChange={(e) =>
                          setNewRoadClass(e.target.value as "arterial" | "local_residential")
                        }
                        className="mt-1 h-8 w-full rounded border border-rule-strong bg-paper px-2 text-xs text-ink outline-none focus:border-signal"
                      >
                        <option value="arterial">Urban Arterial</option>
                        <option value="local_residential">Local Residential</option>
                      </select>
                    </div>
                    <div>
                      <label htmlFor="new-stage" className="block font-mono text-[10px] text-ink-3 uppercase">
                        Submittal Milestone
                      </label>
                      <select
                        id="new-stage"
                        value={newStage}
                        onChange={(e) =>
                          setNewStage(
                            e.target.value as "30-percent" | "60-percent" | "90-percent" | "final",
                          )
                        }
                        className="mt-1 h-8 w-full rounded border border-rule-strong bg-paper px-2 text-xs text-ink outline-none focus:border-signal"
                      >
                        <option value="30-percent">30% Preliminary</option>
                        <option value="60-percent">60% Design Review</option>
                        <option value="90-percent">90% Pre-Final</option>
                        <option value="final">100% Final / Record</option>
                      </select>
                    </div>
                  </div>
                </>
              ) : null}

              <div>
                <label htmlFor="pdf-files-multi" className="block font-mono text-[10px] text-ink-3 uppercase">
                  Select Plan Set / Geotech / Drainage PDF(s)
                </label>
                <input
                  id="pdf-files-multi"
                  type="file"
                  accept="application/pdf"
                  multiple
                  onChange={(e) => {
                    const selected = Array.from(e.target.files ?? [])
                    if (selected.length > 0) {
                      setQueuedFiles((prev) => [
                        ...prev,
                        ...selected.map((f) => ({
                          file: f,
                          category: inferCategory(f.name),
                        })),
                      ])
                    }
                  }}
                  className="mt-1 block w-full rounded border border-dashed border-rule-strong bg-paper p-2.5 text-xs text-ink-2 file:mr-3 file:rounded file:border-0 file:bg-ink file:px-2.5 file:py-1.5 file:text-xs file:font-medium file:text-paper"
                />
              </div>

              {queuedFiles.length > 0 ? (
                <ul className="max-h-40 divide-y divide-rule overflow-y-auto rounded border border-rule bg-paper">
                  {queuedFiles.map((item, idx) => (
                    <li
                      key={`${item.file.name}-${idx}`}
                      className="flex items-center justify-between gap-2 px-3 py-2 text-xs"
                    >
                      <span className="truncate font-mono text-[11px] text-ink">
                        {item.file.name} ({Math.max(1, Math.round(item.file.size / 1024))} KB)
                      </span>
                      <div className="flex items-center gap-1.5">
                        <select
                          aria-label={`Category for ${item.file.name}`}
                          value={item.category}
                          onChange={(e) => {
                            const nextCat = e.target.value
                            setQueuedFiles((prev) =>
                              prev.map((q, qi) => (qi === idx ? { ...q, category: nextCat } : q)),
                            )
                          }}
                          className="h-6 rounded border border-rule-strong bg-paper-raised px-1.5 font-mono text-[10px] text-ink"
                        >
                          <option value="plan_set">Plan Set</option>
                          <option value="geotech_report">Geotech Report</option>
                          <option value="drainage_report">Drainage / HGL Report</option>
                          <option value="special_provisions">Special Provisions</option>
                        </select>
                        <button
                          type="button"
                          onClick={() =>
                            setQueuedFiles((prev) => prev.filter((_, qi) => qi !== idx))
                          }
                          className="font-mono text-[10px] text-ink-3 hover:text-danger"
                        >
                          Remove
                        </button>
                      </div>
                    </li>
                  ))}
                </ul>
              ) : null}

              <div className="flex items-center justify-between gap-2 border-t border-rule pt-3">
                <span className="font-mono text-[10px] text-ink-3">
                  {queuedFiles.length} PDF{queuedFiles.length === 1 ? "" : "s"} queued
                </span>
                <div className="flex gap-2">
                  <button
                    type="button"
                    onClick={() => {
                      setUploadOpen(false)
                      setQueuedFiles([])
                    }}
                    className="h-8 rounded-md px-3 text-xs text-ink-3 hover:bg-paper-sunken hover:text-ink"
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    disabled={uploading || queuedFiles.length === 0}
                    className="h-8 rounded-md bg-ink px-3.5 text-xs font-medium text-paper hover:opacity-90 disabled:opacity-50"
                  >
                    {uploading
                      ? "Parsing PDFs & Evaluating…"
                      : uploadMode === "new_project"
                        ? "Create & Run Live Review"
                        : "Ingest & Re-Run Review"}
                  </button>
                </div>
              </div>
            </form>
          </Panel>
        </div>
      ) : null}
    </div>
  )
}
