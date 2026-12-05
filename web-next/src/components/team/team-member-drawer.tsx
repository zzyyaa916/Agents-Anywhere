"use client"

import * as React from "react"
import { Loader2, X } from "lucide-react"
import { useTranslations } from "next-intl"

import { TeamAvatar } from "@/components/team/team-avatar"
import { TeamEffortSlider } from "@/components/team/team-effort-slider"
import { dashboardApi } from "@/features/dashboard/api"
import type { ProtocolModelItem } from "@/generated/protocol/v1_2/model-catalog-response"
import type { CommitteeMember } from "@/features/team/api"
import {
  activityToSpeakMode,
  SPEAK_MODES,
  speakModeDescriptionKey,
  speakModeLabel,
  type SpeakMode,
} from "@/features/team/model"
import { cn } from "@/lib/utils"

type Catalog = { models: ProtocolModelItem[]; error: string }

export function TeamMemberDrawerContent({
  token,
  open,
  title,
  members,
  connectorId,
  readOnly = false,
  focusRuntimeId = null,
  onClose,
  onPatch,
}: {
  token: string
  open: boolean
  title: string
  members: CommitteeMember[]
  connectorId: string
  readOnly?: boolean
  focusRuntimeId?: string | null
  onClose: () => void
  onPatch?: (runtimeId: string, patch: { model?: string | null; effort?: string | null; speakMode?: SpeakMode }) => Promise<CommitteeMember | null>
}) {
  const t = useTranslations("team")
  const [drafts, setDrafts] = React.useState<CommitteeMember[]>(members)
  const [catalogs, setCatalogs] = React.useState<Record<string, Catalog>>({})
  const [pending, setPending] = React.useState<Record<string, boolean>>({})
  const [errors, setErrors] = React.useState<Record<string, string>>({})
  const requested = React.useRef(new Set<string>())

  React.useEffect(() => { setDrafts(members) }, [members])

  React.useEffect(() => {
    if (!open || !focusRuntimeId) return
    const frame = window.requestAnimationFrame(() => {
      const cards = document.querySelectorAll('[data-slot="team-member-card"]')
      for (const card of cards) {
        if (card.getAttribute("data-runtime-id") === focusRuntimeId) {
          card.scrollIntoView({ block: "center", behavior: "smooth" })
        }
      }
    })
    return () => window.cancelAnimationFrame(frame)
  }, [focusRuntimeId, open, drafts.length])

  React.useEffect(() => {
    if (!open || !token) return
    let cancelled = false
    for (const member of members) {
      const key = member.runtimeId
      const targetConnector = member.connectorId || connectorId
      if (catalogs[key] || requested.current.has(`${targetConnector}:${key}`) || !targetConnector) continue
      requested.current.add(`${targetConnector}:${key}`)
      void dashboardApi.getConnectorRuntimeModelCatalog(token, targetConnector, member.runtimeId)
        .then((response) => {
          if (cancelled) return
          setCatalogs((current) => ({
            ...current,
            [key]: { models: response.catalog?.models ?? [], error: "" },
          }))
        })
        .catch((cause) => {
          if (cancelled) return
          setCatalogs((current) => ({
            ...current,
            [key]: { models: [], error: cause instanceof Error ? cause.message : String(cause) },
          }))
        })
    }
    return () => { cancelled = true }
  }, [catalogs, connectorId, members, open, token])

  if (!open) return null

  function updateDraft(runtimeId: string, patch: Partial<CommitteeMember>) {
    setDrafts((current) => current.map((member) => member.runtimeId === runtimeId ? { ...member, ...patch } : member))
  }

  async function patchMember(runtimeId: string, patch: { model?: string | null; effort?: string | null; speakMode?: SpeakMode }, optimistic: Partial<CommitteeMember>) {
    if (!onPatch || readOnly) return
    const before = drafts.find((member) => member.runtimeId === runtimeId)
    if (!before) return
    updateDraft(runtimeId, optimistic)
    setPending((current) => ({ ...current, [runtimeId]: true }))
    setErrors((current) => ({ ...current, [runtimeId]: "" }))
    try {
      const updated = await onPatch(runtimeId, patch)
      if (updated) updateDraft(runtimeId, updated)
    } catch (cause) {
      updateDraft(runtimeId, before)
      setErrors((current) => ({ ...current, [runtimeId]: cause instanceof Error ? cause.message : String(cause) }))
    } finally {
      setPending((current) => ({ ...current, [runtimeId]: false }))
    }
  }

  return (
    <div className="fixed inset-0 z-[70]" data-slot="team-member-drawer">
      <button type="button" aria-label={t("members.close")} className="absolute inset-0 bg-black/30" onClick={onClose} />
      <aside className="absolute inset-y-0 right-0 flex w-[440px] max-w-full flex-col bg-white shadow-[-12px_0_40px_rgba(0,0,0,.12)]" role="dialog" aria-modal="true" aria-label={title}>
        <header className="flex items-center gap-2.5 border-b border-[#e6e6e1] px-[18px] py-3.5">
          <h2 className="min-w-0 flex-1 truncate text-[15px] font-semibold text-[#1c1c1a]" title={title}>{title}</h2>
          <button type="button" aria-label={t("members.close")} className="inline-flex size-8 items-center justify-center rounded-lg text-[#85857e] hover:bg-[#f2f2ef]" onClick={onClose}>
            <X className="size-4" />
          </button>
        </header>
        <div className="flex-1 overflow-y-auto px-[18px] py-4">
          <p className="mb-3 text-xs text-[#85857e]">{readOnly ? t("members.taskReadOnly") : t("members.description")}</p>
          {drafts.map((member) => {
            const catalog = catalogs[member.runtimeId]
            const mode = member.speakMode ?? activityToSpeakMode(member.activity)
            const currentModel = member.model || catalog?.models.find((item) => item.default)?.id || catalog?.models[0]?.id || ""
            const modelItem = catalog?.models.find((item) => item.id === currentModel) ?? null
            const reasoning = (modelItem?.reasoningItems ?? []).filter((item) => item.metadata?.enabled !== false)
            const currentEffort = member.effort || reasoning.find((item) => item.default)?.id || reasoning[0]?.id || ""
            const busy = pending[member.runtimeId]
            return (
              <section
                key={member.runtimeId}
                data-slot="team-member-card"
                data-runtime-id={member.runtimeId}
                className={cn(
                  "mb-2 rounded-xl border bg-white px-3 py-2.5",
                  focusRuntimeId === member.runtimeId ? "border-[#3b5bdb]" : "border-[#e6e6e1]",
                )}
              >
                <div className="mb-1.5 flex items-center gap-2">
                  <TeamAvatar member={member} size={24} />
                  <b className="min-w-0 truncate text-[13px] font-semibold">{member.name || member.runtimeId}</b>
                  {busy ? <span className="ml-auto text-[11px] text-[#a8a8a0]">{t("members.saving")}</span> : null}
                </div>

                <div className="mt-1.5 flex flex-wrap items-center gap-2.5">
                  <span className="w-[60px] shrink-0 text-xs text-[#85857e]">{t("members.model")}</span>
                  <select
                    aria-label={`${member.name || member.runtimeId} ${t("members.model")}`}
                    data-slot="team-member-model"
                    className="h-[30px] min-w-[180px] max-w-full rounded-lg border border-[#d6d6cf] bg-white px-2 text-[13px] text-[#1c1c1a] outline-none focus:border-[#3b5bdb] disabled:opacity-60"
                    value={currentModel}
                    disabled={readOnly || busy || !catalog || catalog.models.length === 0}
                    onChange={(event) => {
                      const next = catalog?.models.find((item) => item.id === event.target.value)
                      const fallbackEffort = next?.reasoningItems.find((item) => item.metadata?.enabled !== false && item.default)?.id
                        ?? next?.reasoningItems.find((item) => item.metadata?.enabled !== false)?.id
                        ?? null
                      void patchMember(member.runtimeId, { model: event.target.value, effort: fallbackEffort }, { model: event.target.value, effort: fallbackEffort })
                    }}
                  >
                    {!catalog ? <option value={currentModel}>{currentModel || t("members.loadingModels")}</option> : null}
                    {catalog && catalog.models.length === 0 ? <option value={currentModel}>{t("members.noModels")}</option> : null}
                    {catalog?.models.map((item) => (
                      <option key={item.id} value={item.id} disabled={item.metadata?.enabled === false}>
                        {item.group?.displayName ? `${item.group.displayName} · ` : ""}{item.displayName || item.id}
                      </option>
                    ))}
                  </select>
                </div>

                <div className="mt-1.5 flex flex-wrap items-center gap-2.5">
                  <span className="w-[60px] shrink-0 text-xs text-[#85857e]">{t("members.effort")}</span>
                  {reasoning.length > 0 ? (
                    <TeamEffortSlider
                      values={reasoning.map((item) => ({ id: item.id, label: item.displayName || item.id }))}
                      value={currentEffort}
                      disabled={readOnly || busy}
                      ariaLabel={`${member.name || member.runtimeId} ${t("members.effort")}`}
                      onChange={(id) => void patchMember(member.runtimeId, { effort: id }, { effort: id })}
                    />
                  ) : (
                    <span className="text-xs text-[#a8a8a0]">{catalog?.error ? t("members.catalogFailed") : t("members.noEffort")}</span>
                  )}
                </div>

                <div className="mt-1.5">
                  <div className="flex flex-wrap items-center gap-2.5">
                    <span className="w-[60px] shrink-0 text-xs text-[#85857e]">{t("members.speakMode")}</span>
                    <div className="inline-flex rounded-lg bg-[#f2f2ef] p-[3px]">
                      {SPEAK_MODES.map((item) => (
                        <button
                          key={item}
                          type="button"
                          data-slot="team-speak-mode"
                          data-mode={item}
                          title={t(speakModeDescriptionKey(item) as never)}
                          disabled={readOnly || busy}
                          className={cn(
                            "rounded-md px-2.5 py-[3px] text-xs",
                            mode === item ? "bg-white font-semibold text-[#1c1c1a] shadow-sm" : "text-[#85857e]",
                            (readOnly || busy) && "cursor-not-allowed opacity-60",
                          )}
                          onClick={() => void patchMember(member.runtimeId, { speakMode: item }, { speakMode: item, activity: item === "mention_only" ? "mentioned" : item })}
                        >
                          {speakModeLabel(item, (key) => t(key as never))}
                        </button>
                      ))}
                    </div>
                  </div>
                  <p className="mt-1 pl-[70px] text-xs text-[#a8a8a0]">{t(speakModeDescriptionKey(mode) as never)}</p>
                </div>

                {errors[member.runtimeId] ? <p role="alert" className="mt-1.5 text-xs text-[#b42b2b]">{errors[member.runtimeId]}</p> : null}
                {!readOnly && catalog?.error ? <p className="mt-1.5 text-xs text-[#a8a8a0]">{catalog.error}</p> : null}
              </section>
            )
          })}
        </div>
      </aside>
    </div>
  )
}

