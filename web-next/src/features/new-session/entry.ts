export type ProjectEntryIssue =
  | "projectMissingConnector"
  | "projectDeviceRemoved"
  | "projectDeviceOffline"

export type ProjectEntryState = {
  issue: ProjectEntryIssue | null
  canProceed: boolean
}

type ProjectLike = { connectorId?: string | null } | null
type ConnectorLike = { id: string; status: string }

/**
 * A project shortcut is only usable when its connector still exists and is
 * online. The three failure reasons are deliberately distinct so the page can
 * explain what to fix instead of showing a generic "no AI" line.
 */
export function projectEntryState(
  project: ProjectLike,
  connectors: readonly ConnectorLike[],
): ProjectEntryState {
  if (!project) return { issue: null, canProceed: true }
  if (!project.connectorId) return { issue: "projectMissingConnector", canProceed: false }
  const connector = connectors.find((item) => item.id === project.connectorId)
  if (!connector) return { issue: "projectDeviceRemoved", canProceed: false }
  if (connector.status !== "online") return { issue: "projectDeviceOffline", canProceed: false }
  return { issue: null, canProceed: true }
}

/** Project entry has two steps (AI, message); the full flow has four. */
export function newSessionStepList(hasFixedProject: boolean): number[] {
  return hasFixedProject ? [1, 4] : [1, 2, 3, 4]
}
