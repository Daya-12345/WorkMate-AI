import { useCallback, useEffect, useRef, useState } from 'react'
import { synthesizeSpeech, VoiceApiError } from '../services/voiceApi'

export type TtsEngine = 'elevenlabs' | 'browser-tts' | 'unavailable'

export interface UseSpeechSynthesisResult {
  isSupported: boolean
  activeEngine: TtsEngine
  speakingMessageId: string | null
  isSynthesizing: boolean
  voices: SpeechSynthesisVoice[]
  selectedVoiceURI: string
  setSelectedVoiceURI: (uri: string) => void
  rate: number
  setRate: (rate: number) => void
  error: string | null
  fallbackNotice: string | null
  speak: (messageId: string, text: string) => Promise<void> | void
  stop: () => void
}

function hasBrowserSpeechSynthesis(): boolean {
  return (
    typeof window !== 'undefined' &&
    'speechSynthesis' in window &&
    typeof window.SpeechSynthesisUtterance !== 'undefined'
  )
}

export function useSpeechSynthesis(): UseSpeechSynthesisResult {
  const browserTtsAvailable = hasBrowserSpeechSynthesis()
  const [isSupported] = useState<boolean>(
    () => typeof Audio !== 'undefined' || browserTtsAvailable,
  )
  const [activeEngine, setActiveEngine] = useState<TtsEngine>('elevenlabs')
  const [speakingMessageId, setSpeakingMessageId] = useState<string | null>(null)
  const [isSynthesizing, setIsSynthesizing] = useState<boolean>(false)
  const [voices, setVoices] = useState<SpeechSynthesisVoice[]>([])
  const [selectedVoiceURI, setSelectedVoiceURI] = useState<string>('')
  const [rate, setRate] = useState<number>(1.0)
  const [error, setError] = useState<string | null>(null)
  const [fallbackNotice, setFallbackNotice] = useState<string | null>(null)

  const audioRef = useRef<HTMLAudioElement | null>(null)
  const objectUrlRef = useRef<string | null>(null)

  const cleanupAudio = useCallback(() => {
    if (audioRef.current) {
      try {
        audioRef.current.pause()
        audioRef.current.src = ''
      } catch {
        // Ignore
      }
      audioRef.current = null
    }
    if (objectUrlRef.current) {
      try {
        URL.revokeObjectURL(objectUrlRef.current)
      } catch {
        // Ignore
      }
      objectUrlRef.current = null
    }
  }, [])

  useEffect(() => {
    if (browserTtsAvailable) {
      const loadVoices = () => {
        try {
          const available = window.speechSynthesis.getVoices() || []
          setVoices(available)
        } catch {
          setVoices([])
        }
      }
      loadVoices()
      if ('onvoiceschanged' in window.speechSynthesis) {
        window.speechSynthesis.onvoiceschanged = loadVoices
      }
    }

    return () => {
      cleanupAudio()
      if (browserTtsAvailable) {
        try {
          window.speechSynthesis.cancel()
        } catch {
          // Ignore
        }
      }
    }
  }, [browserTtsAvailable, cleanupAudio])

  const stop = useCallback(() => {
    cleanupAudio()
    if (browserTtsAvailable) {
      try {
        window.speechSynthesis.cancel()
      } catch {
        // Ignore
      }
    }
    setIsSynthesizing(false)
    setSpeakingMessageId(null)
  }, [browserTtsAvailable, cleanupAudio])

  const speakWithBrowserFallback = useCallback(
    (messageId: string, cleaned: string) => {
      if (!browserTtsAvailable) {
        setActiveEngine('unavailable')
        setSpeakingMessageId(null)
        setError('Text-to-speech is unavailable in this browser.')
        return
      }

      setActiveEngine('browser-tts')
      try {
        window.speechSynthesis.cancel()
      } catch {
        // Ignore
      }

      try {
        const utterance = new window.SpeechSynthesisUtterance(cleaned)
        utterance.rate = Math.max(0.5, Math.min(2.0, rate))

        if (selectedVoiceURI && voices.length > 0) {
          const matched = voices.find((v) => v.voiceURI === selectedVoiceURI)
          if (matched) {
            utterance.voice = matched
          }
        }

        utterance.onend = () => {
          setSpeakingMessageId((current) =>
            current === messageId ? null : current,
          )
        }
        utterance.onerror = () => {
          setSpeakingMessageId(null)
          setError('Unable to play browser voice output.')
        }

        setSpeakingMessageId(messageId)
        window.speechSynthesis.speak(utterance)
      } catch {
        setSpeakingMessageId(null)
        setError('Text-to-speech playback failed.')
      }
    },
    [browserTtsAvailable, rate, selectedVoiceURI, voices],
  )

  const speak = useCallback(
    async (messageId: string, text: string) => {
      const cleaned = text.trim()
      if (!cleaned) {
        return
      }

      setError(null)
      setFallbackNotice(null)

      // Cancel any active audio or browser speech to prevent overlapping playback.
      stop()

      setIsSynthesizing(true)
      setSpeakingMessageId(messageId)

      try {
        const audioBlob = await synthesizeSpeech(cleaned)
        const url = URL.createObjectURL(audioBlob)
        objectUrlRef.current = url

        const audio = new Audio(url)
        audio.playbackRate = Math.max(0.5, Math.min(2.0, rate))
        audioRef.current = audio

        audio.onended = () => {
          cleanupAudio()
          setSpeakingMessageId((current) =>
            current === messageId ? null : current,
          )
        }
        audio.onerror = () => {
          cleanupAudio()
          setSpeakingMessageId(null)
          setError('Unable to play ElevenLabs audio.')
        }

        setActiveEngine('elevenlabs')
        setIsSynthesizing(false)
        await audio.play()
      } catch (err) {
        setIsSynthesizing(false)
        cleanupAudio()

        if (browserTtsAvailable) {
          const reason =
            err instanceof VoiceApiError
              ? err.message
              : 'ElevenLabs TTS unavailable.'
          setFallbackNotice(
            `${reason} Using browser text-to-speech fallback.`,
          )
          speakWithBrowserFallback(messageId, cleaned)
        } else {
          setSpeakingMessageId(null)
          setError(
            err instanceof VoiceApiError
              ? err.message
              : 'Text-to-speech synthesis failed.',
          )
        }
      }
    },
    [browserTtsAvailable, cleanupAudio, rate, speakWithBrowserFallback, stop],
  )

  return {
    isSupported,
    activeEngine,
    speakingMessageId,
    isSynthesizing,
    voices,
    selectedVoiceURI,
    setSelectedVoiceURI,
    rate,
    setRate,
    error,
    fallbackNotice,
    speak,
    stop,
  }
}
