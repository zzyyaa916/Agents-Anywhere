"use client"

import * as React from "react"
import { ArrowUp, Copy, FileText, Loader2, Paperclip, Plus, Sparkles, X } from "lucide-react"
import { useTranslations } from "next-intl"
import { toast } from "sonner"

import { copyText } from "@/lib/clipboard"
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover"
import { TeamAvatar } from "@/components/team/team-avatar"
import type { Committee, CommitteeAttachment, CommitteeMessage } from "@/features/team/api"
import { committeeAttachmentOpenUrl, committeesApi } from "@/features/team/api"
import { useInstalledSkills } from "@/features/skills/use-installed-skills"
import { leadingSkill } from "@/features/skills/model"
import {
  extractConclusion,
  formatClockTime,
  stripSkillPrefix,
  tokenizeCommitteeMessage,
  type TeamConclusion,
} from "@/features/team/model"

function formatRound(t: ReturnType<typeof useTranslations<"team">>, group: number, round: number, max: number): string {
  return t("feed.round", { group, round, max })
}

export function TeamDiscussion({
  token,
  committee,
  projectId,
  onCommittee,
  onGenerateTask,
}: {
  token: string
  committee: Committee
  projectId: string | null
  onCommittee: (committee: Committee) => void
  onGenerateTask: (conclusion: TeamConclusion) => Promise<void>
}) {
  const t = useTranslations("team")
  const [draft, setDraft] = React.useState("")
  const [attachments, setAttachments] = React.useState<CommitteeAttachment[]>([])
  const [uploading, setUploading] = React.useState(false)
  const [concluding, setConcluding] = React.useState(false)
  const [sending, setSending] = React.useState(false)
  const [error, setError] = React.useState("")
  const [plusOpen, setPlusOpen] = React.useState(false)
  const feedEndRef = React.useRef<HTMLDivElement | null>(null)
  const conclusionRef = React.useRef<HTMLDivElement | null>(null)
  const fileInputRef = React.useRef<HTMLInputElement | null>(null)
  const firstMember = committee.members[0]
  const installed = useInstalledSkills(token, firstMember?.connectorId ?? committee.connectorId, firstMember?.runtimeId)
  // The discussion composer never surfaces default skills; only explicitly
  // chosen, non-default skills are listed here. Typing a skill still works.
  const visibleSkills = React.useMemo(() => installed.filter((skill) => !skill.isDefault), [installed])
  const conclusion = extractConclusion(committee)
  const running = committee.status === "running"
  const hasDraft = draft.trim().length > 0
  const hasPayload = hasDraft || attachments.length > 0
  const mentionMembers = committee.members

  React.useEffect(() => {
    feedEndRef.current?.scrollIntoView({ block: "end" })
  }, [committee.id, committee.messages.length, committee.summary])

  function insertAtMention(name: string) {
    setDraft((current) => {
      const separator = current && !current.endsWith(" ") ? " " : ""
      return `${current}${separator}@${name} `
    })
  }

  function insertSkill(name: string) {
    setDraft((current) => {
      const separator = current && !current.endsWith(" ") ? " " : ""
      return `${current}${separator}/${name} `
    })
  }

  async function send() {
    const content = draft.trim()
    if ((!content && attachments.length === 0) || sending || running || uploading) return
    const skill = leadingSkill(content, installed)
    setSending(true)
    setError("")
    try {
      const updated = await committeesApi.message(token, committee.id, {
        operationId: crypto.randomUUID(),
        content,
        ...(skill ? { skills: [skill] } : {}),
        ...(attachments.length > 0 ? { attachments: attachments.map((attachment) => ({ fileId: attachment.fileId })) } : {}),
      })
      onCommittee(updated)
      setDraft("")
      setAttachments([])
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
                      {renderMessage(message.content, message.skills, committee)}
                      <AttachmentCards message={message} committeeId={committee.id} token={token} />
                    </div>
                  </div>
                </div>
              )
            }
            const member = committee.members.find((row) => row.runtimeId === message.sender)
            const name = message.senderName || member?.name || message.sender
            return (
              <div key={`${message.group}-${message.round}-${index}`} className="flex items-start gap-[9px]" data-slot="team-message-ai">
                <TeamAvatar member={member ?? { runtime: message.senderRuntime ?? message.sender, runtimeId: message.sender, name }} size={34} />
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

      <div className="px-[18px] pb-4 pt-2.5 max-[820px]:px-2.5 max-[820px]:pb-2.5" data-slot="team-composer">
        <div className="mx-auto max-w-[760px] rounded-[14px] border border-[#d6d6cf] bg-white px-2.5 py-2 shadow-[0_2px_8px_rgba(0,0,0,.04)]">
          {error ? <p role="alert" className="px-1 pb-1 text-xs text-[#b42b2b]">{error}</p> : null}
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
          <textarea
            aria-label={t("discussion.composerLabel")}
            className="min-h-[44px] w-full resize-none border-0 bg-transparent px-1 py-1 text-sm outline-none placeholder:text-[#a8a8a0]"
            placeholder={t("discussion.placeholder")}
            value={draft}
            onChange={(event) => setDraft(event.target.value)}
            onKeyDown={(event) => {
              if (event.nativeEvent.isComposing) return
              if (event.key === "Enter" && !event.shiftKey) {
                event.preventDefault()
                void send()
              }
            }}
          />
          <div className="flex flex-wrap items-center gap-1.5">
            <Popover open={plusOpen} onOpenChange={setPlusOpen}>
              <PopoverTrigger asChild>
                <button type="button" aria-label={t("discussion.add")} className="inline-flex size-[30px] shrink-0 items-center justify-center rounded-full border border-[#d6d6cf] text-[#55554e] hover:bg-[#f2f2ef]">
                  <Plus className="size-4" />
                </button>
              </PopoverTrigger>
              <PopoverContent align="start" side="top" className="w-[270px] rounded-xl border border-[#e6e6e1] bg-white p-1.5 shadow-[0_12px_36px_rgba(0,0,0,.14)]">
                <button
                  type="button"
                  data-slot="team-attach"
                  className="flex w-full items-start gap-2 rounded-lg px-2.5 py-2 text-left hover:bg-[#f2f2ef] disabled:opacity-50"
                  disabled={uploading || attachments.length >= 10}
                  onClick={() => { setPlusOpen(false); fileInputRef.current?.click() }}
                >
                  <Paperclip className="mt-0.5 size-4 shrink-0 text-[#85857e]" />
                  <span>
                    <span className="block text-[13px]">{t("discussion.attach")}</span>
                    <span className="block text-xs text-[#85857e]">{t("discussion.attachHint")}</span>
                  </span>
                </button>
                {visibleSkills.length > 0 ? (
                  <>
                    <div className="mx-2.5 my-1 h-px bg-[#e6e6e1]" />
                    <div className="px-2.5 pb-1 text-[11px] text-[#a8a8a0]">{t("discussion.skills")}</div>
                    <div className="max-h-40 overflow-y-auto">
                      {visibleSkills.slice(0, 8).map((skill) => (
                        <button
                          key={skill.name}
                          type="button"
                          className="flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-left text-[13px] hover:bg-[#f2f2ef]"
                          onClick={() => { insertSkill(skill.name); setPlusOpen(false) }}
                        >
                          <FileText className="size-4 shrink-0 text-[#85857e]" />
                          <span className="truncate">/{skill.name}</span>
                          {skill.description ? <span className="truncate text-xs text-[#a8a8a0]">{skill.description}</span> : null}
                        </button>
                      ))}
                    </div>
                  </>
                ) : null}
              </PopoverContent>
            </Popover>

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
    </div>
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
