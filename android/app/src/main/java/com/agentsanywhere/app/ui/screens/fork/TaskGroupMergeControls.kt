package com.agentsanywhere.app.ui.screens.fork

import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import com.agentsanywhere.app.api.TaskGroup
import com.agentsanywhere.app.feature.taskgroups.TaskGroupsController
import kotlinx.coroutines.launch
import java.util.UUID

@Composable
internal fun TaskGroupMergeControls(group: TaskGroup, controller: TaskGroupsController, onUpdate: (TaskGroup) -> Unit) {
    val scope = rememberCoroutineScope()
    var busy by remember(group.id) { mutableStateOf(false) }
    var confirm by remember(group.id) { mutableStateOf(false) }
    var failure by remember(group.id) { mutableStateOf<String?>(null) }
    var operation by rememberSaveable(group.id) { mutableStateOf(UUID.randomUUID().toString()) }
    if (group.base == "conversation") { Text("普通会话没有 Git 分支，无法合并。"); return }
    if (group.selected == null) return
    if (group.baseBranch == null) { Text("未记录基线分支，请重新创建 Git 任务组。"); return }
    Text("胜出方案 ${group.selected + 1} → ${group.baseBranch}")
    group.merge?.let { result ->
        Text("${result.message} ${result.commit} ${result.mergedAt}")
        result.conflicts.forEach { Text(it) }
        if (result.status == "conflict") Text("请打开下方胜出方案 ${group.selected + 1} 会话，手工处理冲突后重试。")
    }
    failure?.let { Text(it, color = MaterialTheme.colorScheme.error) }
    val done = group.merge?.status == "merged" && group.merge.cleanupPending == false
    TextButton(enabled = !busy && !done, onClick = { confirm = true }) { Text(if (done) "已合并" else if (group.merge?.cleanupPending == true) "重试落选清理" else "合并胜出方案") }
    if (confirm) AlertDialog(onDismissRequest = { confirm = false }, title = { Text("合并胜出方案") }, text = { Text("合入 ${group.baseBranch}；成功后删除落选工作区及分支（含未提交改动），保留胜出工作区。正本不干净或发生冲突即停止。") },
        confirmButton = { TextButton(enabled = !busy, onClick = {
            confirm = false; busy = true; failure = null
            scope.launch { try {
                val id = if (group.phase == "merging") group.mergeOperationId ?: operation else operation
                controller.merge(group.id, id).onSuccess { updated -> onUpdate(updated); if (updated.merge?.status != "merged") operation = UUID.randomUUID().toString() }.onFailure { failure = it.message }
            } finally { busy = false } }
        }) { Text("确认合并并清理落选") } }, dismissButton = { TextButton(onClick = { confirm = false }) { Text("取消") } })
}
