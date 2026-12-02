import type { ComponentProps, ReactNode } from "react"

import type { VerdictState } from "@/lib/types"
import { cn } from "@/lib/utils"

export function PageBody({
  className,
  wide = true,
  ...props
}: ComponentProps<"div"> & { wide?: boolean }) {
  return (
    <div
      className={cn(
        "mx-auto w-full px-4 pt-6 pb-16 sm:px-6 lg:px-8 lg:pt-8",
        wide ? "max-w-[1440px]" : "max-w-[1160px]",
        className,
      )}
      {...props}
    />
  )
}

export function PageHeader({
  title,
  description,
  eyebrow,
  actions,
  className,
}: {
  title: ReactNode
  description?: ReactNode
  eyebrow?: ReactNode
  actions?: ReactNode
  className?: string
}) {
  return (
    <div
      className={cn("flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between", className)}
    >
      <div className="min-w-0">
        {eyebrow ? (
          <p className="mb-2 font-mono text-[11px] tracking-[0.08em] text-ink-3 uppercase">
            {eyebrow}
          </p>
        ) : null}
        <h1 className="font-serif text-[1.75rem] leading-[1.1] tracking-[-0.015em] text-ink sm:text-[2rem]">
          {title}
        </h1>
        {description ? (
          <p className="mt-2 max-w-[66ch] text-[14px] leading-relaxed text-ink-2">{description}</p>
        ) : null}
      </div>
      {actions ? <div className="flex shrink-0 flex-wrap items-center gap-2">{actions}</div> : null}
    </div>
  )
}

export function MonoLabel({ className, ...props }: ComponentProps<"p">) {
  return (
    <p
      className={cn("font-mono text-[11px] tracking-[0.08em] text-ink-3 uppercase", className)}
      {...props}
    />
  )
}

export function Panel({ className, ...props }: ComponentProps<"section">) {
  return (
    <section
      className={cn("rounded-lg border border-rule bg-paper-raised text-sm text-ink", className)}
      {...props}
    />
  )
}

export function PanelHeader({
  title,
  meta,
  action,
  className,
}: {
  title: ReactNode
  meta?: ReactNode
  action?: ReactNode
  className?: string
}) {
  return (
    <div
      className={cn(
        "flex min-h-11 items-center justify-between gap-3 border-b border-rule px-4 py-2",
        className,
      )}
    >
      <div className="flex min-w-0 items-baseline gap-2.5">
        <h2 className="truncate text-[13px] font-semibold text-ink">{title}</h2>
        {meta ? <span className="truncate font-mono text-[11px] text-ink-3 tabular-nums">{meta}</span> : null}
      </div>
      {action ? <div className="flex shrink-0 items-center gap-1.5">{action}</div> : null}
    </div>
  )
}

export type PillTone = "neutral" | "signal" | "ok" | "warn" | "danger" | "ink" | "muted"

export function Pill({
  children,
  tone = "neutral",
  className,
}: {
  children: ReactNode
  tone?: PillTone
  className?: string
}) {
  return (
    <span
      className={cn(
        "inline-flex h-5 shrink-0 items-center gap-1 rounded-full border px-2 font-mono text-[10px] tracking-[0.05em] whitespace-nowrap uppercase tabular-nums",
        tone === "neutral" && "border-rule-strong text-ink-3",
        tone === "muted" && "border-transparent bg-paper-sunken text-ink-3",
        tone === "signal" && "border-transparent bg-signal-soft text-signal",
        tone === "ok" && "border-ok/35 bg-ok/10 text-ok",
        tone === "warn" && "border-warn/35 bg-warn/10 text-warn",
        tone === "danger" && "border-danger/35 bg-danger/10 text-danger",
        tone === "ink" && "border-transparent bg-ink text-paper",
        className,
      )}
    >
      {children}
    </span>
  )
}

