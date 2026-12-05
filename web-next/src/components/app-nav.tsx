"use client"

import * as React from "react"
import { ChartNoAxesColumn, Clock3, Columns3, MessageSquare, MonitorSmartphone, Settings, Users } from "lucide-react"
import { useTranslations } from "next-intl"

import { useWorkspace, type AppPage } from "@/components/workspace-context"

type NavItem = { page: AppPage; labelKey: string; icon: React.ComponentType<{ className?: string }>; match: AppPage[] }

const ITEMS: NavItem[] = [
  { page: "home", labelKey: "chat", icon: MessageSquare, match: ["home", "session"] },
  { page: "board", labelKey: "board", icon: Columns3, match: ["board"] },
  { page: "tasks", labelKey: "tasks", icon: Clock3, match: ["tasks"] },
  { page: "joint", labelKey: "team", icon: Users, match: ["joint", "team"] },
  { page: "usage", labelKey: "usage", icon: ChartNoAxesColumn, match: ["usage"] },
  { page: "devices", labelKey: "devices", icon: MonitorSmartphone, match: ["devices", "device"] },
]

export function AppNav() {
  const { page, navigate, openSession, sessions } = useWorkspace()
  const t = useTranslations("nav")
  const activeSessionCount = sessions.filter((session) => !session.archived).length
  return (
    <aside className="hidden h-svh w-[212px] shrink-0 flex-col border-r bg-background min-[821px]:flex">
      <div className="flex items-center gap-2 px-4 pb-3 pt-4">
        <span className="flex size-[26px] items-center justify-center rounded-[7px] bg-foreground text-[13px] font-bold text-background">A</span>
        <span className="min-w-0">
          <span className="block text-sm font-semibold leading-tight">Agents Anywhere</span>
          <span className="block text-[11px] leading-tight text-muted-foreground">fork</span>
        </span>
      </div>

      <nav className="flex flex-1 flex-col gap-0.5 px-2.5 pt-1" aria-label={t("sections")}>
        {ITEMS.map((item) => {
          const Icon = item.icon
          const active = item.match.includes(page)
          return (
            <button
              key={item.labelKey}
              className={`flex h-9 items-center gap-2.5 rounded-lg px-2.5 text-left text-[13px] ${active ? "bg-muted font-semibold" : "text-[#46463f] hover:bg-muted"}`}
              onClick={() => item.labelKey === "chat" ? (sessions[0] ? openSession(sessions[0].id) : navigate("new")) : navigate(item.page)}
              aria-current={active ? "page" : undefined}
            >
              <Icon className="size-[17px] text-muted-foreground" />
              <span className="flex-1 truncate">{t(item.labelKey)}</span>
              {item.labelKey === "chat" && activeSessionCount ? <span className="text-[11px] font-normal text-muted-foreground">{activeSessionCount}</span> : null}
            </button>
          )
        })}
      </nav>

      <div className="border-t px-2.5 py-2">
        <button
          className={`flex h-9 w-full items-center gap-2.5 rounded-lg px-2.5 text-left text-[13px] ${page === "settings" ? "bg-muted font-semibold" : "text-[#46463f] hover:bg-muted"}`}
          onClick={() => navigate("settings")}
          aria-current={page === "settings" ? "page" : undefined}
        >
          <Settings className="size-[17px] text-muted-foreground" />
          <span>{t("settings")}</span>
        </button>
      </div>
    </aside>
  )
}
