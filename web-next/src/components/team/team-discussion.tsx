"use client"

import * as React from "react"
import {
  ArrowLeft,
  ArrowUp,
  Check,
  Copy,
  FileText,
  Folder,
  FolderOpen,
  Loader2,
  Paperclip,
  Plus,
  Search,
  Settings2,
  Sparkles,
  Target,
  X,
} from "lucide-react"
import { useTranslations } from "next-intl"
import { toast } from "sonner"

import { copyText } from "@/lib/clipboard"
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover"
import { TeamAvatar } from "@/components/team/team-avatar"
import type { Committee, CommitteeAttachment, CommitteeMessage } from "@/features/team/api"
import { committeeAttachmentOpenUrl, committeesApi } from "@/features/team/api"
import { dashboardApi } from "@/features/dashboard/api"
import type { FsEntry, ProjectView } from "@/features/dashboard/types"
import { useInstalledSkills } from "@/features/skills/use-installed-skills"
import { leadingSkill } from "@/features/skills/model"
import {
  activityToSpeakMode,
  commonSkillsByUse,
  extractConclusion,
  filterSkills,
  formatClockTime,
  memberDisplayName,
  memberSessionLookup,
  replaceSlashSkill,
  slashSkillQuery,
  speakModeDescriptionKey,
  speakModeLabel,
  SPEAK_MODES,
  stripSkillPrefix,
  tokenizeCommitteeMessage,
  type MemberSessionLike,
  type SpeakMode,
  type TeamConclusion,
} from "@/features/team/model"

function formatRound(t: ReturnType<typeof useTranslations<"team">>, group: number, round: number, max: number): string {
  return t("feed.round", { group, round, max })
}

type MemberSessions = readonly MemberSessionLike[]

