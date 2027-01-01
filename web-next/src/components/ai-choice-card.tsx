import { Check } from "lucide-react"
import { SessionAgentIcon } from "@/components/sidebar/session-agent-icon"

type Props = {
  runtime: string
  id: string
  label: string
  detail?: string
  selected: boolean
  disabled?: boolean
  slot?: string
  onSelect: () => void
}

export function AiChoiceCard({ runtime, id, label, detail, selected, disabled, slot, onSelect }: Props) {
  return (
    <button
      type="button"
      data-slot={slot ?? "ai-choice"}
      data-ai={id}
      disabled={disabled}
      aria-pressed={selected}
      onClick={onSelect}
      className={`relative flex min-w-0 flex-col items-center gap-2 rounded-xl border px-2 py-4 disabled:opacity-50 ${selected
        ? "border-[#3b5bdb] bg-[#edf1fd] dark:border-[#6d8ef0] dark:bg-[#3b5bdb]/15"
        : "bg-card hover:border-[#d6d6cf] dark:hover:border-border"}`}
    >
      <span className={`absolute right-2 top-2 flex size-5 items-center justify-center rounded-full border ${selected
        ? "border-[#3b5bdb] bg-[#3b5bdb] text-white" : "border-[#d6d6cf] text-transparent"}`}>
        <Check className="size-3" aria-hidden="true" />
      </span>
      <span className="flex size-14 items-center justify-center [&>svg]:size-11">
        <SessionAgentIcon runtime={runtime} runtimeType={runtime} colored />
      </span>
      <span className="max-w-full truncate text-sm font-medium" title={label}>
        {label === "DeepSeek Harness" ? <>DeepSeek<span className="max-sm:sr-only"> Harness</span></> : label}
      </span>
      {detail && <span className="text-xs text-muted-foreground">{detail}</span>}
    </button>
  )
}
