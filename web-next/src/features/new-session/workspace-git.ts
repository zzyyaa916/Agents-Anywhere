import { workspacePathKey } from "@/features/dashboard/project-workspaces"
import type { ProjectGitStatus } from "@/features/dashboard/project-git"
import type { FsListResult } from "@/features/dashboard/types"

export type GitHint =
  | { kind: "checking" | "marker" | "unverified" | "unknown" | "folder" | "repository" }
  | { kind: "subdirectory"; root: string }

// Before a project exists, the picker only returns directory names. A missing
// .git entry cannot rule out a linked worktree, submodule or parent repository.
export function directoryHint(listing: FsListResult): GitHint {
  if (listing.targetType && listing.targetType !== "directory") return { kind: "unknown" }
  if (!Array.isArray(listing.entries)) return { kind: "unknown" }
  const marker = listing.entries.find(entry => entry.name === ".git")
  if (marker) return { kind: marker.type === "directory" || marker.type === "file" ? "marker" : "unknown" }
  return { kind: listing.truncated ? "unknown" : "unverified" }
}

export function projectHint(status: ProjectGitStatus, path: string, os?: string | null): GitHint {
  if (!status?.root || status.reason === "git_check_failed") return { kind: "unknown" }
  const selected = workspacePathKey(path, os)
  const root = workspacePathKey(status.root, os)
  if (!selected || !root) return { kind: "unknown" }
  if (selected === root && (status.kind === "repository" || status.kind === "folder")) {
    return { kind: status.kind }
  }
  if (status.kind === "repository" && selected.startsWith(root.endsWith("/") ? root : root + "/")) {
    return { kind: "subdirectory", root: status.root }
  }
  return { kind: "unknown" }
}
