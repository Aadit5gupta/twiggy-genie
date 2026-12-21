import { useEffect, useRef, useState } from 'react'
import { Mic, Square, Volume2, VolumeX } from 'lucide-react'

type Recognition = {
  lang: string
  interimResults: boolean
  onresult: ((event: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void) | null
  onerror: ((event: { error: string }) => void) | null
  onend: (() => void) | null
  start: () => void
  stop: () => void
  abort: () => void
}

type SpeechBrowser = Window & {
  SpeechRecognition?: new () => Recognition
  webkitSpeechRecognition?: new () => Recognition
}

export function VoiceInput({ disabled, onTranscript, onStatus }: {
  disabled: boolean
  onTranscript: (transcript: string) => void
  onStatus: (status: string) => void
}) {
  const browser = window as SpeechBrowser
  const Recognizer = browser.SpeechRecognition ?? browser.webkitSpeechRecognition
  const recognition = useRef<Recognition | null>(null)
  const [listening, setListening] = useState(false)
  useEffect(() => () => {
    const active = recognition.current
    if (active) {
      active.onresult = null
      active.onerror = null
      active.onend = null
      active.abort()
    }
  }, [])

  if (!Recognizer) return null

  function toggle() {
    if (!Recognizer) return
    if (recognition.current) {
      recognition.current.stop()
      return
    }

    const active = new Recognizer()
    active.lang = 'en-IN'
    active.interimResults = false
    let received = false
    let failed = false
    active.onresult = ({ results }) => {
      const transcript = Array.from(results, (result) => result[0]?.transcript || '').join(' ').trim()
      if (transcript) {
        received = true
        onTranscript(transcript)
        onStatus('Review your dictated message before sending.')
      }
    }
    active.onerror = ({ error }) => {
      failed = true
      const denied = error === 'not-allowed' || error === 'service-not-allowed'
      onStatus(denied ? 'Microphone permission is unavailable. You can type your message.' : 'Voice input is unavailable. You can type your message.')
    }
    active.onend = () => {
      recognition.current = null
      setListening(false)
      if (!received && !failed) onStatus('')
    }
    try {
      active.start()
      recognition.current = active
      setListening(true)
      onStatus('Listening… Your browser handles transcription.')
    } catch {
      onStatus('Voice input could not start. You can type your message.')
    }
  }

  return (
    <button type="button" className={`icon-button voice-button${listening ? ' listening' : ''}`} onClick={toggle}
      disabled={disabled && !listening} aria-label={listening ? 'Stop listening' : 'Dictate message'}>
      {listening ? <Square size={16} /> : <Mic size={18} />}
    </button>
  )
}

export function ReadReply({ text }: { text: string }) {
  const utterance = useRef<SpeechSynthesisUtterance | null>(null)
  const [speaking, setSpeaking] = useState(false)
  const [failed, setFailed] = useState(false)
  useEffect(() => () => {
    if (utterance.current) window.speechSynthesis.cancel()
  }, [])

  if (!('speechSynthesis' in window) || typeof SpeechSynthesisUtterance !== 'function') return null

  function toggle() {
    window.speechSynthesis.cancel()
    if (speaking) {
      utterance.current = null
      setSpeaking(false)
      return
    }
    setFailed(false)
    const reply = new SpeechSynthesisUtterance(text)
    reply.lang = 'en-IN'
    reply.onend = () => {
      utterance.current = null
      setSpeaking(false)
    }
    reply.onerror = ({ error }) => {
      utterance.current = null
      setSpeaking(false)
      if (error !== 'canceled' && error !== 'interrupted') setFailed(true)
    }
    utterance.current = reply
    window.speechSynthesis.speak(reply)
    setSpeaking(true)
  }

  return (
    <div className="read-reply">
      <button className="icon-button voice-button" type="button" aria-label={speaking ? 'Stop reading' : 'Read response aloud'} onClick={toggle}>
        {speaking ? <VolumeX size={17} /> : <Volume2 size={17} />}
      </button>
      {failed && <span role="status">Audio playback is unavailable.</span>}
    </div>
  )
}
