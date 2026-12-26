import { KeyRound, ShieldAlert } from 'lucide-react'

interface DemoSessionSelectorProps {
  selectedToken: string
  onChangeToken: (token: string) => void
  compact?: boolean
}

const PRESET_TOKENS = [
  { value: '', label: 'No Session (Policy Q&A Only)' },
  { value: 'demo-session-e101', label: 'demo-session-e101 (Demo Session A)' },
  { value: 'demo-session-e102', label: 'demo-session-e102 (Demo Session B)' },
]

export function DemoSessionSelector({
  selectedToken,
  onChangeToken,
  compact = false,
}: DemoSessionSelectorProps) {
  const isPreset = PRESET_TOKENS.some((p) => p.value === selectedToken)

  return (
    <div className="rounded-xl border border-amber-200 bg-amber-50/70 p-3 text-xs">
      <div className="mb-1.5 flex items-center justify-between gap-2">
        <span className="inline-flex items-center gap-1.5 font-semibold text-amber-900">
          <KeyRound className="h-3.5 w-3.5 text-amber-700" />
          Demo Auth (Dev Only)
        </span>
        <span className="rounded bg-amber-200/70 px-1.5 py-0.5 text-[10px] font-medium text-amber-900">
          Header Token
        </span>
      </div>

      <select
        aria-label="Demo session token"
        value={isPreset ? selectedToken : '__custom__'}
        onChange={(e) => {
          const val = e.target.value
          if (val !== '__custom__') {
            onChangeToken(val)
          }
        }}
        className="w-full rounded-lg border border-amber-300 bg-white px-2.5 py-1.5 text-xs text-slate-800 focus:border-indigo-500 focus:outline-none"
      >
        {PRESET_TOKENS.map((preset) => (
          <option key={preset.value || 'none'} value={preset.value}>
            {preset.label}
          </option>
        ))}
        {!isPreset && <option value="__custom__">Custom Token</option>}
      </select>

      {!compact && (
        <div className="mt-2">
          <label className="mb-1 block text-[11px] font-medium text-amber-900">
            Or enter custom X-Demo-Session-Token:
          </label>
          <input
            type="text"
            value={selectedToken}
            onChange={(e) => onChangeToken(e.target.value)}
            placeholder="e.g. demo-session-e101"
            className="w-full rounded-lg border border-amber-300 bg-white px-2.5 py-1.5 text-xs text-slate-800 placeholder:text-slate-400 focus:border-indigo-500 focus:outline-none"
          />
        </div>
      )}

      <p className="mt-1.5 flex items-start gap-1 text-[11px] leading-snug text-amber-800">
        <ShieldAlert className="mt-0.5 h-3 w-3 shrink-0" />
        <span>
          Local demonstration only. Policy Q&amp;A works without a token; employee
          records require a valid session token.
        </span>
      </p>
    </div>
  )
}
