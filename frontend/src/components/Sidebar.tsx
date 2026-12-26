import {
  Briefcase,
  Laptop,
  MessageSquare,
  Plus,
  Settings,
  ShieldCheck,
  Ticket,
  UserCheck,
  X,
} from 'lucide-react'
import type { ConversationSession, HelpdeskSection } from '../types/chat'
import { DemoSessionSelector } from './DemoSessionSelector'

interface SidebarProps {
  conversations: ConversationSession[]
  activeConversationId: string
  activeSection: HelpdeskSection
  demoSessionToken: string
  mobileOpen: boolean
  onCloseMobile: () => void
  onNewChat: () => void
  onSelectConversation: (id: string) => void
  onSelectSection: (section: HelpdeskSection) => void
  onChangeDemoToken: (token: string) => void
}

const NAV_ITEMS: { id: HelpdeskSection; label: string; icon: typeof Briefcase }[] = [
  { id: 'hr', label: 'HR Helpdesk', icon: Briefcase },
  { id: 'it', label: 'IT Helpdesk', icon: Laptop },
  { id: 'employee', label: 'Employee Services', icon: UserCheck },
  { id: 'tickets', label: 'My Tickets', icon: Ticket },
  { id: 'settings', label: 'Settings', icon: Settings },
]

export function Sidebar({
  conversations,
  activeConversationId,
  activeSection,
  demoSessionToken,
  mobileOpen,
  onCloseMobile,
  onNewChat,
  onSelectConversation,
  onSelectSection,
  onChangeDemoToken,
}: SidebarProps) {
  const content = (
    <aside className="flex h-full w-72 flex-col border-r border-slate-200 bg-white">
      {/* Brand Header */}
      <div className="flex items-center justify-between border-b border-slate-200 px-4 py-3.5">
        <div className="flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-indigo-600 text-white shadow-xs">
            <ShieldCheck className="h-5 w-5" />
          </div>
          <div>
            <h1 className="text-sm font-bold text-slate-900">WorkMate AI</h1>
            <p className="text-[11px] text-slate-500">HR &amp; IT Helpdesk</p>
          </div>
        </div>
        <button
          type="button"
          onClick={onCloseMobile}
          className="rounded-lg p-1 text-slate-500 hover:bg-slate-100 lg:hidden"
          aria-label="Close sidebar"
        >
          <X className="h-5 w-5" />
        </button>
      </div>

      {/* New Chat */}
      <div className="p-3">
        <button
          type="button"
          onClick={() => {
            onNewChat()
            onCloseMobile()
          }}
          className="flex w-full items-center justify-center gap-2 rounded-xl bg-indigo-600 px-3 py-2.5 text-sm font-medium text-white shadow-xs transition hover:bg-indigo-700"
        >
          <Plus className="h-4 w-4" />
          New Chat
        </button>
      </div>

      {/* Helpdesk Navigation */}
      <div className="px-3 pb-2">
        <p className="mb-1.5 px-2 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
          Workspaces
        </p>
        <nav className="space-y-0.5">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon
            const active = activeSection === item.id
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => {
                  onSelectSection(item.id)
                  onCloseMobile()
                }}
                className={`flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2 text-sm font-medium transition ${
                  active
                    ? 'bg-indigo-50 text-indigo-700'
                    : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'
                }`}
              >
                <Icon className="h-4 w-4 shrink-0" />
                {item.label}
              </button>
            )
          })}
        </nav>
      </div>

      {/* Recent Conversations (browser session only) */}
      <div className="flex-1 overflow-y-auto px-3 py-2">
        <p className="mb-1.5 px-2 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
          Recent Conversations
        </p>
        <div className="space-y-1">
          {conversations.map((conv) => {
            const isActive = conv.id === activeConversationId && activeSection !== 'settings'
            return (
              <button
                key={conv.id}
                type="button"
                onClick={() => {
                  onSelectConversation(conv.id)
                  onCloseMobile()
                }}
                className={`flex w-full items-center gap-2 rounded-lg px-2.5 py-2 text-left text-xs transition ${
                  isActive
                    ? 'bg-slate-100 font-semibold text-slate-900'
                    : 'text-slate-600 hover:bg-slate-50 hover:text-slate-900'
                }`}
              >
                <MessageSquare className="h-3.5 w-3.5 shrink-0 text-slate-400" />
                <span className="truncate">{conv.title}</span>
              </button>
            )
          })}
        </div>
      </div>

      {/* Demo Session Selector */}
      <div className="border-t border-slate-200 p-3">
        <DemoSessionSelector
          selectedToken={demoSessionToken}
          onChangeToken={onChangeDemoToken}
          compact
        />
      </div>
    </aside>
  )

  return (
    <>
      {/* Desktop sidebar */}
      <div className="hidden lg:block lg:h-full">{content}</div>

      {/* Mobile drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-40 flex lg:hidden">
          <div
            className="fixed inset-0 bg-slate-900/40"
            onClick={onCloseMobile}
            aria-hidden="true"
          />
          <div className="relative z-50 h-full">{content}</div>
        </div>
      )}
    </>
  )
}
