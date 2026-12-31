"use client"

import * as React from "react"
import Cropper, { type Area, type Point } from "react-easy-crop"
import { Camera, RotateCw, Upload } from "lucide-react"
import { useTranslations } from "next-intl"
import { useTheme } from "next-themes"
import { useFontSize } from "@/features/settings-appearance"
import { toast } from "sonner"

import { Avatar, AvatarFallback, AvatarImage } from "@/components/ui/avatar"
import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import {
  Field,
  FieldDescription,
  FieldGroup,
  FieldLabel,
} from "@/components/ui/field"
import { Input } from "@/components/ui/input"
import { Slider } from "@/components/ui/slider"
import { Spinner } from "@/components/ui/spinner"
import { AccountProfileCard } from "@/components/pages/account-profile-card"
import { accountDisplayName } from "@/features/auth/account-profile"
import { AboutUpdates } from "@/components/settings/about-updates"
import { ArchivedSessionsTab } from "@/components/settings/archived-sessions-tab"
import { ModelConfigsTab } from "@/components/settings/model-configs-tab"
import { DesignDrawer } from "@/components/design-drawer"
import { AdminPage } from "@/components/admin/admin-page"
import { adminSections, isAdminSection, type AdminSection } from "@/features/admin/navigation"
import { McpTab } from "@/components/settings/mcp-tab"
import { nativeDesktop } from "@/features/local-notifications"
import { NotificationsTab } from "@/components/settings/notifications-tab"
import { LogsTab } from "@/components/settings/logs-tab"
import { AiBehaviorTab } from "@/components/settings/ai-behavior-tab"
import { ThisDeviceTab } from "@/components/settings/this-device-tab"
import { SkillsTab } from "@/components/settings/skills-tab"
import { parseSettingsTab, settingsNavigation } from "@/components/settings/settings-navigation"
import { useAuth } from "@/components/auth/auth-context"
import { LocaleSwitcher } from "@/components/locale-switcher"
import { useWorkspace } from "@/components/workspace-context"
import { authApi } from "@/features/auth/api"
import type { AuthMe } from "@/features/auth/types"

const AVATAR_OUTPUT_SIZE = 256
const AVATAR_MAX_FILE_SIZE = 8 * 1024 * 1024

function AccountTab({
  me,
  token,
  onMeChange,
}: {
  me: AuthMe
  token: string
  onMeChange: (me: AuthMe) => void
}) {
  const t = useTranslations("pages.settings")
  const [profileOpen, setProfileOpen] = React.useState(false)
  const [passwordOpen, setPasswordOpen] = React.useState(false)
  const [avatarOpen, setAvatarOpen] = React.useState(false)
  const [clearingAvatar, setClearingAvatar] = React.useState(false)

  const clearAvatar = async () => {
    if (!token || clearingAvatar) return
    setClearingAvatar(true)
    try {
      onMeChange(await authApi.clearAvatar(token))
    } finally {
      setClearingAvatar(false)
    }
  }

  const { signOut } = useAuth()
  return <div className="space-y-3">
    <div className="flex items-center gap-3 rounded-xl border bg-card p-4">
      <button onClick={() => setAvatarOpen(true)} title={t("changeAvatar")}><Avatar className="size-11 rounded-full"><AvatarImage src={me.avatar ?? undefined} alt={accountDisplayName(me)} /><AvatarFallback className="rounded-full bg-primary text-primary-foreground">{accountDisplayName(me).slice(0,2).toUpperCase()}</AvatarFallback></Avatar></button>
      <div className="min-w-0 flex-1"><button title="编辑账号资料" className="block max-w-full truncate text-left text-sm font-semibold" onClick={() => setProfileOpen(true)}>{accountDisplayName(me)}</button><p className="truncate text-xs text-muted-foreground">{me.role === "admin" ? "管理员" : "成员"} · {me.email}</p></div>
      <button className="shrink-0 rounded-lg border px-2.5 py-1 text-xs" onClick={() => setPasswordOpen(true)}>修改密码</button>
    </div>
    <div className="flex items-center gap-3 rounded-xl border bg-card px-3.5 py-3"><div className="flex-1 text-[13px]">退出登录<p className="text-[11px] text-muted-foreground">退出当前设备上的登录</p></div><button className="rounded-lg border px-2.5 py-1 text-xs text-destructive" onClick={signOut}>退出</button></div>
    {process.env.NEXT_PUBLIC_AA_ANDROID === "1" && (
      <button type="button" data-slot="android-options" className="flex min-h-12 w-full items-center justify-between rounded-xl border bg-card px-3.5 text-[13px]"
        onClick={() => window.aaClientMenu?.postMessage("menu")}>
        Android 客户端<span className="text-muted-foreground">版本与更新 ›</span>
      </button>
    )}
    <Dialog open={profileOpen} onOpenChange={setProfileOpen}><DialogContent><DialogTitle>账号资料</DialogTitle><DialogDescription className="sr-only">修改账号显示名称及头像</DialogDescription><AccountProfileCard me={me} token={token} onMeChange={onMeChange} />{me.avatar ? <button disabled={clearingAvatar} onClick={() => void clearAvatar()} className="text-xs text-destructive">移除头像</button> : null}</DialogContent></Dialog>
    <ResetPasswordDialog open={passwordOpen} token={token} onOpenChange={setPasswordOpen} />
    <AvatarCropDialog open={avatarOpen} token={token} userId={accountDisplayName(me)} onMeChange={onMeChange} onOpenChange={setAvatarOpen} />
  </div>
}

