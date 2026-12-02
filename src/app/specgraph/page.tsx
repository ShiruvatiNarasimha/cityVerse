import { Suspense } from "react"

import { SpecGraphView } from "@/components/specgraph/specgraph-view"

export default function SpecGraphPage() {
  return (
    <Suspense
      fallback={
        <div className="p-8 font-mono text-xs text-ink-3">
          Loading SpecGraph Standards Drift CI…
        </div>
      }
    >
      <SpecGraphView />
    </Suspense>
  )
}
