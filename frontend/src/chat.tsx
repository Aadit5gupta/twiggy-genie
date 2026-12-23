import { useEffect, useRef, useState, type FormEvent } from 'react'
import {
  ArrowRight, ArrowUp, Banknote, Check, ChevronDown, Clock3, Flame, Leaf, Loader2,
  ShieldCheck, Sparkles, Utensils, Zap,
} from 'lucide-react'
import { money, type ChatAction, type ChatState, type Dish, type Order, type Preview, type ToolEvent } from './api'
import { DishCard, type BasketConstraints } from './commerce'
import { Notice } from './ui'
import { ReadReply, VoiceInput } from './voice'
import dinner from './dinner-banner.jpg'

export type Turn = {
  id: string
  request: string
  reply: string
  tools: ToolEvent[]
  error?: string
  order?: Order
}

export type Conversation = {
  id: string
  title: string
  turns: Turn[]
  preview?: Preview
  state?: ChatState
}

const suggestions = [
  { icon: Leaf, title: 'Vegetarian picks', prompt: 'Find me a vegetarian dinner under ₹300.' },
  { icon: Clock3, title: 'Ready in 30 min', prompt: 'What can I get delivered in 30 minutes?' },
  { icon: Flame, title: 'Something spicy', prompt: 'Find something spicy that fits my preferences.' },
]

const toolLabels: Record<string, string> = {
  search_restaurants: 'Search restaurants',
  get_menu: 'Check menu',
  add_to_cart: 'Add to cart',
  view_cart: 'Check cart',
  preview_order: 'Prepare order preview',
  place_order: 'Place confirmed order',
  track_order: 'Track order',
  cancel_order: 'Cancel order',
  update_cart_item: 'Update quantity',
  remove_from_cart: 'Remove item',
  clear_cart: 'Clear cart',
  approve_high_total: 'Approve order total',
  approve_high_value_order: 'Approve order total',
}

export function Chat({ conversation, draft, busy, setDraft, send, add, openOrder, signedIn }: {
  conversation: Conversation
  draft: string
  busy: boolean
  setDraft: (draft: string) => void
  send: (message: string, action?: ChatAction, previewRef?: string) => void
  add: (dishId: string, constraints?: BasketConstraints) => void
  openOrder: (orderId: string) => void
  signedIn: boolean
}) {
  const bottom = useRef<HTMLDivElement>(null)
  const composer = useRef<HTMLTextAreaElement>(null)
  const { turns, preview, state } = conversation
  const [voiceStatus, setVoiceStatus] = useState('')

  useEffect(() => {
    if (turns.length) bottom.current?.scrollIntoView({ block: 'nearest' })
  }, [turns, preview, state])

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!busy && draft.trim()) { setVoiceStatus(''); send(draft.trim()) }
  }

  return (
    <section className="chat" aria-label="Genie conversation">
      <div className="chat-scroll">
        {!turns.length ? (
          <section className="welcome">
            <div className="welcome-hero">
              <div className="welcome-copy">
                <h1>What are you<br />craving today?</h1>
                <p>Tell Genie what sounds good and what to leave out. Discover meals that fit your taste, time and budget.</p>
              </div>
              <img className="welcome-photo" src={dinner} alt="" />
            </div>
            <div className="suggestions">
              <h2>Try asking Genie</h2>
              <div className="suggestion-grid">
                {suggestions.map(({ icon: Icon, title, prompt }) => (
                  <button className="suggestion" key={title} onClick={() => { setDraft(prompt); composer.current?.focus() }}>
                    <span className="suggestion-icon"><Icon size={18} /></span>
                    <span className="suggestion-text"><strong>{title}</strong><span className="suggestion-prompt">{prompt}</span></span>
                    <ArrowRight className="suggestion-arrow" size={16} />
                  </button>
                ))}
              </div>
            </div>
          </section>
        ) : (
          <div className="transcript" aria-live="polite" aria-relevant="additions text">
            {turns.map((turn, index) => <ChatTurn key={turn.id} turn={turn} pending={busy && index === turns.length - 1} add={add} disabled={busy} openOrder={openOrder} />)}
            {preview && (state === 'AWAITING_CONFIRMATION' || state === 'AWAITING_EXTRA_APPROVAL') && <OrderPreview preview={preview} state={state} busy={busy} send={send} />}
            {state === 'AWAITING_CANCELLATION' && <div className="notice cancel-prompt"><span>Confirm cancellation of the order Genie identified.</span><button className="button button-secondary" disabled={busy} onClick={() => send('Confirm cancellation', 'confirm_cancel')}>Confirm cancellation</button></div>}
          </div>
        )}
        <div ref={bottom} />
      </div>
      <div className="composer-wrap">
        <form className="composer" onSubmit={submit}>
          <span className="composer-icon"><Sparkles size={19} /></span>
          <textarea ref={composer} rows={1} value={draft} onChange={(event) => setDraft(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
                event.preventDefault()
                if (!busy && draft.trim()) { setVoiceStatus(''); send(draft.trim()) }
              }
            }}
            aria-label="Message Genie" placeholder="Ask about a meal…" maxLength={2400} />
          {signedIn && <VoiceInput disabled={busy} onStatus={setVoiceStatus} onTranscript={(transcript) => {
            const current = composer.current?.value.trim()
            setDraft([current, transcript].filter(Boolean).join(' ').slice(0, 2400))
            composer.current?.focus()
          }} />}
          <button className="send-button" type="submit" disabled={busy || !draft.trim()} aria-label="Send message">{busy ? <Loader2 size={19} className="spin" /> : <ArrowUp size={21} />}</button>
        </form>
        {voiceStatus && <p role="status" className="voice-status">{voiceStatus}</p>}
        <p className="composer-note"><ShieldCheck size={14} /> {signedIn ? 'You’ll review and confirm before any simulated order is placed.' : 'Sign in to chat with Genie and build your cart.'}</p>
      </div>
    </section>
  )
}

