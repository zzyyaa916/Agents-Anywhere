"use client"

import * as React from "react"
import { ChartNoAxesColumn, Columns3, MessageSquare, MoreHorizontal, Users } from "lucide-react"
import { useTranslations } from "next-intl"

import { useWorkspace, type AppPage } from "@/components/workspace-context"

const TABS: { page: AppPage; labelKey: string; icon: React.ComponentType<{ className?: string }>; match: AppPage[] }[] = [
  { page: "home", labelKey: "chat", icon: MessageSquare, match: ["home", "session"] },
  { page: "board", labelKey: "board", icon: Columns3, match: ["board"] },
  { page: "joint", labelKey: "team", icon: Users, match: ["joint", "team"] },
  { page: "usage", labelKey: "usage", icon: ChartNoAxesColumn, match: ["usage"] },
]

export function MobileNav() {
  const { page, navigate } = useWorkspace()
  const t = useTranslations("nav")
  const [more, setMore] = React.useState(false)

  React.useEffect(() => {
    if (!more) return
    const dismiss = () => setMore(false)
    window.addEventListener("hashchange", dismiss)
    return () => window.removeEventListener("hashchange", dismiss)
  }, [more])

  return (
    <>
      {more ? (
        <>
          <button className="fixed inset-0 z-40 bg-black/20 min-[821px]:hidden" aria-label={t("closeMore")} onClick={() => setMore(false)} />
          <div data-slot="section-menu" className="fixed bottom-14 right-2 z-50 w-44 rounded-xl border bg-background p-1 shadow-lg min-[821px]:hidden">
            <button className="flex h-9 w-full items-center rounded-lg px-3 text-left text-[13px] hover:bg-muted" onClick={() => { setMore(false); navigate("tasks") }}>{t("tasks")}</button>
            <button className="flex h-9 w-full items-center rounded-lg px-3 text-left text-[13px] hover:bg-muted" onClick={() => { setMore(false); navigate("devices") }}>{t("devices")}</button>
            <button className="flex h-9 w-full items-center rounded-lg px-3 text-left text-[13px] hover:bg-muted" onClick={() => { setMore(false); navigate("settings") }}>{t("settings")}</button>
          </div>
        </>
      ) : null}

      <nav data-slot="mobile-nav" className="fixed inset-x-0 bottom-0 z-40 flex h-14 border-t bg-background pb-[env(safe-area-inset-bottom)] min-[821px]:hidden" aria-label={t("sections")}>
        {TABS.map((tab) => {
          const Icon = tab.icon
          const active = tab.match.includes(page)
          return (
            <button
              key={tab.labelKey}
              className={`flex flex-1 flex-col items-center justify-center gap-0.5 text-[10px] ${active ? "font-semibold text-foreground" : "text-muted-foreground"}`}
              onClick={() => navigate(tab.page)}
              aria-current={active ? "page" : undefined}
            >
              <Icon className="size-[19px]" />
              {t(tab.labelKey === "usage" ? "usageShort" : tab.labelKey === "team" ? "teamShort" : tab.labelKey)}
            </button>
          )
        })}
        <button
          className={`flex flex-1 flex-col items-center justify-center gap-0.5 text-[10px] ${more ? "font-semibold text-foreground" : "text-muted-foreground"}`}
          onClick={() => setMore((value) => !value)}
          aria-expanded={more}
        >
          <MoreHorizontal className="size-[19px]" />
          {t("more")}
        </button>
      </nav>
    </>
  )
}
