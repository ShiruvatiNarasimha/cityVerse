import { Suspense } from "react"

import { ReviewWorkspace } from "@/components/review/review-workspace"

export default function HomePage() {
  return (
    <Suspense
      fallback={
        <div className="p-8 font-mono text-xs text-ink-3">
          Loading EvidenceComplete review matrix…
        </div>
      }
    >
      <ReviewWorkspace />
    </Suspense>
  )
}
