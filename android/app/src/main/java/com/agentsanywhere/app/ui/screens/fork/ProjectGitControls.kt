package com.agentsanywhere.app.ui.screens.fork

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.agentsanywhere.app.api.ProjectGitPreview
import com.agentsanywhere.app.api.ProjectGitStatus
import com.agentsanywhere.app.feature.taskgroups.ProjectGitController
import kotlinx.coroutines.launch

@Composable
internal fun ProjectGitControls(project: String, controller: ProjectGitController) {
    val scope = rememberCoroutineScope()
    var status by remember(project, controller.scopeKey) { mutableStateOf<ProjectGitStatus?>(null) }
    var error by remember(project, controller.scopeKey) { mutableStateOf<String?>(null) }
    var open by remember(project, controller.scopeKey) { mutableStateOf(false) }
    var busy by remember { mutableStateOf(false) }
    var preview by remember(project, controller.scopeKey) { mutableStateOf<ProjectGitPreview?>(null) }
    LaunchedEffect(project, controller.scopeKey) { controller.status(project).onSuccess { status = it }.onFailure { error = "Git 状态不可用：${it.message}" } }
    fun run(action: suspend () -> Unit) {
        if (busy) return
        busy = true; error = null
        scope.launch {
            try { action(); status = controller.status(project).getOrThrow() }
            catch (cancel: kotlinx.coroutines.CancellationException) { throw cancel }
            catch (failure: Exception) { error = failure.message }
            finally { busy = false }
        }
    }
    TextButton(onClick = { open = true }, contentPadding = PaddingValues(horizontal = 0.dp, vertical = 0.dp)) { Text(status?.label ?: if (error == null) "检测 Git…" else "Git 状态不可用") }
    if (open) AlertDialog(onDismissRequest = { if (!busy) { open = false; preview = null } }, title = { Text("项目 Git") }, text = {
        Column(Modifier.heightIn(max = 420.dp).verticalScroll(rememberScrollState())) {
            Text("总开关对本设备全部项目生效。已有仓库只读；普通文件夹默认 Git 化。每轮回复不会自动提交。")
            status?.let { value ->
                TextButton(enabled = !busy, onClick = { run { controller.settings(project, !value.enabled).getOrThrow() } }) { Text(if (value.enabled) "关闭默认 Git 化与存档" else "开启默认 Git 化与存档") }
                if (value.kind == "folder") TextButton(enabled = !busy && value.eligible && value.enabled, onClick = { run { preview = controller.preview(project, "baseline").getOrThrow() } }) { Text("初始化为 Git 仓库") }
                if (value.managed && value.enabled || value.kind == "folder" && value.eligible && value.enabled) {
                    TextButton(enabled = !busy, onClick = { run { preview = controller.preview(project, "baseline").getOrThrow() } }) { Text("预览会话基线") }
                    TextButton(enabled = !busy && value.managed, onClick = { run { preview = controller.preview(project, "accepted").getOrThrow() } }) { Text("用户验收并存档") }
                }
            }
            preview?.let { value ->
                Text("确认后将存档以下完整清单，请检查敏感文件：")
                value.files.forEach { Text(it) }
                if (value.files.isEmpty()) Text("没有文件变化")
                if (value.excluded.isNotEmpty()) Text("排除：${value.excluded.joinToString("\n")}")
            }
            error?.let { Text(it, color = MaterialTheme.colorScheme.error) }
        }
    }, confirmButton = { preview?.let { value -> TextButton(enabled = !busy, onClick = { run { controller.archive(project, value).getOrThrow(); preview = null } }) { Text("确认清单并存档") } } }, dismissButton = { TextButton(enabled = !busy, onClick = { open = false; preview = null }) { Text("关闭") } })
}

/** Shared status → preview → explicit confirmation contract for single-AI creation. */
@Composable
internal fun rememberProjectGitConfirmation(controller: ProjectGitController): suspend (String) -> Unit {
    var pending by remember(controller.scopeKey) { mutableStateOf<Pair<ProjectGitPreview, kotlinx.coroutines.CompletableDeferred<Boolean>>?>(null) }
    DisposableEffect(controller.scopeKey) { onDispose { pending?.second?.complete(false) } }
    pending?.let { (value, answer) ->
        AlertDialog(onDismissRequest = { answer.complete(false); pending = null },
            title = { Text("会话基线存档") },
            text = { Column(Modifier.heightIn(max = 420.dp).verticalScroll(rememberScrollState())) {
                Text("确认后才初始化并存档以下完整清单；敏感文件默认排除。跳过将继续普通会话。")
                value.files.forEach { Text(it) }
                if (value.excluded.isNotEmpty()) Text("排除（含敏感文件）：${value.excluded.joinToString("\n")}")
            } },
            confirmButton = { TextButton(onClick = { answer.complete(true); pending = null }) { Text("确认清单并存档") } },
            dismissButton = { TextButton(onClick = { answer.complete(false); pending = null }) { Text("跳过并继续会话") } })
    }
    return { project -> kotlinx.coroutines.withContext(kotlinx.coroutines.Dispatchers.Main.immediate) { controller.prepareBaseline(project) { value ->
        val answer = kotlinx.coroutines.CompletableDeferred<Boolean>()
        pending = value to answer
        try { answer.await() } finally { if (pending?.second === answer) pending = null }
    } } }
}