function ResetPasswordDialog({
  open,
  token,
  onOpenChange,
}: {
  open: boolean
  token: string
  onOpenChange: (open: boolean) => void
}) {
  const t = useTranslations("pages.settings")
  const [password, setPassword] = React.useState("")
  const [confirm, setConfirm] = React.useState("")
  const [saving, setSaving] = React.useState(false)
  const [error, setError] = React.useState<string | null>(null)

  React.useEffect(() => {
    if (!open) {
      setPassword("")
      setConfirm("")
      setError(null)
      setSaving(false)
    }
  }, [open])

  const submit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    if (saving) return
    if (password.length < 8) {
      setError(t("passwordTooShort"))
      return
    }
    if (password !== confirm) {
      setError(t("passwordMismatch"))
      return
    }
    setSaving(true)
    setError(null)
    try {
      await authApi.changePassword(token, { newPassword: password })
      toast.success(t("passwordResetSaved"))
      setPassword("")
      setConfirm("")
    } catch (err) {
      toast.error(err instanceof Error ? err.message : t("passwordResetFailed"))
    } finally {
      setSaving(false)
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t("resetPassword")}</DialogTitle>
          <DialogDescription>{t("resetPasswordDescription")}</DialogDescription>
        </DialogHeader>
        <form onSubmit={submit} className="flex flex-col gap-6">
          <FieldGroup>
            <Field data-invalid={Boolean(error && password.length < 8)}>
              <FieldLabel htmlFor="settings-new-password">{t("newPassword")}</FieldLabel>
              <Input
                id="settings-new-password"
                type="password"
                autoComplete="new-password"
                value={password}
                onChange={(event) => setPassword(event.currentTarget.value)}
                aria-invalid={Boolean(error && password.length < 8)}
              />
              <FieldDescription>{t("newPasswordDescription")}</FieldDescription>
            </Field>
            <Field data-invalid={Boolean(error && confirm.length > 0 && password !== confirm)}>
              <FieldLabel htmlFor="settings-confirm-password">{t("confirmPassword")}</FieldLabel>
              <Input
                id="settings-confirm-password"
                type="password"
                autoComplete="new-password"
                value={confirm}
                onChange={(event) => setConfirm(event.currentTarget.value)}
                aria-invalid={Boolean(error && confirm.length > 0 && password !== confirm)}
              />
            </Field>
          </FieldGroup>
          {error ? <p className="text-sm text-destructive">{error}</p> : null}
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
              {t("cancel")}
            </Button>
            <Button type="submit" disabled={saving}>
              {saving ? <Spinner /> : <RotateCw data-icon="inline-start" />}
              {t("savePassword")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}

function AvatarCropDialog({
  open,
  token,
  userId,
  onMeChange,
  onOpenChange,
}: {
  open: boolean
  token: string
  userId: string
  onMeChange: (me: AuthMe) => void
  onOpenChange: (open: boolean) => void
}) {
  const t = useTranslations("pages.settings")
  const [source, setSource] = React.useState<string | null>(null)
  const [crop, setCrop] = React.useState<Point>({ x: 0, y: 0 })
  const [zoom, setZoom] = React.useState(1)
  const [croppedAreaPixels, setCroppedAreaPixels] = React.useState<Area | null>(null)
  const [saving, setSaving] = React.useState(false)
  const [error, setError] = React.useState<string | null>(null)
  const fileInputRef = React.useRef<HTMLInputElement | null>(null)

  React.useEffect(() => {
    if (!open) {
      if (source) URL.revokeObjectURL(source)
      setSource(null)
      setCrop({ x: 0, y: 0 })
      setZoom(1)
      setCroppedAreaPixels(null)
      setSaving(false)
      setError(null)
    }
  }, [open, source])

  const selectFile = (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.currentTarget.files?.[0]
    event.currentTarget.value = ""
    if (!file) return
    if (!file.type.startsWith("image/")) {
      setError(t("avatarInvalidType"))
      return
    }
    if (file.size > AVATAR_MAX_FILE_SIZE) {
      setError(t("avatarTooLarge"))
      return
    }
    setError(null)
    setCrop({ x: 0, y: 0 })
    setZoom(1)
    setCroppedAreaPixels(null)
    setSource((current) => {
      if (current) URL.revokeObjectURL(current)
      return URL.createObjectURL(file)
    })
  }

  const saveAvatar = async () => {
    if (!source || !croppedAreaPixels || saving) return
    setSaving(true)
    setError(null)
    try {
      const avatar = await cropImageToDataUrl(source, croppedAreaPixels)
      onMeChange(await authApi.updateAvatar(token, avatar))
      onOpenChange(false)
    } catch (err) {
      toast.error(err instanceof Error ? err.message : t("avatarUploadFailed"))
    } finally {
      setSaving(false)
    }
  }

  const clearSelectedImage = () => {
    setSource((current) => {
      if (current) URL.revokeObjectURL(current)
      return null
    })
    setCrop({ x: 0, y: 0 })
    setZoom(1)
    setCroppedAreaPixels(null)
    setError(null)
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>{t("changeAvatar")}</DialogTitle>
          <DialogDescription>{t("avatarDescription")}</DialogDescription>
        </DialogHeader>
        <div className="flex flex-col gap-5">
          <Input
            ref={fileInputRef}
            className="sr-only"
            type="file"
            accept="image/*"
            onChange={selectFile}
            tabIndex={-1}
          />
          <div className="relative mx-auto size-64 overflow-hidden rounded-2xl border border-border bg-muted">
            {source ? (
              <Cropper
                image={source}
                crop={crop}
                zoom={zoom}
                aspect={1}
                cropShape="round"
                cropSize={{ width: AVATAR_OUTPUT_SIZE, height: AVATAR_OUTPUT_SIZE }}
                showGrid={false}
                restrictPosition
                objectFit="cover"
                onCropChange={setCrop}
                onZoomChange={setZoom}
                onCropComplete={(_croppedArea, nextAreaPixels) => setCroppedAreaPixels(nextAreaPixels)}
                mediaProps={{ alt: t("avatarPreviewAlt", { userId }) }}
                style={{
                  cropAreaStyle: {
                    border: "2px solid rgba(255, 255, 255, 0.95)",
                    borderRadius: "9999px",
                    boxShadow: "0 0 0 1px rgba(0, 0, 0, 0.35), 0 0 0 9999px rgba(0, 0, 0, 0.48)",
                  },
                }}
              />
            ) : (
              <button
                type="button"
                onClick={() => fileInputRef.current?.click()}
                className="flex size-full flex-col items-center justify-center gap-3 text-muted-foreground transition-colors hover:bg-accent/50 hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              >
                <Camera className="size-8" />
                <span className="text-sm font-medium">{t("avatarEmpty")}</span>
                <span className="text-xs">{t("avatarClickHint")}</span>
              </button>
            )}
          </div>
          <FieldGroup>
            <Field data-disabled={!source}>
              <FieldLabel>{t("avatarZoom")}</FieldLabel>
              <Slider
                value={[zoom]}
                min={1}
                max={3}
                step={0.01}
                disabled={!source}
                onValueChange={(value: number[]) => setZoom(value[0] ?? 1)}
              />
            </Field>
          </FieldGroup>
          {error ? <p className="text-sm text-destructive">{error}</p> : null}
        </div>
        <DialogFooter>
          <Button type="button" variant="outline" onClick={clearSelectedImage} disabled={!source || saving}>
            {t("clearImage")}
          </Button>
          <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
            {t("cancel")}
          </Button>
          <Button type="button" onClick={saveAvatar} disabled={!source || !croppedAreaPixels || saving}>
            {saving ? <Spinner /> : <Upload data-icon="inline-start" />}
            {t("uploadAvatar")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

function AppearanceTab() {
  const { theme, setTheme } = useTheme()
  const [font, setFont] = useFontSize()
  const selected = theme === "light" || theme === "dark" ? theme : "system"
  return <div className="divide-y rounded-xl border bg-card">
    <div className="flex flex-wrap items-center gap-3 px-3.5 py-3"><span className="min-w-0 flex-1 text-[13px]">主题</span><div className="inline-flex rounded-[9px] bg-muted p-[3px]">{([["light","浅色"],["dark","深色"],["system","跟随系统"]] as const).map(([value,label]) => <button key={value} aria-pressed={selected === value} className={`rounded-[7px] px-2.5 py-1 text-[13px] ${selected === value ? "bg-card font-semibold shadow-sm" : "text-muted-foreground"}`} onClick={() => setTheme(value)}>{label}</button>)}</div></div>
    <div className="flex items-center gap-3 px-3.5 py-3"><div className="min-w-0 flex-1 text-[13px]">字号<p className="text-[11px] text-muted-foreground">标题 15 / 正文 14 / 按钮 13 / 提示 12</p></div><div className="inline-flex rounded-[9px] bg-muted p-[3px]">{([["standard","标准"],["large","大"]] as const).map(([value,label]) => <button key={value} aria-pressed={font === value} className={`rounded-[7px] px-2.5 py-1 text-[13px] ${font === value ? "bg-card font-semibold shadow-sm" : "text-muted-foreground"}`} onClick={() => setFont(value)}>{label}</button>)}</div></div>
    <div className="flex items-center gap-3 px-3.5 py-3"><span className="min-w-0 flex-1 text-[13px]">语言</span><LocaleSwitcher /></div>
  </div>
}

export function SettingsPage() {
  const workspace = useWorkspace()
  const { connectors, openSession, projects, sessions, isLoading, refreshData, settingsTab, upsertSession, navigate } = workspace
  const { session, me, refreshMe } = useAuth()
  const t = useTranslations("pages.settings")
  const token = session?.accessToken ?? ""
  const groupHeading = "mx-2 mb-1.5 mt-4 hidden border-t pt-3 text-base font-bold text-foreground first:mt-0 first:border-0 first:pt-0 min-[821px]:block"
  const rawTab = workspace.page === "admin" ? `admin-${workspace.adminSection}` : settingsTab
  const adminTab = rawTab.startsWith("admin-") && isAdminSection(rawTab.slice(6)) ? rawTab.slice(6) as AdminSection : null
  const tab = parseSettingsTab(rawTab)
  const [skillsOpen, setSkillsOpen] = React.useState(false)
  const [hasDesktop, setHasDesktop] = React.useState(false)
  React.useEffect(() => { setHasDesktop(Boolean(nativeDesktop())) }, [])
  React.useEffect(() => { if (rawTab === "skills") setSkillsOpen(true); if (rawTab === "mobile-connections") navigate("devices") }, [rawTab, navigate])
  const labels: Record<AdminSection, string> = { overview: "概览", users: "用户", usage: "使用量", devices: "设备与 Runtime", quality: "运行质量", team: "团队", announcements: "公告", "service-general": "常规", "service-auth": "身份认证", "service-email": "邮件", "service-info": "服务信息" }
  return <div className="block5-page mx-auto w-full max-w-[980px] px-6 py-5 pb-20">
    <div className="grid min-w-0 grid-cols-1 items-start gap-5 min-[821px]:grid-cols-[190px_minmax(0,1fr)]">
      <nav aria-label="设置分组" className="flex min-w-0 max-[821px]:sticky max-[821px]:top-0 max-[821px]:z-10 max-[821px]:bg-background max-[821px]:pt-1 max-[821px]:[&>button]:min-h-11 gap-1 overflow-x-auto pb-1.5 min-[821px]:sticky min-[821px]:top-0 min-[821px]:flex-col min-[821px]:overflow-visible">
        {(["personal", "ai"] as const).map((group) => <React.Fragment key={group}><h2 className={groupHeading}>{group === "personal" ? "个人" : "AI"}</h2>{settingsNavigation.filter((item) => item.group === group && (item.id !== "this-device" || hasDesktop)).map((item) => <button key={item.id} aria-current={!adminTab && tab === item.id ? "page" : undefined} className={`shrink-0 whitespace-nowrap rounded-[7px] px-2.5 py-1.5 text-left text-[13px] hover:bg-muted ${!adminTab && tab === item.id ? "bg-foreground font-semibold text-background min-[821px]:bg-muted min-[821px]:text-foreground" : "bg-muted text-[#46463f] min-[821px]:bg-transparent"}`} onClick={() => navigate("settings", item.id)}>{t(item.labelKey)}</button>)}</React.Fragment>)}
        {me?.role === "admin" ? <><h2 className={groupHeading}>管理员</h2>{adminSections.map((section) => <button key={section} aria-current={adminTab === section ? "page" : undefined} className={`shrink-0 whitespace-nowrap rounded-[7px] px-2.5 py-1.5 text-left text-[13px] hover:bg-muted ${adminTab === section ? "bg-foreground font-semibold text-background min-[821px]:bg-muted min-[821px]:text-foreground" : "bg-muted text-[#46463f] min-[821px]:bg-transparent"}`} onClick={() => navigate("settings", `admin-${section}`)}>{labels[section]}</button>)}</> : null}
      </nav>
      <div className="min-w-0">
        {adminTab ? me?.role === "admin" ? <AdminPage section={adminTab} /> : <p role="alert" className="text-xs text-muted-foreground">仅管理员可访问</p> : <>
          {tab === "account" && me ? <AccountTab me={me} token={token} onMeChange={() => { void refreshMe() }} /> : null}
          {tab === "about" ? <AboutUpdates /> : null}
          {tab === "appearance" ? <AppearanceTab /> : null}
          {tab === "model-configs" ? <ModelConfigsTab token={token} connectors={connectors} /> : null}
          {tab === "mcp" ? <McpTab token={token} connectors={connectors} /> : null}
          {tab === "extensions" ? <div className="rounded-xl border bg-card"><button className="flex w-full items-center gap-3 px-3.5 py-3 text-left" onClick={() => setSkillsOpen(true)}><div className="min-w-0 flex-1 text-[13px]">技能管理<p className="text-[11px] text-muted-foreground">管理设备上的技能，所有会话同步</p></div><span className="text-muted-foreground">›</span></button></div> : null}
          {tab === "archived-sessions" ? <ArchivedSessionsTab sessions={sessions} loading={isLoading} token={token} projects={projects} onOpenSession={openSession} onSessionUpdated={upsertSession} onWorkspaceRefresh={refreshData} /> : null}
          {tab === "ai" ? <AiBehaviorTab token={token} connectors={connectors} /> : null}
          {tab === "notifications" ? <NotificationsTab userId={session?.userId ?? ""} /> : null}
          {tab === "logs" ? <LogsTab token={token} connectors={connectors} /> : null}
          {tab === "this-device" && hasDesktop ? <ThisDeviceTab token={token} /> : null}
        </>}
      </div>
    </div>
    <DesignDrawer open={skillsOpen} onOpenChange={setSkillsOpen} title="技能管理">{skillsOpen ? <SkillsTab token={token} connectors={connectors} /> : null}</DesignDrawer>
  </div>
}

async function cropImageToDataUrl(source: string, crop: Area): Promise<string> {
  const image = await loadImage(source)
  const canvas = document.createElement("canvas")
  canvas.width = AVATAR_OUTPUT_SIZE
  canvas.height = AVATAR_OUTPUT_SIZE
  const context = canvas.getContext("2d")
  if (!context) throw new Error("Canvas is unavailable.")

  context.clearRect(0, 0, AVATAR_OUTPUT_SIZE, AVATAR_OUTPUT_SIZE)
  context.drawImage(
    image,
    crop.x,
    crop.y,
    crop.width,
    crop.height,
    0,
    0,
    AVATAR_OUTPUT_SIZE,
    AVATAR_OUTPUT_SIZE,
  )
  return canvas.toDataURL("image/webp", 0.88)
}

function loadImage(source: string): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const image = new Image()
    image.addEventListener("load", () => resolve(image), { once: true })
    image.addEventListener("error", () => reject(new Error("Image failed to load.")), { once: true })
    image.src = source
  })
}
