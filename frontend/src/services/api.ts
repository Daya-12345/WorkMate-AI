import type {
  ChatApiResponse,
  ChatRequestPayload,
  HealthApiResponse,
  TicketListApiResponse,
} from '../types/chat'

const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000'
).replace(/\/+$/, '')

export class ApiError extends Error {
  status: number

  constructor(message: string, status: number) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

export async function checkBackendHealth(): Promise<HealthApiResponse> {
  const response = await fetch(`${API_BASE_URL}/health`, {
    method: 'GET',
  })
  if (!response.ok) {
    throw new ApiError('Backend health check failed.', response.status)
  }
  return (await response.json()) as HealthApiResponse
}

export async function sendChatMessage(
  payload: ChatRequestPayload,
  demoSessionToken?: string | null,
): Promise<ChatApiResponse> {
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
  }

  const trimmedToken = demoSessionToken?.trim()
  if (trimmedToken) {
    headers['X-Demo-Session-Token'] = trimmedToken
  }

  let response: Response
  try {
    response = await fetch(`${API_BASE_URL}/api/v1/chat`, {
      method: 'POST',
      headers,
      body: JSON.stringify(payload),
    })
  } catch {
    throw new ApiError(
      'Unable to connect to the WorkMate AI backend. Please verify the FastAPI server is running.',
      0,
    )
  }

  if (!response.ok) {
    let detail = 'Request failed.'
    try {
      const errBody = (await response.json()) as { detail?: string }
      if (typeof errBody.detail === 'string' && errBody.detail.trim()) {
        detail = errBody.detail
      }
    } catch {
      // Ignore malformed error body
    }

    if (response.status === 401) {
      throw new ApiError(
        detail ||
          'Authentication required: select a valid Demo Session Token for employee-specific services.',
        401,
      )
    }
    if (response.status === 422) {
      throw new ApiError(detail || 'Please enter a valid message.', 422)
    }
    if (response.status === 503) {
      throw new ApiError(
        'A required backend service is temporarily unavailable. Please try again shortly.',
        503,
      )
    }
    throw new ApiError(
      'An unexpected server error occurred. Please try again.',
      response.status,
    )
  }

  return (await response.json()) as ChatApiResponse
}

export async function fetchMyTickets(
  demoSessionToken?: string | null,
): Promise<TicketListApiResponse> {
  const headers: Record<string, string> = {}
  const trimmedToken = demoSessionToken?.trim()
  if (trimmedToken) {
    headers['X-Demo-Session-Token'] = trimmedToken
  }

  let response: Response
  try {
    response = await fetch(`${API_BASE_URL}/api/v1/tickets`, {
      method: 'GET',
      headers,
    })
  } catch {
    throw new ApiError(
      'Unable to reach the WorkMate AI backend to load tickets.',
      0,
    )
  }

  if (!response.ok) {
    let detail = 'Failed to load tickets.'
    try {
      const errBody = (await response.json()) as { detail?: string }
      if (typeof errBody.detail === 'string' && errBody.detail.trim()) {
        detail = errBody.detail
      }
    } catch {
      // Ignore
    }
    throw new ApiError(detail, response.status)
  }

  return (await response.json()) as TicketListApiResponse
}
