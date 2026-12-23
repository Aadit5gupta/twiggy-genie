import { useCallback, useEffect, useRef, useState } from 'react'
import {
  ArrowUpRight, ChevronDown, LogIn, LogOut, MapPin, Menu, MessageCircle, Plus, Receipt,
  Settings2, ShoppingBag, Store, X,
} from 'lucide-react'
import { AccountDialog, ProfileForm } from './account'
import { api, ApiError, errorMessage, streamChat, type Cart, type ChatAction, type Profile } from './api'
import { Chat, type Conversation, type Turn } from './chat'
import { CartPanel, OrdersPage, RestaurantExplore, type CartChange } from './commerce'
import { Brand, Notice } from './ui'

type Page = 'chat' | 'explore' | 'orders' | 'profile'
const tokenKey = 'twiggy.genie.token'
const demoKey = 'twiggy.genie.demo'

function newConversation(): Conversation {
  return { id: crypto.randomUUID(), title: 'New conversation', turns: [] }
}

function storedToken() {
  try { return sessionStorage.getItem(tokenKey) ?? '' }
  catch { return '' }
}

function storedDemo() {
  try { return sessionStorage.getItem(demoKey) === 'true' }
  catch { return false }
}

function saveToken(token: string, demo = false) {
  try {
    if (token) sessionStorage.setItem(tokenKey, token)
    else sessionStorage.removeItem(tokenKey)
    if (token && demo) sessionStorage.setItem(demoKey, 'true')
    else sessionStorage.removeItem(demoKey)
  } catch {
    // The in-memory session also works when browser storage is disabled.
  }
}