function ChatTurn({ turn, pending, add, disabled, openOrder }: {
  turn: Turn; pending: boolean; add: (dishId: string, constraints?: BasketConstraints) => void
  disabled: boolean; openOrder: (orderId: string) => void
}) {
  const completedCheckout = turn.tools.some((tool) => tool.status === 'completed'
    && ['add_to_cart', 'update_cart_item', 'replace_cart_item', 'preview_order'].includes(tool.name))
  const reply = turn.reply.normalize('NFKC').toLowerCase()
  const recommendations = completedCheckout || pending || turn.error ? [] : turn.tools.flatMap((tool) => {
    if (tool.name !== 'search_restaurants' || tool.status !== 'completed') return []
    const result = tool.output as { restaurants?: { name: string; matching_dishes?: Dish[] }[] } | undefined
    const constraints = Object.fromEntries(Object.entries(tool.input ?? {}).filter(([key]) => basketFilterKeys.has(key))) as BasketConstraints
    return (result?.restaurants ?? []).flatMap((restaurant) => (restaurant.matching_dishes ?? [])
      .filter((dish) => dish.id && reply.includes(dish.name.normalize('NFKC').toLowerCase()))
      .map((dish) => ({ dish, restaurant: restaurant.name, constraints })))
  })
  const unique = recommendations.filter((candidate, index) =>
    recommendations.findIndex(({ dish }) => dish.id === candidate.dish.id) === index,
  ).slice(0, 3)
  return (
    <article className="turn">
      <p className="user-message">{turn.request}</p>
      <div className="genie-message">
        <span className="genie-avatar" aria-hidden><Sparkles size={19} /></span>
        <div className="genie-content">
          <strong className="genie-name">Genie</strong>
          {!!turn.tools.length && <ToolActivity tools={turn.tools} />}
          {turn.reply && <div className="reply">{turn.reply}</div>}
          {turn.reply && !pending && !turn.error && <ReadReply text={turn.reply} />}
          {turn.error && turn.error !== turn.reply && <Notice>{turn.error}</Notice>}
          {!turn.reply && !turn.error && pending && <p className="loading-line"><Loader2 size={15} className="spin" /> Genie is working…</p>}
          {unique.length > 0 && !pending && !turn.error && <div className="dish-grid chat-dishes">
            {unique.map(({ dish, restaurant, constraints }) => <DishCard key={dish.id} dish={dish} restaurant={restaurant} onAdd={() => add(dish.id, constraints)} disabled={disabled} />)}
          </div>}
          {turn.order && <button className="button button-secondary order-link" onClick={() => openOrder(turn.order!.order_id)}><Check size={16} /> View order <ArrowRight size={17} /></button>}
        </div>
      </div>
    </article>
  )
}

