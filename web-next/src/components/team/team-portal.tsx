"use client"

import { useWorkspace } from "@/components/workspace-context"
import { TeamGroupPage } from "@/components/team/team-group-page"
import { TeamGroupsPage } from "@/components/team/team-groups-page"

/**
 * #/joint is the redesigned 联立/讨论 list; #/team/:id opens one group.
 * Legacy #/joint/:id links keep opening the same group page.
 */
export function TeamPortal() {
  const { page, jointGroupId, teamGroupId } = useWorkspace()
  const groupKey = page === "team" ? teamGroupId : jointGroupId
  return groupKey
    ? <TeamGroupPage key={groupKey} groupKey={groupKey} />
    : <TeamGroupsPage />
}
