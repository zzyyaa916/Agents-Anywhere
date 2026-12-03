package com.agentsanywhere.app.ui.screens.fork

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Dialog
import com.agentsanywhere.app.api.DiffAnchor
import com.agentsanywhere.app.api.InlineDraft
import com.agentsanywhere.app.api.InlineView
import com.agentsanywhere.app.feature.fork.ForkController
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import org.json.JSONArray
import org.json.JSONObject
import java.util.UUID

@Composable
fun InlineDiffComments(sessionId: String, controller: ForkController) {
    var open by remember(sessionId, controller.scopeKey) { mutableStateOf(false) }
    TextButton(onClick = { open = true }) { Text("查看 diff / 行内评论") }
    if (!open) return
    // Scope the complete editor to the session/account, including pending retry payloads.
    key(sessionId, controller.scopeKey) { InlineCommentDialog(sessionId, controller) { open = false } }
}

@Composable
private fun InlineCommentDialog(sessionId: String, controller: ForkController, onClose: () -> Unit) {
    val scope = rememberCoroutineScope()
    var view by remember { mutableStateOf<InlineView?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    var busy by remember { mutableStateOf(false) }
    var anchor by remember { mutableStateOf<DiffAnchor?>(null) }
    var body by remember { mutableStateOf("") }
    var drafts by remember { mutableStateOf(emptyList<InlineDraft>()) }
    var attempt by remember { mutableStateOf<JSONObject?>(null) }
    suspend fun refresh() { controller.inlineView(sessionId).onSuccess { view = it }.onFailure { error = it.message } }
    fun send(batch: JSONObject) {
        busy = true; attempt = batch; error = null
        scope.launch {
            try {
                controller.sendInline(sessionId, batch).onSuccess { result ->
                    if (result.optString("status") == "sent") {
                        val ids = batch.getJSONArray("comments"); val sent = (0 until ids.length()).map { ids.getJSONObject(it).getString("id") }.toSet()
                        drafts = drafts.filter { it.id !in sent }; attempt = null
                    } else error = result.optString("message")
                }.onFailure { error = it.message }
                refresh()
            } finally { busy = false }
        }
    }
    fun batch(comments: List<InlineDraft>) = JSONObject().put("operationId", UUID.randomUUID().toString()).put("comments", JSONArray(comments.map { it.json() }))
    LaunchedEffect(sessionId, controller.scopeKey) { while (true) { refresh(); delay(5000) } }
    Dialog(onDismissRequest = { if (!busy) onClose() }) {
        Surface(shape = MaterialTheme.shapes.large) {
            Column(Modifier.padding(16.dp).fillMaxWidth().heightIn(max = 640.dp).verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("Diff 行内评论", style = MaterialTheme.typography.titleMedium)
                TextButton(enabled = !busy, onClick = onClose) { Text("关闭（未发送草稿将丢弃）") }
                error?.let { Text(it, color = MaterialTheme.colorScheme.error) }
                val current = view
                if (current == null) Text("加载中…") else {
                    if (!current.available) Text(current.reason ?: "没有可评论的文本差异")
                    if (!current.deliveryAvailable) Text("发送不可用：需先集成审核闭环回送入口，且会话可写。")
                    current.files.forEach { file ->
                        Text(file.path, style = MaterialTheme.typography.titleSmall)
                        file.rows.forEach { row ->
                            val line = row.anchor
                            Text(if (line == null) row.text else "${line.side}:${line.line} ${row.text} · 评论",
                                modifier = Modifier.fillMaxWidth().clickable(enabled = line != null && current.available && !busy && attempt == null) { anchor = line },
                                style = MaterialTheme.typography.bodySmall)
                        }
                    }
                    anchor?.let { selected ->
                        Text("${selected.path} · ${selected.side}:${selected.line}\n${selected.originalLine}")
                        OutlinedTextField(value = body, onValueChange = { body = it.take(2000) }, enabled = !busy && attempt == null, label = { Text("评论正文") })
                        TextButton(enabled = body.isNotBlank() && !busy && attempt == null && drafts.size < 20, onClick = {
                            drafts = drafts + InlineDraft(UUID.randomUUID().toString(), selected, body); anchor = null; body = ""
                        }) { Text("加入待发送") }
                    }
                    drafts.forEach { draft ->
                        Text("${draft.anchor.path}:${draft.anchor.line} · ${draft.body}")
                        Row {
                            TextButton(enabled = !busy && attempt == null && current.deliveryAvailable, onClick = { send(batch(listOf(draft))) }) { Text("发送此条") }
                            TextButton(enabled = !busy && attempt == null, onClick = { drafts = drafts.filter { it.id != draft.id } }) { Text("移除") }
                        }
                    }
                    TextButton(enabled = drafts.isNotEmpty() && !busy && attempt == null && current.deliveryAvailable, onClick = { send(batch(drafts)) }) { Text("一次发回（${drafts.size}）") }
                    attempt?.let { retry -> TextButton(enabled = !busy && current.deliveryAvailable, onClick = { send(retry) }) { Text("核对并重试本批") } }
                    current.batches.forEach { saved ->
                        val comments = saved.getJSONArray("comments")
                        for (i in 0 until comments.length()) {
                            val comment = comments.getJSONObject(i); val point = comment.getJSONObject("anchor")
                            Text("${point.getString("path")}:${point.getInt("line")} · ${if (comment.optBoolean("expired")) "已过期 · " else ""}${comment.getString("body")} · ${if (saved.optString("status") == "responded") "已回应" else "待处理"}\n原行内容是 ${point.getString("originalLine")}")
                        }
                        Text("投递：${saved.optString("receipt")} · 回应：${saved.optString("responseItemId").takeUnless { it == "null" } ?: "—"}")
                        if (saved.optString("receipt") != "sent") TextButton(enabled = !busy && current.deliveryAvailable, onClick = {
                            busy = true
                            scope.launch { try { controller.retryInline(sessionId, saved.getJSONObject("feedback")).onSuccess { if (it.optString("status") != "sent") error = it.optString("message") }.onFailure { error = it.message }; refresh() } finally { busy = false } }
                        }) { Text("核对本批回执 / 重试") }
                    }
                }
            }
        }
    }
}
