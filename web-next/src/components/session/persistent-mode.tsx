"use client"

import { useRef, type RefObject } from "react"
import { Infinity as InfinityIcon } from "lucide-react"
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from "@/components/ui/tooltip"
import { EffortSparks } from "@/components/team/effort-sparks"

type Option = { id: string; default?: boolean }

export function PersistentTrack({ thumb = true }: { thumb?: boolean }) {
  return (
    <span aria-hidden="true" data-slot="persistent-track"
      className="pointer-events-none absolute inset-0 flex items-center justify-end rounded-full bg-[linear-gradient(100deg,#402568,#673ca0_52%,#4d2a79)] shadow-inner">
      <EffortSparks />
      {thumb && <span className="relative grid size-[26px] place-items-center rounded-full border border-black/10 bg-white text-[#542790] shadow-sm">
        <InfinityIcon className="size-4" strokeWidth={1.8} />
      </span>}
    </span>
  )
}

// Persistent uses the same protocol field as a level, but has no slider position.
export function sliderEfforts<T extends Option>(options: readonly T[]) {
  const levels = options.filter(item => item.id !== "persistent" && item.id !== "ultra")
  const ultra = options.find(item => item.id === "ultra")
  if (ultra) levels.push(ultra)
  return levels
}

export function PersistentModeButton({ options, value, disabled, onChange, previousLevel, inline = false }: {
  options: readonly Option[]
  value: string
  disabled?: boolean
  onChange: (id: string) => void
  previousLevel?: RefObject<string | null>
  inline?: boolean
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
            className={`inline-flex size-[30px] shrink-0 items-center justify-center rounded-full border border-border bg-card text-muted-foreground transition-colors hover:border-[#60349b] hover:text-[#60349b] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#60349b] disabled:cursor-not-allowed disabled:opacity-50 ${inline && active
              ? "absolute right-0 border-black/10 bg-white text-[#542790] shadow-sm"
              : "aria-pressed:border-[#542790] aria-pressed:bg-[#542790] aria-pressed:text-white"}`}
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
