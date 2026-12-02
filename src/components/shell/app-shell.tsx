"use client"

import {
  BookOpenCheckIcon,
  ClipboardCheckIcon,
  FlaskConicalIcon,
  GitCompareArrowsIcon,
  LayersIcon,
  MoonIcon,
  NetworkIcon,
  PanelLeftIcon,
  SearchIcon,
  SlidersHorizontalIcon,
  SunIcon,
  XIcon,
} from "lucide-react"
import Link from "next/link"
import { usePathname, useRouter } from "next/navigation"
import { useEffect, useState, type ReactNode } from "react"

import { Dot, Kbd } from "@/components/shell/primitives"
import type { ScaleDownStatus } from "@/lib/types"
import { cn } from "@/lib/utils"

interface NavEntry {
  href: string
  label: string
  meta?: string
  icon: typeof ClipboardCheckIcon
}

const PRIMARY_NAV: NavEntry[] = [
  {
    href: "/",
    label: "Review Matrix",
    meta: "36",
    icon: ClipboardCheckIcon,
  },
  {
    href: "/evals",
    label: "Eval Benchmark",
    meta: "50",
    icon: FlaskConicalIcon,
  },
]

const SPECGRAPH_NAV: NavEntry[] = [
  {
    href: "/specgraph",
    label: "Standards Drift CI",
    meta: "700-02",
    icon: GitCompareArrowsIcon,
  },
  {
    href: "/specgraph/evals",
    label: "Drift Benchmark",
    meta: "80",
    icon: NetworkIcon,
  },
]

const CORPUS_NAV: NavEntry[] = [
  {
    href: "/standards",
    label: "Omaha Standards",
    meta: "2024",
    icon: BookOpenCheckIcon,
  },
  {
    href: "/settings",
    label: "ScaleDown & Loop",
    icon: SlidersHorizontalIcon,
  },
]

const ROUTE_TITLES: Record<string, string> = {
  "/": "Submittal Review Matrix",
  "/evals": "Mutation Benchmark & Baselines",
  "/specgraph": "SpecGraph Standards Drift CI",
  "/specgraph/evals": "SpecGraph 80-Pair Drift Benchmark",
  "/standards": "Jurisdiction Requirement Compiler",
  "/settings": "ScaleDown AI & Learning Loop",
}

