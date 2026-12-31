"use client"

import * as React from "react"
import { RefreshCw } from "lucide-react"
import { Button } from "@/components/ui/button"

const repo = "zzyyaa916/Agents-Anywhere"
const releases = "https://github.com/" + repo + "/releases"
const feed = "https://api.github.com/repos/" + repo + "/releases?per_page=20"
type Platform = "win32" | "darwin" | "web"

export function clientInfo(ua: string, webVersion: string) {
  const desktop = ua.match(/\bAAFork\/(\d+\.\d+\.\d+)\/(win32|darwin)\b/)
  if (desktop) return { version: desktop[1]!, platform: desktop[2] as Platform, native: true }
  const legacy = ua.match(/\b(?:agents-anywhere-desktop-workbench|AgentsAnywhereFork)\/(\d+\.\d+\.\d+)/i)
  if (legacy && ua.includes("Electron/")) return {version: legacy[1]!, platform: ua.includes("Macintosh") ? "darwin" as const : "win32" as const, native:false}
  return { version: webVersion, platform: "web" as const, native: false }
}

function newer(a: string, b: string) {
  return a.localeCompare(b, "en", { numeric: true }) > 0
}

export function latestRelease(data: unknown, platform: Platform) {
  let latest = ""
  if (!Array.isArray(data)) return latest
  for (const release of data) {
    if (!release || release.draft || release.prerelease) continue
    const [tag, version] = /^v(\d+\.\d+\.\d+)-fork$/.exec(release.tag_name) ?? []
    if (!version || (latest && !newer(version, latest))) continue
    const file = platform === "win32" ? "Agents.Anywhere.Fork.Setup." + version + ".exe"
      : "Agents.Anywhere.Fork-" + version + "-x64.pkg"
    if (platform !== "web" && !(Array.isArray(release.assets) && release.assets.some((a: Record<string, unknown>) =>
      a?.name === file && a.browser_download_url === releases + "/download/" + tag + "/" + file &&
      typeof a.size === "number" && a.size > 0 && /^sha256:[a-f0-9]{64}$/.test(String(a.digest))))) continue
    latest = version
  }
  return latest
}

export function AboutUpdates() {
  const [client, setClient] = React.useState<ReturnType<typeof clientInfo>>()
  const [latest, setLatest] = React.useState("")
  const [checking, setChecking] = React.useState(true)
  const [error, setError] = React.useState("")
  const [refresh, setRefresh] = React.useState(0)
  React.useEffect(() => {
    const info = clientInfo(navigator.userAgent, process.env.NEXT_PUBLIC_FORK_VERSION ?? "")
    setClient(info)
    const controller = new AbortController()
    const timeout = setTimeout(() => controller.abort(), 12000)
    let disposed = false
    setChecking(true)
    setError("")
    fetch(feed, { cache: "no-store", credentials: "omit", referrerPolicy: "no-referrer", signal: controller.signal })
      .then(async res => {
        if (!res.ok) throw Error()
        const version = latestRelease(await res.json(), info.platform)
        if (disposed) return
        setLatest(version)
        if (!version) setError("暂无适用于本端的正式版本")
      })
      .catch(() => { if (!disposed) setError("无法获取最新版本，请检查网络后重试") })
      .finally(() => { clearTimeout(timeout); if (!disposed) setChecking(false) })
    return () => { disposed = true; controller.abort(); clearTimeout(timeout) }
  }, [refresh])
  const platform = client?.platform
  const available = client && latest && newer(latest, client.version)
  return <section className="space-y-4" data-slot="about-updates">
    <h2 className="text-lg font-semibold">关于与更新</h2>
    <div className="rounded-2xl border bg-card p-5">
      <h3 className="font-semibold">Agents Anywhere Fork · {platform === "win32" ? "Windows" : platform === "darwin" ? "Mac" : "网页端"}</h3>
      <dl className="my-5 grid grid-cols-2 gap-4 text-sm">
        <div><dt className="text-muted-foreground">当前版本</dt><dd className="mt-1 text-base font-medium">{client?.version || "—"}</dd></div>
        <div><dt className="text-muted-foreground">最新版本</dt><dd className="mt-1 text-base font-medium">{latest || (checking ? "检查中…" : "—")}</dd></div>
      </dl>
      <div className="flex flex-wrap items-center gap-3">
        <Button variant="outline" disabled={checking} onClick={() => setRefresh(n => n + 1)}>
          <RefreshCw className={checking ? "animate-spin" : ""} />{checking ? "检查中…" : "检查更新"}
        </Button>
        {client?.native && (available || error) && !checking &&
          <Button asChild><a href="/_aa/check-update">{error ? "通过客户端检查" : "立即更新"}</a></Button>}
      </div>
      <p role="status" className="mt-3 text-sm text-muted-foreground">{checking ? "正在检查更新…" : error ||
        (available ? platform === "web" ? "有新版本。网页由服务器统一更新，部署后刷新即可使用。" :
          client.native ? "发现新版本，安装前请先结束本机任务。" : "请从系统托盘选择「检查客户端更新」。"
          : latest === client?.version ? "当前已是最新版本" : "当前版本高于最新正式版")}</p>
    </div>
  </section>
}
