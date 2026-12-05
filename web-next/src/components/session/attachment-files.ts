import type { AttachedFile } from "@/components/attachment-input"

export const MAX_ATTACHMENT_FILES = 5
export const MAX_ATTACHMENT_BYTES = 25 * 1024 * 1024

/**
 * Turn a picker/drop selection into the composer's local attachment records.
 * Kept outside attachment-input.tsx so the composer's menu item can reuse the
 * exact same validation as the legacy direct AttachmentButton.
 */
export function processAttachmentFiles(fileList: FileList | File[]): AttachedFile[] {
  return Array.from(fileList).slice(0, MAX_ATTACHMENT_FILES).flatMap((file) => {
    if (file.size > MAX_ATTACHMENT_BYTES) return []
    const isImage = file.type.startsWith("image/")
    const preview = isImage ? URL.createObjectURL(file) : undefined
    return [{
      id: `${Date.now()}-${Math.random().toString(36).slice(2)}`,
      name: file.name,
      type: isImage ? "image" : "file",
      size: file.size,
      file,
      mediaType: file.type || "application/octet-stream",
      preview,
      uploadStatus: "local",
    }]
  })
}
