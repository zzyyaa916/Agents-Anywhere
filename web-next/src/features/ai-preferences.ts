"use client"
import * as React from "react"
import { apiClient } from "@/lib/api"
export type AiPreferences = {
  autoResume: boolean
  defaultRuntime: string | null
  enterMode: "queue" | "steer"
  committeeMaxRounds: 5 | 10 | 20
  reviewLoopDefault: boolean
}
const defaults: AiPreferences = {
  autoResume: true,
  defaultRuntime: null,
  enterMode: "queue",
  committeeMaxRounds: 10,
  reviewLoopDefault: false,
}
export function shouldSteer(enterMode: "queue" | "steer", modifier: boolean, capable: boolean) {
  return capable && (enterMode === "steer" ? !modifier : modifier)
}
export function useAiPreferences(token: string) {
  const [saved, setSaved] = React.useState<{ token: string; value: AiPreferences } | null>(null)
  const [busy, setBusy] = React.useState(false),
    [error, setError] = React.useState("")
  const readRevision = React.useRef(0)
  React.useEffect(() => {
    if (!token) return
    let active = true
    const read = async () => {
      const current = ++readRevision.current
      try {
        const data = await apiClient.get<AiPreferences>("/preferences/ai", { token })
        if (active && current === readRevision.current) {
          setSaved({ token, value: { ...defaults, ...data } })
          setError("")
        }
      } catch {
        if (active) setError("无法读取 AI 设置")
      }
    }
    const update = () => {
      void read()
    }
    update()
    window.addEventListener("aa:ai-preferences", update)
    return () => {
      active = false
      window.removeEventListener("aa:ai-preferences", update)
    }
  }, [token])
  const save = async (patch: Partial<AiPreferences>) => {
    setBusy(true)
    try {
      const data = await apiClient.patch<AiPreferences>("/preferences/ai", patch, { token })
      ++readRevision.current
      setSaved({ token, value: { ...defaults, ...data } })
      window.dispatchEvent(new Event("aa:ai-preferences"))
    } finally {
      setBusy(false)
    }
  }
  return {
    preferences: saved?.token === token ? saved.value : defaults,
    loading: saved?.token !== token,
    busy,
    error,
    save,
  }
}
