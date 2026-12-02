import { Suspense } from "react"

import { SettingsView } from "@/components/settings/settings-view"

export default function SettingsPage() {
  return (
    <Suspense
      fallback={
        <div className="p-8 font-mono text-xs text-ink-3">
          Loading ScaleDown configuration…
        </div>
      }
    >
      <SettingsView />
    </Suspense>
  )
}
