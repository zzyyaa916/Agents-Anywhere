"use client"

import * as React from "react"
import {
  ArrowLeft,
  FileText,
  Folder,
  Lightbulb,
  Loader2,
  Paperclip,
  Plus,
  Search,
  Settings2,
  Target,
} from "lucide-react"
import { useTranslations } from "next-intl"

import { cn } from "@/lib/utils"
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover"
import { dashboardApi } from "@/features/dashboard/api"
import type { FsEntry } from "@/features/dashboard/types"
import type { InstalledSkill } from "@/features/skills/model"
import { commonSkillsByUse, filterSkills } from "@/features/team/model"
import {
  menuScaleForViewportHeight,
  menuTransformOrigin,
  type MenuScaleSide,
} from "@/features/team/menu-scale"

export function useMenuScale(): number {
  const [scale, setScale] = React.useState(1)
  React.useEffect(() => {
    const update = () => setScale(menuScaleForViewportHeight(window.innerHeight))
    update()
    window.addEventListener("resize", update)
    return () => window.removeEventListener("resize", update)
  }, [])
  return scale
}

export type ComposerPlusMenuProps = {
  open: boolean
  onOpenChange: (open: boolean) => void
  triggerLabel: string
  triggerDataSlot?: string
  triggerClassName?: string
  side?: MenuScaleSide
  filesDisabled?: boolean
  filesDisabledReason?: string
  onPickFiles: () => void
  projectFilesDisabled?: boolean
  projectFilesDisabledReason?: string
  onOpenProjectFiles: () => void
  planMode: boolean
  planDisabled?: boolean
  planDisabledReason?: string
  onTogglePlanMode: () => void
  goalMode: boolean
  goalDisabled?: boolean
  goalDisabledReason?: string
  onToggleGoalMode: () => void
  skills?: readonly InstalledSkill[]
  onPickSkill: (name: string) => void
  onOpenAllSkills: () => void
  allSkillsDisabled?: boolean
}

/**
 * The single ＋ menu shared by the team discussion composer and the session
 * composer. It owns the frozen markup, the proportional scale and the
 * close-before-action behaviour; every item is wired to a real parent handler.
 */
