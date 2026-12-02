import { Suspense } from "react"

import { StandardsView } from "@/components/standards/standards-view"

export default function StandardsPage() {
  return (
    <Suspense
      fallback={
        <div className="p-8 font-mono text-xs text-ink-3">
          Loading Omaha requirement registry…
        </div>
      }
    >
      <StandardsView />
    </Suspense>
  )
}
