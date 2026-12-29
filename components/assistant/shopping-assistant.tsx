"use client"

import { FormEvent, useEffect, useRef, useState } from "react"
import Link from "next/link"
import { MessageCircle, Send, X } from "lucide-react"

type Product = { id: string; name: string; description: string | null; category: string; price_cents: number; currency: string; url: string; stock_quantity: number }
type Source = { title: string; url: string; excerpt: string }
type Reply = { message: string; intent: string; products: Product[]; sources: Source[] }
type Entry = { role: "user" | "assistant"; text: string; intent?: string; products?: Product[]; sources?: Source[] }

const prompts = ["Help me find a gift", "Find rings under $100", "Recommend something minimalist", "Compare two products"]

export function ShoppingAssistant() {
  const [open, setOpen] = useState(false)
  const [input, setInput] = useState("")
  const [messages, setMessages] = useState<Entry[]>([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState("")
  const [failedMessage, setFailedMessage] = useState("")
  const [language, setLanguage] = useState<"en" | "pl" | "uk">("en")
  const abortRef = useRef<AbortController | null>(null)
  const inputRef = useRef<HTMLInputElement>(null)

  useEffect(() => { if (open) inputRef.current?.focus() }, [open])

  async function send(message: string, retry = false) {
    if (!message.trim() || loading) return
    if (!retry) setMessages((current) => [...current, { role: "user", text: message.trim() }])
    setInput("")
    setError("")
    setFailedMessage("")
    setLoading(true)
    const controller = new AbortController()
    abortRef.current = controller
    try {
      const response = await fetch("/api/ai/chat", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ message: message.trim(), language }), signal: controller.signal })
      const data = await response.json()
      if (!response.ok) throw new Error(data.error || "The assistant is unavailable")
      const reply = data as Reply
      setMessages((current) => [...current, { role: "assistant", text: reply.message, intent: reply.intent, products: reply.products, sources: reply.sources }])
    } catch (cause) {
      setError(cause instanceof Error && cause.name === "AbortError" ? "Request cancelled" : cause instanceof Error ? cause.message : "The assistant is unavailable")
      setFailedMessage(message)
    } finally {
      setLoading(false)
      abortRef.current = null
    }
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    void send(input)
  }

  return (
    <div className="fixed bottom-4 right-4 z-50 sm:bottom-6 sm:right-6">
      {open && (
        <section aria-label="Shopping assistant" className="mb-3 flex h-[min(70vh,520px)] w-[min(calc(100vw-2rem),380px)] flex-col overflow-hidden rounded-2xl border border-silver-200 bg-white shadow-silver-lg">
          <header className="flex items-center justify-between border-b border-silver-200 px-4 py-3">
            <div><h2 className="font-medium text-silver-900">Shopping assistant</h2><p className="text-xs text-silver-600">Browse the current collection</p></div>
            <select aria-label="Assistant language" value={language} onChange={(event) => setLanguage(event.target.value as "en" | "pl" | "uk")} className="rounded border border-silver-200 bg-white p-1 text-xs"><option value="en">EN</option><option value="pl">PL</option><option value="uk">UK</option></select>
            <button aria-label="Close assistant" onClick={() => setOpen(false)} className="rounded p-2 hover:bg-silver-100"><X size={18} /></button>
          </header>
          <div aria-live="polite" className="flex-1 space-y-3 overflow-y-auto p-4 text-sm">
            {messages.length === 0 && <><p className="text-silver-600">What are you looking for?</p><div className="flex flex-wrap gap-2">{prompts.map((prompt) => <button key={prompt} onClick={() => void send(prompt)} className="rounded-full border border-silver-200 px-3 py-1.5 text-left hover:bg-silver-50">{prompt}</button>)}</div></>}
            {messages.map((entry, index) => <div key={index} className={entry.role === "user" ? "ml-8 rounded-xl bg-primary p-3 text-white" : "mr-5 rounded-xl bg-silver-50 p-3 text-silver-900"}>
              <p>{entry.text}</p>
              <div className={entry.intent === "product_comparison" ? "grid grid-cols-2 gap-2" : ""}>{entry.products?.map((product) => <Link key={product.id} href={product.url} className="mt-2 block rounded-lg border border-silver-200 bg-white p-2 hover:border-primary"><span className="block font-medium">{product.name}</span><span className="block text-xs text-silver-600">{product.category}</span><span className="block">{new Intl.NumberFormat("en-US", { style: "currency", currency: product.currency }).format(product.price_cents / 100)}</span><span className="block text-xs text-silver-600">{product.stock_quantity > 0 ? "In stock" : "Out of stock"}</span>{entry.intent === "product_comparison" && product.description && <span className="mt-1 block text-xs text-silver-600">{product.description}</span>}</Link>)}</div>
              {entry.sources?.map((source) => <Link key={source.url} href={source.url} className="mt-2 block text-primary underline">Source: {source.title}</Link>)}
            </div>)}
            {loading && <div role="status" className="flex items-center gap-2 text-silver-600"><span>Searching…</span><button onClick={() => abortRef.current?.abort()} className="underline">Cancel</button></div>}
            {error && <div role="alert" className="text-red-600">{error} {failedMessage && <button onClick={() => void send(failedMessage, true)} className="underline">Retry</button>}</div>}
          </div>
          <form onSubmit={submit} className="flex gap-2 border-t border-silver-200 p-3">
            <input ref={inputRef} aria-label="Message to shopping assistant" value={input} onChange={(event) => setInput(event.target.value)} maxLength={2000} placeholder="Ask about products…" className="min-w-0 flex-1 rounded-lg border border-silver-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary" />
            <button aria-label="Send message" disabled={loading || !input.trim()} className="rounded-lg bg-primary p-2 text-white disabled:opacity-50"><Send size={18} /></button>
          </form>
        </section>
      )}
      <button aria-label={open ? "Close shopping assistant" : "Open shopping assistant"} aria-expanded={open} onClick={() => setOpen(!open)} className="ml-auto flex items-center gap-2 rounded-full bg-primary px-4 py-3 text-white shadow-silver-lg hover:opacity-90"><MessageCircle size={20} /><span>Ask IOPAWN</span></button>
    </div>
  )
}