export function TeamDiscussion({
  token,
  committee,
  projectId,
  project,
  sessions,
  onCommittee,
  onGenerateTask,
  onOpenSession,
  onOpenMemberSettings,
  onManageSkills,
}: {
  token: string
  committee: Committee
  projectId: string | null
  project: ProjectView | null
  sessions: MemberSessions
  onCommittee: (committee: Committee) => void
  onGenerateTask: (conclusion: TeamConclusion) => Promise<void>
  onOpenSession: (sessionId: string) => void
  onOpenMemberSettings: (runtimeId: string) => void
  onManageSkills: () => void
}) {
  const t = useTranslations("team")
  const [draft, setDraft] = React.useState("")
  const [attachments, setAttachments] = React.useState<CommitteeAttachment[]>([])
  const [uploading, setUploading] = React.useState(false)
  const [concluding, setConcluding] = React.useState(false)
  const [sending, setSending] = React.useState(false)
  const [error, setError] = React.useState("")
  const [plusOpen, setPlusOpen] = React.useState(false)
  const [planMode, setPlanMode] = React.useState(false)
  const [goalMode, setGoalMode] = React.useState(false)
  const [skillsOpen, setSkillsOpen] = React.useState(false)
  const [skillQuery, setSkillQuery] = React.useState("")
  const [projectFilesOpen, setProjectFilesOpen] = React.useState(false)
  const [dragging, setDragging] = React.useState(false)
  const [slashIndex, setSlashIndex] = React.useState(0)
  const [slashDismissedFor, setSlashDismissedFor] = React.useState<string | null>(null)
  const feedEndRef = React.useRef<HTMLDivElement | null>(null)
  const conclusionRef = React.useRef<HTMLDivElement | null>(null)
  const fileInputRef = React.useRef<HTMLInputElement | null>(null)
  const textareaRef = React.useRef<HTMLTextAreaElement | null>(null)
  const firstMember = committee.members[0]
  const installed = useInstalledSkills(token, firstMember?.connectorId ?? committee.connectorId, firstMember?.runtimeId)
  const conclusion = extractConclusion(committee)
  const running = committee.status === "running"
  const hasDraft = draft.trim().length > 0
  const hasPayload = (hasDraft || attachments.length > 0) && (!goalMode || hasDraft)
  const mentionMembers = committee.members
  const commonSkills = React.useMemo(() => commonSkillsByUse(installed, 4), [installed])
  const slash = slashSkillQuery(draft)
  const slashOpen = Boolean(slash) && slashDismissedFor !== draft
  const slashSkills = React.useMemo(
    () => (slash ? filterSkills(installed, slash.query) : []),
    [installed, slash],
  )

  React.useEffect(() => {
    feedEndRef.current?.scrollIntoView({ block: "end" })
  }, [committee.id, committee.messages.length, committee.summary])

  React.useEffect(() => {
    setSlashIndex(0)
  }, [slash?.query, slashOpen])

  function updateDraft(next: string) {
    setDraft(next)
  }

  function insertText(text: string) {
    const field = textareaRef.current
    const start = field?.selectionStart ?? draft.length
    const end = field?.selectionEnd ?? draft.length
    const before = draft.slice(0, start)
    const separator = before.length > 0 && !/\s$/.test(before) ? " " : ""
    const next = `${before}${separator}${text}${draft.slice(end)}`
    updateDraft(next)
    window.requestAnimationFrame(() => {
      const target = textareaRef.current
      if (!target) return
      const caret = before.length + separator.length + text.length
      target.focus()
      target.setSelectionRange(caret, caret)
    })
  }

  function insertAtMention(name: string) {
    insertText(`@${name} `)
  }

  function insertSkill(name: string) {
    insertText(`/${name} `)
  }

  function chooseSlashSkill(name: string) {
    if (!slash) return
    updateDraft(replaceSlashSkill(draft, slash.start, name))
    setSlashDismissedFor(null)
    window.requestAnimationFrame(() => {
      const target = textareaRef.current
      if (!target) return
      target.focus()
      const caret = draft.slice(0, slash.start).length + name.length + 2
      target.setSelectionRange(caret, caret)
    })
  }

  async function send() {
    const content = draft.trim()
    if ((!content && attachments.length === 0) || sending || running || uploading) return
    if (goalMode && !content) return
    const skill = leadingSkill(content, installed)
    setSending(true)
    setError("")
    try {
      const updated = await committeesApi.message(token, committee.id, {
        operationId: crypto.randomUUID(),
        content,
        ...(skill ? { skills: [skill] } : {}),
        ...(attachments.length > 0 ? { attachments: attachments.map((attachment) => ({ fileId: attachment.fileId })) } : {}),
        ...(planMode ? { planMode: true } : {}),
        ...(goalMode && content ? { goal: content } : {}),
      })
      onCommittee(updated)
      setDraft("")
      setAttachments([])
      setPlanMode(false)
      setGoalMode(false)
      setSlashDismissedFor(null)
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : String(cause))
    } finally {
      setSending(false)
    }
  }

  async function uploadFiles(files: File[]) {
    if (files.length === 0 || uploading) return
    setUploading(true)
    setError("")
    try {
      const result = await committeesApi.uploadAttachments(token, committee.id, files)
      setAttachments((current) => [...current, ...result.attachments].slice(0, 10))
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : String(cause))
    } finally {
      setUploading(false)
    }
  }

  async function endAndGenerate() {
    if (concluding) return
    setConcluding(true)
    try {
      const latest = await committeesApi.conclude(token, committee.id)
      onCommittee(latest)
      if (extractConclusion(latest)) {
        toast.success(t("discussion.conclusionReady"))
        window.setTimeout(() => conclusionRef.current?.scrollIntoView({ block: "center", behavior: "smooth" }), 30)
      } else {
        toast.message(t("discussion.noConclusion"))
      }
    } catch (cause) {
      toast.error(cause instanceof Error ? cause.message : t("discussion.endFailed"))
    } finally {
      setConcluding(false)
    }
  }

  const statusLabel = committee.status === "running"
    ? t("discussion.running")
    : committee.status === "result_unknown"
      ? t("discussion.resultUnknown")
      : t("discussion.finished")

  return (
    <div className="flex min-h-0 flex-1 flex-col" data-slot="team-discussion">
      <div className="min-h-0 flex-1 overflow-y-auto bg-[#f0f0ec] px-[18px] py-[18px] max-[820px]:px-3 max-[820px]:py-3">
        <div className="mx-auto flex max-w-[760px] flex-col gap-[14px]">
          <div className="self-center rounded-full bg-black/5 px-2.5 py-0.5 text-xs text-[#85857e]" data-slot="team-system-pill">
            {formatRound(t, committee.group, committee.round, committee.maxRounds)} · {statusLabel}
          </div>
          {committee.messages.map((message, index) => {
            const clock = formatClockTime(message.createdAt)
            if (message.sender === "user") {
              return (
                <div key={`${message.group}-${message.round}-${index}`} className="flex flex-row-reverse items-start gap-[9px]" data-slot="team-message-me">
                  <div className="max-w-[78%]">
                    <div className="mb-1 text-right text-xs text-[#85857e]">{t("feed.me")}{clock ? ` · ${clock}` : ""}</div>
                    <div className="whitespace-pre-wrap break-words rounded-[12px_4px_12px_12px] bg-[#d9e4ff] px-3 py-2 text-sm text-[#1c1c1a]">
                      <MessageBadges message={message} />
                      {renderMessage(message.content, message.skills, committee)}
                      <AttachmentCards message={message} committeeId={committee.id} token={token} />
                    </div>
                  </div>
                </div>
              )
            }
            const member = committee.members.find((row) => row.runtimeId === message.sender)
            const name = message.senderName || member?.name || message.sender
            const avatarMember = member ?? { runtime: message.senderRuntime ?? message.sender, runtimeId: message.sender, name }
            return (
              <div key={`${message.group}-${message.round}-${index}`} className="flex items-start gap-[9px]" data-slot="team-message-ai">
                {member ? (
                  <MemberAvatarMenu
                    token={token}
                    committee={committee}
                    member={member}
                    sessions={sessions}
                    onCommittee={onCommittee}
                    onMention={insertAtMention}
                    onOpenSession={onOpenSession}
                    onOpenMemberSettings={onOpenMemberSettings}
                  />
                ) : (
                  <TeamAvatar member={avatarMember} size={34} />
                )}
                <div className="min-w-0 max-w-[78%]">
                  <div className="mb-1 text-xs text-[#85857e]">
                    <span className="font-medium text-[#1c1c1a]">{name}</span>
                    <span> · {t("feed.roundShort", { group: message.group, round: message.round })}</span>
                    {clock ? <span> · {clock}</span> : null}
                  </div>
                  <div className="whitespace-pre-wrap break-words rounded-[4px_12px_12px_12px] bg-white px-3 py-2 text-sm text-[#1c1c1a]">
                    {renderMessage(message.content, message.skills, committee)}
                    <AttachmentCards message={message} committeeId={committee.id} token={token} />
                  </div>
                </div>
              </div>
            )
          })}
          {conclusion ? (
            <div ref={conclusionRef} data-slot="team-conclusion" className="rounded-[10px] border border-[#e6e6e1] border-l-[3px] border-l-[#1f9d55] bg-white px-3.5 py-3">
              <div className="mb-1 text-[13px] font-semibold">{t("discussion.conclusionTitle")}</div>
              <p className="whitespace-pre-wrap break-words text-sm">{conclusion.text || t("discussion.conclusionEmpty")}</p>
              <div className="mt-2 flex flex-wrap gap-2">
                <button
                  type="button"
                  data-slot="team-conclusion-task"
                  className="inline-flex h-7 items-center rounded-lg border border-[#d6d6cf] bg-white px-2.5 text-xs hover:bg-[#f2f2ef] disabled:cursor-not-allowed disabled:opacity-40"
                  disabled={!projectId}
                  title={!projectId ? t("discussion.convertNeedsProject") : undefined}
                  onClick={() => {
                    void onGenerateTask(conclusion).catch((cause) => {
                      toast.error(cause instanceof Error ? cause.message : t("discussion.convertFailed"))
                    })
                  }}
                >
                  {t("discussion.convertTask")}
                </button>
                <button
                  type="button"
                  data-slot="team-conclusion-copy"
                  className="inline-flex h-7 items-center gap-1 rounded-lg border border-[#d6d6cf] bg-white px-2.5 text-xs hover:bg-[#f2f2ef]"
                  onClick={() => void copyText(conclusion.text).then(() => toast.success(t("common.copied"))).catch(() => toast.error(t("common.copyFailed")))}
                >
                  <Copy className="size-3" />
                  {t("common.copy")}
                </button>
              </div>
            </div>
          ) : null}
          <div className="self-center rounded-full bg-black/5 px-2.5 py-0.5 text-xs text-[#85857e]">{statusLabel}</div>
          <div ref={feedEndRef} />
        </div>
      </div>

      <div
        className="px-[18px] pb-4 pt-2.5 max-[820px]:px-2.5 max-[820px]:pb-2.5"
        data-slot="team-composer"
        onDragEnter={(event) => {
          if (event.dataTransfer.types.includes("Files")) setDragging(true)
        }}
        onDragOver={(event) => {
          if (!event.dataTransfer.types.includes("Files")) return
          event.preventDefault()
          setDragging(true)
        }}
        onDragLeave={(event) => {
          if (!event.currentTarget.contains(event.relatedTarget as Node | null)) setDragging(false)
        }}
        onDrop={(event) => {
          const files = [...(event.dataTransfer.files ?? [])]
          if (files.length === 0) return
          event.preventDefault()
          setDragging(false)
          void uploadFiles(files)
        }}
      >
        <div className="relative mx-auto max-w-[760px] rounded-[14px] border border-[#d6d6cf] bg-white px-2.5 py-2 shadow-[0_2px_8px_rgba(0,0,0,.04)]">
          {dragging ? (
            <div className="pointer-events-none absolute inset-0 z-20 flex items-center justify-center rounded-[14px] bg-white/80 text-sm font-medium text-[#3b5bdb]" data-slot="team-drop-overlay">
              {t("discussion.dropFiles")}
            </div>
          ) : null}
          <input
            ref={fileInputRef}
            type="file"
            multiple
            hidden
            accept="image/png,image/jpeg,image/webp,image/gif,application/pdf,text/plain,text/markdown,text/csv,application/json,application/zip,.doc,.docx,.xls,.xlsx,.ppt,.pptx"
            onChange={(event) => {
              const files = [...(event.target.files ?? [])]
              event.target.value = ""
              void uploadFiles(files)
            }}
          />
          {error ? <p role="alert" className="px-1 pb-1 text-xs text-[#b42b2b]">{error}</p> : null}
          {attachments.length > 0 ? (
            <div className="flex flex-wrap gap-1.5 px-1 pb-1" data-slot="team-composer-attachments">
              {attachments.map((attachment) => (
                <span key={attachment.fileId} className="inline-flex max-w-[220px] items-center gap-1 rounded-full border border-[#e6e6e1] bg-[#fafaf8] px-2 py-0.5 text-xs text-[#55554e]">
                  <Paperclip className="size-3 shrink-0" />
                  <span className="truncate">{attachment.name}</span>
                  <button
                    type="button"
                    aria-label={t("discussion.removeAttachment", { name: attachment.name })}
                    className="shrink-0 rounded-full text-[#85857e] hover:text-[#1c1c1a]"
                    onClick={() => setAttachments((current) => current.filter((row) => row.fileId !== attachment.fileId))}
                  >
                    <X className="size-3" />
                  </button>
                </span>
              ))}
              {uploading ? <span className="inline-flex items-center gap-1 text-xs text-[#85857e]"><Loader2 className="size-3 animate-spin" />{t("discussion.uploading")}</span> : null}
            </div>
          ) : null}
          <div className="relative">
            {slashOpen ? (
              <div
                role="listbox"
                aria-label={t("discussion.skillMenu")}
                data-slot="team-skill-menu"
                className="absolute inset-x-0 bottom-full z-30 mb-2 max-h-64 overflow-y-auto rounded-xl border border-[#e6e6e1] bg-white p-1 shadow-[0_12px_36px_rgba(0,0,0,.14)]"
                onMouseDown={(event) => event.preventDefault()}
              >
                {slashSkills.length > 0 ? slashSkills.map((skill, index) => (
                  <button
                    key={skill.name}
                    type="button"
                    role="option"
                    aria-selected={index === slashIndex}
                    data-slot="team-skill-suggestion"
                    data-skill-name={skill.name}
                    className={index === slashIndex ? "flex w-full items-baseline gap-2 rounded-lg bg-[#f2f2ef] px-2.5 py-1.5 text-left" : "flex w-full items-baseline gap-2 rounded-lg px-2.5 py-1.5 text-left hover:bg-[#f2f2ef]"}
                    onMouseEnter={() => setSlashIndex(index)}
                    onClick={() => chooseSlashSkill(skill.name)}
                  >
                    <span className="shrink-0 font-mono text-xs text-[#3b5bdb]">/{skill.name}</span>
                    <span className="min-w-0 flex-1 truncate text-xs text-[#85857e]">{skill.description || t("discussion.skillFallback")}</span>
                  </button>
                )) : (
                  <p className="px-2.5 py-2 text-xs text-[#a8a8a0]">{t("discussion.noSkillMatch")}</p>
                )}
              </div>
            ) : null}
            <textarea
              ref={textareaRef}
              aria-label={t("discussion.composerLabel")}
              className="min-h-[44px] w-full resize-none border-0 bg-transparent px-1 py-1 text-sm outline-none placeholder:text-[#a8a8a0]"
              placeholder={t("discussion.placeholder")}
              value={draft}
              onChange={(event) => {
                updateDraft(event.target.value)
                setSlashDismissedFor(null)
              }}
              onPaste={(event) => {
                const files = [...(event.clipboardData?.files ?? [])]
                if (files.length === 0) return
                event.preventDefault()
                void uploadFiles(files)
              }}
              onKeyDown={(event) => {
                if (event.nativeEvent.isComposing) return
                if (event.key === "Escape" && slashOpen) {
                  event.preventDefault()
                  setSlashDismissedFor(draft)
                  return
                }
                if (slashOpen && slashSkills.length > 0) {
                  if (event.key === "ArrowDown" || event.key === "ArrowUp") {
                    event.preventDefault()
                    setSlashIndex((current) => (current + (event.key === "ArrowDown" ? 1 : slashSkills.length - 1)) % slashSkills.length)
                    return
                  }
                  if (event.key === "Tab" || (event.key === "Enter" && !event.shiftKey)) {
                    event.preventDefault()
                    chooseSlashSkill(slashSkills[slashIndex]?.name ?? slashSkills[0]!.name)
                    return
                  }
                }
                if (event.key === "Enter" && !event.shiftKey) {
                  event.preventDefault()
                  void send()
                }
              }}
            />
          </div>
          <div className="flex flex-wrap items-center gap-1.5">
            <Popover open={plusOpen} onOpenChange={setPlusOpen}>
              <PopoverTrigger asChild>
                <button type="button" aria-label={t("discussion.add")} data-slot="team-composer-plus" className="inline-flex size-[30px] shrink-0 items-center justify-center rounded-full border border-[#d6d6cf] text-[#55554e] hover:bg-[#f2f2ef]">
                  <Plus className="size-4" />
                </button>
              </PopoverTrigger>
              <PopoverContent align="start" side="top" className="w-[280px] rounded-xl border border-[#e6e6e1] bg-white p-1.5 shadow-[0_12px_36px_rgba(0,0,0,.14)]">
                <button
                  type="button"
                  data-slot="team-attach"
                  className="flex h-[34px] w-full items-center gap-2.5 rounded-lg px-2.5 text-left text-[13px] hover:bg-[#f2f2ef] disabled:opacity-50"
                  disabled={uploading || attachments.length >= 10}
                  onClick={() => { setPlusOpen(false); fileInputRef.current?.click() }}
                >
                  <Paperclip className="size-4 shrink-0 text-[#85857e]" />
                  <span>{t("discussion.attach")}</span>
                  <span className="text-xs text-[#a8a8a0]">{t("discussion.attachHint")}</span>
                </button>
                <button
                  type="button"
                  data-slot="team-project-files"
                  className="flex h-[34px] w-full items-center gap-2.5 rounded-lg px-2.5 text-left text-[13px] hover:bg-[#f2f2ef] disabled:cursor-not-allowed disabled:opacity-50"
                  disabled={!project}
                  title={!project ? t("discussion.projectFilesUnavailable") : undefined}
                  onClick={() => { setPlusOpen(false); setProjectFilesOpen(true) }}
                >
                  <Folder className="size-4 shrink-0 text-[#85857e]" />
                  <span>{t("discussion.projectFiles")}</span>
                  <span className="min-w-0 truncate text-xs text-[#a8a8a0]">{t("discussion.projectFilesRef")}</span>
                </button>
                <div className="mx-2.5 my-1 h-px bg-[#e6e6e1]" />
                <button
                  type="button"
                  data-slot="team-plan-mode"
                  className="flex h-[34px] w-full items-center gap-2.5 rounded-lg px-2.5 text-left text-[13px] hover:bg-[#f2f2ef]"
                  aria-pressed={planMode}
                  onClick={() => { setPlanMode((current) => !current); setPlusOpen(false) }}
                >
                  <Check className={planMode ? "size-4 shrink-0 text-[#3b5bdb]" : "size-4 shrink-0 text-transparent"} />
                  <span className={planMode ? "text-[#3b5bdb]" : undefined}>{t("discussion.planMode")}</span>
                  <span className="min-w-0 truncate text-xs text-[#a8a8a0]">{t("discussion.planModeHint")}</span>
                  {planMode ? <Check className="ml-auto size-3.5 shrink-0 text-[#3b5bdb]" /> : null}
                </button>
                <button
                  type="button"
                  data-slot="team-goal-mode"
                  className="flex h-[34px] w-full items-center gap-2.5 rounded-lg px-2.5 text-left text-[13px] hover:bg-[#f2f2ef]"
                  aria-pressed={goalMode}
                  onClick={() => { setGoalMode((current) => !current); setPlusOpen(false) }}
                >
                  <Target className="size-4 shrink-0 text-[#85857e]" />
                  <span>{t("discussion.goalMode")}</span>
                  <span className="min-w-0 truncate text-xs text-[#a8a8a0]">{t("discussion.goalModeHint")}</span>
                  {goalMode ? <Check className="ml-auto size-3.5 shrink-0 text-[#3b5bdb]" /> : null}
                </button>
                {commonSkills.length > 0 ? (
                  <>
                    <div className="mx-2.5 my-1 h-px bg-[#e6e6e1]" />
                    <div className="px-2.5 pb-1 text-[11px] text-[#a8a8a0]">{t("discussion.commonSkills")}</div>
                    {commonSkills.map((skill) => (
                      <button
                        key={skill.name}
                        type="button"
                        data-slot="team-common-skill"
                        data-skill-name={skill.name}
                        className="flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-left text-[13px] hover:bg-[#f2f2ef]"
                        onClick={() => { insertSkill(skill.name); setPlusOpen(false) }}
                      >
                        <FileText className="size-4 shrink-0 text-[#85857e]" />
                        <span className="truncate">/{skill.name}</span>
                        <span className="min-w-0 truncate text-xs text-[#a8a8a0]">{skill.description?.trim() || t("discussion.usedTimes", { count: skill.useCount ?? 0 })}</span>
                      </button>
                    ))}
                  </>
                ) : null}
                <div className="mx-2.5 my-1 h-px bg-[#e6e6e1]" />
                <button
                  type="button"
                  data-slot="team-all-skills"
                  className="flex w-full items-center gap-2 rounded-lg px-2.5 py-2 text-left text-[13px] hover:bg-[#f2f2ef]"
                  onClick={() => { setPlusOpen(false); setSkillQuery(""); setSkillsOpen(true) }}
                >
                  <Search className="size-4 shrink-0 text-[#85857e]" />
                  <span>{t("discussion.allSkills")}</span>
                  <span className="text-xs text-[#a8a8a0]">{t("discussion.allSkillsCount", { count: installed.length })}</span>
                </button>
              </PopoverContent>
            </Popover>

            {planMode ? (
              <span className="inline-flex h-[26px] shrink-0 items-center gap-1 rounded-full bg-[#edf1fd] pl-2.5 pr-1 text-xs text-[#3b5bdb]" data-slot="team-plan-pill">
                <Sparkles className="size-3" />
                {t("discussion.planMode")}
                <button type="button" aria-label={t("discussion.clearPlanMode")} className="flex size-[18px] items-center justify-center rounded-full hover:bg-[#3b5bdb]/10" onClick={() => setPlanMode(false)}>
                  <X className="size-3" />
                </button>
              </span>
            ) : null}
            {goalMode ? (
              <span className="inline-flex h-[26px] shrink-0 items-center gap-1 rounded-full bg-[#edf1fd] pl-2.5 pr-1 text-xs text-[#3b5bdb]" data-slot="team-goal-pill">
                <Target className="size-3" />
                {t("discussion.goalMode")}
                <button type="button" aria-label={t("discussion.clearGoalMode")} className="flex size-[18px] items-center justify-center rounded-full hover:bg-[#3b5bdb]/10" onClick={() => setGoalMode(false)}>
                  <X className="size-3" />
                </button>
              </span>
            ) : null}

            <span className="flex flex-wrap items-center gap-1" data-slot="team-mentions">
              {mentionMembers.map((member) => (
                <button
                  key={member.runtimeId}
                  type="button"
                  data-slot="team-mention"
                  className="inline-flex h-7 items-center gap-1.5 rounded-md px-2 text-xs text-[#55554e] hover:bg-[#f2f2ef]"
                  onClick={() => insertAtMention(member.name || member.runtimeId)}
                >
                  <TeamAvatar member={member} size={18} />
                  @{member.name || member.runtimeId}
                </button>
              ))}
            </span>
            <span className="flex-1" />
            <button
              type="button"
              data-slot="team-end"
              className="inline-flex h-7 shrink-0 items-center gap-1 rounded-lg border border-[#d6d6cf] bg-white px-2.5 text-xs hover:bg-[#f2f2ef] disabled:opacity-40"
              disabled={concluding}
              onClick={() => void endAndGenerate()}
            >
              {concluding ? <Loader2 className="size-3 animate-spin" /> : <Sparkles className="size-3" />}
              {concluding ? t("discussion.concluding") : t("discussion.endAndConclusion")}
            </button>
            <button
              type="button"
              aria-label={t("discussion.send")}
              data-slot="team-send"
              className="inline-flex size-8 shrink-0 items-center justify-center rounded-full bg-[#1c1c1a] text-white disabled:opacity-30"
              disabled={!hasPayload || sending || running || uploading}
              onClick={() => void send()}
            >
              <ArrowUp className="size-4" />
            </button>
          </div>
          {running ? <p className="px-1 pt-1 text-[11px] text-[#a8a8a0]">{t("discussion.runningHint")}</p> : null}
        </div>
      </div>

      <SkillsDialog
        open={skillsOpen}
        onOpenChange={setSkillsOpen}
        skills={installed}
        query={skillQuery}
        onQuery={setSkillQuery}
        onPick={(name) => { insertSkill(name); setSkillsOpen(false) }}
        onManage={() => { setSkillsOpen(false); onManageSkills() }}
      />

      {project ? (
        <ProjectFilesDialog
          open={projectFilesOpen}
          onOpenChange={setProjectFilesOpen}
          token={token}
          project={project}
          onPick={(path) => { insertText(`@${path} `); setProjectFilesOpen(false) }}
        />
      ) : null}
    </div>
  )
}

