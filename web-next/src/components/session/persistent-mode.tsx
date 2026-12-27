"use client"

import { useRef, type RefObject } from "react"
import { Infinity as InfinityIcon } from "lucide-react"
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from "@/components/ui/tooltip"

type Option = { id: string; default?: boolean }

// Persistent uses the same protocol field as a level, but has no slider position.
export function sliderEfforts<T extends Option>(options: readonly T[]) {
  const levels = options.filter(item => item.id !== "persistent" && item.id !== "ultra")
  const ultra = options.find(item => item.id === "ultra")
  if (ultra) levels.push(ultra)
  return levels
}

export function PersistentModeButton({ options, value, disabled, onChange, previousLevel }: {
  options: readonly Option[]
  value: string
  disabled?: boolean
  onChange: (id: string) => void
  previousLevel?: RefObject<string | null>
}) {
  const localLevel = useRef<string | null>(null)
  const previous = previousLevel ?? localLevel
  if (!options.some(item => item.id === "persistent")) return null

  const active = value === "persistent"
  const levels = sliderEfforts(options)
  return (
    <TooltipProvider delayDuration={150}>
      <Tooltip>
        <TooltipTrigger asChild>
          <button
            type="button"
            data-slot="persistent-mode"
            aria-label="Persistent"
            aria-pressed={active}
            disabled={disabled || (active && !levels.length)}
            className="inline-flex size-[30px] shrink-0 items-center justify-center rounded-full border border-border bg-card text-muted-foreground transition-colors hover:border-[#3b5bdb] hover:text-[#3b5bdb] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#3b5bdb] aria-pressed:border-[#3b5bdb] aria-pressed:bg-[#3b5bdb] aria-pressed:text-white disabled:cursor-not-allowed disabled:opacity-50"
            onClick={() => {
              if (active) {
                const restore = levels.find(item => item.id === previous.current) ?? levels.find(item => item.default) ?? levels[0]
                if (restore) onChange(restore.id)
              } else {
                previous.current = value
                onChange("persistent")
              }
            }}
          >
            <InfinityIcon className="size-[18px]" strokeWidth={1.6} aria-hidden="true" />
          </button>
        </TooltipTrigger>
        <TooltipContent side="top" sideOffset={3} className="z-[100] rounded-full bg-[#191b1e] px-3.5 py-2 text-[13px] font-medium text-white shadow-lg [&_svg]:hidden">
          Persistent
        </TooltipContent>
      </Tooltip>
    </TooltipProvider>
  )
}
