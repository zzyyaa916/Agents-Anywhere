"use client"

import { currentCatalogId } from "./catalog-selection"
import * as React from "react"
import { EffortSparks } from "@/components/team/effort-sparks"
import { PersistentModeButton, PersistentTrack, sliderEfforts } from "./persistent-mode"
import { useAiPreferences, shouldSteer } from "@/features/ai-preferences"
import { matchesSkillTarget, stripDeletedSkill, subscribeSkillChanges } from "@/features/skills/changes"
import { useSessionMessageQueue } from "./use-session-message-queue"
import { parsePlanningCommand } from "@/features/planning/commands"
import { ArrowUp, Check, ChevronDown, Lightbulb, Loader2, X, Zap } from "lucide-react"
import { toast } from "sonner"

import { Button } from "@/components/ui/button"
import { Alert, AlertDescription } from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { Textarea } from "@/components/ui/textarea"
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover"
import {
  AttachmentPreviewList,
  DragOverlay,
  useAttachments,
  type AttachedFile,
} from "@/components/attachment-input"
import { MAX_ATTACHMENT_FILES, processAttachmentFiles } from "@/components/session/attachment-files"
import {
  ComposerPlusMenu,
  ProjectFilesDialog,
  SkillsPickerDialog,
  type ProjectDirectory,
} from "@/components/team/composer-plus-menu"
import { cn } from "@/lib/utils"
import type {
  ProtocolCapabilitySet,
  ProtocolModelCatalog,
  ProtocolPermissionCatalog,
  RuntimeCommand,
  RuntimeStatusValue,
  SessionRuntimeState,
  SessionView,
} from "@/features/dashboard/types"
import { useTranslations } from "next-intl"
import {
  catalogItemDisabledReason,
  catalogItemEnabled,
  catalogI18nText,
  isDshAutoReviewPermission,
  modelCatalogDisplayName,
  modelIdsForSelectionId,
  permissionIdForSelectionId,
  permissionCatalogI18nText,
  selectionIdForModelCatalog,
  selectionIdForPermissionCatalog,
} from "@/components/session/catalog-selection"
import { SelectionSettingsDrawer } from "@/components/session/selection-settings-drawer"
import { CAPABILITY, capabilityIsUsable, findCapability, attachmentMimeTypes, attachmentImagesAllowed } from "@/components/session/capabilities"
import { sessionRuntimeId, sessionRuntimeType } from "@/features/dashboard/runtime-instances"
import type { InstalledSkill } from "@/features/skills/model"

import {
  commandBlock,
  commandLikeToken,
  commandMatchesQuery,
  commandRequest,
  commandUi,
  exactCommand,
  parseSlashIntent,
  slashMode,
  type CommandBlock,
  type CommandOutcome,
} from "@/components/session/runtime-command-model"

export type { AttachedFile }

