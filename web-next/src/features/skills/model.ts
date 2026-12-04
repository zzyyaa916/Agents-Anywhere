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

const ERRORS: Record<string, string> = {
  unrecognized_skill_source: "没识别出技能来源",
  skill_already_installed: "这个技能已经装过了",
  skill_read_only: "这是系统自带的技能，不能删除",
  "Device skill operation unavailable": "设备不在线，或这个 AI 不支持技能操作",
  "Skill target not found": "找不到这个设备或 AI",
}

/** 后端错误码 → 中文提示；未知错误给通用文案。 */
export function skillErrorText(error: unknown): string {
  const raw = error instanceof Error ? error.message : String(error ?? "")
  const code = Object.keys(ERRORS).find((key) => raw.includes(key))
  return code ? ERRORS[code] ?? code : "操作失败，请稍后重试"
}

/** 只显示能当技能名的 GitHub 来源，缩短成 github.com/owner/repo/... 方便阅读。 */
export function shortSource(source: string | null | undefined): string {
  if (!source) return "本机"
  if (source === "device") return "本机自带"
  return source.replace(/^https?:\/\//, "")
}

/** 「/」菜单：按输入过滤，名字前缀匹配优先，其次名字包含，再次说明包含；同级按使用次数降序。 */
export function filterSkills(skills: InstalledSkill[], query: string): InstalledSkill[] {
  const q = query.trim().toLowerCase()
  const rank = (skill: InstalledSkill) => {
    const name = skill.name.toLowerCase()
    if (!q) return 0
    if (name.startsWith(q)) return 0
    if (name.includes(q)) return 1
    if ((skill.description ?? "").toLowerCase().includes(q)) return 2
    return -1
  }
  return skills
    .map((skill) => [rank(skill), skill] as const)
    .filter(([score]) => score >= 0)
    .sort((a, b) => a[0] - b[0] || b[1].useCount - a[1].useCount || a[1].name.localeCompare(b[1].name))
    .map(([, skill]) => skill)
}

/** 输入框开头是 /xxx（还没打空格）时返回查询词，否则 null。 */
export function slashQuery(value: string): string | null {
  const match = /^\/([\w.-]*)$/.exec(value)
  return match ? match[1] ?? "" : null
}

/** 发送前从正文开头取出技能：「/name 正文」→ skills=[name]，正文保留原样（后端只按 skills 字段加载）。 */
export function leadingSkill(value: string, installed: InstalledSkill[]): string | null {
  const match = /^\/([\w.-]+)(?:\s|$)/.exec(value)
  if (!match) return null
  const name = match[1] ?? ""
  return installed.some((skill) => skill.name === name) ? name : null
}
