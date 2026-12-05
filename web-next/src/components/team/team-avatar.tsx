"use client"

import { SessionAgentIcon } from "@/components/sidebar/session-agent-icon"
import { cn } from "@/lib/utils"

export type TeamAvatarMember = {
  runtime: string
  runtimeType?: string | null
  runtimeId?: string
  name?: string | null
}

export function TeamAvatar({
  member,
  size = 30,
  className,
}: {
  member: TeamAvatarMember
  size?: number
  className?: string
}) {
  const label = member.name || member.runtimeId || member.runtime || "AI"
  const iconSize = Math.round(size * 0.62)
  return (
    <span
      data-slot="team-avatar"
      title={label}
      aria-label={label}
      className={cn(
        "inline-flex shrink-0 items-center justify-center rounded-full border border-[#e6e6e1] bg-white text-[#1c1c1a]",
        className,
      )}
      style={{ width: size, height: size }}
    >
      <span className="flex items-center justify-center [&>svg]:block" style={{ width: iconSize, height: iconSize }}>
        <SessionAgentIcon runtime={member.runtime} runtimeType={member.runtimeType ?? member.runtime} colored />
      </span>
    </span>
  )
}

export function TeamAvatarStack({
  members,
  size = 30,
  className,
}: {
  members: TeamAvatarMember[]
  size?: number
  className?: string
}) {
  const visible = members.slice(0, 3)
  return (
    <span data-slot="team-avatar-stack" className={cn("inline-flex shrink-0", className)}>
      {visible.map((member, index) => (
        <TeamAvatar
          key={`${member.runtimeId ?? member.runtime}-${index}`}
          member={member}
          size={size}
          className={index === 0 ? "" : "-ml-[7px] ring-2 ring-white"}
        />
      ))}
    </span>
  )
}