export function SessionComposer({
  token,
  queueScope,
  onQueueReady,
  allowQueueDelivery = true,
  session,
  runtimeState,
  pendingInteractionCount,
  creatingSession = false,
  sending,
  interrupting,
  value,
  effectiveCapabilities,
  onRefreshModels,
  modelCatalog,
  permissionCatalog,
  runtimeCommands = [],
  commandsLoading = false,
  commandsError = false,
  onCommandQueryChange,
  onValueChange,
  onSelectionChange,
  onSend,
  onInterrupt,
  onCommand,
  skills = [],
  defaultSkills = [],
  onDisableDefaultSkill,
  projectDirectory = null,
}: {
  allowQueueDelivery?: boolean
  onQueueReady?: (enqueue: ((text: string) => boolean) | null) => void
  queueScope?: string
  token: string
  session: SessionView
  runtimeState?: SessionRuntimeState | null
  pendingInteractionCount: number
  creatingSession?: boolean
  sending: boolean
  interrupting: boolean
  value: string
  effectiveCapabilities: ProtocolCapabilitySet | null
  onRefreshModels?: () => void
  modelCatalog: ProtocolModelCatalog | null
  permissionCatalog: ProtocolPermissionCatalog | null
  runtimeCommands: RuntimeCommand[]
  commandsLoading?: boolean
  commandsError?: boolean
  onCommandQueryChange: (query: string | null) => void
  onValueChange: (value: string) => void
  onSelectionChange: (selections: { model?: string; permission?: string }) => Promise<boolean>
  /** 本会话设备上已安装的技能，作为「/」菜单的补充项 */
  skills?: InstalledSkill[]
  /** 设置里默认开启、且本会话没关掉的技能；发送时自动带上 */
  defaultSkills?: string[]
  onDisableDefaultSkill?: (name: string) => void
  /** 会话所在项目/连接器目录；有它时「项目里的文件」才能读取真实目录 */
  projectDirectory?: ProjectDirectory | null
  onSend: (
    content: string,
    attachments: AttachedFile[],
    selections: { model?: string; permission?: string; clientMessageId?: string; steer?: boolean },
  ) => Promise<boolean>
  onInterrupt: () => void
  onCommand: (command: string, options: { args: string[]; raw: string }) => Promise<CommandOutcome>
}) {
  const { preferences: aiPreferences } = useAiPreferences(token)
  const tSession = useTranslations("dashboard.session")
  const tNew = useTranslations("dashboard.new")
  const tPlanning = useTranslations("planning")
  const tGoal = useTranslations("goal")
  const [goalMode,setGoalMode]=React.useState(false)
  const [plusOpen,setPlusOpen]=React.useState(false)
  const [skillsOpen,setSkillsOpen]=React.useState(false)
  const [skillQuery,setSkillQuery]=React.useState("")
  const [projectFilesOpen,setProjectFilesOpen]=React.useState(false)
  const composerRef = React.useRef<HTMLDivElement | null>(null)
  const textareaRef = React.useRef<HTMLTextAreaElement | null>(null)
  const fileInputRef = React.useRef<HTMLInputElement | null>(null)
  React.useEffect(() => subscribeSkillChanges((change) => {
    if (change.action === "deleted" && change.name && matchesSkillTarget(change, session.connectorId, session.runtimeId ?? session.runtime)) onValueChange(stripDeletedSkill(valueRef.current, change.name))
  }), [session.connectorId, session.runtimeId, session.runtime, onValueChange])
  const previousSkillNames = React.useRef<{ key: string; names: string[] }>({ key: "", names: [] })
  React.useEffect(() => {
    const key = `${session.connectorId}|${session.runtimeId ?? session.runtime}`
    if (previousSkillNames.current.key === key) {
      let next = valueRef.current
      for (const name of previousSkillNames.current.names) if (!skills.some((skill) => skill.name === name)) next = stripDeletedSkill(next, name)
      if (next !== valueRef.current) onValueChange(next)
    }
    previousSkillNames.current = { key, names: skills.map((skill) => skill.name) }
  }, [skills, session.connectorId, session.runtimeId, session.runtime, onValueChange])
  const valueRef = React.useRef(value)
  valueRef.current = value
  const pendingCommandRef = React.useRef(false)
  const sessionVisitRef = React.useRef({ id: session.id, sequence: 0 })
  if (sessionVisitRef.current.id !== session.id) {
    sessionVisitRef.current = { id: session.id, sequence: sessionVisitRef.current.sequence + 1 }
  }
  const requestSequenceRef = React.useRef(0)
  const activeCommandRequestRef = React.useRef<number | null>(null)
  const [commandPending, setCommandPending] = React.useState(false)
  const [commandFeedback, setCommandFeedback] = React.useState<CommandOutcome | null>(null)
  const [commandInputError, setCommandInputError] = React.useState<string | null>(null)
  const [resultExpanded, setResultExpanded] = React.useState(false)
  const [selectorRequest, setSelectorRequest] = React.useState(0)
  const [activeCommandIndex, setActiveCommandIndex] = React.useState(0)
  const [menuDismissedFor, setMenuDismissedFor] = React.useState<string | null>(null)
  const commandMenuId = React.useId()
  React.useEffect(() => {
    setGoalMode(false)
    setPlusOpen(false)
    setSkillsOpen(false)
    setProjectFilesOpen(false)
    setCommandFeedback(null)
    setCommandInputError(null)
    setMenuDismissedFor(null)
    setCommandPending(false)
    setSelectorRequest(0)
    pendingCommandRef.current = false
    activeCommandRequestRef.current = null
    return () => { activeCommandRequestRef.current = null }
  }, [session.id])
  const runtimeStatus = effectiveRuntimeStatus(runtimeState, session)
  const runtimeSelections = runtimeState?.selections ?? {}
  const runtimePermissionKnown = Object.prototype.hasOwnProperty.call(runtimeSelections, "permission")
  const runtimeModelKnown = Object.prototype.hasOwnProperty.call(runtimeSelections, "model")
  const pendingSelectionScopes = Array.isArray(runtimeState?.metadata.pendingSelectionScopes)
    ? runtimeState.metadata.pendingSelectionScopes.filter((scope): scope is string => typeof scope === "string")
    : []
  const permissionPending = pendingSelectionScopes.includes("permission")
  const modelPending = pendingSelectionScopes.includes("model")
  const dsh = sessionRuntimeType(session) === "dsh"
  const actualModel = runtimeState?.metadata.modelSelection as { provider?: string; model?: string; reasoningEffort?: string } | undefined
  const actualPermission = runtimeState?.metadata.permissionPreset as { id?: string; name?: string } | undefined
  const runtimeScope = {
    runtimeId: sessionRuntimeId(session),
    runtimeType: sessionRuntimeType(session),
  }
  const isRunning = runtimeStatus === "running"
  const isWaitingApproval = runtimeStatus === "waiting_approval"
  const isBlocked = runtimeStatus === "blocked"
  const isStopping = runtimeStatus === "stopping"
  const isWaiting = runtimeStatus === "waiting" || runtimeStatus === "pending"
  const isDisconnected = runtimeStatus === "disconnected"
  const sourceUnavailable = session.archived
  const connectorOnline = session.connectorStatus === "online"
  const canSteer = session.takeover && connectorOnline && !sourceUnavailable && isRunning && capabilityIsUsable(effectiveCapabilities, CAPABILITY.steer, runtimeScope)
  const sendCapability = findCapability(effectiveCapabilities, CAPABILITY.sendMessage, runtimeScope)
  const canQueue = connectorOnline && !sourceUnavailable && !isDisconnected &&
    (isRunning || isWaiting || isStopping || isWaitingApproval || isBlocked) && Boolean(sendCapability?.supported && sendCapability.allowed)
  const acceptsUserInput = connectorOnline && !sourceUnavailable && !isDisconnected
  const canUseSendMessage = capabilityIsUsable(effectiveCapabilities, CAPABILITY.sendMessage, runtimeScope)
  const canUseCommands = capabilityIsUsable(effectiveCapabilities, CAPABILITY.commands, runtimeScope)
  const canUseInterrupt = capabilityIsUsable(effectiveCapabilities, CAPABILITY.interrupt, runtimeScope)
  const interruptCapability = findCapability(effectiveCapabilities, CAPABILITY.interrupt, runtimeScope)
  const canUseModelCatalog = capabilityIsUsable(effectiveCapabilities, CAPABILITY.modelCatalog, runtimeScope)
  const canUsePermissionCatalog = capabilityIsUsable(
    effectiveCapabilities,
    CAPABILITY.permissionCatalog,
    runtimeScope,
  )
  const canUseEffortCatalog = capabilityIsUsable(effectiveCapabilities, CAPABILITY.effortCatalog, runtimeScope)
  const canUseAttachments = capabilityIsUsable(effectiveCapabilities, CAPABILITY.attachment, runtimeScope)
  const imagesAllowed = attachmentImagesAllowed(effectiveCapabilities, runtimeScope)
  const allowedMimeTypes = React.useMemo(() => attachmentMimeTypes(effectiveCapabilities, runtimeScope), [effectiveCapabilities, runtimeScope])
  const {
    attachments,
    attachmentsAllowed,
    attachmentError,
    isDragging,
    uploadsPending,
    uploadFailed,
    allUploaded,
    add,
    remove,
    clear,
    onDragEnter,
    onDragLeave,
    onDragOver,
    onDrop,
  } = useAttachments({ sessionId: creatingSession ? undefined : session.id, token, enabled: canUseAttachments, allowedMimeTypes, imagesAllowed })
  const canSend =
    (canUseSendMessage || canQueue) &&
    !creatingSession &&
    !sending &&
    !commandPending &&
    !interrupting &&
    acceptsUserInput
  const messageQueue = useSessionMessageQueue({ scope: queueScope,
    remote: !creatingSession && queueScope ? {token,sessionId:session.id} : undefined,
    canSend: allowQueueDelivery && pendingInteractionCount === 0 && !canQueue && canSend && session.takeover,
    autoSend: runtimeStatus === "idle",
    canSteer: canSteer && session.takeover && !sending && !interrupting && !commandPending,
    onSend,
  })
  React.useEffect(() => {
    if (runtimeStatus === "limited") messageQueue.pause()
  }, [runtimeStatus, session.id])
  React.useEffect(() => {
    onQueueReady?.(text => messageQueue.enqueue(text, []))
    return () => onQueueReady?.(null)
  }, [onQueueReady, messageQueue.enqueue])
  const hasInput = value.trim().length > 0 || attachments.length > 0
  const attachmentsReady = attachmentsAllowed && (attachments.length === 0 || (allUploaded && !uploadsPending && !uploadFailed))
  const activeSessionCanInterrupt = Boolean(
    connectorOnline &&
    interruptCapability?.supported &&
    interruptCapability.allowed &&
    (isWaiting || isRunning || isStopping || isWaitingApproval || isBlocked),
  )
  const showInterrupt = !creatingSession && canUseInterrupt && activeSessionCanInterrupt
  const [selectedPermissionMode, setSelectedPermissionMode] = React.useState("")
  const permissionItems = permissionCatalog?.permissions.map((item) => ({
    id: item.id,
    label: permissionCatalogI18nText(tNew, permissionCatalog, item, "labelKey"),
    description: isDshAutoReviewPermission(permissionCatalog, item.id)
      ? undefined : permissionCatalogI18nText(tNew, permissionCatalog, item, "descriptionKey"),
    default: item.default,
    enabled: catalogItemEnabled(item),
    disabledReason: catalogItemDisabledReason(item),
    selectionId: item.selectionId,
    badge: isDshAutoReviewPermission(permissionCatalog, item.id) ? "EXP" : undefined,
  })) ?? []
  const catalogInfo = modelCatalog as (typeof modelCatalog & { stale?: boolean; status?: string }) | null
  const staleModels = catalogInfo?.stale && catalogInfo.status !== "failed"
  const modelItems = modelCatalog?.models.map((item) => ({
    id: item.id,
    label: modelCatalogDisplayName(
      item,
      modelCatalog.models,
      catalogI18nText(tNew, item.metadata, "labelKey", item.displayName),
      tNew("defaultReasoning"),
    ),
    default: item.default,
    enabled: !staleModels && catalogItemEnabled(item),
    disabledReason: staleModels ? "模型目录已过期，请刷新" : catalogItemDisabledReason(item),
    selectionId: item.selectionId,
    group: item.group ?? null,
    reasoningItems: item.reasoningItems.map((reasoning) => ({
      id: reasoning.id,
      label: catalogI18nText(tNew, reasoning.metadata, "labelKey", reasoning.displayName, reasoning.id),
      default: reasoning.default,
      enabled: catalogItemEnabled(reasoning),
      disabledReason: catalogItemDisabledReason(reasoning),
      selectionId: reasoning.selectionId,
    })),
  })) ?? []
  const modelSelectionValue = modelIdsForSelectionId(modelCatalog, runtimeSelections.model ?? null, true)
  const permissionSelectionValue = permissionIdForSelectionId(permissionCatalog, runtimeSelections.permission ?? null, dsh)
  const permissionValue = permissionSelectionValue
  const modelValue = modelSelectionValue?.modelId ?? ""
  const effortValue = modelSelectionValue?.reasoningId ?? ""
  const useDefaultModel = runtimeModelKnown && runtimeSelections.model === null
  const selectedModel = modelValue || (!dsh && creatingSession ? currentCatalogId(modelItems, "", true, useDefaultModel) : "")
  const selectedModelItem = modelItems.find((item) => item.id === selectedModel)
  const effortItems = selectedModelItem?.reasoningItems ?? []
  const selectedReasoning = effortValue || (!dsh && creatingSession ? currentCatalogId(effortItems, "", true, useDefaultModel) : "")
  const permissionLabel =
    permissionItems.find((item) => item.id === selectedPermissionMode)?.label ??
    (dsh && actualPermission
      ? catalogI18nText(tNew, { preset: actualPermission.id }, "labelKey", actualPermission.name)
      : null) ??
    permissionItems.find((item) => item.default)?.label ??
    permissionItems.find((item) => item.enabled)?.label ??
    tNew("permissionMode")
  const modelMismatch = runtimeState?.metadata.modelSelectionMismatch === true
  const modelLabel = selectedModelItem && !selectedModelItem.enabled
    ? selectedModelItem.label + " · " + (selectedModelItem.disabledReason || "模型不可用")
    : selectedModelItem?.label
    ?? (dsh && actualModel?.model ? `${actualModel.model}（${actualModel.provider}）` : null)
    ?? (useDefaultModel ? tNew("runtimeDefault") : runtimeSelections.model ? "所选模型不在当前目录" : "模型未确认")
  const effortLabel = effortItems.find((item) => item.id === selectedReasoning)?.label ?? (dsh ? actualModel?.reasoningEffort : null) ?? tNew("reasoning")
  const contextUsed = typeof runtimeState?.contextUsed === "number" ? runtimeState.contextUsed : null
  const contextLimit = typeof runtimeState?.contextLimit === "number" && runtimeState.contextLimit > 0 ? runtimeState.contextLimit : null
  const contextPercent = contextUsed !== null && contextLimit !== null ? Math.min(100, (contextUsed / contextLimit) * 100) : null
  const compactCommand = runtimeCommands.find((command) => command.id === "compact" && command.enabled)
  const hasSelectors = Boolean(permissionItems.length > 0 || modelItems.length > 0)
  const compactSelectors = hasSelectors && selectorRequest > 0
  const permissionSelectorDisabled = creatingSession || sourceUnavailable || !connectorOnline || !canUsePermissionCatalog
  const modelSelectorDisabled = creatingSession || sourceUnavailable || !connectorOnline || !canUseModelCatalog
  const effortSelectorDisabled = creatingSession || sourceUnavailable || !connectorOnline || !canUseEffortCatalog
  const selectorsDisabled = permissionSelectorDisabled && modelSelectorDisabled

  React.useEffect(() => {
    if (dsh) { setSelectedPermissionMode(permissionValue); return }
    const hasRuntimePermission = permissionItems.some((item) => item.id === permissionValue && item.enabled)
    const defaultPermission = permissionItems.find((item) => item.default && item.enabled)?.id ?? ""
    const createPermission = defaultPermission || permissionItems.find((item) => item.enabled)?.id || ""
    const nextPermission = hasRuntimePermission
      ? permissionValue
      : creatingSession
        ? createPermission
        : runtimePermissionKnown && runtimeSelections.permission === null
        ? defaultPermission
        : ""
    setSelectedPermissionMode(nextPermission)
  }, [creatingSession, dsh, permissionItems, permissionValue, runtimePermissionKnown, runtimeSelections.permission])

  const selectedModelSelection = selectionIdForModelCatalog(modelCatalog, selectedModel, selectedReasoning) ?? (dsh ? runtimeSelections.model : null)
  const selectedPermissionSelection = selectionIdForPermissionCatalog(permissionCatalog, selectedPermissionMode) ?? (dsh && actualPermission?.id !== 'custom' ? runtimeSelections.permission : null)
  const choosePermission = (permissionId: string) => {
    if (permissionId === selectedPermissionMode) return
    const previousPermission = selectedPermissionMode
    const nextSelection = selectionIdForPermissionCatalog(permissionCatalog, permissionId)
    if (!nextSelection) return
    setSelectedPermissionMode(permissionId)
    void onSelectionChange({ permission: nextSelection }).then((ok) => {
      if (!ok && !dsh) setSelectedPermissionMode(previousPermission)
    })
  }
  const chooseModel = (modelId: string, reasoningId: string) => {
    if (!modelMismatch && modelId === selectedModel && reasoningId === selectedReasoning) return
    const nextSelection = selectionIdForModelCatalog(modelCatalog, modelId, reasoningId)
    if (!nextSelection) return toast.error("当前模型不支持所选思考强度")
    void onSelectionChange({ model: nextSelection })
  }
  const planningIntent = parsePlanningCommand(value)
  const goalUsable = capabilityIsUsable(effectiveCapabilities, "session.goal", runtimeScope) && connectorOnline
  const goalIntent = goalUsable && /^\/goal(?:\s|$)/.test(value.trimStart())
  const slashIntent = planningIntent || goalIntent ? null : parseSlashIntent(value)
  // "/Users/me/file.ts" and other non-command slash text never opens the menu.
  const slashCandidate = slashIntent && commandLikeToken(slashIntent) ? slashIntent : null
  const commandQuery = slashCandidate?.command ?? null
  const catalogUsable = canUseCommands && connectorOnline
  const mode = slashMode(slashIntent, runtimeCommands, { usable: catalogUsable, loading: commandsLoading, error: commandsError })
  // `/plan` is parsed by AA, not run by the runtime; offer it wherever planning is usable.
  const planningUsable = capabilityIsUsable(effectiveCapabilities, CAPABILITY.planning, runtimeScope) && connectorOnline
  // The session send contract has no planMode field. The menu therefore drives the
  // real native planning path by keeping `/plan` in the draft, exactly like the
  // existing slash command; it is not a cosmetic flag.
  const planActive = planningIntent !== null
  const togglePlanMode = () => {
    if (!planningUsable) return
    const current = valueRef.current
    const intent = parsePlanningCommand(current)
    if (intent) {
      updateValue(current.trimStart().slice(5).trimStart())
      textareaRef.current?.focus()
      return
    }
    setGoalMode(false)
    updateValue(current.trim() ? `/plan ${current}` : "/plan ")
    window.requestAnimationFrame(() => {
      const target = textareaRef.current
      target?.focus()
      target?.setSelectionRange(target.value.length, target.value.length)
    })
  }
  const toggleGoalMode = () => {
    if (!goalUsable) return
    if (goalMode) {
      setGoalMode(false)
      return
    }
    setGoalMode(true)
    const intent = parsePlanningCommand(valueRef.current)
    if (intent) updateValue(valueRef.current.trimStart().slice(5).trimStart())
    textareaRef.current?.focus()
  }
  const planCommand = React.useMemo<RuntimeCommand>(() => ({
    id: "plan", title: "/plan", description: tPlanning("commandDescription"), aliases: [], category: null, scope: "session",
    enabled: true, disabledReason: null, acceptsArgs: true, argsSchema: null,
    metadata: { ui: { kind: "execute", argumentHint: tPlanning("commandHint") } },
  }), [tPlanning])
  const baseOfferedCommands = React.useMemo(
    () => planningUsable && !runtimeCommands.some((command) => command.id === "plan") ? [planCommand, ...runtimeCommands] : runtimeCommands,
    [planCommand, planningUsable, runtimeCommands],
  )
  // 已安装的技能也出现在「/」菜单里；和原生命令同名时以原生命令为准。选中后插入「/技能名 」，发送时作为 skills 带上。
  const skillCommands = React.useMemo<RuntimeCommand[]>(() => skills
    .filter((skill) => !runtimeCommands.some((command) => command.id === skill.name))
    .map((skill) => ({
      id: skill.name, title: `/${skill.name}`, description: skill.description || "技能", aliases: [], category: "skill", scope: "session",
      enabled: true, disabledReason: null, acceptsArgs: true, argsSchema: null,
      metadata: { ui: { kind: "skill", argumentHint: "要它做什么" } },
    })), [runtimeCommands, skills])
  const offeredCommands:RuntimeCommand[] = [...(goalUsable ? [{...planCommand,id:"goal",title:"/goal",description:tGoal("commandDescription"),metadata:{ui:{kind:"execute",argumentHint:tGoal("objective")}}},...baseOfferedCommands.filter(command=>command.id!=="goal")] : baseOfferedCommands), ...skillCommands]
  const commandSuggestions = React.useMemo(
    () => (commandQuery === null ? [] : offeredCommands.filter((command) => commandMatchesQuery(command, commandQuery))),
    [commandQuery, offeredCommands],
  )
  // A bare "/" in a session that cannot run commands explains why instead of
  // doing nothing, e.g. a runtime or bridge that predates native commands.
  const commandsCapability = findCapability(effectiveCapabilities, CAPABILITY.commands, runtimeScope)
  const commandsUnavailable =
    commandsCapability !== null && !catalogUsable && !planningUsable && slashCandidate?.command === "" && slashCandidate.suffix === ""
      ? !connectorOnline
        ? tSession("commandBlocked_offline")
        : !commandsCapability.supported
          ? tSession("commandUnsupported")
          : commandsCapability.unavailableReason || tSession("commandBlocked_unavailable")
      : null
  const showUnavailableMenu = commandsUnavailable !== null && attachments.length === 0 && menuDismissedFor !== value
  const showCommandMenu =
    slashCandidate !== null &&
    (catalogUsable || planningUsable || goalUsable || skillCommands.length > 0) &&
    slashCandidate.suffix === "" &&
    attachments.length === 0 &&
    menuDismissedFor !== value &&
    (commandSuggestions.length > 0 || (!runtimeCommands.length && (commandsLoading || commandsError)))
  const highlightedCommand = commandSuggestions.length
    ? commandSuggestions[Math.min(activeCommandIndex, commandSuggestions.length - 1)]
    : null
  React.useEffect(() => { setActiveCommandIndex(0) }, [commandQuery])
  const showInterruptAction = showInterrupt && !canQueue && (mode.kind === "message" || goalIntent || goalMode) && !showCommandMenu
  React.useEffect(() => {
    onCommandQueryChange(commandQuery)
  }, [commandQuery, onCommandQueryChange])
  const commandBusy = sending || interrupting || commandPending
  const blockOf = (command: RuntimeCommand): CommandBlock | null => (command === planCommand || command.category === "skill" || (command.id === "goal" && goalUsable)) ? null : commandBusy ? "busy" : commandBlock(command, runtimeStatus, {
    capability: canUseCommands,
    writable: session.takeover && !sourceUnavailable && !creatingSession,
    online: connectorOnline,
  })
  const blockMessage = (command: RuntimeCommand, block: CommandBlock): string => {
    if (block !== "disabled") return tSession(`commandBlocked_${block}`)
    return command.disabledReason && tSession.has(`commandReason_${command.disabledReason}`)
      ? tSession(`commandReason_${command.disabledReason}`)
      : command.disabledReason || tSession("commandUnavailable")
  }
  // AA's own commands carry translated descriptions; native commands keep the runtime's text.
  const commandDescription = (command: RuntimeCommand): string =>
    tSession.has(`commandDescription_${command.id}`) ? tSession(`commandDescription_${command.id}`) : command.description || command.title
  const canSubmitCommand = mode.kind === "command" && !commandPending && connectorOnline
  const canSubmitMessage =
    (canSend || Boolean((goalMode || goalIntent) && goalUsable && !sending && !interrupting) || Boolean(planningIntent && capabilityIsUsable(effectiveCapabilities, CAPABILITY.planning, runtimeScope) && !sending && !interrupting && !commandPending)) &&
    session.takeover &&
    hasInput &&
    attachmentsReady &&
    (attachments.length === 0 || canUseAttachments) && mode.kind === "message"
  const concurrentWriter = runtimeState?.error?.code === "DSH_CONCURRENT_WRITER_DETECTED"
  const updateValue = React.useCallback((nextValue: string) => {
    valueRef.current = nextValue
    onValueChange(nextValue)
    setCommandInputError(null)
  }, [onValueChange])

  const insertComposerText = React.useCallback((text: string) => {
    const current = valueRef.current
    const field = textareaRef.current
    const start = field?.selectionStart ?? current.length
    const end = field?.selectionEnd ?? current.length
    const before = current.slice(0, start)
    const separator = before.length > 0 && !/\s$/.test(before) ? " " : ""
    const next = `${before}${separator}${text}${current.slice(end)}`
    updateValue(next)
    window.requestAnimationFrame(() => {
      const target = textareaRef.current
      if (!target) return
      const caret = before.length + separator.length + text.length
      target.focus()
      target.setSelectionRange(caret, caret)
    })
  }, [updateValue])

  const insertSkill = (name: string) => {
    insertComposerText(`/${name} `)
  }

  const chooseCommand = (command: RuntimeCommand) => {
    if(command.id==="goal" && goalUsable){setGoalMode(true);updateValue("");textareaRef.current?.focus();return}
    const block = blockOf(command)
    if (block) { setCommandInputError(blockMessage(command, block)); return }
    const sourceDraft = valueRef.current
    const resolved = slashIntent && exactCommand(slashIntent, [command]) === command
    const raw = resolved ? sourceDraft : `/${command.id}`
    if (command.acceptsArgs) {
      updateValue(raw === `/${command.id}` ? `${raw} ` : raw)
      textareaRef.current?.focus()
      return
    }
    void runCommand(command, raw, sourceDraft)
  }
  const completeCommand = (command: RuntimeCommand) => {
    if(command.id==="goal" && goalUsable){setGoalMode(true);updateValue("");textareaRef.current?.focus();return}
    updateValue(`/${command.id}${command.acceptsArgs ? " " : ""}`)
    textareaRef.current?.focus()
  }

  const runCommand = async (command: RuntimeCommand, raw: string, sourceDraft = raw) => {
    if (pendingCommandRef.current) return
    const intent = parseSlashIntent(raw)
    const block = blockOf(command)
    if (block) { setCommandInputError(blockMessage(command, block)); return }
    if (attachments.length) { setCommandInputError(tSession("commandAttachments")); return }
    const request = commandRequest(intent, command)
    if (!request) { setCommandInputError(tSession(intent?.multiline ? "commandMultiline" : "commandInvalidArgs")); return }
    const ui = commandUi(command)
    if (ui?.kind === "selector") {
      // The existing settings drawer owns model, reasoning and permission selection.
      const available = ui.target === "model" ? modelItems.length > 0 && !modelSelectorDisabled
        : ui.target === "reasoning" ? effortItems.length > 0 && !effortSelectorDisabled
        : ui.target === "permission" ? permissionItems.length > 0 && !permissionSelectorDisabled : false
      if (!available) {
        setCommandInputError(tSession("commandUnavailable"))
        return
      }
      setSelectorRequest((current) => current + 1)
      return
    }
    const submittedVisit = sessionVisitRef.current
    const requestId = ++requestSequenceRef.current
    activeCommandRequestRef.current = requestId
    const isCurrentRequest = () => sessionVisitRef.current === submittedVisit && activeCommandRequestRef.current === requestId
    pendingCommandRef.current = true
    setCommandPending(true)
    setCommandFeedback(null)
    try {
      const outcome = await onCommand(command.id, { args: request.args, raw: request.raw })
      if (!isCurrentRequest()) return
      if (outcome.ok) {
        // Success is transient (and also shows in the timeline); only failures stay inline until dismissed.
        toast.success(tSession(outcome.state === "completed" ? "commandCompleted" : "commandAccepted"), {
          description: outcome.message ? (outcome.message.length > 200 ? `${outcome.message.slice(0, 200)}…` : outcome.message) : undefined,
        })
      } else {
        setCommandFeedback(outcome)
        setResultExpanded(false)
      }
      if (outcome.ok && valueRef.current === sourceDraft) updateValue("")
    } catch (error) {
      if (isCurrentRequest()) {
        setCommandFeedback({ok:false,state:"unknown",code:"command_outcome_unknown",message:error instanceof Error ? error.message : tSession("commandFailed"),result:null})
      }
    } finally {
      if (isCurrentRequest()) {
        activeCommandRequestRef.current = null
        pendingCommandRef.current = false
        setCommandPending(false)
      }
    }
  }

  const submit = async (steer = false) => {
    if(goalIntent && !value.trimStart().slice(5).trim() && goalUsable){setGoalMode(true);updateValue("");return}
    if((goalMode || goalIntent) && goalUsable && !sending && !interrupting && attachmentsReady && session.takeover){
      const text=value,files=attachments,currentVisit=sessionVisitRef.current
      const objective=goalIntent?text.trimStart().slice(5).trim():text.trim()
      if(!objective)return
      const sent=await onSend("/goal "+objective,files,{})
      if(sent && sessionVisitRef.current===currentVisit){if(valueRef.current===text)updateValue("");files.forEach(file=>remove(file.id));setGoalMode(false)}
      return
    }
    if (!hasInput) return
    if (mode.kind === "pending") {
      setCommandInputError(tSession(commandsError ? "commandCatalogError" : "commandLoading"))
      return
    }
    if (mode.kind === "command") {
      if (attachments.length) { setCommandInputError(tSession("commandAttachments")); return }
      await runCommand(mode.command, value)
      return
    }
    if (!canSubmitMessage) return
    const text = value
    const files = attachments
    if (planningIntent) {
      const currentVisit = sessionVisitRef.current
      const sent = await onSend(text, files, {
        ...(selectedModelSelection ? { model: selectedModelSelection } : {}),
        ...(selectedPermissionSelection ? { permission: selectedPermissionSelection } : {}),
      })
      if (sent && sessionVisitRef.current === currentVisit) {
        if (valueRef.current === text) updateValue("")
        files.forEach(file => remove(file.id))
      }
      return
    }
    if (steer && canSteer) {
      const sent = await onSend(text, files, {
        ...(selectedModelSelection ? { model: selectedModelSelection } : {}),
        ...(selectedPermissionSelection ? { permission: selectedPermissionSelection } : {}),
        clientMessageId: crypto.randomUUID(), steer: true,
      })
      if (sent && valueRef.current === text) { updateValue(""); files.forEach((file) => remove(file.id)) }
      return
    }
    if (canQueue || messageQueue.items.length) {
      if (messageQueue.enqueue(text, files)) {
        updateValue("")
        clear({ revokePreviews: false })
      }
      return
    }
    updateValue("")
    clear({ revokePreviews: false })
    const sent = await onSend(text, files, {
      ...(selectedModelSelection ? { model: selectedModelSelection } : {}),
      ...(selectedPermissionSelection ? { permission: selectedPermissionSelection } : {}),
    })
    if (!sent && valueRef.current === "") {
      updateValue(text)
    }
  }

  const displayStop = showInterruptAction || (showInterrupt && !value.trim() && attachments.length === 0)

  const primaryAction = () => {
    if (displayStop) {
      messageQueue.pause()
      onInterrupt()
      return
    }
    void submit()
  }

  return (
    <div
      className="shrink-0 px-[18px] pb-4 pt-2.5 max-[821px]:px-2.5 max-[821px]:pb-2.5 max-[821px]:pt-2"
      onDragEnter={onDragEnter}
      onDragLeave={onDragLeave}
      onDragOver={onDragOver}
      onDrop={onDrop}
    >
      <DragOverlay isDragging={isDragging} />
      {isRunning ? <div className="mx-auto mb-1 w-full max-w-3xl text-[11px] text-muted-foreground">{canSteer ? `● AI 正在工作 · Enter ${aiPreferences.enterMode === "steer" ? "插队" : "排队"} · Ctrl+Enter ${aiPreferences.enterMode === "steer" ? "排队" : "插队"}` : "AI 正在工作 · 新消息会排队，这一轮结束后自动发出"}</div> : null}
      <div className="mx-auto flex w-full max-w-[760px] flex-col gap-2">
        {messageQueue.syncing && messageQueue.items.length>0 && <p role="status" className="text-sm">本地队列正在同步，确认前不参与自动投递。</p>}
        {messageQueue.error && <p role="alert" className="text-sm text-destructive">{messageQueue.error==="sync"?"队列未同步，自动投递暂停；等待同步恢复。":tSession("queueStorageError")}</p>}
        {messageQueue.items.length > 0 && <div aria-label={tSession("queuedMessages")} className="max-h-48 space-y-1 overflow-y-auto">
          <span className="sr-only">{tSession("queuedMessages")}</span>
          {messageQueue.paused && <div className="flex justify-end pb-1"><Button size="sm" variant="outline" onClick={messageQueue.resume}>{tSession("resumeQueue")}</Button></div>}
          {messageQueue.items.map((item, index) => <div key={item.id} className="flex items-center gap-2 rounded-lg bg-muted/60 px-2 py-1.5">
            <span className="shrink-0 rounded-full bg-background px-2 py-0.5 text-[11px] text-muted-foreground">{tSession("queueIndex", { index: index + 1 })}</span>
            <span className="min-w-0 flex-1 truncate text-[13px]" title={item.text}>{item.text}</span>
            {item.attachments.length > 0 ? <span className="shrink-0 text-[11px] text-muted-foreground">📎{item.attachments.length}</span> : null}
            {item.status === "failed" ? <span className="shrink-0 text-[11px] text-destructive">{tSession("queueFailed")}</span> : null}
            {canSteer && <Button size="sm" variant="outline" className="h-7 px-2 text-xs" disabled={sending || interrupting || item.status === "sending"} onClick={() => void messageQueue.deliver(item.id, true)}>{tSession("sendSupplement")}</Button>}
            {!canQueue && canSend && item.status !== "sending" && <Button size="sm" variant="outline" className="h-7 px-2 text-xs" disabled={pendingInteractionCount > 0 || !allowQueueDelivery} onClick={() => void messageQueue.deliver(item.id, false)}>{tSession(item.status === "failed" ? "retryQueued" : "send")}</Button>}
            <Button size="icon-sm" variant="ghost" className="size-7" aria-label={tSession("removeQueued")} disabled={item.status === "sending"} onClick={() => messageQueue.remove(item.id)}><X className="size-3" /></Button>
          </div>)}
        </div>}
        {commandFeedback ? (
          <Alert variant="destructive" role="alert" className="pr-10">
            <AlertDescription>
              <span>{tSession(commandFeedback.state === "unknown" ? "commandUnknownOutcome" : "commandFailed")}</span>
              {commandFeedback.message ? <div className="mt-1 whitespace-pre-wrap break-words">{commandFeedback.message.length > 500 && !resultExpanded ? `${commandFeedback.message.slice(0, 500)}…` : commandFeedback.message}</div> : null}
              {commandFeedback.message && commandFeedback.message.length > 500 ? <Button type="button" variant="ghost" size="xs" onClick={() => setResultExpanded(!resultExpanded)}>{tSession(resultExpanded ? "commandLess" : "commandDetails")}</Button> : null}
            </AlertDescription>
            <Button type="button" variant="ghost" size="icon-xs" className="absolute right-2 top-2" aria-label={tSession("commandDismiss")} onClick={() => setCommandFeedback(null)}>
              <X className="size-3.5" />
            </Button>
          </Alert>
        ) : null}
        {concurrentWriter ? (
          <div className="rounded-xl border border-amber-500/40 bg-amber-500/10 px-3 py-2 text-xs text-amber-700 dark:text-amber-300">
            {tSession("dshConcurrentWriter")}
          </div>
        ) : null}
        <div
          ref={composerRef}
          className={cn(
            "relative rounded-[14px] border border-[#d6d6cf] bg-card px-2.5 py-2 shadow-[0_2px_8px_rgba(0,0,0,0.04)] transition-colors",
            isDragging && "border-primary bg-primary/5",
          )}
        >
          {showUnavailableMenu ? (
            <div
              role="status"
              className="absolute inset-x-0 bottom-full z-30 mb-2 rounded-xl border border-border bg-popover px-3 py-2 text-xs text-muted-foreground shadow-lg"
            >
              {commandsUnavailable}
            </div>
          ) : null}
          {showCommandMenu ? (
            <div
              id={commandMenuId}
              role="listbox"
              aria-label={tSession("commandMenu")}
              className="absolute inset-x-0 bottom-full z-30 mb-2 max-h-72 overflow-y-auto rounded-xl border border-border bg-popover p-1 text-sm text-popover-foreground shadow-lg"
              onMouseDown={(event) => event.preventDefault()}
            >
              {commandSuggestions.length > 0 ? (
                commandSuggestions.map((command, index) => {
                  const block = blockOf(command)
                  const ui = commandUi(command)
                  const hint = ui?.kind === "execute" ? ui.argumentHint : undefined
                  const highlighted = command === highlightedCommand
                  return (
                    <button
                      key={command.id}
                      id={`${commandMenuId}-${index}`}
                      type="button"
                      role="option"
                      aria-selected={highlighted}
                      aria-disabled={block !== null}
                      className={cn(
                        "flex w-full items-baseline gap-3 rounded-lg px-3 py-2 text-left",
                        highlighted && "bg-accent text-accent-foreground",
                      )}
                      onMouseEnter={() => setActiveCommandIndex(index)}
                      onClick={() => chooseCommand(command)}
                    >
                      <span className={cn("code-mono shrink-0 text-xs", block ? "text-muted-foreground" : "text-primary")}>
                        /{command.id}{hint ? <span className="text-muted-foreground"> {hint}</span> : null}
                      </span>
                      <span className={cn("min-w-0 flex-1 truncate text-xs", block ? "text-muted-foreground/80" : "text-muted-foreground")}>
                        {block ? blockMessage(command, block) : commandDescription(command)}
                      </span>
                    </button>
                  )
                })
              ) : commandsError ? (
                <div role="alert" className="px-3 py-2 text-xs text-destructive">{tSession("commandCatalogError")}</div>
              ) : (
                <div className="flex items-center gap-2 px-3 py-2 text-xs text-muted-foreground">
                  <Loader2 className="size-3.5 animate-spin" />
                  {tSession("commandLoading")}
                </div>
              )}
            </div>
          ) : null}
          {isDragging ? (
            <div className="pointer-events-none absolute inset-0 z-10 flex items-center justify-center rounded-2xl bg-background/75 text-sm font-medium text-foreground backdrop-blur-sm">
              {tSession("dropFiles")}
            </div>
          ) : null}
          <div className="space-y-1 px-1 pt-1">
            <AttachmentPreviewList attachments={attachments} onRemove={remove} />
            {attachmentError ? <p role="alert" className="text-xs text-destructive">{attachmentError}</p> : null}
            {commandInputError ? <p role="alert" className="text-xs text-destructive">{commandInputError}</p> : null}
            <Textarea
              ref={textareaRef}
              value={value}
              onChange={(event) => updateValue(event.currentTarget.value)}
              role={catalogUsable ? "combobox" : undefined}
              aria-expanded={catalogUsable ? showCommandMenu : undefined}
              aria-controls={showCommandMenu ? commandMenuId : undefined}
              aria-autocomplete={catalogUsable ? "list" : undefined}
              aria-activedescendant={showCommandMenu && highlightedCommand ? `${commandMenuId}-${commandSuggestions.indexOf(highlightedCommand)}` : undefined}
              onKeyDown={(event) => {
                if (event.nativeEvent.isComposing) return
                if ((showCommandMenu || showUnavailableMenu) && event.key === "Escape") {
                  event.preventDefault()
                  setMenuDismissedFor(value)
                  return
                }
                if (showCommandMenu && highlightedCommand) {
                  const count = commandSuggestions.length
                  const index = commandSuggestions.indexOf(highlightedCommand)
                  if (event.key === "ArrowDown" || event.key === "ArrowUp") {
                    event.preventDefault()
                    setActiveCommandIndex((index + (event.key === "ArrowDown" ? 1 : count - 1)) % count)
                    return
                  }
                  if (event.key === "Tab" && !event.shiftKey) {
                    event.preventDefault()
                    completeCommand(highlightedCommand)
                    return
                  }
                  if (event.key === "Enter" && !event.shiftKey && !event.ctrlKey && !event.metaKey) {
                    event.preventDefault()
                    chooseCommand(highlightedCommand)
                    return
                  }
                }
                if (event.key === "Enter" && !event.shiftKey) {
                  event.preventDefault()
                  if (!showInterruptAction) void submit(shouldSteer(aiPreferences.enterMode, event.ctrlKey || event.metaKey, canSteer))
                }
              }}
              placeholder={tSession("inputPlaceholder")}
              disabled={!connectorOnline || creatingSession || sourceUnavailable}
              className="min-h-[44px] max-h-40 resize-none overflow-y-auto rounded-none border-0 bg-transparent p-1 text-sm shadow-none focus-visible:ring-0 dark:bg-transparent"
            />
          </div>
          <div className="flex flex-wrap items-center gap-1.5 px-1 pb-1 pt-1.5">
            <div data-slot="composer-controls" className="flex min-w-0 flex-1 flex-wrap items-center gap-1.5 max-[821px]:flex-nowrap max-[821px]:gap-1 max-[821px]:overflow-x-auto">
            <input
              ref={fileInputRef}
              type="file"
              multiple
              hidden
              accept={allowedMimeTypes?.join(",") || undefined}
              onChange={(event) => {
                const files = [...(event.target.files ?? [])]
                event.target.value = ""
                if (files.length > 0) add(processAttachmentFiles(files))
              }}
            />
            <ComposerPlusMenu
              open={plusOpen}
              onOpenChange={setPlusOpen}
              triggerLabel={tNew("attach")}
              triggerDataSlot="session-composer-plus"
              triggerClassName="inline-flex size-[30px] shrink-0 items-center justify-center rounded-full border border-[#d6d6cf] bg-card p-0 text-[#55554e] hover:bg-secondary"
              side="top"
              filesDisabled={!canUseAttachments || sourceUnavailable || creatingSession || attachments.length >= MAX_ATTACHMENT_FILES}
              filesDisabledReason={
                !canUseAttachments
                  ? tNew("attachmentsUnsupported")
                  : attachments.length >= MAX_ATTACHMENT_FILES
                    ? tNew("attachmentLimit", { count: MAX_ATTACHMENT_FILES })
                    : undefined
              }
              onPickFiles={() => fileInputRef.current?.click()}
              projectFilesDisabled={!projectDirectory}
              projectFilesDisabledReason={tSession("projectFilesUnavailable")}
              onOpenProjectFiles={() => setProjectFilesOpen(true)}
              planMode={planActive}
              planDisabled={!planningUsable}
              planDisabledReason={tSession("commandUnsupported")}
              onTogglePlanMode={togglePlanMode}
              goalMode={goalMode}
              goalDisabled={!goalUsable}
              goalDisabledReason={tGoal("stateUnavailable")}
              onToggleGoalMode={toggleGoalMode}
              skills={skills}
              onPickSkill={insertSkill}
              onOpenAllSkills={() => { setSkillQuery(""); setSkillsOpen(true) }}
            />
            {staleModels ? <button type="button" className="text-xs text-muted-foreground" onClick={onRefreshModels}>模型目录已过期 · 刷新</button> : null}
            {hasSelectors ? (
              compactSelectors ? (
                <SelectionSettingsDrawer
                  requestOpenKey={selectorRequest}
                  onOpenChange={(open) => { if (!open) setSelectorRequest(0); else onRefreshModels?.() }}
                  disabled={selectorsDisabled}
                  permissionDisabled={permissionSelectorDisabled}
                  modelDisabled={modelSelectorDisabled}
                  reasoningDisabled={effortSelectorDisabled}
                  buttonLabel={pendingSelectionScopes.length > 0 ? `${tNew("selectionSettings")} · ${tNew("nextTurn")}` : tNew("selectionSettings")}
                  title={tNew("selectionSettings")}
                  description={tNew("selectionSettingsDescription")}
                  permissionLabel={tNew("permissionMode")}
                  modelLabel={tNew("modelAndReasoning")}
                  reasoningLabel={tNew("reasoning")}
                  permissionItems={permissionItems}
                  selectedPermission={selectedPermissionMode}
                  onPermissionChange={choosePermission}
                  modelItems={modelItems}
                  selectedModel={selectedModel}
                  selectedReasoning={selectedReasoning}
                  onModelChange={chooseModel}
                />
              ) : (
                <>
                {modelItems.length > 0 ? (
                  <ModelThinkingControl
                    onRefresh={onRefreshModels}
                    models={effortSelectorDisabled ? modelItems.map(item => ({ ...item, enabled: item.enabled && !item.reasoningItems.length })) : modelItems}
                    modelLabel={modelLabel}
                    effortLabel={effortLabel}
                    selectedModel={selectedModel}
                    selectedReasoning={selectedReasoning}
                    disabled={modelSelectorDisabled || (effortSelectorDisabled && modelItems.every(item => item.reasoningItems.length > 0))}
                    pending={modelPending}
                    nextTurnLabel={tNew("nextTurn")}
                    onSelect={chooseModel}
                  />
                ) : null}
                {permissionItems.length > 0 ? (
                  <DropdownMenu>
                    <DropdownMenuTrigger asChild>
                      <button
                        type="button"
                        className="inline-flex h-7 min-w-0 shrink items-center gap-1 rounded-[7px] px-[9px] text-xs text-[#55554e] hover:bg-secondary disabled:cursor-not-allowed disabled:opacity-40"
                        disabled={permissionSelectorDisabled}
                      >
                        <span className="min-w-0 truncate">{permissionLabel}</span>
                        {permissionPending ? <Badge variant="secondary">{tNew("nextTurn")}</Badge> : null}
                        {permissionItems.find((item) => item.id === selectedPermissionMode)?.badge ? <Badge variant="secondary">EXP</Badge> : null}
                        <ChevronDown className="size-3 opacity-60" />
                      </button>
                    </DropdownMenuTrigger>
                    <DropdownMenuContent align="start" className="w-64 rounded-xl border-border p-1.5 shadow-[0_12px_36px_rgba(0,0,0,0.14)]">
                      {permissionItems.map((item) => (
                        <DropdownMenuItem
                          key={item.id}
                          disabled={!item.enabled}
                          className={cn(
                            "items-start gap-2 rounded-lg px-2.5 py-2",
                            selectedPermissionMode === item.id && "text-[#3b5bdb] focus:text-[#3b5bdb]",
                          )}
                          onSelect={() => choosePermission(item.id)}
                        >
                          <Check className={cn("mt-0.5 size-3.5", selectedPermissionMode === item.id ? "opacity-100" : "opacity-0")} />
                          <span className="min-w-0 flex-1">
                            <span className="flex items-center gap-2 font-medium leading-none">
                              <span>{item.label}</span>
                              {item.badge ? <Badge variant="secondary">{item.badge}</Badge> : null}
                            </span>
                            {(item.enabled ? item.description : item.disabledReason) ? (
                              <span className="mt-1 block whitespace-normal text-xs leading-snug text-muted-foreground">
                                {item.enabled ? item.description : item.disabledReason}
                              </span>
                            ) : null}
                          </span>
                        </DropdownMenuItem>
                      ))}
                    </DropdownMenuContent>
                  </DropdownMenu>
                ) : null}
                </>
              )
            ) : null}
            {planActive ? (
              <span data-slot="session-plan-pill" className="inline-flex h-[26px] max-w-[180px] shrink-0 items-center gap-1 rounded-full bg-[#edf1fd] pl-2.5 pr-1 text-xs text-[#3b5bdb]">
                <Lightbulb className="size-3" aria-hidden="true" />
                <span className="truncate">{tSession("planMode")}</span>
                <button
                  type="button"
                  aria-label={tSession("clearPlanMode")}
                  className="flex size-[18px] shrink-0 items-center justify-center rounded-full hover:bg-[#3b5bdb]/10"
                  onClick={togglePlanMode}
                >
                  <X className="size-3" aria-hidden="true" />
                </button>
              </span>
            ) : null}
            {goalMode ? (
              <span className="inline-flex h-[26px] max-w-[180px] shrink-0 items-center gap-1 rounded-full bg-[#edf1fd] pl-2.5 pr-1 text-xs text-[#3b5bdb]">
                <span className="truncate">{tGoal("title")}</span>
                <button
                  type="button"
                  aria-label={tGoal("clearMode")}
                  className="flex size-[18px] shrink-0 items-center justify-center rounded-full hover:bg-[#3b5bdb]/10"
                  onClick={() => setGoalMode(false)}
                >
                  <X className="size-3" aria-hidden="true" />
                </button>
              </span>
            ) : null}
            {defaultSkills.length ? (
              <div className="flex min-w-0 items-center gap-1 overflow-x-auto max-[821px]:hidden">
                {defaultSkills.map((name) => (
                  <span key={name} className="inline-flex h-[26px] max-w-[180px] shrink-0 items-center gap-1 rounded-full bg-[#edf1fd] pl-2.5 pr-1 text-xs text-[#3b5bdb]">
                    <span className="truncate">/{name}</span>
                    <button
                      type="button"
                      aria-label={tSession("disableDefaultSkill", { name })}
                      className="flex size-[18px] shrink-0 items-center justify-center rounded-full hover:bg-[#3b5bdb]/10"
                      onClick={() => onDisableDefaultSkill?.(name)}
                    >
                      ×
                    </button>
                  </span>
                ))}
              </div>
            ) : null}
            </div>
            <div data-slot="composer-actions" className="flex min-w-0 shrink-0 items-center gap-1.5 max-[821px]:w-full max-[821px]:basis-full max-[821px]:justify-start">
            {contextPercent !== null ? (
              <Popover>
                <PopoverTrigger asChild>
                  <button type="button" className="inline-flex h-[30px] shrink-0 items-center gap-1 rounded-[7px] px-1.5 text-xs tabular-nums text-muted-foreground hover:bg-secondary" aria-label={tSession("contextTitle")}>
                    <svg viewBox="0 0 36 36" className="size-[22px] -rotate-90">
                      <circle cx="18" cy="18" r="15" fill="none" stroke="currentColor" strokeWidth="3" className="text-muted/60" />
                      <circle cx="18" cy="18" r="15" fill="none" stroke={contextPercent >= 90 ? "#ef1c1c" : contextPercent >= 75 ? "#f59e0b" : "#a7a7a0"} strokeWidth="3" strokeLinecap="round" strokeDasharray="94.2" strokeDashoffset={94.2 * (1 - contextPercent / 100)} />
                    </svg>
                    <span style={{ color: contextPercent >= 75 ? (contextPercent >= 90 ? "#ef1c1c" : "#f59e0b") : undefined }}>{Math.round(contextPercent)}%</span>
                  </button>
                </PopoverTrigger>
                <PopoverContent side="top" align="end" className="w-[250px] rounded-xl p-3">
                  <div className="flex items-center justify-between text-[13px]"><b>{tSession("contextTitle")}</b><span className="text-muted-foreground">{Math.round(contextPercent)}%</span></div>
                  <div className="my-2 h-2 overflow-hidden rounded-full bg-muted"><i className="block h-full rounded-full" style={{ width: `${contextPercent}%`, background: contextPercent >= 90 ? "#ef1c1c" : contextPercent >= 75 ? "#f59e0b" : "#a7a7a0" }} /></div>
                  <div className="text-xs text-muted-foreground">{tSession("contextTokens", { used: Math.round((contextUsed ?? 0) / 1000), limit: Math.round((contextLimit ?? 0) / 1000) })}</div>
                  <div className="mt-1 text-[11px] text-muted-foreground">{contextPercent >= 90 ? tSession("contextCritical") : contextPercent >= 75 ? tSession("contextHigh") : tSession("contextOk")}</div>
                  {compactCommand ? (
                    <Button size="sm" variant="outline" className="mt-2 w-full" onClick={() => void onCommand("compact", { args: [], raw: "/compact" })}>{tSession("compactNow")}</Button>
                  ) : null}
                </PopoverContent>
              </Popover>
            ) : null}
            <Button
              type="button"
              size="icon"
              aria-label={displayStop ? tSession("interrupt") : tSession("send")}
              className="size-8 shrink-0 rounded-full bg-foreground text-background hover:bg-black"
              disabled={displayStop ? interrupting : !(canSubmitCommand || canSubmitMessage)}
              onClick={primaryAction}
            >
              {sending || interrupting || commandPending ? (
                <Loader2 className="size-4 animate-spin" />
              ) : displayStop ? (
                <span aria-hidden="true" className="size-2.5 rounded-[2px] bg-background" />
              ) : (
                <ArrowUp className="size-4" />
              )}
            </Button>
            {defaultSkills.length ? (
              <div className="hidden min-w-0 items-center gap-1 overflow-x-auto max-[821px]:flex">
                {defaultSkills.map((name) => (
                  <span key={name} className="inline-flex h-[26px] max-w-[180px] shrink-0 items-center gap-1 rounded-full bg-[#edf1fd] pl-2.5 pr-1 text-xs text-[#3b5bdb]">
                    <span className="truncate">/{name}</span>
                    <button
                      type="button"
                      aria-label={tSession("disableDefaultSkill", { name })}
                      className="flex size-[18px] shrink-0 items-center justify-center rounded-full hover:bg-[#3b5bdb]/10"
                      onClick={() => onDisableDefaultSkill?.(name)}
                    >
                      ×
                    </button>
                  </span>
                ))}
              </div>
            ) : null}
            </div>
          </div>
        </div>
      </div>
      <SkillsPickerDialog
        open={skillsOpen}
        onOpenChange={setSkillsOpen}
        skills={skills}
        query={skillQuery}
        onQuery={setSkillQuery}
        onPick={(name) => { insertSkill(name); setSkillsOpen(false) }}
      />
      {projectDirectory ? (
        <ProjectFilesDialog
          open={projectFilesOpen}
          onOpenChange={setProjectFilesOpen}
          token={token}
          project={projectDirectory}
          onPick={(path) => { insertComposerText(`@${path} `); setProjectFilesOpen(false) }}
        />
      ) : null}
    </div>
  )
}

