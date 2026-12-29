import { createHmac, randomBytes, randomUUID, timingSafeEqual } from "node:crypto"
import { NextRequest, NextResponse } from "next/server"

const secret = process.env.AI_SESSION_SECRET || randomBytes(32).toString("hex")

function sessionFromCookie(value: string | undefined): string | undefined {
  if (!value) return undefined
  const [id, signature] = value.split(".")
  if (!id || !signature || !/^[0-9a-f-]{36}$/.test(id) || !/^[0-9a-f]{64}$/.test(signature)) return undefined
  const expected = createHmac("sha256", secret).update(id).digest("hex")
  return timingSafeEqual(Buffer.from(signature), Buffer.from(expected)) ? id : undefined
}

export async function POST(request: NextRequest) {
  const origin = request.headers.get("origin")
  const expectedOrigin = process.env.NEXT_PUBLIC_SITE_URL ? new URL(process.env.NEXT_PUBLIC_SITE_URL).origin : request.nextUrl.origin
  if (origin && origin !== expectedOrigin) {
    return NextResponse.json({ error: "Invalid origin" }, { status: 403 })
  }
  if (Number(request.headers.get("content-length") ?? "0") > 16384) {
    return NextResponse.json({ error: "Request too large" }, { status: 413 })
  }
  let body: unknown
  try {
    body = await request.json()
  } catch {
    return NextResponse.json({ error: "Invalid request" }, { status: 400 })
  }
  const message = body && typeof body === "object" ? (body as Record<string, unknown>).message : undefined
  const language = body && typeof body === "object" ? (body as Record<string, unknown>).language : undefined
  if (typeof message !== "string" || !message.trim() || message.length > 2000 || (language !== undefined && !["en", "pl", "uk"].includes(String(language)))) {
    return NextResponse.json({ error: "Invalid message or language" }, { status: 400 })
  }

  const existingId = sessionFromCookie(request.cookies.get("iopawn_ai_session")?.value)
  const sessionId = existingId ?? randomUUID()
  const baseUrl = process.env.AI_SERVICE_URL ?? "http://localhost:8000"
  let response: NextResponse
  try {
    const upstream = await fetch(`${baseUrl}/api/v1/chat`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...(process.env.AI_INTERNAL_TOKEN ? { "x-iopawn-ai-token": process.env.AI_INTERNAL_TOKEN } : {}) },
      body: JSON.stringify({ message: message.trim(), session_id: sessionId, language: language ?? "en" }),
      cache: "no-store",
      signal: AbortSignal.timeout(20000),
    })
    if (!upstream.ok) {
      response = NextResponse.json({ error: upstream.status === 429 ? "Please wait before sending another message." : "The assistant is unavailable. Please try again later." }, { status: upstream.status === 429 ? 429 : 503 })
    } else {
      response = NextResponse.json(await upstream.json())
    }
  } catch {
    response = NextResponse.json({ error: "The assistant is unavailable. Please try again later." }, { status: 503 })
  }
  const signature = createHmac("sha256", secret).update(sessionId).digest("hex")
  response.cookies.set("iopawn_ai_session", `${sessionId}.${signature}`, { httpOnly: true, sameSite: "lax", secure: process.env.NODE_ENV === "production", path: "/api/ai", maxAge: 1800 })
  return response
}
