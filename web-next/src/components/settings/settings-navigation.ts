import { Info, Archive, Bell, Boxes, FileText, Sparkles, Sun, User, SlidersHorizontal, Server } from "lucide-react"

export const settingsNavigation = [
  { id: "account", labelKey: "account", icon: User, group: "personal" },
  { id: "about", labelKey: "aboutUpdates", icon: Info, group: "personal" },
  { id: "appearance", labelKey: "appearance", icon: Sun, group: "personal" },
  { id: "notifications", labelKey: "notificationsTitle", icon: Bell, group: "personal" },
  { id: "this-device", labelKey: "thisDeviceTitle", icon: Server, group: "personal" },
  { id: "archived-sessions", labelKey: "archivedSessions", icon: Archive, group: "personal" },
  { id: "logs", labelKey: "logsTitle", icon: FileText, group: "personal" },
  { id: "ai", labelKey: "aiBehaviorTitle", icon: SlidersHorizontal, group: "ai" },
  { id: "model-configs", labelKey: "modelConfigsTitle", icon: Boxes, group: "ai" },
  { id: "mcp", labelKey: "mcpTitle", icon: Server, group: "ai" },
  { id: "extensions", labelKey: "extensionsTitle", icon: Sparkles, group: "ai" },
] as const
export const settingsNavigationGroups = ["personal", "ai"] as const
export type SettingsTab = (typeof settingsNavigation)[number]["id"]
export const DEFAULT_SETTINGS_TAB: SettingsTab = "account"
export function parseSettingsTab(value: string | undefined): SettingsTab {
  if (value === "service-models" || value === "channel-switch") return "model-configs"
  if (value === "skills") return "extensions"
  return settingsNavigation.find((item) => item.id === value)?.id ?? DEFAULT_SETTINGS_TAB
}
