export type PickedFile = {
  name: string
  path: string
  sourceUrl?: string
  mediaType?: string
  size?: number
}

export function nativeFilePreviewUrl({
  connectorId,
  root,
  file,
  sessionId,
}: {
  connectorId?: string | null
  root: string
  file: PickedFile
  sessionId?: string | null
}) {
  const search = new URLSearchParams({
    connectorId: connectorId ?? "",
    root,
    path: file.path,
    name: file.name,
  })
  if (sessionId) search.set("sessionId", sessionId)
  if (file.sourceUrl) search.set("sourceUrl", file.sourceUrl)
  if (file.mediaType) search.set("mediaType", file.mediaType)
  if (typeof file.size === "number") search.set("size", String(file.size))
  return `/#/preview?${search.toString()}`
}

export function openNativeFilePreviewWindow({
  connectorId,
  root,
  file,
  onBlocked,
  sessionId,
}: {
  token?: string | null
  connectorId?: string | null
  root: string
  file: PickedFile
  onBlocked?: () => void
  sessionId?: string | null
}) {
  if (process.env.NEXT_PUBLIC_AA_ANDROID === "1") {
    window.location.assign(nativeFilePreviewUrl({ connectorId, root, file, sessionId }))
    return
  }
  const child = window.open(
    nativeFilePreviewUrl({ connectorId, root, file, sessionId }),
    "_blank",
    "width=980,height=720,resizable=yes,scrollbars=yes",
  )
  if (!child) {
    onBlocked?.()
    return
  }
  child.focus()
}
