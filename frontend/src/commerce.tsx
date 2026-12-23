import { useEffect, useState, type FormEvent } from 'react'
import {
  ArrowLeft, ArrowRight, Check, Clock3, ChefHat, Leaf, Minus, PackageCheck, Plus,
  Receipt, Search, ShoppingBag, Star, Store, Trash2, Truck, X,
} from 'lucide-react'
import { api, dietLabels, errorMessage, money, statusLabels, streamOrder, type Cart, type Dish, type Order, type OrderStatus, type Profile, type Restaurant } from './api'
import { Dialog, Empty, Notice } from './ui'

export type BasketConstraints = Partial<NonNullable<Cart['constraints']>>
export type CartChange = { type: 'add' | 'set' | 'remove'; dishId: string; quantity?: number; constraints?: BasketConstraints }

type MealWeather = { city: string; condition: 'rain' | 'hot' | 'cool' | 'mild'; degrees_c: number }
const weatherLabels = { rain: 'Rain forecast', hot: 'Hot forecast', cool: 'Cool forecast', mild: 'Mild forecast' }

export function CartPanel({ cart, profile, busy, error, onChange, onReview, close }: {
  cart: Cart | null
  profile: Profile | null
  busy: boolean
  error: string
  onChange: (change: CartChange) => void
  onReview: () => void
  close: () => void
}) {
  const constraints = cart?.constraints
  const count = cart?.items.reduce((total, item) => total + item.quantity, 0) ?? 0
  return (
    <aside className="cart-panel" aria-label="Your cart">
      <div className="cart-heading">
        <span className="panel-icon"><ShoppingBag size={21} /></span>
        <div><h2>Your cart</h2><p>{count} {count === 1 ? 'item' : 'items'}</p></div>
        <button className="icon-button mobile-cart-close" onClick={close} aria-label="Close cart"><X size={21} /></button>
      </div>
      <div className="cart-body">
        {error && <Notice>{error}</Notice>}
        {cart?.items.length ? (
          <>
            <h3 className="restaurant-title"><Store size={16}/>{cart.restaurant_name || cart.restaurant_id}</h3>
            <ul className="cart-items">
              {cart.items.map((item) => (
                <li key={item.dish_id}>
                  <span className={`diet-dot ${item.veg_type}`} aria-label={item.veg_type} />
                  <div className="cart-item-content">
                    <strong>{item.name}</strong>
                    <span className="caption">{money.format(item.price)} each</span>
                    <div className="cart-item-actions">
                      <div className="stepper" aria-label={`Quantity for ${item.name}`}>
                        <button aria-label={`Decrease ${item.name}`} disabled={busy} onClick={() => onChange(
                          item.quantity === 1 ? { type: 'remove', dishId: item.dish_id }
                            : { type: 'set', dishId: item.dish_id, quantity: item.quantity - 1 },
                        )}><Minus size={13} /></button>
                        <output>{item.quantity}</output>
                        <button aria-label={`Increase ${item.name}`} disabled={busy} onClick={() => onChange({ type: 'set', dishId: item.dish_id, quantity: item.quantity + 1 })}><Plus size={13} /></button>
                      </div>
                      <button className="icon-button remove-button" aria-label={`Remove ${item.name}`} disabled={busy} onClick={() => onChange({ type: 'remove', dishId: item.dish_id })}><Trash2 size={15} /></button>
                    </div>
                  </div>
                  <strong className="cart-subtotal">{money.format(item.subtotal)}</strong>
                </li>
              ))}
            </ul>
          </>
        ) : <Empty icon={<ShoppingBag size={24} />} title="Your cart is empty">Ask Genie to add a dish or choose one from Explore.</Empty>}
        {constraints && (constraints.diet || constraints.jain_friendly || constraints.allergens.length > 0 || constraints.budget != null || constraints.max_eta_minutes != null || constraints.min_spice_level != null || constraints.max_spice_level != null) && (
          <div className="cart-preferences">
            <p><Check size={16} /> Cart constraints</p>
            <div className="chips">
              {constraints.diet && <span>{dietLabels[constraints.diet]}</span>}
              {constraints.jain_friendly && <span>Jain-friendly</span>}
              {constraints.budget != null && <span>Up to {money.format(constraints.budget)}</span>}
              {constraints.max_eta_minutes != null && <span>Within {constraints.max_eta_minutes} min</span>}
              {constraints.min_spice_level != null && <span>Spice at least {constraints.min_spice_level}</span>}
              {constraints.max_spice_level != null && <span>Spice at most {constraints.max_spice_level}</span>}
              {constraints.allergens.map((allergen) => <span key={allergen}>Avoid {allergen}</span>)}
            </div>
          </div>
        )}
        {profile && (
          <div className="cart-preferences">
            <p><Leaf size={16} /> Your preferences</p>
            <div className="chips">
              <span>{dietLabels[profile.diet]}</span>
              {profile.budget !== null && <span>Budget {money.format(profile.budget)}</span>}
              {profile.allergens.map((allergen) => <span key={allergen}>Avoid {allergen}</span>)}
            </div>
          </div>
        )}
      </div>
      <div className="cart-footer">
        {cart?.eta_minutes != null && <div className="cart-estimate"><Clock3 size={16} /> Estimated delivery <strong>{cart.eta_minutes} min</strong></div>}
        <div className="cart-total"><span>Total</span><strong>{money.format(cart?.total ?? 0)}</strong></div>
        <button className="button button-primary full" disabled={busy || !count} onClick={onReview}>Review order <ArrowRight size={17} /></button>
      </div>
    </aside>
  )
}

