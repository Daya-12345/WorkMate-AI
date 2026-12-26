import { useCallback, useEffect, useRef, useState } from 'react'
import { transcribeAudio, VoiceApiError } from '../services/voiceApi'

export type RecognitionStatus = 'idle' | 'listening' | 'processing' | 'error'
export type SttEngine = 'groq-whisper' | 'browser-web-speech' | 'unavailable'

interface SpeechRecognitionErrorEventLike extends Event {
  error: string
}

interface SpeechRecognitionResultEventLike extends Event {
  results: {
    length: number
    [index: number]: {
      isFinal: boolean
      [index: number]: {
        transcript: string
      }
    }
  }
}

interface SpeechRecognitionLike extends EventTarget {
  lang: string
  continuous: boolean
  interimResults: boolean
  maxAlternatives: number
  onstart: (() => void) | null
  onresult: ((event: SpeechRecognitionResultEventLike) => void) | null
  onerror: ((event: SpeechRecognitionErrorEventLike) => void) | null
  onend: (() => void) | null
  start: () => void
  stop: () => void
  abort: () => void
}

type SpeechRecognitionConstructor = new () => SpeechRecognitionLike

function getSpeechRecognitionConstructor(): SpeechRecognitionConstructor | null {
  if (typeof window === 'undefined') {
    return null
  }
  const win = window as unknown as {
    SpeechRecognition?: SpeechRecognitionConstructor
    webkitSpeechRecognition?: SpeechRecognitionConstructor
  }
  return win.SpeechRecognition || win.webkitSpeechRecognition || null
}

function hasMediaRecorderSupport(): boolean {
  return (
    typeof window !== 'undefined' &&
    typeof navigator !== 'undefined' &&
    Boolean(navigator.mediaDevices?.getUserMedia) &&
    typeof MediaRecorder !== 'undefined'
  )
}

function mapRecognitionError(code: string): string {
  switch (code) {
    case 'not-allowed':
    case 'service-not-allowed':
      return 'Microphone permission was denied. Please allow microphone access or use text chat.'
    case 'audio-capture':
      return 'No microphone was found. Please connect a microphone or use text chat.'
    case 'no-speech':
      return 'No speech was detected. Please try speaking again.'
    case 'network':
      return 'Network error during speech recognition. Please check your connection.'
    case 'aborted':
      return 'Voice input was cancelled.'
    default:
      return 'Speech recognition service is unavailable. You can continue using text chat.'
  }
}

export interface UseSpeechRecognitionResult {
  isSupported: boolean
  activeEngine: SttEngine
  status: RecognitionStatus
  transcript: string
  error: string | null
  fallbackNotice: string | null
  language: string
  setLanguage: (lang: string) => void
  startListening: () => void
  stopListening: () => void
  cancelListening: () => void
  clearTranscript: () => void
}

