"use client"

import type {
  ProtocolModelCatalog,
  ProtocolModelItem,
  ProtocolPermissionCatalog,
  ProtocolPermissionItem,
  ProtocolReasoningItem,
} from "@/features/dashboard/types"

type CatalogItem = ProtocolModelItem | ProtocolPermissionItem | ProtocolReasoningItem

export function catalogItemEnabled(item: CatalogItem): boolean {
  if (typeof item.enabled === "boolean") return item.enabled
  return typeof item.metadata?.enabled === "boolean" ? item.metadata.enabled : true
}

export function catalogItemDisabledReason(item: CatalogItem): string | null {
  if (typeof item.disabledReason === "string" && item.disabledReason.trim()) {
    return item.disabledReason.trim()
  }
  const metadataReason = item.metadata?.disabledReason
  return typeof metadataReason === "string" && metadataReason.trim()
    ? metadataReason.trim()
    : null
}

const dshPermissionLabelKeys: Record<string, string> = {
  "read-only": "permissionModes.dsh.readOnly.label",
  "workspace-write": "permissionModes.dsh.workspaceWrite.label",
  "danger-full-access": "permissionModes.dsh.fullAccess.label",
  "auto": "permissionModes.dsh.auto.label",
}

export function isDshAutoReviewPermission(catalog: ProtocolPermissionCatalog | null, id: string): boolean {
  return catalog?.runtime === "dsh" && catalog.permissions.some(
    (item) => item.id === id && dshPermissionPreset(catalog, item) === "auto",
  )
}

export function permissionSelectionForNewSessionPreference(
  catalog: ProtocolPermissionCatalog | null,
  id: string,
): string | null {
  return isDshAutoReviewPermission(catalog, id) ? null : selectionIdForPermissionCatalog(catalog, id)
}

function dshPermissionPreset(catalog: ProtocolPermissionCatalog | null, item: ProtocolPermissionItem): string | null {
  if (catalog?.runtime !== "dsh") return null
  const preset = item.metadata?.preset
  if (typeof preset === "string" && preset) return preset
  return item.displayName === "auto" || item.displayName === "Auto review" ? "auto" : null
}

export function permissionCatalogI18nText(
  translate: (key: string) => string,
  catalog: ProtocolPermissionCatalog | null,
  item: ProtocolPermissionItem,
  field: "labelKey" | "descriptionKey",
): string {
  const preset = dshPermissionPreset(catalog, item)
  return catalogI18nText(
    translate,
    preset ? { ...item.metadata, preset } : item.metadata,
    field,
    field === "labelKey" ? item.displayName : item.description,
  )
}

export function effortDisplayName(id: string, label: string): string {
  return id === "persistent" ? "Persistent" : label
}

export function catalogI18nText(
  translate: (key: string) => string,
  metadata: Record<string, unknown> | null | undefined,
  field: "labelKey" | "descriptionKey",
  fallback: string | null | undefined,
  reasoningId?: string,
): string {
  const i18n = metadata?.i18n
  const preset = metadata?.preset
  const rawKey = (isRecord(i18n) ? i18n[field] : undefined)
    ?? (field === "labelKey" && typeof preset === "string" ? dshPermissionLabelKeys[preset] : undefined)
  const reasoningKeys: Record<string, string> = { none: "none", minimal: "minimal", low: "low", medium: "medium", high: "high", xhigh: "xhigh", max: "max", ultra: "ultra" }
  if (!rawKey && field === "labelKey" && reasoningId && reasoningKeys[reasoningId]) return translate(`reasoningModes.${reasoningKeys[reasoningId]}`)
  if (typeof rawKey !== "string" || !rawKey) {
    return field === "labelKey" && reasoningId ? effortDisplayName(reasoningId, fallback ?? "") : fallback ?? ""
  }
  const key = rawKey.startsWith("dashboard.new.")
    ? rawKey.slice("dashboard.new.".length)
    : rawKey
  try {
    return translate(key)
  } catch {
    return fallback ?? ""
  }
}