/**
 * Work-only legacy groups have no committee yet. The drawer states that fact
 * instead of inventing a default 被 @ 才发言 value; the group page creates the
 * real discussion face before showing editable member settings.
 */
export function TeamMemberDrawerStatus({
  title,
  loading,
  error,
  onRetry,
  onClose,
}: {
  title: string
  loading: boolean
  error: string
  onRetry?: () => void
  onClose: () => void
}) {
  const t = useTranslations("team")
  return (
    <div className="fixed inset-0 z-[70]" data-slot="team-member-drawer">
      <button type="button" aria-label={t("members.close")} className="absolute inset-0 bg-black/30" onClick={onClose} />
      <aside className="absolute inset-y-0 right-0 flex w-[440px] max-w-full flex-col bg-white shadow-[-12px_0_40px_rgba(0,0,0,.12)]" role="dialog" aria-modal="true" aria-label={title}>
        <header className="flex items-center gap-2.5 border-b border-[#e6e6e1] px-[18px] py-3.5">
          <h2 className="min-w-0 flex-1 truncate text-[15px] font-semibold" title={title}>{title}</h2>
          <button type="button" aria-label={t("members.close")} className="inline-flex size-8 items-center justify-center rounded-lg text-[#85857e] hover:bg-[#f2f2ef]" onClick={onClose}><X className="size-4" /></button>
        </header>
        <div className="flex flex-1 flex-col items-center justify-center gap-2 px-[18px] py-4 text-center">
          {loading ? <Loader2 className="size-4 animate-spin text-[#85857e]" /> : null}
          <p className="text-xs text-[#85857e]" data-slot="team-member-drawer-status">
            {error || (loading ? t("members.linking") : t("members.noCommittee"))}
          </p>
          {onRetry && error ? (
            <button type="button" className="text-xs underline" onClick={onRetry}>{t("group.retryLink")}</button>
          ) : null}
        </div>
      </aside>
    </div>
  )
}