function MessageBadges({ message }: { message: CommitteeMessage }) {
  const t = useTranslations("team")
  if (!message.planMode && !message.goal) return null
  return (
    <span className="mb-1 flex flex-wrap gap-1">
      {message.planMode ? (
        <span data-slot="team-message-plan" className="inline-flex rounded-full bg-[#e8ecfb] px-1.5 py-0.5 text-xs font-medium text-[#3b5bdb]">
          {t("discussion.planMode")}
        </span>
      ) : null}
      {message.goal ? (
        <span data-slot="team-message-goal" className="inline-flex max-w-full rounded-full bg-[#e8ecfb] px-1.5 py-0.5 text-xs font-medium text-[#3b5bdb]">
          <span className="truncate">{t("discussion.goalBadge", { goal: message.goal })}</span>
        </span>
      ) : null}
    </span>
  )
}

function MemberAvatarMenu({
  token,
  committee,
  member,
  sessions,
  onCommittee,
  onMention,
  onOpenSession,
  onOpenMemberSettings,
}: {
  token: string
  committee: Committee
  member: Committee["members"][number]
  sessions: MemberSessions
  onCommittee: (committee: Committee) => void
  onMention: (name: string) => void
  onOpenSession: (sessionId: string) => void
  onOpenMemberSettings: (runtimeId: string) => void
}) {
  const t = useTranslations("team")
  const [open, setOpen] = React.useState(false)
  const [pending, setPending] = React.useState(false)
  const [error, setError] = React.useState("")
  const currentMode = member.speakMode ?? activityToSpeakMode(member.activity)
  const lookup = memberSessionLookup(member, sessions)
  const name = memberDisplayName(member)
  const noSessionReason = lookup.reason === "archived"
    ? t("avatar.sessionArchived", { name })
    : lookup.reason === "unknownRuntime"
      ? t("avatar.unknownRuntime")
      : t("avatar.noSession", { name })

  async function chooseMode(mode: SpeakMode) {
    if (pending || mode === currentMode) return
    setPending(true)
    setError("")
    try {
      const updated = await committeesApi.patchMember(token, committee.id, member.runtimeId, { speakMode: mode })
      onCommittee(updated)
      setOpen(false)
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : String(cause))
    } finally {
      setPending(false)
    }
  }

  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <button
          type="button"
          data-slot="team-ai-avatar"
          data-runtime-id={member.runtimeId}
          aria-label={t("avatar.open", { name })}
          className="shrink-0 rounded-full focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#3b5bdb]"
        >
          <TeamAvatar member={member} size={34} />
        </button>
      </PopoverTrigger>
      <PopoverContent align="start" side="bottom" className="w-[300px] rounded-xl border border-[#e6e6e1] bg-white p-1.5 shadow-[0_12px_36px_rgba(0,0,0,.14)]">
        <div className="px-2.5 py-1.5">
          <div className="truncate text-[13px] font-semibold" data-slot="team-avatar-name">{name}</div>
          <div className="truncate text-xs text-[#85857e]">
            {member.model || t("header.defaultModel")} · {member.effort || t("header.defaultEffort")}
          </div>
        </div>
        <div className="mx-2.5 my-1 h-px bg-[#e6e6e1]" />
        <div className="px-2.5 pb-1 pt-0.5 text-[11px] text-[#a8a8a0]">{t("avatar.activity")}</div>
        <div className="grid grid-cols-3 gap-1 px-1" role="group" aria-label={t("avatar.activity")}>
          {SPEAK_MODES.map((mode) => (
            <button
              key={mode}
              type="button"
              data-slot="team-avatar-mode"
              data-mode={mode}
              aria-pressed={currentMode === mode}
              disabled={pending}
              className={currentMode === mode
                ? "rounded-lg border border-[#3b5bdb] bg-[#edf1fd] px-1 py-1 text-xs font-medium text-[#3b5bdb]"
                : "rounded-lg border border-[#e6e6e1] bg-white px-1 py-1 text-xs text-[#55554e] hover:bg-[#f2f2ef] disabled:opacity-50"}
              onClick={() => void chooseMode(mode)}
            >
              {speakModeLabel(mode, (key) => t(key as never))}
            </button>
          ))}
        </div>
        <p className="px-2.5 pb-1 pt-1 text-[11px] text-[#a8a8a0]">{t(speakModeDescriptionKey(currentMode) as never)}</p>
        <div className="mx-2.5 my-1 h-px bg-[#e6e6e1]" />
        <button
          type="button"
          data-slot="team-avatar-mention"
          className="flex w-full items-center gap-2 rounded-lg px-2.5 py-2 text-left text-[13px] hover:bg-[#f2f2ef]"
          onClick={() => { onMention(name); setOpen(false) }}
        >
          <span className="w-4 shrink-0 text-center text-[#85857e]">@</span>
          {t("avatar.mention")}
        </button>
        <button
          type="button"
          data-slot="team-avatar-session"
          className="flex w-full items-center gap-2 rounded-lg px-2.5 py-2 text-left text-[13px] hover:bg-[#f2f2ef] disabled:cursor-not-allowed disabled:opacity-50"
          disabled={!lookup.session}
          title={lookup.session ? undefined : noSessionReason}
          onClick={() => {
            if (!lookup.session) return
            onOpenSession(lookup.session.id)
            setOpen(false)
          }}
        >
          <FolderOpen className="size-4 shrink-0 text-[#85857e]" />
          {lookup.session ? t("avatar.openSession") : t("avatar.sessionUnavailable")}
        </button>
        {!lookup.session ? (
          <p className="px-2.5 pb-1 text-[11px] text-[#a8a8a0]" data-slot="team-avatar-session-reason">{noSessionReason}</p>
        ) : null}
        <button
          type="button"
          data-slot="team-avatar-settings"
          className="flex w-full items-center gap-2 rounded-lg px-2.5 py-2 text-left text-[13px] hover:bg-[#f2f2ef]"
          onClick={() => { onOpenMemberSettings(member.runtimeId); setOpen(false) }}
        >
          <Settings2 className="size-4 shrink-0 text-[#85857e]" />
          <span className="min-w-0 flex-1 truncate">{t("avatar.modelSettings")}</span>
          <span className="shrink-0 text-xs text-[#a8a8a0]">{member.model || t("header.defaultModel")} · {member.effort || t("header.defaultEffort")}</span>
        </button>
        {error ? <p role="alert" className="px-2.5 py-1 text-xs text-[#b42b2b]">{error}</p> : null}
      </PopoverContent>
    </Popover>
  )
}