export function RestaurantExplore({ token, onChange, disabled, onError }: {
  token: string
  onChange: (change: CartChange) => void
  disabled: boolean
  onError: (error: unknown) => void
}) {
  const [query, setQuery] = useState('')
  const [search, setSearch] = useState('')
  const [byMeal, setByMeal] = useState(false)
  const [mealPeriod, setMealPeriod] = useState<string>()
  const [weather, setWeather] = useState<MealWeather>()
  const [restaurants, setRestaurants] = useState<Restaurant[]>([])
  const [menu, setMenu] = useState<{ restaurant: Restaurant; dishes: Dish[] } | null>(null)
  const [busy, setBusy] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    const controller = new AbortController()
    setError('')
    setBusy(true)
    const query = new URLSearchParams({ limit: '20', ...(search ? { dish_name: search } : {}) })
    const path = byMeal ? '/restaurants/recommend-now?weather=true' : `/restaurants?${query}`
    api<{ restaurants: Restaurant[]; meal_period?: string; weather?: MealWeather }>(path, token, 'GET', undefined, controller.signal)
      .then(({ restaurants, meal_period, weather }) => {
        setRestaurants(restaurants)
        setMealPeriod(meal_period)
        setWeather(weather)
      })
      .catch((failure) => { if (!controller.signal.aborted) { setError(errorMessage(failure)); onError(failure) } })
      .finally(() => { if (!controller.signal.aborted) setBusy(false) })
    return () => controller.abort()
  }, [token, search, byMeal, onError])

  async function open(restaurant: Restaurant) {
    setError('')
    setBusy(true)
    try {
      setMenu(await api<{ restaurant: Restaurant; dishes: Dish[] }>(`/restaurants/${restaurant.id}/menu`, token))
    } catch (failure) {
      setError(errorMessage(failure))
      onError(failure)
    } finally {
      setBusy(false)
    }
  }

  function applySearch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setMenu(null)
    setByMeal(false)
    setSearch(query.trim())
  }

  return (
    <div className="content-page">
      <div className="page-intro">
        <span className="page-icon"><Store size={23} /></span>
        <h1>Explore menus</h1>
        <p>Browse restaurants and search for a dish in your delivery city.</p>
      </div>
      <form className="search-form" onSubmit={applySearch}>
        <Search size={19} /><input aria-label="Dish name" maxLength={120} value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search by dish name" />
        <button className="button button-secondary" disabled={busy}>Search</button>
      </form>
      {!menu && (
        <button className="button button-secondary" aria-pressed={byMeal} onClick={() => setByMeal(!byMeal)} disabled={busy}>
          <Clock3 size={16} /> {byMeal ? 'All menus' : 'Suggestions for now'}
        </button>
      )}
      {error && <Notice>{error}</Notice>}
      {menu ? (
        <section className="menu-view">
          <button className="text-button inline" onClick={() => setMenu(null)}><ArrowLeft size={17} /> Back to restaurants</button>
          <h2>{menu.restaurant.name}</h2>
          <p>{menu.restaurant.cuisine} · {menu.restaurant.city}</p>
          <div className="dish-grid">
            {menu.dishes.map((dish) => <DishCard key={dish.id} dish={dish} onAdd={() => onChange({ type: 'add', dishId: dish.id, quantity: 1 })} disabled={disabled} />)}
          </div>
          {!menu.dishes.length && <Empty icon={<ChefHat size={25} />} title="No menu items available">Try another restaurant.</Empty>}
        </section>
      ) : busy ? <p role="status" className="loading-line">Loading restaurants…</p> : byMeal ? (
        <section className="menu-view">
          {mealPeriod && <h2>{mealPeriod.charAt(0).toUpperCase() + mealPeriod.slice(1)} picks</h2>}
          {weather && <p className="caption">
            {weather.city} · {weatherLabels[weather.condition]} · {weather.degrees_c}°C{' · '}
            <a href="https://api.met.no/" target="_blank" rel="noreferrer">Forecast from MET Norway</a>{' · '}
            <a href="https://creativecommons.org/licenses/by/4.0/" target="_blank" rel="noreferrer">CC BY 4.0</a>
          </p>}
          <div className="dish-grid">
            {restaurants.flatMap((restaurant) => (restaurant.matching_dishes ?? []).slice(0, 2).map((dish) => (
              <DishCard key={dish.id} dish={dish} restaurant={restaurant.name}
                disabled={disabled} onAdd={() => onChange({ type: 'add', dishId: dish.id, quantity: 1 })} />
            )))}
          </div>
          {!restaurants.length && !error && <Empty icon={<ChefHat size={25} />} title="No matching suggestions">Browse all menus to see other dishes.</Empty>}
        </section>
      ) : (
        <div className="restaurant-list">
          {restaurants.map((restaurant) => (
            <article key={restaurant.id} className="restaurant-card">
              <span className="panel-icon"><Store size={18} /></span>
              <div>
                <h3>{restaurant.name}</h3>
                <p>{restaurant.cuisine} · {restaurant.city}</p>
                {search && restaurant.matching_dishes?.length ? <p>{restaurant.matching_dishes.slice(0, 3).map((dish) => dish.name).join(' · ')}</p> : null}
              </div>
              <span className="rating"><Star size={14} fill="currentColor" /> {restaurant.rating}</span>
              <button className="button button-secondary" onClick={() => { void open(restaurant) }} disabled={busy}>View menu <ArrowRight size={15} /></button>
            </article>
          ))}
          {!restaurants.length && !error && <Empty icon={<Search size={25} />} title="No results">Try another dish name or clear your search.</Empty>}
        </div>
      )}
    </div>
  )
}

