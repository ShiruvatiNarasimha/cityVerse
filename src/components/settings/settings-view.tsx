"use client"

import {
  ActivityIcon,
  CheckCircle2Icon,
  KeyRoundIcon,
  RefreshCwIcon,
} from "lucide-react"
import { useEffect, useState } from "react"

import {
  Dot,
  PageBody,
  PageHeader,
  Panel,
  PanelHeader,
  Pill,
  StatCell,
} from "@/components/shell/primitives"
import type { ScaleDownStatus } from "@/lib/types"

interface ProbeResult {
  connected: boolean
  configured: boolean
  api_url: string
  original_tokens?: number
  compressed_tokens?: number
  compression_ratio?: number
  latency_ms?: number
  message: string
}

export function SettingsView() {
  const [status, setStatus] = useState<ScaleDownStatus | null>(null)
  const [apiKey, setApiKey] = useState("")
  const [apiUrl, setApiUrl] = useState("https://api.scaledown.xyz")
  const [probe, setProbe] = useState<ProbeResult | null>(null)
  const [testing, setTesting] = useState(false)
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    fetch("/api/ec/settings/scaledown")
      .then((r) => (r.ok ? r.json() : null))
      .then((s: ScaleDownStatus | null) => {
        if (s) {
          setStatus(s)
          setApiUrl(s.api_url)
        }
      })
      .catch(() => {})
  }, [])

  const runProbe = async () => {
    setTesting(true)
    try {
      const res = await fetch("/api/ec/settings/scaledown/test", { method: "POST" })
      if (res.ok) setProbe(await res.json())
    } finally {
      setTesting(false)
    }
  }

  const saveConfig = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!apiKey.trim()) return
    setSaving(true)
    try {
      const res = await fetch("/api/ec/settings/scaledown", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ api_key: apiKey.trim(), api_url: apiUrl.trim() }),
      })
      if (res.ok) {
        const body = await res.json()
        setStatus((prev) =>
          prev
            ? {
                ...prev,
                configured: body.configured,
                masked_key: body.masked_key,
                api_url: body.api_url,
              }
            : null,
        )
        setProbe(body.probe)
        setApiKey("")
      }
    } finally {
      setSaving(false)
    }
  }

  return (
    <PageBody wide={false}>
      <PageHeader
        eyebrow="ScaleDown AI Integration & Continuous Learning"
        title="Model Routing, Context Compression & Learning Loop"
        description="Connects EvidenceComplete to ScaleDown’s Constrained Decoding Models at https://api.scaledown.xyz (`x-api-key`) for lossless context compression, calibrated rubric classification, and schema-driven extraction."
        actions={
          <button
            type="button"
            disabled={testing}
            onClick={runProbe}
            className="inline-flex h-8 items-center gap-1.5 rounded-md bg-ink px-3.5 text-[13px] font-medium text-paper hover:opacity-90 disabled:opacity-50"
          >
            {testing ? (
              <RefreshCwIcon className="size-3.5 animate-spin" strokeWidth={1.75} />
            ) : (
              <ActivityIcon className="size-3.5" strokeWidth={1.75} />
            )}
            {testing ? "Testing api.scaledown.xyz…" : "Test Live ScaleDown Probe"}
          </button>
        }
      />

      {status ? (
        <div className="mt-5 grid grid-cols-1 gap-px overflow-hidden rounded-lg border border-rule bg-rule sm:grid-cols-3">
          <StatCell
            label="ScaleDown Key Status"
            value={status.configured ? (status.masked_key ?? "Configured") : "Local Mode"}
            note={`Host: ${status.api_url}`}
            tone={status.configured ? "ok" : "warn"}
          />
          <StatCell
            label="Engineer Reviews Logged"
            value={status.engineer_feedback_count}
            note="Human-in-the-loop sign-offs"
          />
          <StatCell
            label="Promoted Regression Cases"
            value={status.regression_cases_captured}
            note="Suite: engineer_regression_v1"
            tone="ok"
          />
        </div>
      ) : null}

      {probe ? (
        <Panel className="mt-5 p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="flex items-center gap-2 text-[13px] font-semibold text-ink">
              <Dot tone={probe.connected ? "ok" : "signal"} live={probe.connected} />
              {probe.message}
            </p>
            {probe.latency_ms !== undefined ? (
              <Pill tone="ok">
                {probe.compressed_tokens} / {probe.original_tokens} tok (
                {Math.round((probe.compression_ratio ?? 1) * 100)}%) · {probe.latency_ms} ms
              </Pill>
            ) : null}
          </div>
        </Panel>
      ) : null}

      <div className="mt-6 grid grid-cols-1 gap-5 lg:grid-cols-2">
        <Panel>
          <PanelHeader
            title="ScaleDown API Credentials"
            meta="Writes to backend/.env (gitignored)"
          />
          <form onSubmit={saveConfig} className="space-y-3 p-4">
            <div>
              <label htmlFor="sd-url" className="block font-mono text-[10px] text-ink-3 uppercase">
                API Host (Per docs.scaledown.ai)
              </label>
              <input
                id="sd-url"
                type="url"
                value={apiUrl}
                onChange={(e) => setApiUrl(e.target.value)}
                className="mt-1 h-8 w-full rounded border border-rule-strong bg-paper px-2.5 font-mono text-xs text-ink outline-none focus:border-signal"
              />
            </div>
            <div>
              <label htmlFor="sd-key" className="block font-mono text-[10px] text-ink-3 uppercase">
                SCALEDOWN_API_KEY (x-api-key header)
              </label>
              <input
                id="sd-key"
                type="password"
                value={apiKey}
                onChange={(e) => setApiKey(e.target.value)}
                placeholder={
                  status?.configured
                    ? `Active key: ${status.masked_key} (paste to rotate)`
                    : "Paste your ScaleDown API key…"
                }
                className="mt-1 h-8 w-full rounded border border-rule-strong bg-paper px-2.5 font-mono text-xs text-ink outline-none focus:border-signal"
              />
            </div>
            <button
              type="submit"
              disabled={saving || !apiKey.trim()}
              className="inline-flex h-8 items-center gap-1.5 rounded-md bg-ink px-3.5 text-xs font-medium text-paper hover:opacity-90 disabled:opacity-50"
            >
              <KeyRoundIcon className="size-3.5" strokeWidth={1.75} />
              {saving ? "Saving & Probing…" : "Save Key & Verify Connection"}
            </button>
          </form>
        </Panel>

        <Panel>
          <PanelHeader
            title="Pipeline Model Routing Architecture"
            meta="Cost-disciplined post-retrieval execution"
          />
          <ul className="divide-y divide-rule text-xs">
            {(status?.supported_endpoints ?? []).map((ep) => (
              <li key={ep} className="flex items-start gap-2.5 px-4 py-3 text-ink-2">
                <CheckCircle2Icon className="mt-0.5 size-3.5 shrink-0 text-ok" strokeWidth={2} />
                <span className="font-mono text-[11px]">{ep}</span>
              </li>
            ))}
          </ul>
        </Panel>
      </div>
    </PageBody>
  )
}
