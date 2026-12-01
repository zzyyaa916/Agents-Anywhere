package com.agentsanywhere.app.ui.screens.sessiondetail

import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.agentsanywhere.app.api.SessionCheckpoint
import com.agentsanywhere.app.feature.checkpoints.CheckpointsController
import com.agentsanywhere.app.model.AgentSession
import kotlinx.coroutines.launch
import org.json.JSONObject
import java.util.UUID

@Composable
internal fun CheckpointControls(session: AgentSession, idle: Boolean, controller: CheckpointsController) {
    val scope = rememberCoroutineScope()
    var points by remember(session.id, controller.scopeKey) { mutableStateOf(emptyList<SessionCheckpoint>()) }
    var name by rememberSaveable(session.id) { mutableStateOf("") }
    var operations by rememberSaveable(session.id, controller.scopeKey) { mutableStateOf(mapOf<String, String>()) }
    var busy by remember { mutableStateOf(false) }
    var open by remember { mutableStateOf(false) }
    var message by remember { mutableStateOf<String?>(null) }
    var confirmation by remember { mutableStateOf<Pair<String, SessionCheckpoint>?>(null) }
    suspend fun refresh() { controller.list(session.id).onSuccess { points = it }.onFailure { message = it.message } }
    LaunchedEffect(session.id, controller.scopeKey) { refresh() }
    fun run(key: String, action: suspend (String) -> Boolean) {
        if (busy) return
        busy = true; message = null
        val operation = operations[key] ?: UUID.randomUUID().toString()
        operations = operations + (key to operation)
        scope.launch { try { if (action(operation)) operations = operations - key; refresh() }
            catch (cancel: kotlinx.coroutines.CancellationException) { throw cancel }
            catch (error: Exception) { message = error.message }
            finally { busy = false } }
    }
    Column(Modifier.fillMaxWidth().padding(8.dp)) {
        TextButton(onClick = { open = !open }) { Text("检查点 · ${points.size}") }
        message?.let { Text(it) }
        if (open) {
            Text("文件存档；回退不删对话。每点 64 MiB，每会话 256 MiB / 50 点；忽略文件不存档。")
            if (!idle) Text("请等待本轮结束后操作检查点。")
            OutlinedTextField(value = name, onValueChange = { name = it.take(120) }, label = { Text("检查点名称（可选）") })
            Row {
                TextButton(enabled = idle && !busy, onClick = { run("create") { operation -> controller.create(session.id, operation, name).getOrThrow(); name = ""; true } }) { Text("打检查点") }
                TextButton(enabled = !busy, onClick = { scope.launch { refresh() } }) { Text("刷新检查点") }
            }
            points.forEach { point -> key(point.id) {
                var renamed by remember(point.id, point.name) { mutableStateOf(point.name) }
                Text("${point.createdAt} · ${point.bytes} B · 时间线 ${point.orderSeq ?: "空"}")
                OutlinedTextField(value = renamed, onValueChange = { renamed = it.take(120) }, label = { Text("检查点名称") })
                Row {
                    TextButton(enabled = !busy && renamed.isNotBlank(), onClick = { run("rename:${point.id}") { controller.rename(session.id, point.id, renamed.trim()).getOrThrow(); true } }) { Text("改名") }
                    TextButton(enabled = idle && !busy, onClick = { confirmation = "restore" to point }) { Text("回退文件") }
                    TextButton(enabled = idle && !busy, onClick = { confirmation = "fork" to point }) { Text("从此点分叉") }
                    TextButton(enabled = idle && !busy, onClick = { confirmation = "delete" to point }) { Text("删除") }
                }
            } }
        }
    }
    confirmation?.let { (action, point) -> AlertDialog(onDismissRequest = { confirmation = null }, title = { Text(point.name) }, text = { Text(when (action) {
        "restore" -> "恢复该点文件并删除之后新增的非忽略文件；全部对话保留。会给 AI 发送系统提示，启动一轮仅知悉、不修改文件的回复。"
        "fork" -> "使用当前 AI，从该点文件和之前的冻结上下文创建并启动独立会话，原会话不变。"
        else -> "只删除此检查点，不删除会话及其他检查点。"
    }) }, confirmButton = { TextButton(enabled = !busy, onClick = {
        confirmation = null
        run("$action:${point.id}") { operation ->
            if (action == "delete") { controller.delete(session.id, point.id).getOrThrow(); true }
            else {
                val target = if (action == "fork") JSONObject().put("runtime", session.runtimeType).put("runtimeId", session.runtimeId).put("selections", JSONObject()) else null
                val result = controller.action(session.id, point.id, action, operation, target).getOrThrow()
                if (action == "restore") { message = result.optString("message"); result.optString("status") == "complete" }
                else { val candidate = result.getJSONArray("candidates").getJSONObject(0); message = "分叉会话：${candidate.optString("sessionId")}；请从项目列表打开，状态 ${candidate.optString("phase")}"; candidate.optString("phase") == "sent" }
            }
        }
    }) { Text("确认") } }, dismissButton = { TextButton(onClick = { confirmation = null }) { Text("取消") } }) }
}