export function DishCard({ dish, onAdd, disabled, restaurant }: { dish: Dish; onAdd: () => void; disabled: boolean; restaurant?: string }) {
  return (
    <article className="dish-card">
      <div className="dish-name"><span className={`diet-dot ${dish.veg_type}`} aria-label={dish.veg_type} /><strong>{dish.name}</strong></div>
      {restaurant && <span className="caption">{restaurant}</span>}
      <div className="dish-meta">
        <span>{money.format(dish.price)}</span>
        {dish.eta_minutes != null && <span><Clock3 size={13} /> {dish.eta_minutes} min</span>}
        {dish.jain_friendly && <span><Leaf size={13} /> Jain-friendly</span>}
      </div>
      <button className="button button-secondary" onClick={onAdd} disabled={disabled}><Plus size={15} /> Add</button>
    </article>
  )
}

const lifecycle: { status: OrderStatus; icon: typeof Check }[] = [
  { status: 'PLACED', icon: Receipt },
  { status: 'ACCEPTED', icon: Check },
  { status: 'PREPARING', icon: ChefHat },
  { status: 'OUT_FOR_DELIVERY', icon: Truck },
  { status: 'DELIVERED', icon: PackageCheck },
]

export function OrdersPage({ token, orderId, showOrder, onError }: {
  token: string
  orderId: string | null
  showOrder: (order: string | null) => void
  onError: (error: unknown) => void
}) {
  const [orders, setOrders] = useState<Order[]>([])
  const [selected, setSelected] = useState<Order | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(true)
  const [cancelOpen, setCancelOpen] = useState(false)
  const [cancelBusy, setCancelBusy] = useState(false)

  useEffect(() => {
    const controller = new AbortController()
    let timer: number | undefined
    setError('')
    setBusy(true)
    setSelected(null)
    setCancelOpen(false)

    async function update() {
      try {
        if (orderId) {
          let terminal = false
          await streamOrder(token, orderId, (next) => {
            terminal = ['DELIVERED', 'CANCELLED'].includes(next.status)
            if (controller.signal.aborted) return
            setSelected((current) => current?.status === 'CANCELLED' ? current : next)
            setError('')
            setBusy(false)
          }, controller.signal)
          if (!terminal && !controller.signal.aborted) timer = window.setTimeout(update, 1200)
        } else {
          setOrders(await api<Order[]>('/orders', token, 'GET', undefined, controller.signal))
        }
      } catch (failure) {
        if (controller.signal.aborted) return
        setError(errorMessage(failure))
        onError(failure)
        if (orderId) timer = window.setTimeout(update, 5000)
      } finally {
        if (!controller.signal.aborted) setBusy(false)
      }
    }

    void update()
    return () => {
      controller.abort()
      window.clearTimeout(timer)
    }
  }, [orderId, token, onError])

  async function cancel() {
    if (!selected) return
    setCancelBusy(true)
    try {
      setSelected(await api<Order>(`/orders/${encodeURIComponent(selected.order_id)}/cancel`, token, 'POST'))
      setCancelOpen(false)
    } catch (failure) {
      setError(errorMessage(failure))
      onError(failure)
      setCancelOpen(false)
    } finally {
      setCancelBusy(false)
    }
  }

  return (
    <div className="content-page">
      <div className="page-intro">
        <span className="page-icon">{orderId ? <Truck size={23} /> : <Receipt size={23} />}</span>
        <h1>{orderId ? 'Track your order' : 'Order history'}</h1>
        <p>{orderId ? 'Updates come directly from the order simulator.' : 'Review your simulated orders and track deliveries.'}</p>
      </div>
      {error && <Notice>{error}</Notice>}
      {busy && <p className="loading-line" role="status">Loading orders…</p>}
      {orderId ? <>
        <button className="text-button inline" onClick={() => showOrder(null)}><ArrowLeft size={17} /> All orders</button>
        {selected && (
          <section className="order-card" aria-label="Order status">
            <header>
              <div><p className="caption">{selected.order_id}</p><h2>{selected.restaurant_name || 'Twiggy order'}</h2></div>
              <span className={`status-chip ${selected.status === 'CANCELLED' ? 'cancelled' : ''}`}>{statusLabels[selected.status]}</span>
            </header>
            {selected.status !== 'CANCELLED' && (
              <ol className="timeline">
                {lifecycle.map(({ status, icon: Icon }, index) => {
                  const event = selected.events.find((event) => event.status === status)
                  const finished = index <= lifecycle.findIndex((step) => step.status === selected.status)
                  return <li key={status} className={finished ? 'complete' : ''} aria-current={status === selected.status ? 'step' : undefined}>
                    <span><Icon size={18} /></span><div><strong>{statusLabels[status]}</strong>{event && <time dateTime={event.at}>{new Date(event.at).toLocaleTimeString('en-IN', { hour: 'numeric', minute: '2-digit' })}</time>}</div>
                  </li>
                })}
              </ol>
            )}
            <ul className="order-items">{selected.items.map((item) => <li key={item.dish_id}><span>{item.quantity} × {item.name}</span><strong>{money.format(item.subtotal)}</strong></li>)}</ul>
            <div className="cart-total"><span>Total</span><strong>{money.format(selected.total)}</strong></div>
            {['PLACED', 'ACCEPTED', 'PREPARING'].includes(selected.status) && <button className="button button-secondary danger" onClick={() => setCancelOpen(true)}>Cancel order</button>}
          </section>
        )}
        {cancelOpen && <Dialog title="Cancel this order?" close={() => setCancelOpen(false)}><p className="dialog-copy">This action ends the simulated delivery for {selected?.order_id}.</p><button className="button button-primary full" onClick={() => { void cancel() }} disabled={cancelBusy}>{cancelBusy ? 'Cancelling…' : 'Confirm cancellation'}</button></Dialog>}
      </> : (
        <div className="restaurant-list">
          {orders.map((order) => (
            <article className="restaurant-card" key={order.order_id}>
              <span className="panel-icon"><PackageCheck size={19} /></span>
              <div><h3>{order.restaurant_name || 'Twiggy order'}</h3><p>{order.order_id} · {money.format(order.total)}</p></div>
              <span className="status-chip">{statusLabels[order.status]}</span>
              <button className="button button-secondary" onClick={() => showOrder(order.order_id)}>View order <ArrowRight size={16} /></button>
            </article>
          ))}
          {!orders.length && !busy && !error && <Empty icon={<Receipt size={25} />} title="No orders yet">Confirmed orders will appear here.</Empty>}
        </div>
      )}
    </div>
  )
}