export function modelCatalogDisplayName(
  item: ProtocolModelItem,
  models: readonly ProtocolModelItem[],
  label: string,
  defaultReasoningLabel: string,
): string {
  const provider = metadataString(item.metadata, "provider")
  const model = metadataString(item.metadata, "model")
  if (!provider || !model || item.metadata.reasoningEffort !== null) return label

  const hasExplicitReasoningVariant = models.some(
    (candidate) =>
      metadataString(candidate.metadata, "provider") === provider &&
      metadataString(candidate.metadata, "model") === model &&
      typeof candidate.metadata.reasoningEffort === "string" &&
      candidate.metadata.reasoningEffort.length > 0,
  )
  if (!hasExplicitReasoningVariant || label.endsWith(` · ${defaultReasoningLabel}`)) return label
  return `${label} · ${defaultReasoningLabel}`
}

export function selectionIdForModelCatalog(
  catalog: Pick<ProtocolModelCatalog, "models"> | null,
  modelId: string,
  reasoningId: string,
): string | null {
  if (!catalog || !modelId) return null
  const model = catalog.models.find((item) => item.id === modelId)
  if (!model || !catalogItemEnabled(model)) return null
  if (reasoningId) {
    const reasoning = model.reasoningItems.find((item) => item.id === reasoningId)
    return reasoning && catalogItemEnabled(reasoning) ? reasoning.selectionId : null
  }
  return model.selectionId
    ?? model.reasoningItems.find((item) => item.default && catalogItemEnabled(item))?.selectionId
    ?? null
}

export function modelIdsForSelectionId(
  catalog: ProtocolModelCatalog | null,
  selectionId: string | null | undefined,
  includeDisabled = false,
): { modelId: string; reasoningId: string } | null {
  if (!catalog || !selectionId) return null
  for (const model of catalog.models) {
    if (!includeDisabled && !catalogItemEnabled(model)) continue
    if (model.selectionId === selectionId) return { modelId: model.id, reasoningId: "" }
    const reasoning = model.reasoningItems.find(
      (item) => item.selectionId === selectionId && (includeDisabled || catalogItemEnabled(item)),
    )
    if (reasoning) return { modelId: model.id, reasoningId: reasoning.id }
  }
  return null
}

export function selectionIdForPermissionCatalog(
  catalog: ProtocolPermissionCatalog | null,
  permissionId: string,
): string | null {
  if (!catalog || !permissionId) return null
  return catalog.permissions.find(
    (item) => item.id === permissionId && catalogItemEnabled(item),
  )?.selectionId ?? null
}

export function permissionIdForSelectionId(
  catalog: ProtocolPermissionCatalog | null,
  selectionId: string | null | undefined,
  includeDisabled = false,
): string {
  if (!catalog || !selectionId) return ""
  return catalog.permissions.find(
    (item) => item.selectionId === selectionId && (includeDisabled || catalogItemEnabled(item)),
  )?.id ?? ""
}

export type ModelOptionGroup = {
  id: string
  displayName: string
  /** Row text under this group's header, without the provider the header shows. */
  itemDisplayName?: string | null
}

export type ModelOptionSection<T> = {
  /** Group id, or null for the headerless section. */
  id: string | null
  /** Header text, or null when the section renders without a header. */
  displayName: string | null
  items: T[]
}

/**
 * Splits model options into provider sections in first-appearance order of
 * `group.id`. With fewer than two distinct groups the list stays flat (one
 * headerless section in catalog order); otherwise ungrouped models trail in a
 * final headerless section.
 */
export function groupModelOptions<T extends { group?: ModelOptionGroup | null }>(
  items: readonly T[],
): ModelOptionSection<T>[] {
  const sections = new Map<string, ModelOptionSection<T>>()
  const ungrouped: T[] = []
  for (const item of items) {
    const group = item.group
    if (!group) {
      ungrouped.push(item)
      continue
    }
    let section = sections.get(group.id)
    if (!section) {
      section = { id: group.id, displayName: group.displayName, items: [] }
      sections.set(group.id, section)
    }
    section.items.push(item)
  }
  if (sections.size < 2) return [{ id: null, displayName: null, items: [...items] }]
  const result = [...sections.values()]
  if (ungrouped.length > 0) result.push({ id: null, displayName: null, items: ungrouped })
  return result
}

