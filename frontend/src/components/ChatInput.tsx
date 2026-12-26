import { type KeyboardEvent, useEffect, useState } from 'react'
import { Mic, MicOff, Send, X } from 'lucide-react'
import { useSpeechRecognition } from '../hooks/useSpeechRecognition'

interface ChatInputProps {
  onSend: (message: string) => void
  disabled?: boolean
  speechLanguage?: string
}

export function ChatInput({
  onSend,
  disabled = false,
  speechLanguage = 'en-IN',
}: ChatInputProps) {
  const [value, setValue] = useState('')
  const {
    isSupported,
    activeEngine,
    status,
    transcript,
    error,
    fallbackNotice,
    setLanguage,
    startListening,
    stopListening,
    cancelListening,
    clearTranscript,
  } = useSpeechRecognition(speechLanguage)

  useEffect(() => {
    setLanguage(speechLanguage)
  }, [speechLanguage, setLanguage])

  useEffect(() => {
    if (transcript) {
      setValue(transcript)
    }
  }, [transcript])

  const isListening = status === 'listening'
  const isProcessing = status === 'processing'

  const handleSubmit = () => {
    const trimmed = value.trim()
    if (!trimmed || disabled) {
      return
    }
    if (isListening) {
      stopListening()
    }
    onSend(trimmed)
    setValue('')
    clearTranscript()
  }

  const handleKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      handleSubmit()
    }
  }

  const handleMicToggle = () => {
    if (isListening) {
      stopListening()
    } else {
      startListening()
    }
  }

  const handleCancelVoice = () => {
    cancelListening()
    setValue('')
  }

  return (
    <div className="border-t border-slate-200 bg-white px-4 py-3 sm:px-6">
      <div className="mx-auto max-w-4xl space-y-2">
        {(isListening || isProcessing || error || fallbackNotice) && (
          <div
            role="status"
            className={`flex items-center justify-between rounded-lg px-3 py-1.5 text-xs ${
              error
                ? 'border border-rose-200 bg-rose-50 text-rose-800'
                : fallbackNotice
                  ? 'border border-amber-200 bg-amber-50 text-amber-800'
                  : 'border border-indigo-200 bg-indigo-50 text-indigo-800'
            }`}
          >
            <div className="flex items-center gap-2">
              {isListening && (
                <span className="h-2.5 w-2.5 animate-pulse rounded-full bg-rose-500" />
              )}
              <span>
                {error
                  ? error
                  : isListening
                    ? `Listening (${speechLanguage} via ${activeEngine === 'groq-whisper' ? 'Groq Whisper' : 'Browser STT'})... Speak now, then review text before sending.`
                    : isProcessing
                      ? 'Transcribing audio...'
                      : fallbackNotice}
              </span>
            </div>
            {(isListening || isProcessing) && (
              <button
                type="button"
                onClick={handleCancelVoice}
                aria-label="Cancel voice input"
                title="Cancel voice input"
                className="inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-[11px] font-medium text-indigo-700 hover:bg-indigo-100"
              >
                <X className="h-3.5 w-3.5" />
                Cancel
              </button>
            )}
          </div>
        )}

        <div className="flex items-end gap-2">
          <button
            type="button"
            onClick={handleMicToggle}
            disabled={disabled || !isSupported}
            aria-label={
              !isSupported
                ? 'Voice input unavailable in this browser'
                : isListening
                  ? 'Stop voice input'
                  : 'Start voice input'
            }
            title={
              !isSupported
                ? 'Speech recognition is not supported in this browser'
                : isListening
                  ? 'Stop recording'
                  : 'Speak your question'
            }
            className={`inline-flex h-[44px] w-[44px] shrink-0 items-center justify-center rounded-xl border transition ${
              !isSupported
                ? 'cursor-not-allowed border-slate-200 bg-slate-100 text-slate-400'
                : isListening
                  ? 'border-rose-300 bg-rose-50 text-rose-600 hover:bg-rose-100'
                  : 'border-slate-300 bg-slate-50 text-slate-600 hover:border-indigo-300 hover:bg-indigo-50 hover:text-indigo-700'
            } disabled:opacity-60`}
          >
            {isListening ? <MicOff className="h-4 w-4" /> : <Mic className="h-4 w-4" />}
          </button>

          <textarea
            rows={1}
            value={value}
            disabled={disabled}
            onChange={(e) => setValue(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="Ask an HR policy, IT support, or employee leave question... (Enter to send, Shift+Enter for new line)"
            className="max-h-36 min-h-[44px] flex-1 resize-y rounded-xl border border-slate-300 bg-slate-50 px-3.5 py-2.5 text-sm text-slate-900 placeholder:text-slate-400 focus:border-indigo-500 focus:bg-white focus:outline-none disabled:cursor-not-allowed disabled:opacity-60"
          />

          <button
            type="button"
            onClick={handleSubmit}
            disabled={disabled || !value.trim()}
            aria-label="Send message"
            className="inline-flex h-[44px] items-center gap-2 rounded-xl bg-indigo-600 px-4 text-sm font-medium text-white shadow-xs transition hover:bg-indigo-700 disabled:cursor-not-allowed disabled:bg-slate-300"
          >
            <Send className="h-4 w-4" />
            <span className="hidden sm:inline">Send</span>
          </button>
        </div>
      </div>
    </div>
  )
}
