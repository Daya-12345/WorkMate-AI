import {
  AlertTriangle,
  Bot,
  CheckCircle2,
  ExternalLink,
  EyeOff,
  ShieldAlert,
  Square,
  Ticket,
  User,
  Volume2,
  Wrench,
  XCircle,
} from 'lucide-react'
import type { ChatMessageItem } from '../types/chat'
import { CitationList } from './CitationList'

interface ChatMessageProps {
  message: ChatMessageItem
  ttsSupported?: boolean
  isSpeaking?: boolean
  ttsEngine?: string
  isLatestMessage?: boolean
  isLoading?: boolean
  onConfirmTicket?: () => void
  onCancelTicket?: () => void
  onSpeak?: (messageId: string, text: string) => void
  onStopSpeaking?: () => void
}

export function ChatMessage({
  message,
  ttsSupported = false,
  isSpeaking = false,
  ttsEngine = 'elevenlabs',
  isLatestMessage = false,
  isLoading = false,
  onConfirmTicket,
  onCancelTicket,
  onSpeak,
  onStopSpeaking,
}: ChatMessageProps) {
  const isUser = message.role === 'user'

  if (isUser) {
    return (
      <div className="flex items-start justify-end gap-3">
        <div className="max-w-2xl rounded-2xl rounded-tr-sm bg-indigo-600 px-4 py-3 text-sm leading-relaxed whitespace-pre-wrap text-white shadow-sm">
          {message.content}
        </div>
        <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-slate-200 text-slate-700">
          <User className="h-4 w-4" />
        </div>
      </div>
    )
  }

  return (
    <div className="flex items-start gap-3">
      <div
        className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-lg text-white shadow-sm ${
          message.isError
            ? 'bg-rose-600'
            : message.guardrailBlocked
              ? 'bg-amber-600'
              : 'bg-indigo-600'
        }`}
      >
        {message.isError ? (
          <AlertTriangle className="h-4 w-4" />
        ) : message.guardrailBlocked ? (
          <ShieldAlert className="h-4 w-4" />
        ) : (
          <Bot className="h-4 w-4" />
        )}
      </div>

      <div
        className={`max-w-3xl flex-1 rounded-2xl rounded-tl-sm border px-4 py-3 shadow-sm ${
          message.isError
            ? 'border-rose-200 bg-rose-50/70'
            : message.guardrailBlocked
              ? 'border-amber-200 bg-amber-50/60'
              : 'border-slate-200 bg-white'
        }`}
      >
        <div className="mb-2 flex items-start justify-between gap-2">
          <div className="flex flex-wrap items-center gap-1.5">
            {message.questionCategory && !message.isError && (
              <span className="rounded-md bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-600">
                {message.questionCategory.replace('_', ' ')}
              </span>
            )}
            {message.mcpToolUsed && (
              <span className="inline-flex items-center gap-1 rounded-md bg-emerald-50 px-2 py-0.5 text-[11px] font-medium text-emerald-700">
                <Wrench className="h-3 w-3" />
                MCP: {message.mcpToolUsed}
              </span>
            )}
            {message.guardrailBlocked && (
              <span className="inline-flex items-center gap-1 rounded-md bg-amber-100 px-2 py-0.5 text-[11px] font-medium text-amber-900">
                <ShieldAlert className="h-3 w-3" />
                Blocked by security guardrails
                {message.guardrailReason ? ` (${message.guardrailReason})` : ''}
              </span>
            )}
            {message.piiRedacted && (
              <span className="inline-flex items-center gap-1 rounded-md bg-sky-50 px-2 py-0.5 text-[11px] font-medium text-sky-800">
                <EyeOff className="h-3 w-3" />
                Sensitive PII was redacted before processing
              </span>
            )}
          </div>

          {!message.isError && onSpeak && onStopSpeaking && (
            <button
              type="button"
              disabled={!ttsSupported}
              onClick={() =>
                isSpeaking ? onStopSpeaking() : onSpeak(message.id, message.content)
              }
              aria-label={
                !ttsSupported
                  ? 'Text-to-speech unavailable'
                  : isSpeaking
                    ? 'Stop reading aloud'
                    : 'Read answer aloud'
              }
              title={
                !ttsSupported
                  ? 'Text-to-speech is not supported in this browser'
                  : isSpeaking
                    ? 'Stop speaking'
                    : 'Read answer aloud'
              }
              className={`inline-flex shrink-0 items-center gap-1 rounded-lg border px-2 py-1 text-[11px] font-medium transition ${
                !ttsSupported
                  ? 'cursor-not-allowed border-slate-200 bg-slate-50 text-slate-400'
                  : isSpeaking
                    ? 'border-indigo-300 bg-indigo-50 text-indigo-700 hover:bg-indigo-100'
                    : 'border-slate-200 bg-slate-50 text-slate-600 hover:border-indigo-300 hover:bg-indigo-50 hover:text-indigo-700'
              }`}
            >
              {isSpeaking ? (
                <>
                  <Square className="h-3 w-3 fill-current" />
                  <span>
                    Stop ({ttsEngine === 'elevenlabs' ? 'ElevenLabs' : 'Browser'})
                  </span>
                </>
              ) : (
                <>
                  <Volume2 className="h-3.5 w-3.5" />
                  <span>Listen</span>
                </>
              )}
            </button>
          )}
        </div>

        {/* Plain text rendering prevents raw HTML / XSS execution */}
        <div
          className={`text-sm leading-relaxed whitespace-pre-wrap ${
            message.isError ? 'text-rose-900' : 'text-slate-800'
          }`}
        >
          {message.content}
        </div>

        {/* Pending Ticket Preview with Confirm / Cancel */}
        {message.pendingTicket && (
          <div className="mt-3 rounded-xl border border-indigo-200 bg-indigo-50/50 p-3.5 text-xs">
            <div className="mb-2 flex items-center gap-1.5 font-semibold text-indigo-900">
              <Ticket className="h-4 w-4 text-indigo-600" />
              IT Ticket Preview (Awaiting Confirmation)
            </div>
            <dl className="grid grid-cols-1 gap-1.5 text-slate-700 sm:grid-cols-3">
              <div>
                <dt className="text-[11px] font-medium text-slate-500">Title</dt>
                <dd className="font-semibold text-slate-900">
                  {message.pendingTicket.title}
                </dd>
              </div>
              <div>
                <dt className="text-[11px] font-medium text-slate-500">Category</dt>
                <dd className="font-medium">{message.pendingTicket.category}</dd>
              </div>
              <div>
                <dt className="text-[11px] font-medium text-slate-500">Priority</dt>
                <dd className="font-medium">{message.pendingTicket.priority}</dd>
              </div>
            </dl>
            <p className="mt-2 text-slate-600">
              {message.pendingTicket.description}
            </p>
            {isLatestMessage && onConfirmTicket && onCancelTicket && (
              <div className="mt-3 flex items-center gap-2">
                <button
                  type="button"
                  disabled={isLoading}
                  onClick={onConfirmTicket}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-indigo-700 disabled:opacity-50"
                >
                  <CheckCircle2 className="h-3.5 w-3.5" />
                  Confirm Ticket
                </button>
                <button
                  type="button"
                  disabled={isLoading}
                  onClick={onCancelTicket}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
                >
                  <XCircle className="h-3.5 w-3.5" />
                  Cancel
                </button>
              </div>
            )}
          </div>
        )}

        {/* Confirmed Monday.com Ticket Card */}
        {message.createdTicket && (
          <div className="mt-3 rounded-xl border border-emerald-200 bg-emerald-50/70 p-3.5 text-xs">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-1.5 font-semibold text-emerald-900">
                <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                Monday.com Ticket Created (#{message.createdTicket.ticket_id})
              </div>
              {message.createdTicket.url && (
                <a
                  href={message.createdTicket.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-1 rounded-lg border border-emerald-300 bg-white px-2.5 py-1 text-xs font-medium text-emerald-800 hover:bg-emerald-100"
                >
                  <span>Open in Monday.com</span>
                  <ExternalLink className="h-3 w-3" />
                </a>
              )}
            </div>
            <p className="mt-1.5 text-emerald-900">
              <span className="font-medium">{message.createdTicket.title}</span> —{' '}
              {message.createdTicket.category} ({message.createdTicket.priority})
            </p>
          </div>
        )}

        {message.citations && message.citations.length > 0 && (
          <CitationList citations={message.citations} />
        )}
      </div>
    </div>
  )
}
