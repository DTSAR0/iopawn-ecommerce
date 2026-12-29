import { NextRequest, NextResponse } from "next/server"
import { db } from "@/lib/prisma"

export const dynamic = "force-dynamic"

export async function GET(_request: NextRequest, context: { params: Promise<{ id: string }> }) {
  const { id } = await context.params
  if (!id || id.length > 100) return NextResponse.json({ error: "Invalid product ID" }, { status: 400 })
  try {
    const product = await db.product.findUnique({
      where: { id },
      select: { id: true, slug: true, name: true, description: true, priceCents: true, stockQuantity: true, featured: true, updatedAt: true, category: { select: { name: true } } },
    })
    return product ? NextResponse.json(product, { headers: { "Cache-Control": "no-store" } }) : NextResponse.json({ error: "Product not found" }, { status: 404 })
  } catch {
    return NextResponse.json({ error: "Catalogue unavailable" }, { status: 503 })
  }
}