function SkillsDialog({
  open,
  onOpenChange,
  skills,
  query,
  onQuery,
  onPick,
  onManage,
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
  skills: ReturnType<typeof useInstalledSkills>
  query: string
  onQuery: (value: string) => void
  onPick: (name: string) => void
  onManage: () => void
}) {
  const t = useTranslations("team")
  const filtered = React.useMemo(() => filterSkills(skills, query), [skills, query])
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="z-[80] sm:max-w-md" data-slot="team-skills-dialog">
        <DialogHeader>
          <DialogTitle>{t("discussion.allSkills")}</DialogTitle>
          <DialogDescription>{t("discussion.allSkillsHint")}</DialogDescription>
        </DialogHeader>
        <div className="flex items-center gap-2 rounded-lg border border-[#d6d6cf] px-2.5">
          <Search className="size-4 shrink-0 text-[#85857e]" />
          <input
            data-slot="team-skills-search"
            className="h-9 w-full border-0 bg-transparent text-sm outline-none"
            placeholder={t("discussion.skillSearch")}
            value={query}
            onChange={(event) => onQuery(event.target.value)}
            autoFocus
          />
        </div>
        <div className="max-h-[320px] overflow-y-auto" data-slot="team-skills-list">
          {filtered.length === 0 ? (
            <p className="px-1 py-4 text-center text-xs text-[#85857e]">{t("discussion.noSkillMatch")}</p>
          ) : filtered.map((skill) => (
            <button
              key={skill.name}
              type="button"
              data-slot="team-skill-option"
              data-skill-name={skill.name}
              className="flex w-full items-start gap-2 rounded-lg px-2.5 py-2 text-left hover:bg-[#f2f2ef]"
              onClick={() => onPick(skill.name)}
            >
              <FileText className="mt-0.5 size-4 shrink-0 text-[#85857e]" />
              <span className="min-w-0 flex-1">
                <span className="block truncate text-[13px]">/{skill.name}{skill.isDefault ? <span className="ml-1 text-[11px] text-[#a8a8a0]">{t("discussion.defaultSkill")}</span> : null}</span>
                {skill.description ? <span className="block truncate text-xs text-[#85857e]">{skill.description}</span> : null}
              </span>
              {skill.useCount > 0 ? <span className="shrink-0 text-xs text-[#a8a8a0]">{skill.useCount}</span> : null}
            </button>
          ))}
        </div>
        <div className="flex justify-end border-t border-[#e6e6e1] pt-2">
          <button type="button" data-slot="team-manage-skills" className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-[#d6d6cf] bg-white px-3 text-[13px] hover:bg-[#f2f2ef]" onClick={onManage}>
            <Settings2 className="size-3.5" />
            {t("discussion.manageSkills")}
          </button>
        </div>
      </DialogContent>
    </Dialog>
  )
}