export function VerdictPill({ verdict }: { verdict: VerdictState }) {
  switch (verdict) {
    case "SUPPORTED_PASS":
      return <Pill tone="ok">Pass</Pill>
    case "SUPPORTED_FAIL":
      return <Pill tone="signal">Fail</Pill>
    case "INSUFFICIENT_EVIDENCE":
      return <Pill tone="warn">Needs Evidence</Pill>
    case "NOT_APPLICABLE":
      return <Pill tone="muted">N/A</Pill>
    case "UNRESOLVED_SYSTEM_ERROR":
      return <Pill tone="danger">System Unresolved</Pill>
  }
}

export function Dot({
  tone = "ok",
  live = false,
  className,
}: {
  tone?: "ok" | "signal" | "warn" | "muted" | "ink"
  live?: boolean
  className?: string
}) {
  return (
    <span
      aria-hidden
      className={cn(
        "inline-block size-1.5 shrink-0 rounded-full",
        tone === "ok" && "bg-ok text-ok",
        tone === "signal" && "bg-signal text-signal",
        tone === "warn" && "bg-warn text-warn",
        tone === "muted" && "bg-rule-strong text-rule-strong",
        tone === "ink" && "bg-ink text-ink",
        live && "live-dot",
        className,
      )}
    />
  )
}

export function Kbd({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <kbd
      className={cn(
        "inline-flex h-5 min-w-5 items-center justify-center rounded border border-rule-strong bg-paper px-1 font-mono text-[10px] text-ink-3",
        className,
      )}
    >
      {children}
    </kbd>
  )
}

export function StatCell({
  label,
  value,
  note,
  tone = "default",
}: {
  label: string
  value: ReactNode
  note?: ReactNode
  tone?: "default" | "signal" | "ok" | "warn"
}) {
  return (
    <div className="flex min-w-0 flex-col justify-between gap-2 bg-paper-raised px-4 py-3.5">
      <p className="font-mono text-[10px] tracking-[0.08em] text-ink-3 uppercase">{label}</p>
      <div>
        <p
          className={cn(
            "text-[1.5rem] leading-none font-semibold tracking-[-0.02em] tabular-nums",
            tone === "default" && "text-ink",
            tone === "signal" && "text-signal",
            tone === "ok" && "text-ok",
            tone === "warn" && "text-warn",
          )}
        >
          {value}
        </p>
        {note ? <p className="mt-1.5 truncate text-xs text-ink-3">{note}</p> : null}
      </div>
    </div>
  )
}

export function BarList({
  items,
  format = (n) => `${(n * 100).toFixed(1)}%`,
  color = "var(--viz-1)",
  max = 1,
}: {
  items: { label: string; value: number; detail?: string; highlight?: boolean }[]
  format?: (n: number) => string
  color?: string
  max?: number
}) {
  const top = Math.max(max, ...items.map((i) => i.value), 0.001)
  return (
    <ul className="space-y-2.5">
      {items.map((item) => (
        <li
          key={item.label}
          className="grid grid-cols-[minmax(0,11rem)_minmax(0,1fr)] items-center gap-3 text-xs"
        >
          <span
            className={cn(
              "truncate",
              item.highlight ? "font-semibold text-ink" : "text-ink-2",
            )}
            title={item.label}
          >
            {item.label}
          </span>
          <span className="flex min-w-0 items-center gap-2.5">
            <span className="h-2 flex-1 overflow-hidden rounded-full bg-paper-sunken">
              <span
                className="block h-full rounded-full transition-[width] duration-300"
                style={{
                  width: `${Math.max(2, (item.value / top) * 100)}%`,
                  background: item.highlight ? "var(--signal)" : color,
                }}
              />
            </span>
            <span className="w-14 shrink-0 text-right font-mono text-[11px] font-medium text-ink tabular-nums">
              {format(item.value)}
            </span>
            {item.detail ? (
              <span className="hidden truncate font-mono text-[10px] text-ink-3 sm:inline">
                {item.detail}
              </span>
            ) : null}
          </span>
        </li>
      ))}
    </ul>
  )
}
