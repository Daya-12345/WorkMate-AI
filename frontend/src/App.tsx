import { useCallback, useEffect, useState } from 'react'
import { ChatWindow } from './components/ChatWindow'
import { Sidebar } from './components/Sidebar'
import { useSpeechSynthesis } from './hooks/useSpeechSynthesis'
import { ApiError, checkBackendHealth, sendChatMessage } from './services/api'
import type {
  ChatMessageItem,
  ConversationSession,
  HelpdeskSection,
} from './types/chat'

function createNewSession(): ConversationSession {
  const randomSuffix = Math.random().toString(36).slice(2, 10)
  return {
    id: `conv-${randomSuffix}`,
    title: 'New Conversation',
    messages: [],
    updatedAt: new Date().toISOString(),
  }
}

export default function App() {
  const [conversations, setConversations] = useState<ConversationSession[]>(() => [
    createNewSession(),
  ])
  const [activeConversationId, setActiveConversationId] = useState<string>(
    () => conversations[0].id,
  )
  const [activeSection, setActiveSection] = useState<HelpdeskSection>('chat')
  const [demoSessionToken, setDemoSessionToken] = useState<string>('')
  const [speechLanguage, setSpeechLanguage] = useState<string>('en-IN')
  const [isLoading, setIsLoading] = useState<boolean>(false)
  const [backendOnline, setBackendOnline] = useState<boolean | null>(null)
  const [mobileSidebarOpen, setMobileSidebarOpen] = useState<boolean>(false)

  const {
    isSupported: ttsSupported,
    activeEngine: ttsEngine,
    fallbackNotice: ttsFallbackNotice,
    speakingMessageId,
    voices: ttsVoices,
    selectedVoiceURI,
    setSelectedVoiceURI,
    rate: speechRate,
    setRate: setSpeechRate,
    speak,
    stop: stopSpeaking,
  } = useSpeechSynthesis()

  useEffect(() => {
    let mounted = true
    checkBackendHealth()
      .then(() => {
        if (mounted) setBackendOnline(true)
      })
      .catch(() => {
        if (mounted) setBackendOnline(false)
      })
    return () => {
      mounted = false
    }
  }, [])

  const activeConversation =
    conversations.find((c) => c.id === activeConversationId) || conversations[0]

  const handleNewChat = useCallback(() => {
    stopSpeaking()
    const fresh = createNewSession()
    setConversations((prev) => [fresh, ...prev])
    setActiveConversationId(fresh.id)
    setActiveSection('chat')
  }, [stopSpeaking])

  const handleSelectConversation = useCallback(
    (id: string) => {
      stopSpeaking()
      setActiveConversationId(id)
      setActiveSection('chat')
    },
    [stopSpeaking],
  )

  const handleSelectSection = useCallback(
    (section: HelpdeskSection) => {
      stopSpeaking()
      setActiveSection(section)
    },
    [stopSpeaking],
  )

  const handleSendMessage = useCallback(
    async (rawMessage: string) => {
      const trimmed = rawMessage.trim()
      if (!trimmed || isLoading) {
        return
      }

      stopSpeaking()
      const targetConvId = activeConversation.id
      const userMsg: ChatMessageItem = {
        id: `msg-${Date.now()}-u`,
        role: 'user',
        content: trimmed,
        timestamp: new Date().toISOString(),
      }

      setConversations((prev) =>
        prev.map((conv) =>
          conv.id === targetConvId
            ? {
                ...conv,
                title:
                  conv.messages.length === 0
                    ? trimmed.slice(0, 36) + (trimmed.length > 36 ? '...' : '')
                    : conv.title,
                messages: [...conv.messages, userMsg],
                updatedAt: new Date().toISOString(),
              }
            : conv,
        ),
      )

      setIsLoading(true)
      try {
        const res = await sendChatMessage(
          { message: trimmed, conversation_id: targetConvId },
          demoSessionToken,
        )
        setBackendOnline(true)

        const assistantMsg: ChatMessageItem = {
          id: `msg-${Date.now()}-a`,
          role: 'assistant',
          content: res.answer,
          timestamp: new Date().toISOString(),
          citations: res.citations,
          questionCategory: res.question_category,
          intent: res.intent,
          guardrailBlocked: res.guardrail_blocked,
          guardrailReason: res.guardrail_reason,
          piiRedacted: res.pii_redacted,
          mcpToolUsed: res.mcp_tool_used,
          pendingTicket: res.pending_ticket,
          createdTicket: res.created_ticket,
        }

        setConversations((prev) =>
          prev.map((conv) =>
            conv.id === targetConvId
              ? {
                  ...conv,
                  messages: [...conv.messages, assistantMsg],
                  updatedAt: new Date().toISOString(),
                }
              : conv,
          ),
        )
      } catch (err) {
        const errorText =
          err instanceof ApiError
            ? err.message
            : 'An unexpected error occurred while contacting WorkMate AI.'
        if (err instanceof ApiError && err.status === 0) {
          setBackendOnline(false)
        }

        const errorMsg: ChatMessageItem = {
          id: `msg-${Date.now()}-e`,
          role: 'assistant',
          content: errorText,
          timestamp: new Date().toISOString(),
          isError: true,
        }

        setConversations((prev) =>
          prev.map((conv) =>
            conv.id === targetConvId
              ? {
                  ...conv,
                  messages: [...conv.messages, errorMsg],
                  updatedAt: new Date().toISOString(),
                }
              : conv,
          ),
        )
      } finally {
        setIsLoading(false)
      }
    },
    [activeConversation.id, demoSessionToken, isLoading, stopSpeaking],
  )

  return (
    <div className="flex h-screen w-screen overflow-hidden bg-slate-50">
      <Sidebar
        conversations={conversations}
        activeConversationId={activeConversation.id}
        activeSection={activeSection}
        demoSessionToken={demoSessionToken}
        mobileOpen={mobileSidebarOpen}
        onCloseMobile={() => setMobileSidebarOpen(false)}
        onNewChat={handleNewChat}
        onSelectConversation={handleSelectConversation}
        onSelectSection={handleSelectSection}
        onChangeDemoToken={setDemoSessionToken}
      />
      <ChatWindow
        messages={activeConversation.messages}
        conversationId={activeConversation.id}
        activeSection={activeSection}
        isLoading={isLoading}
        backendOnline={backendOnline}
        demoSessionToken={demoSessionToken}
        speechLanguage={speechLanguage}
        onChangeSpeechLanguage={setSpeechLanguage}
        ttsSupported={ttsSupported}
        ttsEngine={ttsEngine}
        ttsFallbackNotice={ttsFallbackNotice}
        speakingMessageId={speakingMessageId}
        ttsVoices={ttsVoices}
        selectedVoiceURI={selectedVoiceURI}
        onChangeVoiceURI={setSelectedVoiceURI}
        speechRate={speechRate}
        onChangeSpeechRate={setSpeechRate}
        onSpeak={speak}
        onStopSpeaking={stopSpeaking}
        onChangeDemoToken={setDemoSessionToken}
        onSendMessage={handleSendMessage}
        onOpenMobileSidebar={() => setMobileSidebarOpen(true)}
      />
    </div>
  )
}
