"use client"

import {
  ChevronDownIcon,
  ChevronRightIcon,
  CpuIcon,
  FileUpIcon,
  SplitIcon,
} from "lucide-react"
import { useEffect, useState } from "react"

import {
  PageBody,
  PageHeader,
  Panel,
  PanelHeader,
  Pill,
} from "@/components/shell/primitives"
import type { CompiledRequirement } from "@/lib/types"
import { cn } from "@/lib/utils"

interface VersionMigration {
  requirement_id: string
  title: string
  from_version: string
  to_version: string
  old_section: string
  new_section: string
  old_threshold: string
  new_threshold: string
  old_text: string
  new_text: string
  change_severity: string
}

export function StandardsView() {
  const [requirements, setRequirements] = useState<CompiledRequirement[]>([])
  const [migrations, setMigrations] = useState<VersionMigration[]>([])
  const [expandedId, setExpandedId] = useState<string | null>("OMAHA-PV-002")
  const [compiling, setCompiling] = useState(false)
  const [uploadSpecOpen, setUploadSpecOpen] = useState(false)
  const [specUploading, setSpecUploading] = useState(false)
  const [compileNotice, setCompileNotice] = useState<string | null>(null)
  const [ruleFilter, setRuleFilter] = useState<string>("ALL")

  useEffect(() => {
    Promise.all([
      fetch("/api/ec/jurisdictions/omaha-ne/requirements?version=2024").then((r) =>
        r.ok ? r.json() : [],
      ),
      fetch(
        "/api/ec/jurisdictions/omaha-ne/version-diff?from_version=2019&to_version=2024",
      ).then((r) => (r.ok ? r.json() : { migrations: [] })),
    ])
      .then(([reqs, diff]) => {
        setRequirements(reqs)
        setMigrations(diff.migrations ?? [])
      })
      .catch(() => {})
  }, [])

  const runCompile = async () => {
    setCompiling(true)
    setCompileNotice(null)
    try {
      const res = await fetch("/api/ec/jurisdictions/omaha-ne/compile?version=2024", {
        method: "POST",
      })
      if (res.ok) {
        const body = await res.json()
        setRequirements(body.requirements ?? [])
        setCompileNotice(
          `Compiled ${body.total_compiled} total atomic rules (${body.newly_compiled} newly extracted).`,
        )
      }
    } finally {
      setCompiling(false)
    }
  }

  const handleUploadSpecPdf = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    const form = e.currentTarget
    const fileInput = form.elements.namedItem("spec_pdf") as HTMLInputElement | null
    const titleInput = form.elements.namedItem("spec_title") as HTMLInputElement | null
    const file = fileInput?.files?.[0]
    if (!file) return

    setSpecUploading(true)
    setCompileNotice(null)
    try {
      const fd = new FormData()
      fd.append("file", file)
      fd.append("title", titleInput?.value || file.name)
      fd.append("doc_type", "special_provisions")
      fd.append("version", "2024")

      const upRes = await fetch("/api/ec/jurisdictions/omaha-ne/documents", {
        method: "POST",
        body: fd,
      })
      if (!upRes.ok) throw new Error("Failed to ingest specification PDF.")

      const compRes = await fetch("/api/ec/jurisdictions/omaha-ne/compile?version=2024", {
        method: "POST",
      })
      if (compRes.ok) {
        const body = await compRes.json()
        setRequirements(body.requirements ?? [])
        setCompileNotice(
          `Ingested ${file.name} and compiled ${body.newly_compiled} new atomic requirement(s) via ScaleDown Extract (${body.total_compiled} active).`,
        )
      }
      setUploadSpecOpen(false)
    } finally {
      setSpecUploading(false)
    }
  }

  const visibleReqs = requirements.filter(
    (r) => ruleFilter === "ALL" || r.rule_type === ruleFilter,
  )

  return (
    <PageBody>
      <PageHeader
        eyebrow="Requirement Compiler & Version Registry"
        title="City of Omaha Governing Standards (2019 → 2024)"
        description="Compiles raw specification sections into structured, testable predicates with exact source provenance, and detects breaking rule changes across municipal standard releases."
        actions={
          <>
            <button
              type="button"
              onClick={() => setUploadSpecOpen(true)}
              className="inline-flex h-8 items-center gap-1.5 rounded-md bg-signal px-3.5 text-[13px] font-medium text-paper-raised transition-opacity hover:opacity-90"
            >
              <FileUpIcon className="size-3.5" strokeWidth={1.75} />
              Upload Standard / Special Provision PDF
            </button>
            <button
              type="button"
              disabled={compiling}
              onClick={runCompile}
              className="inline-flex h-8 items-center gap-1.5 rounded-md bg-ink px-3.5 text-[13px] font-medium text-paper transition-opacity hover:opacity-90 disabled:opacity-50"
            >
              <CpuIcon className="size-3.5" strokeWidth={1.75} />
              {compiling ? "Compiling Sections…" : "Re-Compile 2024 Corpus"}
            </button>
          </>
        }
      />

      {compileNotice ? (
        <div className="mt-4 rounded-md border border-ok/35 bg-ok/10 px-3.5 py-2.5 font-mono text-xs text-ok">
          {compileNotice}
        </div>
      ) : null}

      {/* Contxt Conflicts-style 2019 Archived vs 2024 Current Diff */}
      <div className="mt-6">
        <p className="font-mono text-[11px] tracking-[0.08em] text-ink-3 uppercase">
          Standards-Version Regression Detector · 2019 Archived → 2024 Current ({migrations.length} Breaking Updates)
        </p>
        <ul className="mt-3 grid grid-cols-1 gap-3 lg:grid-cols-2">
          {migrations.map((m) => (
            <li
              key={m.requirement_id}
              className="overflow-hidden rounded-lg border border-rule bg-paper-raised"
            >
              <div className="flex items-center justify-between gap-2 border-b border-rule px-4 py-2.5">
                <p className="flex items-center gap-2 text-[13px] font-semibold text-ink">
                  <SplitIcon className="size-3.5 text-signal" strokeWidth={1.75} />
                  {m.title}
                </p>
                <span className="font-mono text-[11px] text-ink-3">{m.requirement_id}</span>
              </div>
              <div className="grid grid-cols-1 gap-3 p-3.5 sm:grid-cols-2">
                <div className="rounded-md border border-ok/35 bg-paper-raised p-3">
                  <p className="font-mono text-[10px] tracking-[0.08em] text-ok uppercase">
                    2024 Current (§{m.new_section})
                  </p>
                  <p className="mt-1 font-serif text-lg leading-tight text-ink">
                    {m.new_threshold}
                  </p>
                  <p className="mt-2 border-l-2 border-rule-strong pl-2 text-xs leading-relaxed text-ink-2">
                    “{m.new_text}”
                  </p>
                </div>

                <div className="rounded-md border border-rule bg-paper p-3">
                  <p className="font-mono text-[10px] tracking-[0.08em] text-signal uppercase">
                    2019 Superseded (§{m.old_section})
                  </p>
                  <p className="mt-1 font-serif text-lg leading-tight text-ink-3 line-through decoration-signal/60">
                    {m.old_threshold}
                  </p>
                  <p className="mt-2 border-l-2 border-rule-strong pl-2 text-xs leading-relaxed text-ink-3">
                    “{m.old_text}”
                  </p>
                </div>
              </div>
            </li>
          ))}
        </ul>
      </div>

      {/* Atomic Requirement Registry Table */}
      <Panel className="mt-8 overflow-hidden">
        <PanelHeader
          title="Compiled Atomic Requirement Registry (Omaha 2024)"
          meta={`${visibleReqs.length} of ${requirements.length} rules`}
          action={
            <div className="flex gap-1">
              {(["ALL", "deterministic", "semantic", "judgment_required"] as const).map((rt) => (
                <button
                  key={rt}
                  type="button"
                  onClick={() => setRuleFilter(rt)}
                  className={cn(
                    "h-7 rounded px-2 font-mono text-[10px] uppercase transition-colors",
                    ruleFilter === rt
                      ? "bg-ink text-paper"
                      : "text-ink-3 hover:bg-paper-sunken hover:text-ink",
                  )}
                >
                  {rt.replace("_", " ")}
                </button>
              ))}
            </div>
          }
        />

        <ul className="divide-y divide-rule">
          {visibleReqs.map((r) => {
            const open = expandedId === r.requirement_id
            return (
              <li key={r.requirement_id} className="bg-paper-raised">
                <button
                  type="button"
                  onClick={() => setExpandedId(open ? null : r.requirement_id)}
                  className="flex w-full items-center justify-between gap-3 px-4 py-3 text-left transition-colors hover:bg-paper"
                >
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-mono text-xs font-semibold text-ink">
                        {r.requirement_id}
                      </span>
                      <Pill tone="neutral">{r.rule_type.replace("_", " ")}</Pill>
                      <Pill tone="muted">{r.discipline}</Pill>
                      <span className="font-mono text-[11px] text-ink-3">
                        §{r.section} · p. {r.source_page}
                      </span>
                    </div>
                    <p className="mt-1 text-[13px] font-medium text-ink">{r.title}</p>
                  </div>
                  <div className="flex items-center gap-3">
                    <span className="hidden font-mono text-xs text-ink-2 sm:inline">
                      {r.predicate} {r.operator ?? ""}{" "}
                      {String(r.value)} {r.unit ?? ""}
                    </span>
                    {open ? (
                      <ChevronDownIcon className="size-4 text-ink-3" />
                    ) : (
                      <ChevronRightIcon className="size-4 text-ink-3" />
                    )}
                  </div>
                </button>
                {open ? (
                  <div className="border-t border-rule bg-paper px-4 py-3">
                    <p className="mb-2 text-xs leading-relaxed text-ink-2">
                      <span className="font-semibold text-ink">Verbatim Source Clause:</span> “
                      {r.requirement_text}”
                    </p>
                    <pre className="overflow-x-auto rounded border border-rule bg-paper-raised p-3 font-mono text-[11px] text-ink-2">
                      {JSON.stringify(r, null, 2)}
                    </pre>
                  </div>
                ) : null}
              </li>
            )
          })}
        </ul>
      </Panel>

      {uploadSpecOpen ? (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Upload governing standard PDF"
          className="fixed inset-0 z-50 flex items-center justify-center bg-ink/40 p-4"
          onClick={() => setUploadSpecOpen(false)}
        >
          <Panel
            className="w-full max-w-md p-5"
            onClick={(e) => e.stopPropagation()}
          >
            <h2 className="font-serif text-xl text-ink">
              Upload Governing Standard or Special Provision
            </h2>
            <p className="mt-1 text-xs leading-relaxed text-ink-2">
              ScaleDown Extract parses normative (“shall”, “must”, “minimum”, “maximum”) clauses from your PDF and compiles them into versioned atomic requirements with page and bounding-box provenance.
            </p>
            <form onSubmit={handleUploadSpecPdf} className="mt-4 space-y-3">
              <div>
                <label htmlFor="spec-title" className="block font-mono text-[10px] text-ink-3 uppercase">
                  Specification / Provision Title
                </label>
                <input
                  id="spec-title"
                  name="spec_title"
                  type="text"
                  required
                  placeholder="e.g. Omaha 2024 Special Provisions — Fiber & Paving"
                  className="mt-1 h-8 w-full rounded border border-rule-strong bg-paper px-2.5 text-xs text-ink outline-none focus:border-signal"
                />
              </div>
              <div>
                <label htmlFor="spec-pdf" className="block font-mono text-[10px] text-ink-3 uppercase">
                  PDF Document
                </label>
                <input
                  id="spec-pdf"
                  name="spec_pdf"
                  type="file"
                  accept="application/pdf"
                  required
                  className="mt-1 block w-full text-xs text-ink-2 file:mr-3 file:rounded file:border-0 file:bg-ink file:px-2.5 file:py-1.5 file:text-xs file:font-medium file:text-paper"
                />
              </div>
              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setUploadSpecOpen(false)}
                  className="h-8 rounded-md px-3 text-xs text-ink-3 hover:bg-paper-sunken hover:text-ink"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={specUploading}
                  className="h-8 rounded-md bg-ink px-3.5 text-xs font-medium text-paper hover:opacity-90 disabled:opacity-50"
                >
                  {specUploading ? "Extracting & Compiling…" : "Ingest & Compile Rules"}
                </button>
              </div>
            </form>
          </Panel>
        </div>
      ) : null}
    </PageBody>
  )
}
