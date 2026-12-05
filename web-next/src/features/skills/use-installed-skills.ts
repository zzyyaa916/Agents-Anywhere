"use client"
import * as React from "react"
import { apiClient } from "@/lib/api"
import type { InstalledSkill, SkillListResponse } from "@/features/skills/model"
import { matchesSkillTarget, subscribeSkillChanges } from "./changes"

export function useInstalledSkills(token: string | undefined, connectorId: string | undefined, runtimeId: string | undefined): InstalledSkill[] {
  const [skills, setSkills] = React.useState<{ key: string; list: InstalledSkill[] } | null>(null)
  const key = `${token}|${connectorId}|${runtimeId}`
  React.useEffect(() => {
    if (!token || !connectorId || !runtimeId) return
    let alive = true, revision = 0
    const read = async () => {
      const current = ++revision
      try {
        const data = await apiClient.get<SkillListResponse>("/skills", { token, query: { connectorId, runtimeId } })
        if (alive && revision === current) setSkills({ key, list: Array.isArray(data.skills) ? data.skills : [] })
      } catch { /* Retain the last confirmed list during transient failures. */ }
    }
    const unsubscribe = subscribeSkillChanges((change) => {
      if (!matchesSkillTarget(change, connectorId, runtimeId)) return
      if (change.action === "deleted" && change.name) setSkills((current) => current?.key === key ? { key, list: current.list.filter((skill) => skill.name !== change.name) } : current)
      void read()
    })
    void read()
    return () => { alive = false; unsubscribe() }
  }, [token, connectorId, runtimeId, key])
  return skills?.key === key ? skills.list : []
}
