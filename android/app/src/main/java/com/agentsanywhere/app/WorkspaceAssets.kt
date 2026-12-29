package com.agentsanywhere.app

import android.content.res.AssetManager
import android.net.Uri
import android.webkit.WebResourceResponse
import java.io.FileNotFoundException

// Requests keep the production HTTPS origin (including cookies and WebSockets).
// Only known static asset paths can be served out of the signed package.
internal fun workspacePath(uri: Uri, method: String): String? {
    if (method != "GET" || !isWorkspaceOrigin(uri)) return null
    val raw = uri.path?.removePrefix("/") ?: return null
    if (raw.startsWith("api/") || raw.startsWith(".well-known/")) return null
    val path = when (raw.trimEnd('/')) {
        "", "bootstrap", "login", "privacy", "register", "preview", "share" ->
            raw.trimEnd('/').let { if (it.isEmpty()) "index.html" else "$it/index.html" }
        else -> raw
    }
    val parts = path.split('/')
    if (parts.any { it.isBlank() || it == "." || it == ".." || '\\' in it || '\u0000' in it }) return null
    if (path.substringAfterLast('.') !in workspaceTypes) return null
    return "workspace/" + parts.joinToString("/") { "p-$it" }
}

private val workspaceTypes = mapOf(
    "html" to "text/html", "js" to "application/javascript", "css" to "text/css",
    "txt" to "text/plain", "webmanifest" to "application/manifest+json",
    "woff" to "font/woff", "woff2" to "font/woff2", "ttf" to "font/ttf",
    "svg" to "image/svg+xml", "png" to "image/png", "jpg" to "image/jpeg", "webp" to "image/webp",
)

internal fun AssetManager.workspaceResponse(uri: Uri, method: String): WebResourceResponse? {
    val path = workspacePath(uri, method) ?: return null
    val mime = workspaceTypes.getValue(path.substringAfterLast('.'))
    val stream = try { open(path) } catch (_: FileNotFoundException) { return null }
    val encoding = if (mime.startsWith("text/") || mime.startsWith("application/")) "utf-8" else null
    return WebResourceResponse(mime, encoding, 200, "OK",
        mapOf("Cache-Control" to "no-store", "X-Content-Type-Options" to "nosniff"), stream)
}
