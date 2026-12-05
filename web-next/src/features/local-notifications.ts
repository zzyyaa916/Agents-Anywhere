"use client"
import * as React from "react"
export type LocalNotificationPreferences = { complete: boolean; decision: boolean; sound: boolean }
const DEFAULTS: LocalNotificationPreferences = { complete: true, decision: true, sound: false }
export type LocalSession = {
  id: string
  title?: string | null
  status: string
  reviewState?: string | null
  quotaLimit?: { state?: string } | null
}
export type NativeDesktop = {
  connector: {
    getState: () => Promise<{
      openAtLogin: boolean
      startConnectorOnLaunch: boolean
      connectorId?: string
      running?: boolean
    }>
    saveSettings: (patch: {
      openAtLogin?: boolean
      startConnectorOnLaunch?: boolean
      notificationsEnabled?: boolean
    }) => Promise<unknown>
    restart: () => Promise<unknown>
  }
  notifications?: {
    show: (input: { title: string; body: string; sessionId?: string }) => Promise<unknown>
  }
}
export function nativeDesktop(): NativeDesktop | undefined {
  return (window as unknown as { desktopWorkbench?: NativeDesktop }).desktopWorkbench
}
export function readLocalNotifications(userId: string): LocalNotificationPreferences {
  try {
    const raw = JSON.parse(localStorage.getItem(`aa.notifications.${userId}`) ?? "{}")
    return {
      complete: typeof raw.complete === "boolean" ? raw.complete : DEFAULTS.complete,
      decision: typeof raw.decision === "boolean" ? raw.decision : DEFAULTS.decision,
      sound: typeof raw.sound === "boolean" ? raw.sound : false,
    }
  } catch {
    return DEFAULTS
  }
}
export function notificationKind(
  previous: LocalSession | undefined,
  next: LocalSession,
): "complete" | "decision" | null {
  if (!previous) return null
  const pending =
    next.status === "waiting_approval" ||
    next.reviewState === "decision_required" ||
    next.reviewState === "pending_review" ||
    next.quotaLimit?.state === "limited"
  const wasPending =
    previous.status === "waiting_approval" ||
    previous.reviewState === "decision_required" ||
    previous.reviewState === "pending_review" ||
    previous.quotaLimit?.state === "limited"
  if (pending && !wasPending) return "decision"
  return next.status === "idle" && ["running", "waiting", "stopping"].includes(previous.status)
    ? "complete"
    : null
}
export function useLocalNotifications(userId: string) {
  const [preferences, setPreferences] = React.useState<LocalNotificationPreferences>(DEFAULTS)
  React.useEffect(() => {
    const read = () => setPreferences(readLocalNotifications(userId))
    read()
    window.addEventListener("aa:notifications", read)
    window.addEventListener("storage", read)
    return () => {
      window.removeEventListener("aa:notifications", read)
      window.removeEventListener("storage", read)
    }
  }, [userId])
  const save = (next: LocalNotificationPreferences) => {
    localStorage.setItem(`aa.notifications.${userId}`, JSON.stringify(next))
    setPreferences(next)
    window.dispatchEvent(new Event("aa:notifications"))
  }
  return [preferences, save] as const
}
let audio: AudioContext | undefined
export async function prepareNotificationSound() {
  audio ??= new AudioContext()
  if (audio.state === "suspended") await audio.resume()
}
export function playNotificationSound() {
  if (!audio || audio.state !== "running") return
  const oscillator = audio.createOscillator(),
    gain = audio.createGain()
  oscillator.connect(gain)
  gain.connect(audio.destination)
  oscillator.frequency.value = 660
  gain.gain.setValueAtTime(0.05, audio.currentTime)
  gain.gain.exponentialRampToValueAtTime(0.001, audio.currentTime + 0.15)
  oscillator.start()
  oscillator.stop(audio.currentTime + 0.15)
}
export function useSessionNotifications(userId: string, sessions: LocalSession[]) {
  const [preferences] = useLocalNotifications(userId)
  const previous = React.useRef<{ user: string; sessions: Map<string, LocalSession> }>({
    user: userId,
    sessions: new Map(),
  })
  React.useEffect(() => {
    if (previous.current.user !== userId) previous.current = { user: userId, sessions: new Map() }
    for (const session of sessions) {
      const kind = notificationKind(previous.current.sessions.get(session.id), session)
      if (!kind || !preferences[kind]) continue
      const title = kind === "complete" ? "AI 已完成" : "需要你拍板",
        body = session.title ?? "会话"
      const desktop = nativeDesktop()
      if (desktop?.notifications)
        void desktop.notifications.show({ title, body, sessionId: session.id }).catch(() => {})
      else if (typeof Notification !== "undefined" && Notification.permission === "granted") {
        const notice = new Notification(title, { body, tag: `${kind}:${session.id}` })
        notice.onclick = () => {
          window.location.hash = `#/session/${session.id}`
          window.focus()
          notice.close()
        }
      }
      if (preferences.sound) playNotificationSound()
    }
    previous.current.sessions = new Map(sessions.map((session) => [session.id, session]))
  }, [userId, sessions, preferences])
}
