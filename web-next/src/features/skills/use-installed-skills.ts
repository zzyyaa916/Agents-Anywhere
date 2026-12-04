"use client"

import * as React from "react"

import { apiClient } from "@/lib/api"
import type { InstalledSkill, SkillListResponse } from "@/features/skills/model"

/** 当前会话所在「设备 + AI」上装了哪些技能；读不到时返回空列表，不影响发消息。 */
export function useInstalledSkills(token: string | undefined, connectorId: string | undefined, runtimeId: string | undefined): InstalledSkill[] {
  const [skills, setSkills] = React.useState<{ key: string; list: InstalledSkill[] } | null>(null)
  const key = `${connectorId ?? ""}|${runtimeId ?? ""}`
  React.useEffect(() => {
    if (!token || !connectorId || !runtimeId) return
    let alive = true
    const query = `connectorId=${encodeURIComponent(connectorId)}&runtimeId=${encodeURIComponent(runtimeId)}`
    apiClient
      .get<SkillListResponse>(`/skills?${query}`, { token })
      .then((data) => { if (alive) setSkills({ key, list: Array.isArray(data?.skills) ? data.skills : [] }) })
      .catch(() => { if (alive) setSkills({ key, list: [] }) })
    return () => { alive = false }
  }, [token, connectorId, runtimeId, key])
  return skills?.key === key ? skills.list : []
}
