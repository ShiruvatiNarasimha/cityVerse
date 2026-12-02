import { Suspense } from "react"

import { SpecGraphEvalsView } from "@/components/specgraph/specgraph-evals-view"

export default function SpecGraphEvalsPage() {
  return (
    <Suspense
      fallback={
        <div className="p-8 font-mono text-xs text-ink-3">
          Loading SpecGraph 80-pair benchmark…
        </div>
      }
    >
      <SpecGraphEvalsView />
    </Suspense>
  )
}
