export type Diet = 'veg' | 'jain' | 'eggetarian' | 'nonveg'

export type Profile = {
  diet: Diet
  allergens: string[]
  city: string
  budget: number | null
  address: string | null
  lat: number | null
  lng: number | null
}

export type PreferenceMemory = {
  cuisines: string[]
  dishes: string[]
  average_spice_level: number | null
}

export type Dish = {
  id: string
  dish_id?: string
  name: string
  price: number
  veg_type: string
  jain_friendly: boolean
  allergens: string[]
  spice_level: number
  eta_minutes?: number
}

export type CartItem = Omit<Dish, 'id' | 'dish_id'> & {
  dish_id: string
  quantity: number
  subtotal: number
}

export type Cart = {
  items: CartItem[]
  total: number
  eta_minutes: number | null
  restaurant_id: string | null
  restaurant_name: string | null
  version: number
  constraints?: {
    diet: Diet | null
    jain_friendly: boolean | null
    allergens: string[]
    budget: number | null
    max_eta_minutes: number | null
    min_spice_level: number | null
    max_spice_level: number | null
  }
}

export type Preview = Cart & {
  preview_ref?: string
  expires_at: string
  requires_extra_approval: boolean
  delivery_address: string | null
  delivery_city: string
}

export type OrderStatus = 'PLACED' | 'ACCEPTED' | 'PREPARING' | 'OUT_FOR_DELIVERY' | 'DELIVERED' | 'CANCELLED'

export type Order = Omit<Preview, 'expires_at' | 'requires_extra_approval' | 'version' | 'constraints'> & {
  order_id: string
  status: OrderStatus
  placed_at: string
  events: { status: OrderStatus; at: string }[]
}

export type Restaurant = {
  id: string
  restaurant_id?: string
  name: string
  city: string
  cuisine: string
  rating: number
  matching_dishes?: Dish[]
}

export type ToolEvent = {
  name: string
  status: 'started' | 'completed' | 'error'
  input?: Record<string, unknown>
  output?: unknown
  duration_ms?: number
}

export type ChatAction = 'preview' | 'confirm' | 'approve_high_total' | 'confirm_cancel'
export type ChatState =
  | 'AWAITING_EXTRA_APPROVAL'
  | 'AWAITING_CONFIRMATION'
  | 'AWAITING_CANCELLATION'
  | 'COMMITTING_ORDER'
  | 'ORDER_PLACED'
  | string

export type ChatEvent =
  | { event: 'tool'; data: ToolEvent }
  | { event: 'message'; data: { text: string } }
  | { event: 'preview'; data: Preview }
  | { event: 'order'; data: Order }
  | { event: 'state'; data: { state: ChatState } }
  | { event: 'error'; data: { code: string; message: string } }
  | { event: 'done'; data: { conversation_id: string; iterations: number } }

export class ApiError extends Error {
  constructor(readonly status: number, readonly code: string | undefined, message: string) {
    super(message)
    this.name = 'ApiError'
  }
}

async function responseError(response: Response): Promise<ApiError> {
  const body = await response.json().catch(() => ({}))
  const detail = body.detail ?? body.error ?? body
  const validation = Array.isArray(detail) ? detail.map((item) => item.msg).filter(Boolean).join('. ') : null
  const message = typeof detail === 'string' ? detail : detail.message ?? detail.msg ?? validation ?? body.message
  return new ApiError(response.status, detail.code, message || `Request failed (${response.status}). Please try again.`)
}

export async function api<T>(path: string, token?: string, method = 'GET', body?: unknown, signal?: AbortSignal): Promise<T> {
  const response = await fetch(`/api${path}`, {
    method,
    headers: {
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(body !== undefined ? { 'Content-Type': 'application/json' } : {}),
    },
    body: body === undefined ? undefined : JSON.stringify(body),
    signal,
  })
  if (!response.ok) throw await responseError(response)
  if (response.status === 204) return undefined as T
  return response.json() as Promise<T>
}

export async function streamChat(
  token: string,
  input: { message: string; conversation_id: string; action?: ChatAction; preview_ref?: string },
  onEvent: (event: ChatEvent) => void,
  signal: AbortSignal,
) {
  const response = await fetch('/api/chat', {
    method: 'POST',
    headers: {
      Authorization: `Bearer ${token}`,
      'Content-Type': 'application/json',
      Accept: 'text/event-stream',
    },
    body: JSON.stringify(input),
    signal,
  })
  await readEvents(response, (event, data) => onEvent({ event, data } as ChatEvent))
}

export async function streamOrder(token: string, orderId: string, onOrder: (order: Order) => void, signal: AbortSignal) {
  const response = await fetch(`/api/orders/${encodeURIComponent(orderId)}/events`, {
    headers: { Authorization: `Bearer ${token}`, Accept: 'text/event-stream' },
    signal,
  })
  await readEvents(response, (event, data) => {
    if (event === 'order') onOrder(data as Order)
  })
}

async function readEvents(response: Response, onEvent: (event: string, data: unknown) => void) {
  if (!response.ok) throw await responseError(response)
  if (!response.body || !response.headers.get('content-type')?.includes('text/event-stream')) {
    throw new Error('The server did not return an event stream.')
  }

  let pending = ''
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader()

  function emit(frame: string) {
    let event = 'message'
    const payload: string[] = []
    for (const line of frame.split(/\r?\n/)) {
      if (line.startsWith('event:')) event = line.slice(6).trim()
      if (line.startsWith('data:')) payload.push(line.slice(5).trimStart())
    }
    if (payload.length) onEvent(event, JSON.parse(payload.join('\n')))
  }

  try {
    while (true) {
      const { value, done } = await reader.read()
      if (done) break
      pending += value
      let delimiter = /\r?\n\r?\n/.exec(pending)
      while (delimiter) {
        emit(pending.slice(0, delimiter.index))
        pending = pending.slice(delimiter.index + delimiter[0].length)
        delimiter = /\r?\n\r?\n/.exec(pending)
      }
    }
    if (pending.trim()) emit(pending)
  } finally {
    await reader.cancel().catch(() => undefined)
  }
}

export function errorMessage(error: unknown) {
  if (error instanceof ApiError) return error.message
  if (error instanceof TypeError) return 'Twiggy could not reach the server. Check your connection and try again.'
  return error instanceof Error ? error.message : 'Something went wrong. Please try again.'
}

export const money = new Intl.NumberFormat('en-IN', {
  style: 'currency', currency: 'INR', maximumFractionDigits: 2, minimumFractionDigits: 0,
})

export const dietLabels: Record<Diet, string> = {
  veg: 'Vegetarian', jain: 'Jain', eggetarian: 'Eggetarian', nonveg: 'Any diet',
}

export const statusLabels: Record<OrderStatus, string> = {
  PLACED: 'Order placed',
  ACCEPTED: 'Accepted',
  PREPARING: 'Preparing',
  OUT_FOR_DELIVERY: 'Out for delivery',
  DELIVERED: 'Delivered',
  CANCELLED: 'Cancelled',
}