const basketFilterKeys = new Set(['diet', 'jain_friendly', 'allergens', 'budget', 'max_eta_minutes', 'min_spice_level', 'max_spice_level'])
const hiddenFields = /token|secret|password|confirmation_id|approval_id|preview_ref|authorization|address|^lat$|^lng$|description/i

function sanitizeTrace(value: unknown): unknown {
  if (Array.isArray(value)) return value.slice(0, 8).map(sanitizeTrace)
  if (value && typeof value === 'object') {
    return Object.fromEntries(Object.entries(value).filter(([key]) => !hiddenFields.test(key)).map(([key, entry]) => [key, sanitizeTrace(entry)]))
  }
  if (typeof value === 'string') return value.slice(0, 500)
  return value
}

function ToolActivity({ tools }: { tools: ToolEvent[] }) {
  const [expanded, setExpanded] = useState(false)
  const latest = tools.at(-1)!
  return (
    <details className="tool-activity" onToggle={(event) => setExpanded(event.currentTarget.open)}>
      <summary><Zap size={15} /><strong>MCP activity</strong><span>{toolLabels[latest.name] ?? latest.name.replaceAll('_', ' ')}</span>
        {latest.status === 'started' ? <Loader2 className="spin" size={14} aria-label="Running" /> : <ChevronDown size={15} />}</summary>
      {expanded && <div className="tool-trace">{tools.map((tool, index) => <ToolTrace tool={tool} key={`${tool.name}-${index}`} />)}</div>}
    </details>
  )
}

function ToolTrace({ tool }: { tool: ToolEvent }) {
  const label = toolLabels[tool.name] ?? tool.name.replaceAll('_', ' ')
  const data = JSON.stringify(sanitizeTrace({ input: tool.input, output: tool.output }), null, 2)
  return (
    <details className="trace-entry">
      <summary><Zap size={14} /><span>{label}</span><small>{tool.status === 'started' ? 'Running' : tool.status === 'error' ? 'Could not complete' : tool.duration_ms != null ? `${Math.round(tool.duration_ms)} ms` : 'Complete'}</small></summary>
      <pre>{data === '{}' ? 'Waiting for tool result.' : data}</pre>
    </details>
  )
}

function OrderPreview({ preview, state, busy, send }: { preview: Preview; state: ChatState; busy: boolean; send: (message: string, action: ChatAction, previewRef?: string) => void }) {
  const extra = state === 'AWAITING_EXTRA_APPROVAL'
  return (
    <article className="order-preview" aria-label="Order preview">
      <header>
        <span className="panel-icon"><Utensils size={20} /></span>
        <div><h2>Review your order</h2><p>{preview.restaurant_name || preview.restaurant_id}</p></div>
        <span className="status-chip">{extra ? 'High total' : 'Ready to confirm'}</span>
      </header>
      <ul className="order-items">
        {preview.items.map((item) => <li key={item.dish_id}><span>{item.quantity} × {item.name}</span><strong>{money.format(item.subtotal)}</strong></li>)}
      </ul>
      <div className="preview-meta">
        {(preview.delivery_address || preview.delivery_city) && <span>{[preview.delivery_address, preview.delivery_city].filter(Boolean).join(', ')}</span>}
        {preview.eta_minutes != null && <span><Clock3 size={16} /> Estimated delivery {preview.eta_minutes} min</span>}
      </div>
      <div className="cart-total"><span>Total</span><strong>{money.format(preview.total)}</strong></div>
      {extra && <p className="caption"><Banknote size={15} /> Orders above ₹2,000 require an additional approval.</p>}
      <button className="button button-primary full" disabled={busy} onClick={() => extra ? send('Approve high total', 'approve_high_total', preview.preview_ref) : send('Confirm order', 'confirm', preview.preview_ref)}>
        {extra ? `Approve ${money.format(preview.total)} total` : 'Confirm order'} <ArrowRight size={17} />
      </button>
    </article>
  )
}
