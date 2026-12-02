package com.agentsanywhere.app.ui.screens.sessiondetail

import androidx.compose.foundation.layout.Row
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import com.agentsanywhere.app.feature.fork.ForkController
import kotlinx.coroutines.*
import org.json.JSONObject

@Composable
internal fun AutoResumeControl(id: String, controller: ForkController) {
    var data by remember(id, controller.scopeKey) { mutableStateOf<JSONObject?>(null) }
    var busy by remember(id, controller.scopeKey) { mutableStateOf(false) }
    var error by remember(id, controller.scopeKey) { mutableStateOf("") }
    val scope = rememberCoroutineScope()
    LaunchedEffect(id, controller.scopeKey) {
        while (isActive) {
            controller.autoResume(id)
                .onSuccess { data = it; error = "" }
                .onFailure { error = "自动续跑状态读取失败" }
            delay(15000)
        }
    }
    val available = data?.optBoolean("available") == true
    val enabled = data?.optBoolean("enabled") == true
    Row {
        Switch(
            checked = available && enabled,
            enabled = !busy && available,
            onCheckedChange = { value ->
                busy = true
                scope.launch {
                    controller.autoResume(id, value)
                        .onSuccess { data = it; error = "" }
                        .onFailure { error = "设置保存失败" }
                    busy = false
                }
            },
        )
        val status = if (available) {
            if (enabled) "已开启，恢复时需服务端确认" else "已关闭"
        } else data?.optString("reason") ?: "正在检查"
        Text("限额恢复后自动续跑 · $status · $error")
    }
}
