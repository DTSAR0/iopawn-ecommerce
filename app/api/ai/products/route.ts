import { NextRequest, NextResponse } from "next/server"
import { Prisma } from "@prisma/client"
import { db } from "@/lib/prisma"

export const dynamic = "force-dynamic"

// Bounded public catalogue contract. Prices and stock are read from Prisma on each request.
export async function GET(request: NextRequest) {
  const params = request.nextUrl.searchParams
  const limit = Number(params.get("limit") ?? "50")
  const minPrice = params.has("min_price_cents") ? Number(params.get("min_price_cents")) : undefined
  const maxPrice = params.has("max_price_cents") ? Number(params.get("max_price_cents")) : undefined
  const query = params.get("query")?.trim()
  const category = params.get("category")?.trim()
  const cursor = params.get("cursor")?.trim()
  if (!Number.isInteger(limit) || limit < 1 || limit > 100 ||
      [minPrice, maxPrice].some((value) => value !== undefined && (!Number.isSafeInteger(value) || value < 0)) ||
      (minPrice !== undefined && maxPrice !== undefined && minPrice > maxPrice) ||
      (query?.length ?? 0) > 200 || (category?.length ?? 0) > 100 || (cursor?.length ?? 0) > 100) {
    return NextResponse.json({ error: "Invalid catalogue filter" }, { status: 400 })
  }

  const where: Prisma.ProductWhereInput = {
    ...(minPrice !== undefined || maxPrice !== undefined ? { priceCents: { gte: minPrice, lte: maxPrice } } : {}),
    ...(category ? { category: { name: { equals: category, mode: "insensitive" } } } : {}),
    ...(query ? { OR: [
      { name: { contains: query, mode: "insensitive" } },
      { description: { contains: query, mode: "insensitive" } },
    ] } : {}),
  }
  try {
    const rows = await db.product.findMany({
      where,
      select: { id: true, slug: true, name: true, description: true, priceCents: true, stockQuantity: true, featured: true, updatedAt: true, category: { select: { name: true } } },
      orderBy: { id: "asc" },
      take: limit + 1,
      ...(cursor ? { cursor: { id: cursor }, skip: 1 } : {}),
    })
    const hasMore = rows.length > limit
    const items = rows.slice(0, limit)
    return NextResponse.json({ items, next_cursor: hasMore ? items[items.length - 1].id : null }, { headers: { "Cache-Control": "no-store" } })
  } catch {
    return NextResponse.json({ error: "Catalogue unavailable" }, { status: 503 })
  }
}
