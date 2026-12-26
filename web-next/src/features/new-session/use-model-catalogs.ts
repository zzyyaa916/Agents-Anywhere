"use client"

import * as React from "react"
import { catalogItemEnabled, selectionIdForModelCatalog } from "@/components/session/catalog-selection"
import { dashboardApi } from "@/features/dashboard/api"
import type { ProtocolModelItem } from "@/generated/protocol/v1_2/model-catalog-response"

export type RuntimeInstance = { version?: string; connectorId: string; runtimeId: string; type: string }
type Catalog = {
  models: ProtocolModelItem[]
  error: string
  stale?: boolean
  pending?: boolean
  source?: string
  fetchedAt?: string
}
type Choice = { model: string; effort: string }

export function instanceKey(instance: RuntimeInstance) {
  return JSON.stringify([instance.connectorId, instance.runtimeId, instance.type, instance.version])
}

export function selectionFor(catalog: Catalog | undefined, choice: Choice | undefined) {
  if (!catalog || catalog.pending || catalog.stale || !choice) return null
  return selectionIdForModelCatalog(catalog, choice.model, choice.effort)
}

// A union is only for browsing. Selection IDs are scoped to a single runtime.
export function previewCatalog(entries: (Catalog | undefined)[]): Catalog | undefined {
  const loaded = entries.filter((entry): entry is Catalog => Boolean(entry))
  if (!loaded.length) return undefined
  if (entries.length === 1) return loaded[0]
  const models = new Map<string, ProtocolModelItem>()
  for (const entry of loaded) {
    if (entry.stale) continue
    for (const model of entry.models) {
      const previous = models.get(model.id)
      if (!previous) {
        models.set(model.id, model)
        continue
      }
      const efforts = new Map(previous.reasoningItems.map(item => [item.id, item]))
      for (const item of model.reasoningItems) {
        if (!efforts.has(item.id)) efforts.set(item.id, item)
      }
      models.set(model.id, { ...previous, reasoningItems: [...efforts.values()] })
    }
  }
  const pending = loaded.length < entries.length || loaded.some(entry => entry.pending)
  if (!models.size && pending) return undefined
  return { models: [...models.values()], pending, error: models.size ? "" : loaded.find(item => item.error)?.error ?? "" }
}

async function readCatalog(token: string, target: RuntimeInstance, signal: AbortSignal): Promise<Catalog> {
  const { catalog } = await dashboardApi.getConnectorRuntimeModelCatalog(token, target.connectorId, target.runtimeId, signal)
  if (catalog.runtime && target.type && catalog.runtime !== target.type) throw new Error("模型目录与 AI 不匹配")
  const models = catalog.models.filter(catalogItemEnabled).map(item => ({
    ...item,
    reasoningItems: (item.reasoningItems ?? []).filter(r => catalogItemEnabled(r) && r.selectionId),
  })).filter(item => item.selectionId || item.reasoningItems.length)
  const { status, stale, source, fetchedAt } = catalog
  const error = status === "unconfigured" ? "未配置 Provider" : status === "offline" ? "Provider 离线"
    : status === "failed" ? "部分模型读取失败" : status === "empty" ? "Provider 没有模型"
    : stale ? "目录已过期，请刷新" : ""
  return {
    models,
    error,
    // A partial DSH response still carries enabled models for healthy providers.
    stale: status === "offline" || status === "unconfigured" || Boolean(stale && status !== "failed"),
    source: typeof source === "string" ? source : undefined,
    fetchedAt: typeof fetchedAt === "string" ? fetchedAt : undefined,
  }
}

export function useModelCatalogs(token: string, instances: RuntimeInstance[]) {
  const [revision, reloadModels] = React.useReducer((n: number) => n + 1, 0)
  const targets = JSON.stringify(instances)
  const cache = React.useMemo(() => new Map<string, Catalog>(), [token])
  const [snapshot, setSnapshot] = React.useState<{ cache: typeof cache; results: Record<string, Catalog> }>({
    cache, results: {},
  })
  const results = snapshot.cache === cache ? snapshot.results : {}
  const active = instances.length > 0 && Boolean(token)

  React.useEffect(() => {
    if (!active) return
    const timer = window.setInterval(() => { if (!document.hidden) reloadModels() }, 60000)
    window.addEventListener("online", reloadModels)
    return () => { window.clearInterval(timer); window.removeEventListener("online", reloadModels) }
  }, [active])

  React.useEffect(() => {
    const controller = new AbortController()
    const pending: Record<string, Catalog> = {}
    for (const instance of JSON.parse(targets) as RuntimeInstance[]) {
      if (!token) break
      const key = instanceKey(instance)
      const cached = cache.get(key)
      if (cached) pending[key] = { ...cached, pending: true }
      const signal = AbortSignal.any([controller.signal, AbortSignal.timeout(15000)])
      const publish = (entry: Catalog) => {
        if (!controller.signal.aborted) {
          setSnapshot(current => ({ cache, results: { ...current.results, [key]: entry } }))
        }
      }
      const fail = (error: string) => publish({ models: [], ...cached, stale: true, error })
      const timedOut = () => fail("读取超时")
      signal.addEventListener("abort", timedOut, { once: true })
      void readCatalog(token, instance, signal).then(entry => {
        if (signal.aborted) return
        cache.set(key, entry)
        if (cache.size > 100) cache.delete(cache.keys().next().value!)
        publish(entry)
      }).catch(cause => {
        if (!signal.aborted) fail(cause instanceof Error ? cause.message : "读取失败")
      }).finally(() => signal.removeEventListener("abort", timedOut))
    }
    setSnapshot({ cache, results: pending })
    return () => controller.abort()
  }, [targets, revision, token, cache])

  return { results, reloadModels }
}
