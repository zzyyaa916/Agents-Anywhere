package com.agentsanywhere.app.ui.screens.sessiondetail

import androidx.compose.foundation.layout.Column
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.*
import com.agentsanywhere.app.feature.fork.ForkController
import kotlinx.coroutines.delay
import org.json.JSONObject

internal val LocalScheduledJobController = staticCompositionLocalOf<ForkController?> { null }

internal fun scheduledJobLinkId(url: String): String? =
    Regex("""^/\?scheduledJob=([a-f0-9]{32})$""").matchEntire(url)?.groupValues?.get(1)

@Composable
internal fun ScheduledJobLinkDialog(id: String, controller: ForkController, close: () -> Unit) {
    var task by remember(id) { mutableStateOf<JSONObject?>(null) }
    var error by remember(id) { mutableStateOf("") }
    LaunchedEffect(id,controller.scopeKey) {
        while(true) {
            controller.scheduledJobs().onSuccess { response ->
                val jobs=response.getJSONArray("jobs")
                task=(0 until jobs.length()).map { jobs.getJSONObject(it) }.firstOrNull { it.getString("id")==id }
                error=if(task==null)"该任务已删除或不可访问" else ""
            }.onFailure { error=it.message.orEmpty() }
            delay(5000)
        }
    }
    AlertDialog(onDismissRequest=close,title={Text("定时任务")},text={
        Column {
            if(error.isNotBlank())Text(error)
            task?.let { job ->
                Text(job.getString("content"))
                Text((if(job.getBoolean("enabled"))"已启用" else "已停用")+" · 下次触发 "+(job.optString("nextRunAt").takeUnless { it=="null" }?:"无"))
                Text(job.getJSONObject("schedule").getString("timezone"))
                val rows=job.getJSONArray("occurrences")
                repeat(rows.length()) { index ->
                    val row=rows.getJSONObject(index)
                    Text(row.getString("scheduledAt")+" · "+com.agentsanywhere.app.ui.screens.home.scheduledStateLabel(row.getString("state")))
                }
            }
        }
    },confirmButton={TextButton(onClick=close){Text("关闭")}})
}