export default function App() {
  const [token, setToken] = useState(storedToken)
  const [demo, setDemo] = useState(storedDemo)
  const [demoBusy, setDemoBusy] = useState(false)
  const [conversations, setConversations] = useState(() => [newConversation()])
  const [activeId, setActiveId] = useState('')
  const [profile, setProfile] = useState<Profile | null>(null)
  const [cart, setCart] = useState<Cart | null>(null)
  const [page, setPage] = useState<Page>('chat')
  const [orderId, setOrderId] = useState<string | null>(null)
  const [draft, setDraft] = useState('')
  const [signInOpen, setSignInOpen] = useState(false)
  const [onboarding, setOnboarding] = useState(false)
  const [navOpen, setNavOpen] = useState(false)
  const [cartOpen, setCartOpen] = useState(false)
  const [chatBusy, setChatBusy] = useState(false)
  const [cartBusy, setCartBusy] = useState(false)
  const [cartError, setCartError] = useState('')
  const [signingOut, setSigningOut] = useState(false)
  const [accountError, setAccountError] = useState('')
  const [accountLoading, setAccountLoading] = useState(Boolean(token))
  const chatRequest = useRef<AbortController | null>(null)
  const cartRequest = useRef<AbortController | null>(null)
  const conversation = conversations.find((entry) => entry.id === activeId) ?? conversations[0]
  const cartQuantity = cart?.items.reduce((sum, item) => sum + item.quantity, 0) ?? 0
  const interactionBusy = chatBusy || cartBusy

  const reset = useCallback(() => {
    chatRequest.current?.abort()
    cartRequest.current?.abort()
    chatRequest.current = null
    cartRequest.current = null
    saveToken('')
    setToken('')
    setDemo(false)
    setProfile(null)
    setCart(null)
    setActiveId('')
    setConversations([newConversation()])
    setPage('chat')
    setOrderId(null)
    setDraft('')
    setOnboarding(false)
    setNavOpen(false)
    setCartOpen(false)
    setCartError('')
    setAccountError('')
    setAccountLoading(false)
    setChatBusy(false)
    setCartBusy(false)
  }, [])

  const handleAuthError = useCallback((failure: unknown) => {
    if (failure instanceof ApiError && failure.status === 401) {
      reset()
      setAccountError('Your session has expired. Sign in again to continue.')
      setSignInOpen(true)
    }
  }, [reset])

  useEffect(() => {
    if (!token) return
    const controller = new AbortController()
    setAccountLoading(true)
    Promise.all([
      api<Profile>('/profile', token, 'GET', undefined, controller.signal),
      api<Cart>('/cart', token, 'GET', undefined, controller.signal),
    ]).then(([snapshot, basket]) => {
      if (!controller.signal.aborted) {
        setProfile(snapshot)
        setCart(basket)
        setAccountError('')
      }
    }).catch((failure) => {
      if (!controller.signal.aborted) {
        setAccountError(errorMessage(failure))
        handleAuthError(failure)
      }
    }).finally(() => { if (!controller.signal.aborted) setAccountLoading(false) })
    return () => controller.abort()
  }, [handleAuthError, token])

  useEffect(() => {
    function closeOnEscape(event: KeyboardEvent) {
      if (event.key === 'Escape') {
        setNavOpen(false)
        setCartOpen(false)
      }
    }
    window.addEventListener('keydown', closeOnEscape)
    return () => window.removeEventListener('keydown', closeOnEscape)
  }, [])

  useEffect(() => {
    const drawer = navOpen ? document.querySelector('.sidebar')
      : cartOpen && window.matchMedia('(max-width: 900px)').matches ? document.querySelector('.cart-panel') : null
    if (!drawer) return
    const previous = document.activeElement
    const controls = () => Array.from(drawer.querySelectorAll<HTMLElement>(
      'button:not(:disabled), a[href], input:not(:disabled), summary, [tabindex="0"]',
    )).filter((element) => element.getClientRects().length > 0)
    controls()[0]?.focus()
    function keepFocus(event: KeyboardEvent) {
      if (event.key !== 'Tab') return
      const items = controls()
      const first = items[0]
      const last = items.at(-1)
      if (!first || !last) return
      if (!drawer?.contains(document.activeElement) || (event.shiftKey ? document.activeElement === first : document.activeElement === last)) {
        event.preventDefault()
        const next = event.shiftKey ? last : first
        next.focus()
      }
    }
    document.addEventListener('keydown', keepFocus)
    return () => {
      document.removeEventListener('keydown', keepFocus)
      if (previous instanceof HTMLElement && previous.isConnected) previous.focus()
    }
  }, [navOpen, cartOpen])

  function authenticate(nextToken: string, signup: boolean, demoSession = false) {
    setToken(nextToken)
    setDemo(demoSession)
    saveToken(nextToken, demoSession)
    setSignInOpen(false)
    setAccountError('')
    setOnboarding(signup)
    setPage(signup ? 'profile' : 'chat')
  }

  async function startDemo() {
    if (demoBusy) return
    setDemoBusy(true)
    setAccountError('')
    try {
      const result = await api<{ token: string }>('/eval/token', undefined, 'POST', {
        city: 'Bengaluru', diet: 'veg', allergens: ['peanut'], budget: 500,
      })
      authenticate(result.token, false, true)
    } catch (failure) {
      setSignInOpen(false)
      setAccountError(errorMessage(failure))
    } finally {
      setDemoBusy(false)
    }
  }

  async function signOut() {
    if (!token || signingOut) return
    setSigningOut(true)
    try {
      await api<void>('/auth/logout', token, 'POST')
      reset()
    } catch (failure) {
      if (failure instanceof ApiError && failure.status === 401) reset()
      else setAccountError(errorMessage(failure))
    } finally {
      setSigningOut(false)
    }
  }

  function navigate(next: Page) {
    setNavOpen(false)
    if (!token && next !== 'chat') {
      setSignInOpen(true)
      return
    }
    setPage(next)
    if (next === 'orders') setOrderId(null)
  }

  function startConversation() {
    if (interactionBusy) return
    const next = newConversation()
    setConversations((history) => [next, ...history.filter((item) => item.turns.length > 0)].slice(0, 30))
    setActiveId(next.id)
    setDraft('')
    navigate('chat')
  }

  function selectConversation(id: string) {
    if (interactionBusy) return
    setActiveId(id)
    setDraft('')
    navigate('chat')
  }

  function updateConversation(id: string, update: (entry: Conversation) => Conversation) {
    setConversations((items) => items.map((entry) => entry.id === id ? update(entry) : entry))
  }

  function clearPreviews() {
    setConversations((items) => items.map((entry) => entry.preview ? { ...entry, preview: undefined, state: undefined } : entry))
  }

  async function send(message: string, action?: ChatAction, previewRef?: string) {
    if (!token) {
      setDraft(message)
      setSignInOpen(true)
      return
    }
    if (chatRequest.current || cartRequest.current) return

    const controller = new AbortController()
    const id = conversation.id
    const turn: Turn = { id: crypto.randomUUID(), request: message, reply: '', tools: [] }
    chatRequest.current = controller
    setChatBusy(true)
    setCartError('')
    setDraft('')
    updateConversation(id, (entry) => ({
      ...entry,
      title: entry.turns.length ? entry.title : message,
      turns: [...entry.turns, turn],
    }))

    function updateTurn(update: (current: Turn) => Turn) {
      updateConversation(id, (entry) => ({ ...entry, turns: entry.turns.map((item) => item.id === turn.id ? update(item) : item) }))
    }

    try {
      await streamChat(token, { message, conversation_id: id, action, preview_ref: previewRef }, ({ event, data }) => {
        if (controller.signal.aborted) return
        if (event === 'tool') {
          updateTurn((current) => {
            const matching = current.tools.findLastIndex((tool) => tool.name === data.name && tool.status === 'started')
            const tools = [...current.tools]
            if (data.status !== 'started' && matching >= 0) tools[matching] = { ...tools[matching], ...data }
            else tools.push(data)
            return { ...current, tools }
          })
          if (data.status === 'completed' && ['add_to_cart', 'update_cart_item', 'replace_cart_item', 'remove_from_cart', 'clear_cart', 'place_order'].includes(data.name)) {
            clearPreviews()
            const updated = data.output as Cart | undefined
            if (updated && Array.isArray(updated.items) && typeof updated.version === 'number') setCart(updated)
          }
        }
        if (event === 'message') updateTurn((current) => ({ ...current, reply: current.reply + data.text }))
        if (event === 'preview') updateConversation(id, (entry) => ({ ...entry, preview: data }))
        if (event === 'state') updateConversation(id, (entry) => ({
          ...entry,
          state: data.state,
          preview: ['APPROVAL_DECLINED', 'RESOLVING_CONSTRAINTS'].includes(data.state) ? undefined : entry.preview,
        }))
        if (event === 'order') {
          updateTurn((current) => ({ ...current, order: data }))
          clearPreviews()
        }
        if (event === 'error') {
          updateTurn((current) => ({ ...current, error: data.message }))
          if (action !== 'confirm_cancel') clearPreviews()
        }
      }, controller.signal)
    } catch (failure) {
      if (!controller.signal.aborted) {
        updateTurn((current) => ({ ...current, error: errorMessage(failure) }))
        handleAuthError(failure)
      }
    } finally {
      if (!controller.signal.aborted) {
        try {
          const updated = await api<Cart>('/cart', token, 'GET', undefined, controller.signal)
          if (!controller.signal.aborted) setCart(updated)
        } catch (failure) {
          if (!controller.signal.aborted) {
            setCartError(errorMessage(failure))
            handleAuthError(failure)
          }
        }
      }
      if (chatRequest.current === controller) {
        chatRequest.current = null
        setChatBusy(false)
      }
    }
  }

  async function changeCart({ type, dishId, quantity, constraints }: CartChange) {
    if (!token || chatRequest.current || cartRequest.current) return
    const controller = new AbortController()
    cartRequest.current = controller
    setCartBusy(true)
    setCartError('')
    const resource = '/cart/items'
    const item = `${resource}/${encodeURIComponent(dishId)}`
    try {
      let response: Cart
      if (type === 'add') response = await api<Cart>(resource, token, 'POST', { dish_id: dishId, quantity, constraints }, controller.signal)
      else if (type === 'set') response = await api<Cart>(item, token, 'PATCH', { quantity }, controller.signal)
      else response = await api<Cart>(item, token, 'DELETE', undefined, controller.signal)
      if (!controller.signal.aborted) {
        setCart(response ?? await api<Cart>('/cart', token, 'GET', undefined, controller.signal))
        if (!controller.signal.aborted) clearPreviews()
      }
    } catch (failure) {
      if (!controller.signal.aborted) {
        setCartError(errorMessage(failure))
        setCartOpen(true)
        handleAuthError(failure)
      }
    } finally {
      if (cartRequest.current === controller) {
        cartRequest.current = null
        setCartBusy(false)
      }
    }
  }

  function review() {
    if (profile && !profile.address && !demo) {
      setAccountError('Add your delivery address to review the order.')
      setCartOpen(false)
      navigate('profile')
      return
    }
    setPage('chat')
    setCartOpen(false)
    void send('Review my order', 'preview')
  }

  function saved(nextProfile: Profile) {
    setProfile(nextProfile)
    setAccountError('')
    clearPreviews()
    setOnboarding(false)
    navigate('chat')
    if (token) {
      api<Cart>('/cart', token).then(setCart).catch((failure) => {
        handleAuthError(failure)
        setCartError(errorMessage(failure))
      })
    }
  }

  function showOrder(nextOrder: string | null) {
    setOrderId(nextOrder)
    setPage('orders')
  }

  const navItems = [
    { page: 'chat', icon: MessageCircle, label: 'Chat' },
    { page: 'explore', icon: Store, label: 'Explore menus' },
    { page: 'orders', icon: Receipt, label: 'Order history' },
  ] as const

  return (
    <div className={`app-shell ${navOpen ? 'nav-open' : ''} ${cartOpen ? 'cart-open' : ''}`}>
      {(navOpen || cartOpen) && <button className="drawer-backdrop" aria-label="Close drawer" onClick={() => { setNavOpen(false); setCartOpen(false) }} />}
      <aside className="sidebar" aria-label="Workspace" id="workspace-menu">
        <div className="sidebar-brand"><Brand /><button className="icon-button mobile-close" aria-label="Close menu" onClick={() => setNavOpen(false)}><X size={21} /></button></div>
        <button className="button button-new full" onClick={startConversation} disabled={interactionBusy}><Plus size={18} /> New conversation</button>
        <nav className="workspace-nav" aria-label="Main navigation">
          {navItems.map(({ page: target, icon: Icon, label }) => (
            <button key={target} aria-current={page === target ? 'page' : undefined} onClick={() => navigate(target)}><Icon size={19} /> {label}</button>
          ))}
          <button aria-current={page === 'profile' ? 'page' : undefined} onClick={() => navigate('profile')}><Settings2 size={19} /> Preferences</button>
        </nav>
        {conversations.some(({ turns }) => turns.length) && <div className="conversation-list">
          <h2>Conversations</h2>
          {conversations.filter((entry) => entry.turns.length).map((entry) => (
            <button key={entry.id} className={page === 'chat' && conversation.id === entry.id ? 'active' : ''} disabled={interactionBusy} onClick={() => selectConversation(entry.id)} title={entry.title}>
              <MessageCircle size={15} /><span>{entry.title}</span>
            </button>
          ))}
        </div>}
      </aside>
      <header className="topbar">
        <div className="topbar-title">
          <button className="icon-button menu-toggle" onClick={() => { setNavOpen(!navOpen); setCartOpen(false) }} aria-label="Open menu" aria-expanded={navOpen} aria-controls="workspace-menu"><Menu size={21} /></button>
          <Brand compact />
        </div>
        <nav className="top-navigation" aria-label="Quick navigation">
          {navItems.map(({ page: target, label }) => (
            <button key={target} aria-current={page === target ? 'page' : undefined} onClick={() => navigate(target)}>{label}</button>
          ))}
        </nav>
        <div className="topbar-actions">
          {token ? <>
            <button className="city-button" onClick={() => navigate('profile')}><MapPin size={17} /><span>{profile?.city ?? 'Delivery city'}</span><ChevronDown size={14} /></button>
            <button className="icon-button" title="Sign out" aria-label="Sign out" onClick={() => { void signOut() }} disabled={signingOut || interactionBusy}><LogOut size={18} /></button>
          </> : <>
            <button className="button sign-in-button" onClick={() => setSignInOpen(true)}><LogIn size={16} /><span>Sign in</span></button>
            <button className="button button-primary demo-button" onClick={() => { void startDemo() }} disabled={demoBusy}>{demoBusy ? 'Opening…' : 'Try demo'}<ArrowUpRight size={15} /></button>
          </>}
            <button className="icon-button cart-toggle" aria-label={`Open cart, ${cartQuantity} items`} aria-expanded={cartOpen} onClick={() => { setCartOpen(!cartOpen); setNavOpen(false) }}>
              <ShoppingBag size={21} />{cartQuantity > 0 && <span>{cartQuantity}</span>}
            </button>
        </div>
      </header>
      <main className="workspace">
        {accountError && <div className="workspace-notice"><Notice>{accountError}</Notice></div>}
        {page === 'chat' && <Chat key={conversation.id} conversation={conversation} busy={interactionBusy} draft={draft} setDraft={setDraft} send={(message, action, previewRef) => { void send(message, action, previewRef) }}
          add={(dishId, constraints) => { void changeCart({ type: 'add', dishId, quantity: 1, constraints }) }} openOrder={showOrder} signedIn={Boolean(token)} />}
        {page === 'profile' && (accountLoading ? <p className="loading-line content-page" role="status">Loading preferences…</p> : <ProfileForm profile={profile ?? undefined} onboarding={onboarding} token={token} onSave={saved} onError={handleAuthError} />)}
        {page === 'explore' && <RestaurantExplore token={token} onChange={(change) => { void changeCart(change) }} disabled={interactionBusy} onError={handleAuthError} />}
        {page === 'orders' && <OrdersPage token={token} orderId={orderId} showOrder={showOrder} onError={handleAuthError} />}
      </main>
      <CartPanel cart={cart} profile={profile} busy={interactionBusy} error={cartError} onChange={(change) => { void changeCart(change) }} onReview={review} close={() => setCartOpen(false)} />
      {signInOpen && <AccountDialog close={() => setSignInOpen(false)} onSuccess={authenticate} onDemo={() => { void startDemo() }} demoBusy={demoBusy} />}
    </div>
  )
}