function ProjectFilesDialog({
  open,
  onOpenChange,
  token,
  project,
  onPick,
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
  token: string
  project: ProjectView
  onPick: (relativePath: string) => void
}) {
  const t = useTranslations("team")
  const [entries, setEntries] = React.useState<FsEntry[]>([])
  const [currentPath, setCurrentPath] = React.useState<string | null>(null)
  const [loading, setLoading] = React.useState(false)
  const [error, setError] = React.useState("")
  const [query, setQuery] = React.useState("")
  const root = project.workspacePath.replaceAll("\\", "/").replace(/\/+$/, "")

  React.useEffect(() => {
    if (!open) return
    setEntries([])
    setCurrentPath(null)
    setQuery("")
  }, [open])

  React.useEffect(() => {
    if (!open || !token || !project.connectorId || !project.workspacePath) return
    let cancelled = false
    setLoading(true)
    setError("")
    void dashboardApi.connectorFsList(token, project.connectorId, {
      root: project.workspacePath,
      path: currentPath,
    }).then((response) => {
      if (cancelled) return
      setEntries(Array.isArray(response.result?.entries) ? response.result.entries : [])
    }).catch((cause) => {
      if (!cancelled) setError(cause instanceof Error ? cause.message : String(cause))
    }).finally(() => {
      if (!cancelled) setLoading(false)
    })
    return () => { cancelled = true }
  }, [currentPath, open, project.connectorId, project.workspacePath, token])

  function relativePath(path: string): string {
    const normalized = path.replaceAll("\\", "/")
    return normalized.startsWith(`${root}/`) ? normalized.slice(root.length + 1) : normalized
  }

  const visible = React.useMemo(() => {
    const needle = query.trim().toLowerCase()
    return entries
      .filter((entry) => entry.type === "directory" || entry.type === "file" || entry.type === "symlink")
      .filter((entry) => !needle || entry.name.toLowerCase().includes(needle))
      .slice()
      .sort((left, right) => {
        if (left.type === "directory" && right.type !== "directory") return -1
        if (left.type !== "directory" && right.type === "directory") return 1
        return left.name.localeCompare(right.name)
      })
  }, [entries, query])

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="z-[80] sm:max-w-lg" data-slot="team-project-files-dialog">
        <DialogHeader>
          <DialogTitle>{t("discussion.projectFiles")}</DialogTitle>
          <DialogDescription>{t("discussion.projectFilesHint", { project: project.name })}</DialogDescription>
        </DialogHeader>
        <div className="flex items-center gap-2">
          {currentPath ? (
            <button type="button" aria-label={t("discussion.projectFilesUp")} className="inline-flex size-8 shrink-0 items-center justify-center rounded-lg border border-[#d6d6cf] hover:bg-[#f2f2ef]" onClick={() => {
              const parts = currentPath.replaceAll("\\", "/").split("/").filter(Boolean)
              const rootParts = root.split("/").filter(Boolean)
              const parent = parts.slice(0, -1).join("/")
              setCurrentPath(parts.length <= rootParts.length || parent === rootParts.join("/") ? null : parent)
            }}>
              <ArrowLeft className="size-4" />
            </button>
          ) : null}
          <div className="flex min-w-0 flex-1 items-center gap-1 rounded-lg border border-[#d6d6cf] px-2.5">
            <Search className="size-4 shrink-0 text-[#85857e]" />
            <input
              data-slot="team-project-files-search"
              className="h-9 w-full border-0 bg-transparent text-sm outline-none"
              placeholder={t("discussion.projectFilesSearch")}
              value={query}
              onChange={(event) => setQuery(event.target.value)}
            />
          </div>
        </div>
        <div className="min-h-[220px] max-h-[360px] overflow-y-auto" data-slot="team-project-files-list">
          {loading ? (
            <p className="flex items-center gap-2 px-2.5 py-6 text-xs text-[#85857e]"><Loader2 className="size-3 animate-spin" />{t("discussion.projectFilesLoading")}</p>
          ) : error ? (
            <p role="alert" className="px-2.5 py-6 text-xs text-[#b42b2b]">{error}</p>
          ) : visible.length === 0 ? (
            <p className="px-2.5 py-6 text-center text-xs text-[#85857e]">{t("discussion.projectFilesEmpty")}</p>
          ) : visible.map((entry) => (
            <button
              key={entry.path}
              type="button"
              data-slot="team-project-file"
              data-path={entry.path}
              data-kind={entry.type}
              className="flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-left text-[13px] hover:bg-[#f2f2ef]"
              onClick={() => {
                if (entry.type === "directory") {
                  setCurrentPath(entry.path)
                  setQuery("")
                } else {
                  onPick(relativePath(entry.path))
                }
              }}
            >
              {entry.type === "directory" ? <Folder className="size-4 shrink-0 text-[#a8a8a0]" /> : <FileText className="size-4 shrink-0 text-[#85857e]" />}
              <span className="min-w-0 flex-1 truncate">{entry.name}</span>
              {typeof entry.size === "number" ? <span className="shrink-0 text-xs text-[#a8a8a0]">{formatBytes(entry.size)}</span> : null}
            </button>
          ))}
        </div>
      </DialogContent>
    </Dialog>
  )
}

