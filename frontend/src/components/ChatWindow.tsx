import { useEffect, useRef } from 'react'
import { Menu, ShieldCheck, Sparkles, Volume2 } from 'lucide-react'
import type { ChatMessageItem, HelpdeskSection } from '../types/chat'
import { ChatInput } from './ChatInput'
import { ChatMessage } from './ChatMessage'
import { DemoSessionSelector } from './DemoSessionSelector'
import { LoadingIndicator } from './LoadingIndicator'
import { MyTicketsView } from './MyTicketsView'
import { SuggestedQuestions } from './SuggestedQuestions'

interface ChatWindowProps {
  messages: ChatMessageItem[]
  conversationId: string
  activeSection: HelpdeskSection
  isLoading: boolean
  backendOnline: boolean | null
  demoSessionToken: string
  speechLanguage: string
  onChangeSpeechLanguage: (lang: string) => void
  ttsSupported: boolean
  ttsEngine: string
  ttsFallbackNotice: string | null
  speakingMessageId: string | null
  ttsVoices: SpeechSynthesisVoice[]
  selectedVoiceURI: string
  onChangeVoiceURI: (uri: string) => void
  speechRate: number
  onChangeSpeechRate: (rate: number) => void
  onSpeak: (messageId: string, text: string) => void
  onStopSpeaking: () => void
  onChangeDemoToken: (token: string) => void
  onSendMessage: (message: string) => void
  onOpenMobileSidebar: () => void
}

const SECTION_DESCRIPTIONS: Record<HelpdeskSection, string> = {
  chat: 'Ask company HR policy, IT support, or personal leave questions.',
  hr: 'HR Helpdesk: Leave policies, hybrid work-from-home, and expense reimbursements.',
  it: 'IT Helpdesk: Password security, VPN access, laptop policies, and incident reporting.',
  employee:
    'Employee Services: Check your personal leave balances, leave history, and profile (requires Demo Session Token).',
  tickets: 'My Tickets: View your Monday.com IT support tickets.',
  settings: 'Configure your demo session, voice preferences, and inspect backend connectivity.',
}

