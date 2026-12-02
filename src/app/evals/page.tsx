import { Suspense } from "react"

import { EvalsView } from "@/components/evals/evals-view"

export default function EvalsPage() {
  return (
    <Suspense
      fallback={
        <div className="p-8 font-mono text-xs text-ink-3">
          Loading evaluation benchmark…
        </div>
      }
    >
      <EvalsView />
    </Suspense>
  )
}