export function useSpeechRecognition(
  defaultLanguage = 'en-IN',
): UseSpeechRecognitionResult {
  const mediaRecorderSupported = hasMediaRecorderSupport()
  const webSpeechSupported = getSpeechRecognitionConstructor() !== null

  const [isSupported] = useState<boolean>(
    () => mediaRecorderSupported || webSpeechSupported,
  )
  const [activeEngine, setActiveEngine] = useState<SttEngine>(() =>
    mediaRecorderSupported
      ? 'groq-whisper'
      : webSpeechSupported
        ? 'browser-web-speech'
        : 'unavailable',
  )
  const [status, setStatus] = useState<RecognitionStatus>('idle')
  const [transcript, setTranscript] = useState<string>('')
  const [error, setError] = useState<string | null>(null)
  const [fallbackNotice, setFallbackNotice] = useState<string | null>(null)
  const [language, setLanguage] = useState<string>(defaultLanguage)

  const recognitionRef = useRef<SpeechRecognitionLike | null>(null)
  const mediaRecorderRef = useRef<MediaRecorder | null>(null)
  const mediaStreamRef = useRef<MediaStream | null>(null)
  const chunksRef = useRef<Blob[]>([])
  const cancelledRef = useRef<boolean>(false)

  const releaseMediaStream = useCallback(() => {
    if (mediaStreamRef.current) {
      for (const track of mediaStreamRef.current.getTracks()) {
        track.stop()
      }
      mediaStreamRef.current = null
    }
  }, [])

  useEffect(() => {
    return () => {
      if (recognitionRef.current) {
        try {
          recognitionRef.current.abort()
        } catch {
          // Ignore cleanup errors
        }
        recognitionRef.current = null
      }
      if (mediaRecorderRef.current && mediaRecorderRef.current.state !== 'inactive') {
        try {
          mediaRecorderRef.current.stop()
        } catch {
          // Ignore
        }
      }
      releaseMediaStream()
    }
  }, [releaseMediaStream])

  const startBrowserWebSpeech = useCallback(() => {
    const RecognitionCtor = getSpeechRecognitionConstructor()
    if (!RecognitionCtor) {
      setStatus('error')
      setError('Speech recognition is not supported in this browser. Please use text chat.')
      return
    }

    if (recognitionRef.current) {
      try {
        recognitionRef.current.abort()
      } catch {
        // Ignore
      }
    }

    cancelledRef.current = false
    setError(null)
    setActiveEngine('browser-web-speech')

    try {
      const recognition = new RecognitionCtor()
      recognition.lang = language
      recognition.continuous = false
      recognition.interimResults = true
      recognition.maxAlternatives = 1

      recognition.onstart = () => {
        setStatus('listening')
      }

      recognition.onresult = (event) => {
        if (cancelledRef.current) {
          return
        }
        let combined = ''
        for (let i = 0; i < event.results.length; i += 1) {
          const piece = event.results[i]?.[0]?.transcript ?? ''
          combined += piece
        }
        setTranscript(combined.trim())
      }

      recognition.onerror = (event) => {
        if (cancelledRef.current && event.error === 'aborted') {
          setStatus('idle')
          return
        }
        setStatus('error')
        setError(mapRecognitionError(event.error))
      }

      recognition.onend = () => {
        recognitionRef.current = null
        setStatus((prev) => (prev === 'error' ? 'error' : 'idle'))
      }

      recognitionRef.current = recognition
      recognition.start()
    } catch {
      setStatus('error')
      setError('Unable to start microphone recording. Please use text chat.')
    }
  }, [language])

  const startGroqRecorder = useCallback(async () => {
    cancelledRef.current = false
    setError(null)
    setFallbackNotice(null)
    chunksRef.current = []

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      if (cancelledRef.current) {
        for (const track of stream.getTracks()) {
          track.stop()
        }
        return
      }

      mediaStreamRef.current = stream
      const mimeType = MediaRecorder.isTypeSupported('audio/webm;codecs=opus')
        ? 'audio/webm;codecs=opus'
        : MediaRecorder.isTypeSupported('audio/webm')
          ? 'audio/webm'
          : ''

      const recorder = mimeType
        ? new MediaRecorder(stream, { mimeType })
        : new MediaRecorder(stream)

      recorder.ondataavailable = (event: BlobEvent) => {
        if (event.data && event.data.size > 0) {
          chunksRef.current.push(event.data)
        }
      }

      recorder.onstop = async () => {
        releaseMediaStream()
        mediaRecorderRef.current = null

        if (cancelledRef.current) {
          chunksRef.current = []
          setStatus('idle')
          return
        }

        const audioBlob = new Blob(chunksRef.current, {
          type: recorder.mimeType || 'audio/webm',
        })
        chunksRef.current = []

        if (audioBlob.size === 0) {
          setStatus('error')
          setError('No audio was captured. Please try speaking again.')
          return
        }

        setStatus('processing')
        try {
          const result = await transcribeAudio(audioBlob, language)
          setActiveEngine('groq-whisper')
          setTranscript(result.transcript)
          setStatus('idle')
        } catch (err) {
          if (getSpeechRecognitionConstructor() !== null) {
            setActiveEngine('browser-web-speech')
            setFallbackNotice(
              'Groq Whisper is unavailable; switched to browser speech recognition fallback.',
            )
            setStatus('error')
            setError(
              err instanceof VoiceApiError
                ? `${err.message} Click the mic again to use browser speech fallback.`
                : 'Groq Whisper unavailable. Click the mic again to use browser speech fallback.',
            )
          } else {
            setStatus('error')
            setError(
              err instanceof VoiceApiError
                ? err.message
                : 'Speech transcription failed. You can continue using text chat.',
            )
          }
        }
      }

      mediaRecorderRef.current = recorder
      setActiveEngine('groq-whisper')
      setStatus('listening')
      recorder.start()
    } catch (err) {
      releaseMediaStream()
      const name = err instanceof DOMException ? err.name : ''
      if (name === 'NotAllowedError' || name === 'PermissionDeniedError') {
        setStatus('error')
        setError(mapRecognitionError('not-allowed'))
      } else if (name === 'NotFoundError' || name === 'DevicesNotFoundError') {
        setStatus('error')
        setError(mapRecognitionError('audio-capture'))
      } else if (getSpeechRecognitionConstructor() !== null) {
        setFallbackNotice('Using browser speech recognition fallback.')
        startBrowserWebSpeech()
      } else {
        setStatus('error')
        setError('Unable to access microphone. You can continue using text chat.')
      }
    }
  }, [language, releaseMediaStream, startBrowserWebSpeech])

  const startListening = useCallback(() => {
    if (hasMediaRecorderSupport() && activeEngine !== 'browser-web-speech') {
      void startGroqRecorder()
      return
    }
    if (getSpeechRecognitionConstructor() !== null) {
      startBrowserWebSpeech()
      return
    }
    setStatus('error')
    setError('Speech recognition is not supported in this browser. Please use text chat.')
  }, [activeEngine, startBrowserWebSpeech, startGroqRecorder])

  const stopListening = useCallback(() => {
    if (mediaRecorderRef.current && mediaRecorderRef.current.state !== 'inactive') {
      setStatus('processing')
      try {
        mediaRecorderRef.current.stop()
      } catch {
        setStatus('idle')
      }
      return
    }
    if (recognitionRef.current) {
      setStatus('processing')
      try {
        recognitionRef.current.stop()
      } catch {
        setStatus('idle')
      }
    }
  }, [])

  const cancelListening = useCallback(() => {
    cancelledRef.current = true
    setTranscript('')
    setError(null)
    if (mediaRecorderRef.current && mediaRecorderRef.current.state !== 'inactive') {
      try {
        mediaRecorderRef.current.stop()
      } catch {
        // Ignore
      }
      mediaRecorderRef.current = null
    }
    releaseMediaStream()
    if (recognitionRef.current) {
      try {
        recognitionRef.current.abort()
      } catch {
        // Ignore
      }
      recognitionRef.current = null
    }
    setStatus('idle')
  }, [releaseMediaStream])

  const clearTranscript = useCallback(() => {
    setTranscript('')
  }, [])

  return {
    isSupported,
    activeEngine,
    status,
    transcript,
    error,
    fallbackNotice,
    language,
    setLanguage,
    startListening,
    stopListening,
    cancelListening,
    clearTranscript,
  }
}