/**
 * Rows of one section. Under a provider header a row drops the provider the
 * header already shows; flat lists and the selected-model label keep the
 * catalog display name, which stays unique on its own.
 */
export function modelSectionRows<T extends { label: string; group?: ModelOptionGroup | null }>(
  section: ModelOptionSection<T>,
): T[] {
  if (!section.displayName) return section.items
  return section.items.map((item) => item.group?.itemDisplayName ? { ...item, label: item.group.itemDisplayName } : item)
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value)
}

function metadataString(metadata: Record<string, unknown> | null | undefined, key: string): string | null {
  const value = metadata?.[key]
  return typeof value === "string" && value.length > 0 ? value : null
}

export function selectionConfirmation(
  sessionId: string,
  requested: Record<string, string | null>,
  state: { sessionId?: string; selections: Record<string, string | null>; metadata?: Record<string, unknown> } | null | undefined,
  modelCatalog: ProtocolModelCatalog | null,
  permissionCatalog: ProtocolPermissionCatalog | null,
  translate: (key: string) => string,
): { label: string; pending: boolean } | null {
  if (!state || state.sessionId !== sessionId) return null
  const effect = state.metadata?.selection_effect
  if (effect !== "applied" && effect !== "next_turn") return null
  const pendingScopes = Array.isArray(state.metadata?.pendingSelectionScopes) ? state.metadata.pendingSelectionScopes : []
  const entries = Object.entries(requested)
  if (entries.some(([scope, value]) => scope === "model" && !value)) return null
  const same = (scope: string, left: string | null, right: string | null | undefined) => {
    if (left === right) return true
    if (scope === "model") {
      const a = modelIdsForSelectionId(modelCatalog, left, true)
      const b = modelIdsForSelectionId(modelCatalog, right, true)
      return Boolean(a && b && a.modelId === b.modelId && a.reasoningId === b.reasoningId)
    }
    const leftPermission = left ? permissionIdForSelectionId(permissionCatalog, left, true) : ""
    const rightPermission = right ? permissionIdForSelectionId(permissionCatalog, right, true) : ""
    return Boolean(leftPermission && rightPermission && leftPermission === rightPermission)
  }
  if (!entries.length || entries.some(([scope, value]) => !same(scope, value, state.selections[scope]))) return null
  const labels = entries.map(([scope, selectionId]) => {
    if (scope === "model") {
      for (const model of modelCatalog?.models ?? []) {
        const effort = model.reasoningItems.find(item => item.selectionId === selectionId)
        if (model.selectionId === selectionId || effort) {
          const name = catalogI18nText(translate, model.metadata, "labelKey", model.group?.itemDisplayName ?? model.displayName)
          return effort ? `${name} · ${catalogI18nText(translate, effort.metadata, "labelKey", effort.displayName, effort.id)}` : name
        }
      }
      return translate("modelAndReasoning")
    }
    const permission = permissionCatalog?.permissions.find(item => item.selectionId === selectionId)
    return permission ? permissionCatalogI18nText(translate, permissionCatalog, permission, "labelKey") : translate("permissionMode")
  })
  return { label: labels.join(" · "), pending: effect === "next_turn" || entries.some(([scope]) => pendingScopes.includes(scope)) }
}


export function displayedModelLabel(selected: string | undefined, fallback: string, unsynced: string, mismatch: boolean) {
  return mismatch ? unsynced : selected ?? fallback
}

export function currentCatalogId(items: { id: string; enabled: boolean; default?: boolean }[],
  reported: string, creating: boolean | undefined, useDefault: boolean) {
  if (items.some(item => item.enabled && item.id === reported)) return reported
  if (!creating && !useDefault) return ""
  return items.find(item => item.enabled && item.default)?.id ?? (creating ? items.find(item => item.enabled)?.id : undefined) ?? ""
}
