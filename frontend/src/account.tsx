import { useEffect, useState, type FormEvent } from 'react'
import { ArrowRight, MapPin, Sparkles } from 'lucide-react'
import { api, dietLabels, errorMessage, type Diet, type PreferenceMemory, type Profile } from './api'
import { Dialog, Notice } from './ui'

export const cities = ['Bengaluru', 'Mumbai', 'Delhi', 'Hyderabad', 'Chennai', 'Pune'] as const
const initialProfile: Profile = { city: 'Bengaluru', diet: 'nonveg', budget: null, allergens: [], address: null, lat: null, lng: null }

export function AccountDialog({ close, onSuccess, onDemo, demoBusy }: { close: () => void; onSuccess: (token: string, signup: boolean) => void; onDemo: () => void; demoBusy: boolean }) {
  const [signup, setSignup] = useState(false)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    setError('')
    setBusy(true)
    try {
      const auth = await api<{ token: string }>(`/auth/${signup ? 'register' : 'login'}`, undefined, 'POST', {
        email: form.get('email'), password: form.get('password'),
      })
      onSuccess(auth.token, signup)
    } catch (failure) {
      setError(errorMessage(failure))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Dialog title={signup ? 'Create your account' : 'Welcome back'} close={close}>
      <form className="account-form" onSubmit={submit}>
        {error && <Notice>{error}</Notice>}
        <label>Email address<input type="email" name="email" maxLength={254} autoComplete="email" required placeholder="you@example.com" /></label>
        <label>Password<input type="password" name="password" minLength={8} maxLength={128} autoComplete={signup ? 'new-password' : 'current-password'} required /></label>
        <button className="button button-primary full" disabled={busy}>
          {busy ? 'Please wait…' : signup ? 'Create account' : 'Sign in'}<ArrowRight size={17} />
        </button>
        <p className="form-footer">
          {signup ? 'Already have an account?' : 'New to Twiggy Genie?'}{' '}
          <button type="button" className="text-button" onClick={() => { setSignup(!signup); setError('') }} disabled={busy}>
            {signup ? 'Sign in' : 'Create an account'}
          </button>
        </p>
      </form>
      <button className="button button-secondary full" onClick={onDemo} disabled={busy || demoBusy}>{demoBusy ? 'Opening demo…' : 'Try demo'}<ArrowRight size={17} /></button>
    </Dialog>
  )
}

export function ProfileForm({ profile = initialProfile, onboarding, token, onSave, onError }: {
  profile?: Profile
  onboarding: boolean
  token: string
  onSave: (profile: Profile) => void
  onError: (failure: unknown) => void
}) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const allergens = String(form.get('allergens')).split(',').map((name) => name.trim()).filter(Boolean)
    const lat = nullableNumber(form.get('lat'))
    const lng = nullableNumber(form.get('lng'))
    if ((lat === null) !== (lng === null)) {
      setError('Enter both latitude and longitude, or leave both blank.')
      return
    }
    setBusy(true)
    setError('')
    try {
      const saved = await api<Profile>('/profile', token, 'PUT', {
        city: form.get('city'),
        diet: form.get('diet'),
        address: String(form.get('address')).trim() || null,
        budget: nullableNumber(form.get('budget')),
        allergens, lat, lng,
      })
      onSave(saved)
    } catch (failure) {
      setError(errorMessage(failure))
      onError(failure)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="content-page">
      <div className="page-intro">
        <span className="page-icon"><MapPin size={23} /></span>
        <h1>{onboarding ? 'Make it yours.' : 'Your preferences'}</h1>
        <p>Set your delivery details, dietary needs and budget for Genie to use on every order.</p>
      </div>
      <form className="account-form surface-form" onSubmit={submit}>
        {error && <Notice>{error}</Notice>}
        <div className="form-grid">
          <label>Delivery city<select name="city" defaultValue={profile.city}>{cities.map((city) => <option key={city}>{city}</option>)}</select></label>
          <label>Diet<select name="diet" defaultValue={profile.diet}>{Object.entries(dietLabels).map(([id, name]) => <option value={id as Diet} key={id}>{name}</option>)}</select></label>
        </div>
        <label>Delivery address<input name="address" defaultValue={profile.address ?? ''} maxLength={400} placeholder="Street, area and PIN code" /></label>
        <div className="form-grid">
          <label>Allergens<input name="allergens" defaultValue={profile.allergens.join(', ')} placeholder="Peanut, dairy, shellfish" /><small>Separate allergens with commas.</small></label>
          <label>Default budget (₹)<input name="budget" type="number" min="0" max="100000" step="1" defaultValue={profile.budget ?? ''} placeholder="Optional" /></label>
        </div>
        <details className="form-details">
          <summary>Delivery coordinates</summary>
          <p>Genie uses a city-level estimate when coordinates are blank.</p>
          <div className="form-grid">
            <label>Latitude<input name="lat" type="number" min="-90" max="90" step="any" defaultValue={profile.lat ?? ''} /></label>
            <label>Longitude<input name="lng" type="number" min="-180" max="180" step="any" defaultValue={profile.lng ?? ''} /></label>
          </div>
        </details>
        <button className="button button-primary" disabled={busy}>{busy ? 'Saving…' : 'Save preferences'}<ArrowRight size={17} /></button>
      </form>
      {!onboarding && <MemoryPanel token={token} onError={onError} />}
    </div>
  )
}

function MemoryPanel({ token, onError }: { token: string; onError: (failure: unknown) => void }) {
  const [memory, setMemory] = useState<PreferenceMemory | null>(null)
  const [error, setError] = useState('')
  const [clearing, setClearing] = useState(false)

  useEffect(() => {
    const controller = new AbortController()
    api<PreferenceMemory>('/preferences', token, 'GET', undefined, controller.signal)
      .then(setMemory)
      .catch((failure) => {
        if (!controller.signal.aborted) { setError(errorMessage(failure)); onError(failure) }
      })
    return () => controller.abort()
  }, [token, onError])

  async function clear() {
    setClearing(true)
    setError('')
    try {
      setMemory(await api<PreferenceMemory>('/preferences', token, 'DELETE'))
    } catch (failure) {
      setError(errorMessage(failure))
      onError(failure)
    } finally {
      setClearing(false)
    }
  }

  const hasMemory = Boolean(memory && (memory.cuisines.length || memory.dishes.length || memory.average_spice_level != null))
  return (
    <section className="memory-panel" aria-label="Order preferences learned by Genie">
      <div className="memory-title"><Sparkles size={18} /><h2>Learned preferences</h2></div>
      <p>Genie uses past orders to rank dishes that fit your current needs.</p>
      {error && <Notice>{error}</Notice>}
      {!memory && !error && <p role="status">Loading learned preferences…</p>}
      {memory && !hasMemory && <p>No preferences learned yet.</p>}
      {memory && hasMemory && <>
        <dl>
          {!!memory.cuisines.length && <><dt>Cuisines</dt><dd>{memory.cuisines.join(', ')}</dd></>}
          {!!memory.dishes.length && <><dt>Dishes</dt><dd>{memory.dishes.join(', ')}</dd></>}
          {memory.average_spice_level != null && <><dt>Average spice level</dt><dd>{memory.average_spice_level} / 5</dd></>}
        </dl>
        <button className="button button-secondary" disabled={clearing} onClick={() => { void clear() }}>{clearing ? 'Clearing…' : 'Clear learned preferences'}</button>
      </>}
    </section>
  )
}

function nullableNumber(value: FormDataEntryValue | null) {
  return value ? Number(value) : null
}