export function AppShell({ children }: { children: ReactNode }) {
  const pathname = usePathname()
  const router = useRouter()
  const [collapsed, setCollapsed] = useState(false)
  const [mobileOpen, setMobileOpen] = useState(false)
  const [dark, setDark] = useState(() =>
    typeof window !== "undefined" ? window.localStorage.getItem("ec-theme") === "dark" : false,
  )
  const [cmdOpen, setCmdOpen] = useState(false)
  const [cmdQuery, setCmdQuery] = useState("")
  const [sdStatus, setSdStatus] = useState<ScaleDownStatus | null>(null)

  useEffect(() => {
    document.documentElement.classList.toggle("dark", dark)
  }, [dark])

  useEffect(() => {
    let active = true
    fetch("/api/ec/settings/scaledown")
      .then((r) => (r.ok ? r.json() : null))
      .then((data: ScaleDownStatus | null) => {
        if (active && data) setSdStatus(data)
      })
      .catch(() => {})
    return () => {
      active = false
    }
  }, [pathname])

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault()
        setCmdOpen((v) => !v)
      } else if (e.key === "Escape") {
        setCmdOpen(false)
      }
    }
    window.addEventListener("keydown", onKey)
    return () => window.removeEventListener("keydown", onKey)
  }, [])

  const toggleTheme = () => {
    const next = !dark
    setDark(next)
    document.documentElement.classList.toggle("dark", next)
    window.localStorage.setItem("ec-theme", next ? "dark" : "light")
  }

  const currentTitle = ROUTE_TITLES[pathname] ?? "EvidenceComplete"

  const quickCommands = [
    { label: "Open Submittal Review Matrix (Omaha 60%)", href: "/", hint: "Matrix" },
    { label: "Run 50-Case Submittal Mutation Benchmark", href: "/evals", hint: "Evals" },
    { label: "Open SpecGraph Standards Drift CI (Omaha 700-23 → 700-02 & Lincoln)", href: "/specgraph", hint: "SpecGraph" },
    { label: "Open SpecGraph 80-Pair 6-Baseline Drift Benchmark", href: "/specgraph/evals", hint: "CI Evals" },
    { label: "Inspect Omaha Requirement Registry", href: "/standards", hint: "Standards" },
    { label: "Configure ScaleDown API Key (api.scaledown.xyz)", href: "/settings", hint: "API" },
  ].filter((item) => item.label.toLowerCase().includes(cmdQuery.toLowerCase()))

  const renderSidebarBody = (onNavigate?: () => void) => (
    <div className="flex h-full flex-col bg-sidebar text-sidebar-foreground">
      {/* Workspace Brand Block */}
      <div className="border-b border-rule px-3 py-3">
        <div className="flex items-center gap-2.5">
          <span className="inline-flex size-7 shrink-0 items-center justify-center rounded-md bg-ink font-serif text-[15px] font-medium text-paper">
            E
          </span>
          {!collapsed ? (
            <div className="min-w-0 flex-1 leading-tight">
              <p className="truncate text-[13px] font-semibold text-ink">EvidenceComplete</p>
              <p className="truncate font-mono text-[10px] text-ink-3">
                Omaha Public Works · 2024
              </p>
            </div>
          ) : null}
        </div>
      </div>

      {/* Navigation Groups */}
      <nav aria-label="Primary navigation" className="flex-1 space-y-5 overflow-y-auto px-2 py-3">
        <div>
          {!collapsed ? (
            <p className="mb-1.5 px-2 font-mono text-[10px] tracking-[0.08em] text-ink-3 uppercase">
              Review & Audit
            </p>
          ) : null}
          <ul className="space-y-0.5">
            {PRIMARY_NAV.map((item) => {
              const active = pathname === item.href
              return (
                <li key={item.href}>
                  <Link
                    href={item.href}
                    onClick={onNavigate}
                    className={cn(
                      "flex h-8 items-center gap-2.5 rounded-md px-2 text-[13px] transition-colors",
                      active
                        ? "bg-paper-sunken font-medium text-ink"
                        : "text-ink-2 hover:bg-paper-sunken/70 hover:text-ink",
                    )}
                  >
                    <item.icon className="size-4 shrink-0 text-ink-3" strokeWidth={1.75} />
                    {!collapsed ? (
                      <>
                        <span className="flex-1 truncate">{item.label}</span>
                        {item.meta ? (
                          <span className="font-mono text-[10px] text-ink-3 tabular-nums">
                            {item.meta}
                          </span>
                        ) : null}
                      </>
                    ) : null}
                  </Link>
                </li>
              )
            })}
          </ul>
        </div>

        <div>
          {!collapsed ? (
            <p className="mb-1.5 px-2 font-mono text-[10px] tracking-[0.08em] text-ink-3 uppercase">
              SpecGraph Standards CI
            </p>
          ) : null}
          <ul className="space-y-0.5">
            {SPECGRAPH_NAV.map((item) => {
              const active = pathname === item.href
              return (
                <li key={item.href}>
                  <Link
                    href={item.href}
                    onClick={onNavigate}
                    className={cn(
                      "flex h-8 items-center gap-2.5 rounded-md px-2 text-[13px] transition-colors",
                      active
                        ? "bg-paper-sunken font-medium text-ink"
                        : "text-ink-2 hover:bg-paper-sunken/70 hover:text-ink",
                    )}
                  >
                    <item.icon className="size-4 shrink-0 text-signal" strokeWidth={1.75} />
                    {!collapsed ? (
                      <>
                        <span className="flex-1 truncate">{item.label}</span>
                        {item.meta ? (
                          <span className="font-mono text-[10px] text-signal tabular-nums">
                            {item.meta}
                          </span>
                        ) : null}
                      </>
                    ) : null}
                  </Link>
                </li>
              )
            })}
          </ul>
        </div>

        <div>
          {!collapsed ? (
            <p className="mb-1.5 px-2 font-mono text-[10px] tracking-[0.08em] text-ink-3 uppercase">
              Governing Corpus
            </p>
          ) : null}
          <ul className="space-y-0.5">
            {CORPUS_NAV.map((item) => {
              const active = pathname === item.href
              return (
                <li key={item.href}>
                  <Link
                    href={item.href}
                    onClick={onNavigate}
                    className={cn(
                      "flex h-8 items-center gap-2.5 rounded-md px-2 text-[13px] transition-colors",
                      active
                        ? "bg-paper-sunken font-medium text-ink"
                        : "text-ink-2 hover:bg-paper-sunken/70 hover:text-ink",
                    )}
                  >
                    <item.icon className="size-4 shrink-0 text-ink-3" strokeWidth={1.75} />
                    {!collapsed ? (
                      <>
                        <span className="flex-1 truncate">{item.label}</span>
                        {item.meta ? (
                          <span className="font-mono text-[10px] text-ink-3 tabular-nums">
                            {item.meta}
                          </span>
                        ) : null}
                      </>
                    ) : null}
                  </Link>
                </li>
              )
            })}
          </ul>
        </div>

        {!collapsed ? (
          <div className="mx-1 rounded-md border border-rule bg-paper px-3 py-2.5">
            <p className="font-mono text-[10px] tracking-[0.08em] text-ink-3 uppercase">
              Core Invariant
            </p>
            <p className="mt-1 text-xs leading-relaxed text-ink-2">
              Every applicable rule resolves to{" "}
              <span className="font-medium text-ok">Pass</span>,{" "}
              <span className="font-medium text-signal">Fail</span>,{" "}
              <span className="font-medium text-warn">Insufficient</span>,{" "}
              <span className="font-medium text-ink">N/A</span>, or{" "}
              <span className="font-medium text-danger">System Error</span>. Zero silent skips.
            </p>
          </div>
        ) : null}
      </nav>

      {/* Footer Telemetry & Theme */}
      <div className="space-y-1.5 border-t border-rule px-2.5 py-2.5">
        <Link
          href="/settings"
          onClick={onNavigate}
          className="flex items-center gap-2 rounded-md px-2 py-1.5 font-mono text-[11px] text-ink-3 transition-colors hover:bg-paper-sunken hover:text-ink"
        >
          <Dot
            tone={sdStatus?.configured ? "ok" : "warn"}
            live={Boolean(sdStatus?.configured)}
          />
          {!collapsed ? (
            <span className="truncate">
              {sdStatus?.configured
                ? `ScaleDown Live (${sdStatus.masked_key})`
                : "ScaleDown CDM · Local Mode"}
            </span>
          ) : null}
        </Link>

        <div className="flex items-center justify-between px-1">
          {!collapsed ? (
            <span className="flex items-center gap-1.5 font-mono text-[10px] text-ink-3">
              <LayersIcon className="size-3" strokeWidth={1.75} />
              Omaha 60% Roadway
            </span>
          ) : null}
          <button
            type="button"
            onClick={toggleTheme}
            aria-label={dark ? "Switch to light paper theme" : "Switch to dark ink theme"}
            className="inline-flex size-7 items-center justify-center rounded-md text-ink-3 transition-colors hover:bg-paper-sunken hover:text-ink"
          >
            {dark ? <SunIcon className="size-3.5" /> : <MoonIcon className="size-3.5" />}
          </button>
        </div>
      </div>
    </div>
  )

  return (
    <div className="flex min-h-dvh w-full bg-background text-foreground">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 focus:rounded-md focus:bg-ink focus:px-3 focus:py-1.5 focus:text-xs focus:text-paper"
      >
        Skip to main content
      </a>

      {/* Desktop Left Sidebar */}
      <aside
        className={cn(
          "sticky top-0 hidden h-dvh shrink-0 border-r border-rule transition-[width] duration-200 lg:block",
          collapsed ? "w-14" : "w-60",
        )}
      >
        {renderSidebarBody()}
      </aside>

      {/* Mobile Sidebar Overlay */}
      {mobileOpen ? (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div
            className="fixed inset-0 bg-ink/40"
            onClick={() => setMobileOpen(false)}
            aria-hidden
          />
          <div className="relative z-10 h-full w-64 border-r border-rule bg-sidebar">
            {renderSidebarBody(() => setMobileOpen(false))}
          </div>
        </div>
      ) : null}

      {/* Main Column */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-12 shrink-0 items-center gap-2 border-b border-rule bg-background/90 px-3 backdrop-blur-sm sm:px-5">
          <button
            type="button"
            onClick={() => {
              if (window.innerWidth < 1024) setMobileOpen(true)
              else setCollapsed((c) => !c)
            }}
            aria-label="Toggle navigation sidebar"
            className="-ml-1 inline-flex size-8 items-center justify-center rounded-md text-ink-3 transition-colors hover:bg-paper-sunken hover:text-ink"
          >
            <PanelLeftIcon className="size-4" strokeWidth={1.75} />
          </button>
          <span aria-hidden className="h-4 w-px bg-rule" />

          <nav aria-label="Breadcrumb" className="min-w-0 flex-1">
            <ol className="flex min-w-0 items-center gap-1.5 text-[13px]">
              <li className="hidden text-ink-3 sm:block">City of Omaha</li>
              <li aria-hidden className="hidden text-ink-3 sm:block">
                /
              </li>
              <li aria-current="page" className="truncate font-medium text-ink">
                {currentTitle}
              </li>
            </ol>
          </nav>

          <button
            type="button"
            onClick={() => setCmdOpen(true)}
            className="inline-flex h-8 items-center gap-2 rounded-md border border-rule bg-paper-raised pr-1.5 pl-2.5 text-[13px] text-ink-3 transition-colors hover:border-rule-strong hover:text-ink-2 sm:w-64"
          >
            <SearchIcon className="size-3.5" strokeWidth={2} />
            <span className="hidden flex-1 text-left sm:inline">Jump to screen or action…</span>
            <span className="hidden gap-0.5 sm:flex">
              <Kbd>⌘</Kbd>
              <Kbd>K</Kbd>
            </span>
          </button>
        </header>

        <main id="main-content" className="flex min-h-0 flex-1 flex-col">
          {children}
        </main>
      </div>

      {/* Command Palette Modal */}
      {cmdOpen ? (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Quick navigation"
          className="fixed inset-0 z-50 flex items-start justify-center bg-ink/35 px-4 pt-24"
          onClick={() => setCmdOpen(false)}
        >
          <div
            className="w-full max-w-lg overflow-hidden rounded-lg border border-rule bg-paper-raised shadow-[0_18px_44px_-18px_rgb(21_20_18/0.4)]"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center gap-2 border-b border-rule px-3.5 py-2.5">
              <SearchIcon className="size-4 text-ink-3" strokeWidth={1.75} />
              <input
                type="text"
                autoFocus
                value={cmdQuery}
                onChange={(e) => setCmdQuery(e.target.value)}
                placeholder="Type a view, benchmark, or standard…"
                aria-label="Filter commands"
                className="flex-1 bg-transparent text-[13px] text-ink outline-none placeholder:text-ink-3"
              />
              <button
                type="button"
                onClick={() => setCmdOpen(false)}
                aria-label="Close command menu"
                className="inline-flex size-6 items-center justify-center rounded text-ink-3 hover:bg-paper-sunken hover:text-ink"
              >
                <XIcon className="size-3.5" />
              </button>
            </div>
            <ul className="divide-y divide-rule py-1">
              {quickCommands.map((cmd) => (
                <li key={cmd.href}>
                  <button
                    type="button"
                    onClick={() => {
                      setCmdOpen(false)
                      setCmdQuery("")
                      router.push(cmd.href)
                    }}
                    className="flex w-full items-center justify-between px-4 py-2.5 text-left text-[13px] text-ink-2 transition-colors hover:bg-paper-sunken hover:text-ink"
                  >
                    <span>{cmd.label}</span>
                    <span className="font-mono text-[10px] tracking-[0.06em] text-ink-3 uppercase">
                      {cmd.hint}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          </div>
        </div>
      ) : null}
    </div>
  )
}
