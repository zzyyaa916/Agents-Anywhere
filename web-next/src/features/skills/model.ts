// 技能管理：接口形状见 docs/api/ui-backend.md「技能」。前端只做展示和调用，不伪造搜索/推荐数据。

export type InstalledSkill = {
  name: string
  description?: string | null
  source?: string | null
  installedAt?: string | null
  canDelete?: boolean
  isDefault: boolean
  useCount: number
}

export type SkillListResponse = { skills: InstalledSkill[]; capabilities?: Record<string, boolean> }

export type SkillCandidate = {
  name: string
  source: string
  skill?: string | null
  ref?: string | null
  directory?: string | null
  description?: string | null
  reason?: string | null
}

export type ResolveResponse = { kind: "one" | "search" | "none"; candidates: SkillCandidate[]; originalText: string }

export type InstallResponse =
  | { status: "installed"; skill: SkillCandidate }
  | { status: "selection_required"; candidates: SkillCandidate[] }

export type SkillTarget = { connectorId: string; runtimeId: string }

const ERROR_KEYS: Record<string, string> = {
  unrecognized_skill_source: "unrecognized",
  skill_already_installed: "alreadyInstalled",
  skill_read_only: "readOnly",
  "Device skill operation unavailable": "deviceUnavailable",
  "Skill target not found": "targetNotFound",
}

/** 后端错误码 → i18n key；未知错误返回 null，由调用方给通用文案。 */
export function skillErrorKey(error: unknown): string | null {
  const raw = error instanceof Error ? error.message : String(error ?? "")
  const code = Object.keys(ERROR_KEYS).find((key) => raw.includes(key))
  return code ? ERROR_KEYS[code] ?? null : null
}

/** 只显示能当技能名的 GitHub 来源，缩短成 github.com/owner/repo/... 方便阅读。 */
export function shortSource(source: string | null | undefined): string {
  if (!source) return "本机"
  if (source === "device") return "本机自带"
  return source.replace(/^https?:\/\//, "")
}

/**
 * 多技能仓库让用户选一个时，把父候选的 ref/source 带到选中的候选上。
 * `skill` 一定落名：root 目录是空串，靠名字才能在第二次安装时唯一定位。
 */
export function selectionCandidate(parent: SkillCandidate, child: SkillCandidate): SkillCandidate {
  return {
    ...child,
    source: child.source || parent.source,
    ref: child.ref ?? parent.ref,
    skill: child.skill ?? child.name,
  }
}

/** 发送前从正文开头取出技能：「/name 正文」→ skills=[name]，正文保留原样（后端只按 skills 字段加载）。 */
export function leadingSkill(value: string, installed: InstalledSkill[]): string | null {
  const match = /^\/([\w.-]+)(?:\s|$)/.exec(value)
  if (!match) return null
  const name = match[1] ?? ""
  return installed.some((skill) => skill.name === name) ? name : null
}
