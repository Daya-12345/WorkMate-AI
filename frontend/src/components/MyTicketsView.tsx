import { useCallback, useEffect, useState } from 'react'
import { ExternalLink, RefreshCw, ShieldAlert, Ticket } from 'lucide-react'
import { ApiError, fetchMyTickets } from '../services/api'
import type { CreatedTicket } from '../types/chat'

interface MyTicketsViewProps {
  demoSessionToken: string
}

export function MyTicketsView({ demoSessionToken }: MyTicketsViewProps) {
  const [tickets, setTickets] = useState<CreatedTicket[]>([])
  const [loading, setLoading] = useState<boolean>(false)
  const [error, setError] = useState<string | null>(null)

  const loadTickets = useCallback(async () => {
    if (!demoSessionToken.trim()) {
      setTickets([])
      setError(null)
      return
    }
    setLoading(true)
    setError(null)
    try {
      const res = await fetchMyTickets(demoSessionToken)
      setTickets(res.tickets)
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : 'Unable to retrieve your Monday.com tickets.',
      )
    } finally {
      setLoading(false)
    }
  }, [demoSessionToken])

  useEffect(() => {
    void loadTickets()
  }, [loadTickets])

  if (!demoSessionToken.trim()) {
    return (
      <div className="flex-1 overflow-y-auto p-6">
        <div className="mx-auto max-w-2xl rounded-2xl border border-amber-200 bg-amber-50 p-6 text-sm text-amber-900">
          <div className="mb-2 flex items-center gap-2 font-semibold">
            <ShieldAlert className="h-5 w-5 text-amber-700" />
            Demo Session Required
          </div>
          <p>
            Please select a development demo session token (e.g.,{' '}
            <code className="rounded bg-amber-100 px-1.5 py-0.5 text-xs">
              demo-session-e101
            </code>
            ) in the sidebar or Settings to view your Monday.com IT support tickets.
          </p>
        </div>
      </div>
    )
  }

  return (
    <div className="flex-1 overflow-y-auto p-6">
      <div className="mx-auto max-w-4xl space-y-4">
        <div className="flex items-center justify-between">
          <div>
            <h3 className="flex items-center gap-2 text-lg font-semibold text-slate-900">
              <Ticket className="h-5 w-5 text-indigo-600" />
              My IT Support Tickets (Monday.com)
            </h3>
            <p className="text-xs text-slate-500">
              Showing tickets scoped strictly to your active demo session.
            </p>
          </div>
          <button
            type="button"
            onClick={() => void loadTickets()}
            disabled={loading}
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
            Refresh
          </button>
        </div>

        {error && (
          <div className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">
            {error}
          </div>
        )}

        {!loading && !error && tickets.length === 0 && (
          <div className="rounded-2xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-500">
            No IT support tickets found for your employee account yet.
          </div>
        )}

        <div className="space-y-3">
          {tickets.map((t) => (
            <div
              key={t.ticket_id}
              className="rounded-2xl border border-slate-200 bg-white p-4 shadow-xs"
            >
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div>
                  <div className="flex items-center gap-2">
                    <span className="rounded bg-slate-100 px-2 py-0.5 font-mono text-xs text-slate-600">
                      #{t.ticket_id}
                    </span>
                    <h4 className="text-sm font-semibold text-slate-900">
                      {t.title}
                    </h4>
                  </div>
                  {t.description && (
                    <p className="mt-1.5 text-xs text-slate-600">{t.description}</p>
                  )}
                </div>

                {t.url && (
                  <a
                    href={t.url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-center gap-1 rounded-lg border border-indigo-200 bg-indigo-50 px-2.5 py-1 text-xs font-medium text-indigo-700 hover:bg-indigo-100"
                  >
                    <span>Open in Monday.com</span>
                    <ExternalLink className="h-3 w-3" />
                  </a>
                )}
              </div>

              <div className="mt-3 flex flex-wrap items-center gap-2 text-[11px]">
                <span className="rounded-md bg-slate-100 px-2 py-0.5 font-medium text-slate-700">
                  Category: {t.category}
                </span>
                <span className="rounded-md bg-amber-50 px-2 py-0.5 font-medium text-amber-800">
                  Priority: {t.priority}
                </span>
                <span className="rounded-md bg-emerald-50 px-2 py-0.5 font-medium text-emerald-700">
                  Status: {t.status}
                </span>
                {t.created_at && (
                  <span className="text-slate-400">
                    Created: {new Date(t.created_at).toLocaleString()}
                  </span>
                )}
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}
