"use client"

import { SessionAgentIcon } from "@/components/sidebar/session-agent-icon"
import { cn } from "@/lib/utils"

/**
 * The 18–30px AI mark used by the board cards, task rows and detail drawer.
 * It follows the frozen design's white circle + brand mark.
 */
export function AiMark({
  runtimeId,
  runtimeType,
  size = 18,
  className,
}: {
  runtimeId: string | null
  runtimeType: string | null
  size?: number
  className?: string
}) {
  const iconSize = Math.round(size * 0.62)
  const label = runtimeType || runtimeId || "AI"
  return (
    <span
      data-slot="ai-mark"
      role="img"
      aria-label={label}
      title={label}
      className={cn(
        "inline-flex shrink-0 items-center justify-center rounded-full border border-[#e6e6e1] bg-white text-[#1c1c1a]",
        className,
      )}
      style={{ width: size, height: size }}
    >
      <span className="flex items-center justify-center [&>svg]:block" style={{ width: iconSize, height: iconSize }}>
        <SessionAgentIcon runtime={runtimeType || runtimeId || ""} runtimeType={runtimeType || runtimeId || ""} colored />
      </span>
    </span>
  )
}