function renderMessage(content: string, skills: string[] | undefined, committee: Committee): React.ReactNode {
  const body = stripSkillPrefix(content, skills)
  const tokens = tokenizeCommitteeMessage(body, committee.members)
  return (
    <>
      {skills && skills.length > 0 ? (
        <span className="mb-1 flex flex-wrap gap-1">
          {skills.map((skill) => (
            <span key={skill} className="inline-flex rounded-full bg-[#edf1fd] px-1.5 py-0.5 text-xs font-medium text-[#3b5bdb]">/{skill}</span>
          ))}
        </span>
      ) : null}
      {tokens.map((token, index) => {
        if (token.type === "mention") return <span key={index} className="font-semibold text-[#3b5bdb]">{token.value}</span>
        if (token.type === "skill") return <span key={index} className="font-medium text-[#3b5bdb]">{token.value}</span>
        return <React.Fragment key={index}>{token.value}</React.Fragment>
      })}
    </>
  )
}

function AttachmentCards({ message, committeeId, token }: { message: CommitteeMessage; committeeId: string; token: string }) {
  const attachments = message.attachments ?? []
  if (attachments.length === 0) return null
  return (
    <span className="mt-1.5 flex flex-col gap-1" data-slot="team-message-attachments">
      {attachments.map((attachment) => (
        <a
          key={attachment.fileId}
          href={committeeAttachmentOpenUrl(token, committeeId, attachment.fileId)}
          target="_blank"
          rel="noreferrer"
          data-slot="team-attachment-card"
          className="inline-flex max-w-full items-center gap-1.5 rounded-lg border border-[#e6e6e1] bg-[#fafaf8] px-2 py-1 text-xs text-[#1c1c1a] hover:bg-[#f2f2ef]"
        >
          <Paperclip className="size-3 shrink-0 text-[#85857e]" />
          <span className="min-w-0 truncate">{attachment.name}</span>
          {typeof attachment.size === "number" ? <span className="shrink-0 text-[#a8a8a0]">{formatBytes(attachment.size)}</span> : null}
        </a>
      ))}
    </span>
  )
}

function formatBytes(size: number): string {
  if (size < 1024) return `${size} B`
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KB`
  return `${(size / (1024 * 1024)).toFixed(1)} MB`
}