type ModelThinkingOption = {
  id: string
  label: string
  enabled: boolean
  reasoningItems: { id: string; label: string; enabled: boolean; default?: boolean }[]
}

function ModelThinkingControl({
  onRefresh,
  models,
  modelLabel,
  effortLabel,
  selectedModel,
  selectedReasoning,
  disabled,
  pending,
  nextTurnLabel,
  onSelect,
}: {
  onRefresh?: () => void
  models: ModelThinkingOption[]
  modelLabel: string
  effortLabel: string
  selectedModel: string
  selectedReasoning: string
  disabled: boolean
  pending: boolean
  nextTurnLabel: string
  onSelect: (modelId: string, reasoningId: string) => void
}) {
  const [open, setOpen] = React.useState(false)
  const [view, setView] = React.useState<"effort" | "models">("effort")
  const previousLevel = React.useRef<string | null>(null)
  React.useEffect(() => { previousLevel.current = null }, [selectedModel])
  const [drag, setDrag] = React.useState(false)
  const trackRef = React.useRef<HTMLDivElement>(null)
  const model = models.find((item) => item.id === selectedModel)
  const options = model?.reasoningItems.filter(item => item.enabled) ?? []
  const efforts = sliderEfforts(options)
  const persistent = selectedReasoning === "persistent" && options.some(item => item.id === selectedReasoning)
  const index = Math.max(0, efforts.findIndex((item) => item.id === selectedReasoning))
  const [preview, setPreview] = React.useState(index)
  const position = Math.min(preview, Math.max(0, efforts.length - 1))
  const center = (i: number) => {
    const fraction = i / Math.max(1, efforts.length - 1)
    return `calc(11px + ${fraction * 100}% - ${fraction * 22}px)`
  }
  const showPersistent = persistent && !drag
  const label = showPersistent ? "Persistent" : efforts[position]?.label ?? effortLabel
  const max = !showPersistent && efforts.length > 1 && position === efforts.length - 1

  React.useEffect(() => { setPreview(index) }, [index, selectedModel, selectedReasoning])

  const paint = (clientX: number) => {
    const rect = trackRef.current?.getBoundingClientRect()
    if (!rect || !efforts.length) return 0
    const ratio = Math.min(1, Math.max(0, (clientX - rect.left - 11) / Math.max(1, rect.width - 22)))
    const next = Math.round(ratio * (efforts.length - 1))
    setPreview(next)
    return next
  }

  return (
    <Popover open={open} onOpenChange={(next) => { setOpen(next); if (next) onRefresh?.(); else setView("effort") }}>
      <PopoverTrigger asChild>
        <button
          type="button"
          className="inline-flex h-7 min-w-0 shrink items-center gap-1.5 rounded-[7px] px-[9px] text-xs text-[#55554e] hover:bg-secondary disabled:cursor-not-allowed disabled:opacity-40"
          disabled={disabled}
        >
          <Zap className="size-3.5 shrink-0" aria-hidden="true" />
          <span className="min-w-0 max-w-40 truncate">{modelLabel}</span>
          {selectedReasoning && options.some(e => e.id === selectedReasoning) ? <>
            <span className="text-[#a8a8a0]">·</span>
            <b className={cn("shrink-0 font-semibold", showPersistent && "text-[#542790] dark:text-[#c5a7ff]", max && "text-[#8b5cf6]")}>{label}</b>
          </> : null}
          {pending ? <Badge variant="secondary">{nextTurnLabel}</Badge> : null}
          <span aria-hidden="true" className="text-[#a8a8a0]">▾</span>
        </button>
      </PopoverTrigger>
      <PopoverContent side="top" align="start" className="w-[236px] p-2">
        {view === "models" ? (
          <div>
            <button type="button" className="mb-1 w-full rounded-md px-2 py-1 text-left text-xs text-muted-foreground hover:bg-accent" onClick={() => setView("effort")}>‹ {modelLabel}</button>
            <div className="max-h-72 overflow-auto">
              {models.map((item) => (
                <button
                  key={item.id}
                  type="button"
                  disabled={!item.enabled}
                  className="flex h-8 w-full items-center gap-2 rounded-md px-2 text-left text-[13px] hover:bg-accent disabled:opacity-40"
                  onClick={() => {
                    onSelect(item.id, item.reasoningItems.find((reason) => reason.enabled && reason.id === selectedReasoning)?.id ?? item.reasoningItems.find(reason => reason.enabled && reason.default)?.id ?? item.reasoningItems.find((reason) => reason.enabled)?.id ?? "")
                    setView("effort")
                  }}
                >
                  <span className="w-3.5 text-primary">{item.id === selectedModel ? "✓" : ""}</span>
                  <span className="truncate">{item.label}</span>
                </button>
              ))}
            </div>
          </div>
        ) : (
          <div className="px-1 pb-1 pt-1 text-center">
            <div className={cn("h-6 text-[15px] font-semibold", showPersistent && "text-[#542790] dark:text-[#c5a7ff]", max && "text-[#8b5cf6]")}>
              {!model ? "请选择模型" : !options.length ? "此模型不支持思考强度" : label}
            </div>
            <button type="button" className="mb-2 text-xs text-muted-foreground hover:text-foreground" onClick={() => setView("models")}>{modelLabel} ›</button>
            <div className="relative flex min-h-[30px] items-center gap-1.5">
              {efforts.length > 0 ? (
                <div
                  ref={trackRef}
                  role="slider"
                  aria-label="思考强度"
                  aria-valuemin={1}
                  aria-valuemax={efforts.length}
                  aria-valuenow={position + 1}
                  aria-valuetext={label}
                  tabIndex={0}
                  onKeyDown={(event) => {
                    const step = { ArrowLeft: -1, ArrowDown: -1, ArrowRight: 1, ArrowUp: 1 }[event.key]
                    if (!step && event.key !== "Home" && event.key !== "End") return
                    event.preventDefault()
                    const next = event.key === "Home" ? 0 : event.key === "End" ? efforts.length - 1
                      : Math.max(0, Math.min(efforts.length - 1, position + (step ?? 0)))
                    if (model && (persistent || next !== position)) {
                      setPreview(next)
                      onSelect(model.id, efforts[next]!.id)
                    }
                  }}
                  className="relative mx-1 h-[22px] flex-1 touch-none select-none rounded-full bg-[#e8e9eb] dark:bg-muted"
                  onPointerDown={(event) => {
                    event.currentTarget.setPointerCapture(event.pointerId)
                    setDrag(true)
                    paint(event.clientX)
                  }}
                  onPointerMove={(event) => { if (drag) paint(event.clientX) }}
                  onPointerUp={(event) => {
                    const next = paint(event.clientX)
                    setDrag(false)
                    const option = efforts[next]
                    if (option && option.enabled && model) onSelect(model.id, option.id)
                  }}
                  onPointerCancel={() => { setDrag(false); setPreview(index) }}
                >
                  <div
                    className={`absolute inset-y-0 left-0 rounded-full ${drag ? "" : "transition-[width] duration-200"}`}
                    style={{
                      width: position === 0 ? 0 : center(position),
                      background: max ? "linear-gradient(90deg,#2f3fd6,#5b4ff0 45%,#9b6cf7 75%,#c9b6fb)" : "linear-gradient(90deg,#8aa6f5,#3b5bdb)",
                    }}
                  >{max && <EffortSparks />}</div>
                  {showPersistent && <PersistentTrack thumb={false} />}
                  {!showPersistent && efforts.map((item, position) => (
                    <span key={item.id} className="pointer-events-none absolute top-1/2 size-1 -translate-x-1/2 -translate-y-1/2 rounded-full" style={{ left: center(position), background: position < preview ? "rgb(255 255 255 / .7)" : "#b6b6b6" }} />
                  ))}
                  {!showPersistent && <span
                    className={`pointer-events-none absolute top-1/2 size-[22px] -translate-x-1/2 -translate-y-1/2 rounded-full bg-white shadow ${drag ? "" : "transition-[left] duration-200"}`}
                    style={{ left: center(position) }}
                  />}
                </div>
              ) : null}
              {model && <PersistentModeButton inline previousLevel={previousLevel} options={options} value={selectedReasoning}
                disabled={disabled || !model.enabled} onChange={id => onSelect(model.id, id)} />}
            </div>
          </div>
        )}
      </PopoverContent>
    </Popover>
  )
}

function effectiveRuntimeStatus(
  runtimeState: SessionRuntimeState | null | undefined,
  session: SessionView,
): RuntimeStatusValue {
  if (runtimeState) return runtimeState.status
  return session.connectorStatus === "offline" ? "disconnected" : session.status
}
