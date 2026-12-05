export type DeviceSystem = {
  status: "live" | "cached" | "unavailable"
  stale: boolean
  sampledAt?: string
  connectorVersion?: string | null
  hostname?: string
  os?: string
  architecture?: string
  cpuCount?: number
  cpuPercent?: number | null
  memory?: { total: number; used: number; percent: number } | null
  disk?: { total: number; used: number; free: number; percent: number } | null
}
export type Enrollment = { enrollmentId: string; installCommand: string; expiresAt: string }
export type EnrollmentStatus = {
  status: "waiting" | "registered" | "expired"
  connectorId?: string
  online?: boolean
}
export function enrollmentCommand(
  command: string,
  mode: "pc" | "server",
  user: string,
  host: string,
) {
  if (mode === "server") return command
  if (!/^[A-Za-z_][A-Za-z0-9_.-]*$/.test(user) || !/^[A-Za-z0-9][A-Za-z0-9.:[\]-]*$/.test(host))
    return null
  return `ssh ${user}@${host} "${command.replace(/[\\"$`]/g, "\\$&")}"`
}
export function gigabytes(bytes: number | undefined) {
  return bytes == null ? "—" : `${(bytes / 1024 ** 3).toFixed(1)} GB`
}