export function ComposerPlusMenu({
  open,
  onOpenChange,
  triggerLabel,
  triggerDataSlot = "composer-plus",
  triggerClassName,
  side = "top",
  filesDisabled = false,
  filesDisabledReason,
  onPickFiles,
  projectFilesDisabled = false,
  projectFilesDisabledReason,
  onOpenProjectFiles,
  planMode,
  planDisabled = false,
  planDisabledReason,
  onTogglePlanMode,
  goalMode,
  goalDisabled = false,
  goalDisabledReason,
  onToggleGoalMode,
  skills = [],
  onPickSkill,
  onOpenAllSkills,
  allSkillsDisabled = false,
}: ComposerPlusMenuProps) {
  const t = useTranslations("team")
  const scale = useMenuScale()
  const commonSkills = React.useMemo(() => commonSkillsByUse(skills, 4), [skills])

  function choose(action: () => void) {
    onOpenChange(false)
    action()
  }

  return (
    <Popover open={open} onOpenChange={onOpenChange}>
      <PopoverTrigger asChild>
        <button
          type="button"
          aria-label={triggerLabel}
          data-slot={triggerDataSlot}
          className={triggerClassName}
        >
          <Plus className="size-4" />
        </button>
      </PopoverTrigger>
      <PopoverContent
        align="start"
        side={side}
        data-slot="composer-plus-menu"
        data-menu-scale={scale}
        className="w-[280px] gap-0 rounded-xl border border-[#e6e6e1] bg-white p-[5px] shadow-[0_12px_36px_rgba(0,0,0,.14)]"
        style={{
          transform: `scale(${scale})`,
          transformOrigin: menuTransformOrigin(side),
        }}
      >
        <div className="px-2.5 pb-0.5 pt-1.5 text-xs leading-[1.6] text-[#a8a8a0]">{t("discussion.addSection")}</div>
        <button
          type="button"
          data-slot="team-attach"
          className="flex h-[34px] w-full items-center gap-2.5 rounded-lg px-2.5 text-left text-[13px] hover:bg-[#f2f2ef] disabled:opacity-50"
          disabled={filesDisabled}
          title={filesDisabled ? filesDisabledReason : undefined}
          onClick={() => choose(onPickFiles)}
        >
          <Paperclip className="size-4 shrink-0 text-[#85857e]" />
          <span>{t("discussion.attach")}</span>
          <span className="text-xs text-[#a8a8a0]">{t("discussion.attachHint")}</span>
        </button>
        <button
          type="button"
          data-slot="team-project-files"
          className="flex h-[34px] w-full items-center gap-2.5 rounded-lg px-2.5 text-left text-[13px] hover:bg-[#f2f2ef] disabled:cursor-not-allowed disabled:opacity-50"
          disabled={projectFilesDisabled}
          title={projectFilesDisabled ? projectFilesDisabledReason : undefined}
          onClick={() => choose(onOpenProjectFiles)}
        >
          <Folder className="size-4 shrink-0 text-[#85857e]" />
          <span>{t("discussion.projectFiles")}</span>
          <span className="min-w-0 truncate text-xs text-[#a8a8a0]">{t("discussion.projectFilesRef")}</span>
        </button>
        <div className="mx-1.5 my-1 h-px bg-[#e6e6e1]" />
        <div className="px-2.5 pb-0.5 pt-1.5 text-xs leading-[1.6] text-[#a8a8a0]">{t("discussion.modeSection")}</div>
        <button
          type="button"
          data-slot="team-plan-mode"
          className={cn("flex h-[34px] w-full items-center gap-2.5 rounded-lg px-2.5 text-left text-[13px] hover:bg-[#f2f2ef] disabled:cursor-not-allowed disabled:opacity-50", planMode && "text-[#3b5bdb]")}
          aria-pressed={planMode}
          disabled={planDisabled}
          title={planDisabled ? planDisabledReason : undefined}
          onClick={() => choose(onTogglePlanMode)}
        >
          <Lightbulb className={planMode ? "size-4 shrink-0 text-[#3b5bdb]" : "size-4 shrink-0 text-[#85857e]"} />
          <span>{t("discussion.planMode")}</span>
          <span className="min-w-0 truncate text-xs text-[#a8a8a0]">{t("discussion.planModeHint")}</span>
          {planMode ? <span className="ml-auto shrink-0">✓</span> : null}
        </button>
        <button
          type="button"
          data-slot="team-goal-mode"
          className={cn("flex h-[34px] w-full items-center gap-2.5 rounded-lg px-2.5 text-left text-[13px] hover:bg-[#f2f2ef] disabled:cursor-not-allowed disabled:opacity-50", goalMode && "text-[#3b5bdb]")}
          aria-pressed={goalMode}
          disabled={goalDisabled}
          title={goalDisabled ? goalDisabledReason : undefined}
          onClick={() => choose(onToggleGoalMode)}
        >
          <Target className={goalMode ? "size-4 shrink-0 text-[#3b5bdb]" : "size-4 shrink-0 text-[#85857e]"} />
          <span>{t("discussion.goalMode")}</span>
          <span className="min-w-0 truncate text-xs text-[#a8a8a0]">{t("discussion.goalModeHint")}</span>
          {goalMode ? <span className="ml-auto shrink-0">✓</span> : null}
        </button>
        {commonSkills.length > 0 ? (
          <>
            <div className="mx-1.5 my-1 h-px bg-[#e6e6e1]" />
            <div className="px-2.5 pb-0.5 pt-1.5 text-xs leading-[1.6] text-[#a8a8a0]">{t("discussion.commonSkills")}</div>
            {commonSkills.map((skill) => (
              <button
                key={skill.name}
                type="button"
                data-slot="team-common-skill"
                data-skill-name={skill.name}
                className="flex h-[34px] w-full items-center gap-2.5 rounded-lg px-2.5 text-left text-[13px] hover:bg-[#f2f2ef]"
                onClick={() => choose(() => onPickSkill(skill.name))}
              >
                <span aria-hidden="true" className="w-4 shrink-0 text-center font-mono text-[#85857e]">/</span>
                <span className="truncate">{skill.name}</span>
                <span className="min-w-0 truncate text-xs text-[#a8a8a0]">{skill.description?.trim() || t("discussion.usedTimes", { count: skill.useCount ?? 0 })}</span>
              </button>
            ))}
          </>
        ) : null}
        <button
          type="button"
          data-slot="team-all-skills"
          className="flex h-[34px] w-full items-center gap-2.5 rounded-lg px-2.5 text-left text-[13px] hover:bg-[#f2f2ef] disabled:cursor-not-allowed disabled:opacity-50"
          disabled={allSkillsDisabled}
          onClick={() => choose(onOpenAllSkills)}
        >
          <span aria-hidden="true" className="w-4 shrink-0 text-center text-[#85857e]">⋯</span>
          <span>{t("discussion.allSkills")}</span>
          <span className="text-xs text-[#a8a8a0]">{t("discussion.allSkillsCount", { count: skills.length })}</span>
          <span aria-hidden="true" className="ml-auto shrink-0 text-[#a8a8a0]">›</span>
        </button>
      </PopoverContent>
    </Popover>
  )
}

export function SkillsPickerDialog({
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
  skills: readonly InstalledSkill[]
  query: string
  onQuery: (value: string) => void
  onPick: (name: string) => void
  onManage?: () => void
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
        {onManage ? (
          <div className="flex justify-end border-t border-[#e6e6e1] pt-2">
            <button type="button" data-slot="team-manage-skills" className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-[#d6d6cf] bg-white px-3 text-[13px] hover:bg-[#f2f2ef]" onClick={onManage}>
              <Settings2 className="size-3.5" />
              {t("discussion.manageSkills")}
            </button>
          </div>
        ) : null}
      </DialogContent>
    </Dialog>
  )
}

export type ProjectDirectory = {
  name: string
  connectorId: string
  workspacePath: string
}

export function ProjectFilesDialog({
  open,
  onOpenChange,
  token,
  project,
  onPick,
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
  token: string
  project: ProjectDirectory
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

function formatBytes(size: number): string {
  if (size < 1024) return `${size} B`
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KB`
  return `${(size / (1024 * 1024)).toFixed(1)} MB`
}
