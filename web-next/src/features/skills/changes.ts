export const SKILLS_CHANGED = "aa:skills-changed"
const STORAGE_KEY = "aa.skills.changed"
export type SkillChange = {
  connectorId?: string
  runtimeId?: string | null
  name?: string
  action?: string
}
export function matchesSkillTarget(change: SkillChange, connectorId?: string, runtimeId?: string) {
  return (
    (!change.connectorId || change.connectorId === connectorId) &&
    (!change.runtimeId || change.runtimeId === runtimeId)
  )
}
export function stripDeletedSkill(text: string, name: string) {
  const escaped = name.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")
  return text.replace(new RegExp(`(^|\\s)/${escaped}(?=\\s|$)`, "g"), "$1").trimStart()
}
export function dispatchSkillChange(change: SkillChange) {
  window.dispatchEvent(new CustomEvent(SKILLS_CHANGED, { detail: change }))
}
export function publishSkillChange(change: SkillChange) {
  dispatchSkillChange(change)
  try {
    localStorage.setItem(
      STORAGE_KEY,
      JSON.stringify({ ...change, at: Date.now(), nonce: Math.random() }),
    )
  } catch {
    /* Storage can be disabled. */
  }
}
export function subscribeSkillChanges(listener: (change: SkillChange) => void) {
  const local = (event: Event) => listener((event as CustomEvent<SkillChange>).detail ?? {})
  const storage = (event: StorageEvent) => {
    if (event.key !== STORAGE_KEY || !event.newValue) return
    try {
      listener(JSON.parse(event.newValue))
    } catch {
      /* Ignore unrelated malformed storage. */
    }
  }
  window.addEventListener(SKILLS_CHANGED, local)
  window.addEventListener("storage", storage)
  return () => {
    window.removeEventListener(SKILLS_CHANGED, local)
    window.removeEventListener("storage", storage)
  }
}
