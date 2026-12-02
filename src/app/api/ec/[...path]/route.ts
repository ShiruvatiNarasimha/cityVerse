import type { NextRequest } from "next/server"

export const maxDuration = 60

function resolveBackendUrl(): string {
  const raw = (
    process.env.EVIDENCE_BACKEND_URL ||
    process.env.NEXT_PUBLIC_API_URL ||
    "http://127.0.0.1:8000"
  ).trim()

  const withProtocol = /^https?:\/\//i.test(raw) ? raw : `https://${raw}`
  return withProtocol.replace(/\/+$/, "").replace(/\/api$/i, "")
}

async function proxyToBackend(
  request: NextRequest,
  context: { params: Promise<{ path: string[] }> },
) {
  const backendUrl = resolveBackendUrl()
  const { path } = await context.params
  const joined = path.join("/")
  const search = request.nextUrl.search
  const targetUrl = `${backendUrl}/api/${joined}${search}`

  const headers = new Headers()
  const contentType = request.headers.get("content-type")
  if (contentType) {
    headers.set("content-type", contentType)
  }
  const accept = request.headers.get("accept")
  if (accept) {
    headers.set("accept", accept)
  }

  const init: RequestInit = {
    method: request.method,
    headers,
    cache: "no-store",
  }

  if (request.method !== "GET" && request.method !== "HEAD") {
    const buf = await request.arrayBuffer()
    if (buf.byteLength > 0) {
      init.body = buf
    }
  }

  try {
    const upstream = await fetch(targetUrl, init)
    const outHeaders = new Headers()
    const upstreamType = upstream.headers.get("content-type")
    if (upstreamType) outHeaders.set("content-type", upstreamType)
    const disposition = upstream.headers.get("content-disposition")
    if (disposition) outHeaders.set("content-disposition", disposition)

    return new Response(upstream.body, {
      status: upstream.status,
      headers: outHeaders,
    })
  } catch (err) {
    return Response.json(
      {
        detail: `EvidenceComplete Python backend unreachable at ${backendUrl} (${String(err)}).`,
      },
      { status: 502 },
    )
  }
}

export async function GET(
  request: NextRequest,
  context: { params: Promise<{ path: string[] }> },
) {
  return proxyToBackend(request, context)
}

export async function POST(
  request: NextRequest,
  context: { params: Promise<{ path: string[] }> },
) {
  return proxyToBackend(request, context)
}

export async function PUT(
  request: NextRequest,
  context: { params: Promise<{ path: string[] }> },
) {
  return proxyToBackend(request, context)
}

export async function DELETE(
  request: NextRequest,
  context: { params: Promise<{ path: string[] }> },
) {
  return proxyToBackend(request, context)
}