export function ChatWindow({
  messages,
  conversationId,
  activeSection,
  isLoading,
  backendOnline,
  demoSessionToken,
  speechLanguage,
  onChangeSpeechLanguage,
  ttsSupported,
  ttsEngine,
  ttsFallbackNotice,
  speakingMessageId,
  ttsVoices,
  selectedVoiceURI,
  onChangeVoiceURI,
  speechRate,
  onChangeSpeechRate,
  onSpeak,
  onStopSpeaking,
  onChangeDemoToken,
  onSendMessage,
  onOpenMobileSidebar,
}: ChatWindowProps) {
  const bottomRef = useRef<HTMLDivElement | null>(null)

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, isLoading])

  return (
    <div className="flex h-full flex-1 flex-col bg-slate-50">
      {/* Top Bar */}
      <header className="flex items-center justify-between border-b border-slate-200 bg-white px-4 py-3 sm:px-6">
        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={onOpenMobileSidebar}
            className="rounded-lg p-1.5 text-slate-600 hover:bg-slate-100 lg:hidden"
            aria-label="Open menu"
          >
            <Menu className="h-5 w-5" />
          </button>
          <div>
            <div className="flex items-center gap-2">
              <h2 className="text-sm font-semibold text-slate-900">
                WorkMate AI Assistant
              </h2>
              <span className="hidden rounded-md bg-slate-100 px-2 py-0.5 text-[11px] font-mono text-slate-500 sm:inline">
                {conversationId}
              </span>
            </div>
            <p className="text-xs text-slate-500">{SECTION_DESCRIPTIONS[activeSection]}</p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <span
            className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-medium ${
              backendOnline === true
                ? 'bg-emerald-50 text-emerald-700'
                : backendOnline === false
                  ? 'bg-rose-50 text-rose-700'
                  : 'bg-slate-100 text-slate-600'
            }`}
          >
            <span
              className={`h-2 w-2 rounded-full ${
                backendOnline === true
                  ? 'bg-emerald-500'
                  : backendOnline === false
                    ? 'bg-rose-500'
                    : 'bg-slate-400'
              }`}
            />
            {backendOnline === true
              ? 'API Connected'
              : backendOnline === false
                ? 'API Offline'
                : 'Checking API...'}
          </span>
        </div>
      </header>

      {/* Main Content */}
      {activeSection === 'tickets' ? (
        <MyTicketsView demoSessionToken={demoSessionToken} />
      ) : activeSection === 'settings' ? (
        <div className="flex-1 overflow-y-auto p-6">
          <div className="mx-auto max-w-2xl space-y-5">
            <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
              <h3 className="mb-1 text-base font-semibold text-slate-900">
                Development Demo Authentication
              </h3>
              <p className="mb-4 text-sm text-slate-600">
                Select or enter a development-only{' '}
                <code className="rounded bg-slate-100 px-1.5 py-0.5 text-xs">
                  X-Demo-Session-Token
                </code>{' '}
                for testing employee-specific MCP queries.
              </p>
              <DemoSessionSelector
                selectedToken={demoSessionToken}
                onChangeToken={onChangeDemoToken}
              />
            </div>

            <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
              <h3 className="mb-3 flex items-center gap-2 text-base font-semibold text-slate-900">
                <Volume2 className="h-4 w-4 text-indigo-600" />
                Voice Preferences (Browser STT &amp; TTS)
              </h3>
              <div className="space-y-4 text-sm">
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-700">
                    Speech Recognition Language
                  </label>
                  <select
                    value={speechLanguage}
                    onChange={(e) => onChangeSpeechLanguage(e.target.value)}
                    className="w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-800"
                  >
                    <option value="en-IN">English (India) — en-IN</option>
                    <option value="en-US">English (US) — en-US</option>
                    <option value="en-GB">English (UK) — en-GB</option>
                  </select>
                </div>

                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-700">
                    Text-to-Speech Voice
                  </label>
                  <select
                    value={selectedVoiceURI}
                    disabled={!ttsSupported || ttsVoices.length === 0}
                    onChange={(e) => onChangeVoiceURI(e.target.value)}
                    className="w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-800 disabled:bg-slate-100"
                  >
                    <option value="">Browser Default Voice</option>
                    {ttsVoices.map((v) => (
                      <option key={v.voiceURI} value={v.voiceURI}>
                        {v.name} ({v.lang})
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-700">
                    Speech Rate: {speechRate.toFixed(2)}x
                  </label>
                  <input
                    type="range"
                    min="0.75"
                    max="1.5"
                    step="0.05"
                    value={speechRate}
                    onChange={(e) => onChangeSpeechRate(parseFloat(e.target.value))}
                    className="w-full accent-indigo-600"
                  />
                </div>
              </div>
            </div>

            <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
              <h3 className="mb-2 flex items-center gap-2 text-base font-semibold text-slate-900">
                <ShieldCheck className="h-4 w-4 text-indigo-600" />
                Backend Connection
              </h3>
              <p className="text-sm text-slate-600">
                API Base URL:{' '}
                <code className="rounded bg-slate-100 px-1.5 py-0.5 text-xs">
                  {import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000'}
                </code>
              </p>
            </div>
          </div>
        </div>
      ) : (
        <>
          <div className="flex-1 overflow-y-auto px-4 py-6 sm:px-6">
            <div className="mx-auto max-w-4xl space-y-6">
              {messages.length === 0 ? (
                <div className="space-y-6 pt-4">
                  <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs">
                    <div className="mb-2 inline-flex items-center gap-1.5 rounded-full bg-indigo-50 px-3 py-1 text-xs font-medium text-indigo-700">
                      <Sparkles className="h-3.5 w-3.5" />
                      Agentic HR &amp; IT Helpdesk
                    </div>
                    <h2 className="text-2xl font-bold tracking-tight text-slate-900">
                      How can I help you today?
                    </h2>
                    <p className="mt-1.5 text-sm leading-relaxed text-slate-600">
                      WorkMate AI answers company HR and IT policy questions with verified
                      document citations, protects sensitive PII, supports voice input and
                      playback, and securely retrieves employee leave records when a demo
                      session is active.
                    </p>
                  </div>

                  <div>
                    <h3 className="mb-2.5 text-xs font-semibold uppercase tracking-wider text-slate-500">
                      Suggested Questions
                    </h3>
                    <SuggestedQuestions
                      onSelectQuestion={onSendMessage}
                      disabled={isLoading}
                    />
                  </div>
                </div>
              ) : (
                <div className="space-y-5">
                  {ttsFallbackNotice && (
                    <div
                      role="status"
                      className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-1.5 text-xs text-amber-800"
                    >
                      {ttsFallbackNotice}
                    </div>
                  )}
                  {messages.map((msg, idx) => (
                    <ChatMessage
                      key={msg.id}
                      message={msg}
                      ttsSupported={ttsSupported}
                      ttsEngine={ttsEngine}
                      isSpeaking={speakingMessageId === msg.id}
                      isLatestMessage={idx === messages.length - 1}
                      isLoading={isLoading}
                      onConfirmTicket={() => onSendMessage('Confirm')}
                      onCancelTicket={() => onSendMessage('Cancel')}
                      onSpeak={onSpeak}
                      onStopSpeaking={onStopSpeaking}
                    />
                  ))}
                  {isLoading && <LoadingIndicator />}
                  <div ref={bottomRef} />
                </div>
              )}
            </div>
          </div>

          <ChatInput
            onSend={onSendMessage}
            disabled={isLoading}
            speechLanguage={speechLanguage}
          />
        </>
      )}
    </div>
  )
}
