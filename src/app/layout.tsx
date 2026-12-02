import type { Metadata, Viewport } from "next"
import { Archivo, IBM_Plex_Mono, Newsreader } from "next/font/google"
import { Suspense } from "react"

import { AppShell } from "@/components/shell/app-shell"
import { TooltipProvider } from "@/components/ui/tooltip"

import "./globals.css"

const sans = Archivo({
  subsets: ["latin"],
  variable: "--font-archivo",
  display: "swap",
})

const serif = Newsreader({
  subsets: ["latin"],
  style: ["normal", "italic"],
  variable: "--font-newsreader",
  display: "swap",
})

const mono = IBM_Plex_Mono({
  subsets: ["latin"],
  weight: ["400", "500"],
  variable: "--font-plex-mono",
  display: "swap",
})

export const metadata: Metadata = {
  title: {
    default: "EvidenceComplete — Municipal Plan Review Reliability Engine",
    template: "%s · EvidenceComplete",
  },
  description:
    "Version-aware, multimodal municipal compliance engine that compiles jurisdiction standards into atomic rules, cites drawing and report evidence, enforces calibrated abstention, and proves zero silent skips.",
}

export const viewport: Viewport = {
  themeColor: "#f8f7f4",
  colorScheme: "light dark",
}

export default function RootLayout({
  children,
}: {
  children: React.ReactNode
}) {
  return (
    <html
      lang="en"
      data-scroll-behavior="smooth"
      className={`${sans.variable} ${serif.variable} ${mono.variable}`}
      suppressHydrationWarning
    >
      <body className="min-h-dvh font-sans antialiased">
        <TooltipProvider>
          <Suspense fallback={<div className="min-h-dvh bg-background" />}>
            <AppShell>{children}</AppShell>
          </Suspense>
        </TooltipProvider>
      </body>
    </html>
  )
}
