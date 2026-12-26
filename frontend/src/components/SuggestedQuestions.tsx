import { ArrowUpRight, Laptop, ShieldCheck, CalendarDays, LifeBuoy, Home } from 'lucide-react'

interface SuggestedQuestionsProps {
  onSelectQuestion: (question: string) => void
  disabled?: boolean
}

const SUGGESTED_QUESTIONS = [
  {
    question: 'How many casual leaves do employees receive?',
    category: 'HR Policy',
    icon: CalendarDays,
  },
  {
    question: 'What is the work-from-home policy?',
    category: 'HR Policy',
    icon: Home,
  },
  {
    question: 'What should I do if my company laptop is lost?',
    category: 'IT Security',
    icon: Laptop,
  },
  {
    question: 'How can I request IT support?',
    category: 'IT Helpdesk',
    icon: LifeBuoy,
  },
  {
    question: 'How can I check my leave balance?',
    category: 'Employee Services',
    icon: ShieldCheck,
  },
]

export function SuggestedQuestions({
  onSelectQuestion,
  disabled = false,
}: SuggestedQuestionsProps) {
  return (
    <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-3">
      {SUGGESTED_QUESTIONS.map((item) => {
        const Icon = item.icon
        return (
          <button
            key={item.question}
            type="button"
            disabled={disabled}
            onClick={() => onSelectQuestion(item.question)}
            className="group flex flex-col justify-between rounded-xl border border-slate-200 bg-white p-3.5 text-left shadow-xs transition hover:border-indigo-300 hover:bg-indigo-50/30 disabled:cursor-not-allowed disabled:opacity-50"
          >
            <div className="mb-2 flex items-center justify-between">
              <span className="inline-flex items-center gap-1.5 rounded-md bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-600 group-hover:bg-indigo-100 group-hover:text-indigo-700">
                <Icon className="h-3.5 w-3.5" />
                {item.category}
              </span>
              <ArrowUpRight className="h-4 w-4 text-slate-400 transition group-hover:text-indigo-600" />
            </div>
            <p className="text-sm font-medium text-slate-800">{item.question}</p>
          </button>
        )
      })}
    </div>
  )
}
