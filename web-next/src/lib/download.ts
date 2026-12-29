export function downloadBlob(blob: Blob, filename: string) {
  if (process.env.NEXT_PUBLIC_AA_ANDROID === "1" &&
      !window.dispatchEvent(new CustomEvent("aa-save", { cancelable: true, detail: { blob, filename } }))) return
  const url = URL.createObjectURL(blob)
  const anchor = document.createElement("a")
  anchor.href = url
  anchor.download = filename || "download"
  document.body.appendChild(anchor)
  anchor.click()
  document.body.removeChild(anchor)
  URL.revokeObjectURL(url)
}
