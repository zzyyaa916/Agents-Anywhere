"use client"

import * as React from "react"

import { cn } from "@/lib/utils"

export function TeamEffortSlider({
  values,
  value,
  onChange,
  disabled,
  ariaLabel,
}: {
  values: { id: string; label: string }[]
  value: string
  onChange: (id: string) => void
  disabled?: boolean
  ariaLabel: string
}) {
  const trackRef = React.useRef<HTMLDivElement | null>(null)
  const [dragging, setDragging] = React.useState(false)
  const index = Math.max(0, values.findIndex((item) => item.id === value))
  const count = values.length
  const fraction = count > 1 ? index / (count - 1) : 0
  const isMax = count > 1 && index === count - 1

  const setFromClientX = React.useCallback((clientX: number) => {
    const track = trackRef.current
    if (!track || count <= 1 || disabled) return
    const rect = track.getBoundingClientRect()
    const usable = Math.max(1, rect.width - 22)
    const next = Math.min(1, Math.max(0, (clientX - rect.left - 11) / usable))
    const nextIndex = Math.round(next * (count - 1))
    const item = values[nextIndex]
    if (item && item.id !== value) onChange(item.id)
  }, [count, disabled, onChange, value, values])

  React.useEffect(() => {
    if (!dragging) return
    const move = (event: PointerEvent) => setFromClientX(event.clientX)
    const up = () => setDragging(false)
    window.addEventListener("pointermove", move)
    window.addEventListener("pointerup", up)
    window.addEventListener("pointercancel", up)
    return () => {
      window.removeEventListener("pointermove", move)
      window.removeEventListener("pointerup", up)
      window.removeEventListener("pointercancel", up)
    }
  }, [dragging, setFromClientX])

  return (
    <div className={cn("flex min-w-[200px] flex-1 items-center gap-2.5", isMax && "max")} data-slot="team-effort-slider">
      <div
        ref={trackRef}
        role="slider"
        aria-label={ariaLabel}
        aria-valuemin={1}
        aria-valuemax={Math.max(1, count)}
        aria-valuenow={index + 1}
        aria-valuetext={values[index]?.label ?? value}
        aria-disabled={disabled || count <= 1}
        tabIndex={disabled || count <= 1 ? -1 : 0}
        className={cn(
          "relative h-[22px] flex-1 touch-none select-none rounded-full bg-[#f2f2ef]",
          disabled && "cursor-not-allowed opacity-60",
          !disabled && count > 1 && "cursor-pointer",
        )}
        onPointerDown={(event) => {
          if (disabled || count <= 1) return
          event.preventDefault()
          setDragging(true)
          setFromClientX(event.clientX)
        }}
        onKeyDown={(event) => {
          if (disabled || count <= 1) return
          if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return
          event.preventDefault()
          const nextIndex = Math.min(count - 1, Math.max(0, index + (event.key === "ArrowRight" ? 1 : -1)))
          const item = values[nextIndex]
          if (item) onChange(item.id)
        }}
      >
        <span
          className="absolute inset-y-0 left-0 overflow-hidden rounded-full bg-gradient-to-r from-[#8aa6f5] to-[#3b5bdb]"
          style={{
            width: `calc(${fraction} * (100% - 22px) + 11px)`,
            transition: dragging ? "none" : undefined,
            ...(isMax ? { background: "linear-gradient(90deg, #2f3fd6, #5b4ff0 45%, #9b6cf7 75%, #c9b6fb)" } : {}),
          }}
        >
          {isMax ? Array.from({ length: 10 }, (_, spark) => (
            <i
              key={spark}
              className="absolute size-[3px] rounded-full bg-white/90 motion-safe:animate-pulse"
              style={{ left: `${(spark * 37) % 97}%`, top: `${(20 + spark * 53) % 100}%`, animationDelay: `${(spark * 0.23 % 1.6).toFixed(2)}s` }}
            />
          )) : null}
        </span>
        {values.map((item, dot) => (
          <span
            key={item.id}
            aria-hidden="true"
            className="pointer-events-none absolute top-1/2 size-1 -translate-y-1/2 rounded-full bg-[#c9c9c2]"
            style={{ left: `calc(11px + ${count > 1 ? dot / (count - 1) : 0} * (100% - 22px))`, marginLeft: -2 }}
          />
        ))}
        <span
          className="absolute size-[22px] rounded-full bg-white shadow-[0_1px_4px_rgba(0,0,0,.25)]"
          style={{
            left: `calc(${fraction} * (100% - 22px))`,
            top: "calc(50% - 11px)",
            transition: dragging ? "none" : undefined,
            transform: dragging ? "scale(1.12)" : undefined,
            transformOrigin: "center",
            boxShadow: isMax ? "0 1px 6px rgba(91,79,240,.35)" : undefined,
          }}
        />
      </div>
      <b className={cn("min-w-[34px] text-[13px] font-normal text-[#3b5bdb]", isMax && "text-[#8b5cf6]")}>{values[index]?.label ?? value}</b>
    </div>
  )
}
