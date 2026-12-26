export interface Citation {
  document_name: string
  category: string
  section: string
  page_number: number
  similarity_score: number
}

export interface PendingTicket {
  title: string
  category: string
  priority: string
  description: string
  request_ref?: string
}

export interface CreatedTicket {
  ticket_id: string
  title: string
  description: string
  category: string
  priority: string
  status: string
  employee_id?: string
  board_id?: string
  url?: string | null
  created_at?: string
}

export interface TicketListApiResponse {
  employee_id: string
  count: number
  tickets: CreatedTicket[]
}

export interface ChatRequestPayload {
  message: string
  conversation_id?: string
}

export interface ChatApiResponse {
  answer: string
  conversation_id: string
  question_category: string
  intent: string
  citations: Citation[]
  guardrail_blocked: boolean
  guardrail_reason: string | null
  pii_redacted: boolean
  mcp_tool_used: string | null
  pending_ticket?: PendingTicket | null
  created_ticket?: CreatedTicket | null
  has_sufficient_context: boolean
}

export interface HealthApiResponse {
  status: string
  app_name: string
  environment: string
}

export interface ChatMessageItem {
  id: string
  role: 'user' | 'assistant'
  content: string
  timestamp: string
  citations?: Citation[]
  questionCategory?: string
  intent?: string
  guardrailBlocked?: boolean
  guardrailReason?: string | null
  piiRedacted?: boolean
  mcpToolUsed?: string | null
  pendingTicket?: PendingTicket | null
  createdTicket?: CreatedTicket | null
  isError?: boolean
}

export interface ConversationSession {
  id: string
  title: string
  messages: ChatMessageItem[]
  updatedAt: string
}

export type HelpdeskSection =
  | 'chat'
  | 'hr'
  | 'it'
  | 'employee'
  | 'tickets'
  | 'settings'
