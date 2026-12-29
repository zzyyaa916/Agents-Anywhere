package com.agentsanywhere.app

import android.content.ContentResolver
import android.net.Uri
import android.util.Base64
import androidx.webkit.JavaScriptReplyProxy
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.OutputStream

// One foreground Save As operation, bound to the initiating document. The page
// never receives a file handle, filesystem path, content URI or read ability.
internal class WorkspaceDocument(
    private val resolver: ContentResolver,
    private val scope: CoroutineScope,
    private val choose: (String) -> Unit,
) {
    private var owner: JavaScriptReplyProxy? = null
    private var stream: OutputStream? = null
    private var picking = false
    private var busy = false

    fun receive(reply: JavaScriptReplyProxy, message: String) {
        if (message.startsWith("save:")) {
            if (owner != null || picking || busy || message.length > 170) {
                reply.postMessage("error")
                return
            }
            owner = reply
            picking = true
            val name = message.drop(5).filter { it != '/' && it != '\\' && !it.isISOControl() }
                .trim(' ', '.').ifEmpty { "download" }
            runCatching { choose(name) }.onFailure { picking = false; reset("error") }
            return
        }
        if (reply !== owner || picking || busy) return
        val out = stream ?: return
        when {
            message == "finish" -> write(out, null)
            message.startsWith("chunk:") && message.length <= 65542 -> write(out, message.drop(6))
            else -> reset("error")
        }
    }

    fun selected(uri: Uri?) {
        picking = false
        val reply = owner ?: return
        if (uri == null || uri.scheme != "content") { reset("cancel"); return }
        busy = true
        scope.launch {
            try {
                withContext(Dispatchers.IO) {
                    val target = checkNotNull(resolver.openOutputStream(uri, "wt"))
                    synchronized(this@WorkspaceDocument) {
                        if (owner === reply) stream = target else target.close()
                    }
                }
                if (owner === reply) reply.postMessage("ready")
            } catch (_: Exception) {
                if (owner === reply) reset("error")
            } finally { busy = false }
        }
    }

    private fun write(out: OutputStream, encoded: String?) {
        busy = true
        scope.launch {
            try {
                withContext(Dispatchers.IO) {
                    if (encoded == null) out.close()
                    else out.write(Base64.decode(encoded, Base64.NO_WRAP))
                }
                if (stream === out) {
                    if (encoded == null) { stream = null; reset("saved") }
                    else owner?.postMessage("ready")
                }
            } catch (_: Exception) {
                if (stream === out) reset("error")
            } finally { busy = false }
        }
    }

    @Synchronized fun reset(result: String? = null) {
        val reply = owner
        owner = null
        val previous = stream
        stream = null
        runCatching { previous?.close() }
        if (result != null) reply?.postMessage(result)
    }
}
