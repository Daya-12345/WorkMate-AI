import { BookOpen, FileText } from 'lucide-react'
import type { Citation } from '../types/chat'

interface CitationListProps {
  citations: Citation[]
}

export function CitationList({ citations }: CitationListProps) {
  if (!citations.length) {
    return null
  }

  return (
    <div className="mt-3 border-t border-slate-200/80 pt-2.5">
      <div className="mb-1.5 flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wide text-slate-500">
        <BookOpen className="h-3.5 w-3.5 text-indigo-600" />
        Policy Sources
      </div>
      <div className="flex flex-wrap gap-2">
        {citations.map((c, idx) => (
          <div
            key={`${c.document_name}-${c.section}-${c.page_number}-${idx}`}
            className="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-xs text-slate-700"
          >
            <FileText className="h-3.5 w-3.5 shrink-0 text-indigo-600" />
            <span className="font-medium text-slate-800">{c.document_name}</span>
            <span className="rounded bg-indigo-50 px-1.5 py-0.5 text-[10px] font-semibold text-indigo-700">
              {c.category}
            </span>
            <span className="text-slate-500">
              {c.section} (p.{c.page_number})
            </span>
            <span className="text-[11px] text-slate-400">
              {Math.round(c.similarity_score * 100)}% match
            </span>
          </div>
        ))}
      </div>
    </div>
  )
}
