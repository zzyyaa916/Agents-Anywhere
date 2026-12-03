package com.agentsanywhere.app.ui.screens.home

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.agentsanywhere.app.feature.fork.ForkController
import com.agentsanywhere.app.feature.sessions.SessionsState
import com.agentsanywhere.app.model.AgentSession
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import org.json.JSONArray
import org.json.JSONObject

private fun JSONArray.rows() = (0 until length()).map { getJSONObject(it) }

@Composable
private fun JobChoice(label: String, selected: String, choices: Map<String,String>, choose: (String)->Unit) {
    var open by remember { mutableStateOf(false) }
    Box {
        TextButton(onClick={open=true}) { Text(label+" · "+(choices[selected]?:"请选择")) }
        DropdownMenu(expanded=open,onDismissRequest={open=false}) {
            choices.forEach { (id,name) -> DropdownMenuItem(text={Text(name)},onClick={choose(id);open=false}) }
        }
    }
}

@Composable
internal fun ScheduledJobsScreen(controller: ForkController, state: SessionsState, close: ()->Unit, openSession: (AgentSession)->Unit) {
    BackHandler(onBack=close)
    val scope=rememberCoroutineScope()
    var jobs by remember { mutableStateOf(JSONArray()) }
    var health by remember { mutableStateOf(JSONObject()) }
    var error by remember { mutableStateOf("") }
    var retry by remember { mutableStateOf<Pair<String,String>?>(null) }
    var busy by remember { mutableStateOf(false) }
    var target by remember { mutableStateOf("session") }
    var session by remember { mutableStateOf("") }
    var project by remember { mutableStateOf("") }
    var runtime by remember { mutableStateOf("") }
    var content by remember { mutableStateOf("") }
    var kind by remember { mutableStateOf("once") }
    var starts by remember { mutableStateOf("") }
    var zone by remember { mutableStateOf("Asia/Shanghai") }
    var interval by remember { mutableStateOf("3600") }
    var weekday by remember { mutableStateOf("0") }
    var selectedModel by remember { mutableStateOf("") }
    var models by remember { mutableStateOf<Map<String,String>>(emptyMap()) }
    LaunchedEffect(project,runtime) {
        models=emptyMap();selectedModel=""
        val connector=state.projects.firstOrNull { it.id==project }?.connectorId
        if(connector!=null&&runtime.isNotBlank())controller.scheduledModels(connector,runtime).onSuccess { result ->
            models=result.getJSONObject("catalog").getJSONArray("models").rows().flatMap { model ->
                val efforts=model.optJSONArray("reasoningItems")?.rows().orEmpty()
                if(efforts.isNotEmpty())efforts.mapNotNull { effort ->
                    effort.optString("selectionId").takeUnless { it.isBlank()||it=="null" }?.let { it to (model.getString("displayName")+" · "+effort.getString("displayName")) }
                } else listOfNotNull(model.optString("selectionId").takeUnless { it.isBlank()||it=="null" }?.let { it to model.getString("displayName") })
            }.toMap()
        }.onFailure { error=it.message.orEmpty() }
    }
    suspend fun refresh() {
        controller.scheduledJobs().onSuccess { jobs=it.getJSONArray("jobs") }.onFailure { error=it.message.orEmpty() }
        controller.runtimeHealth().onSuccess { health=it }.onFailure { error=it.message.orEmpty() }
    }
    LaunchedEffect(controller.scopeKey) { while(true) { refresh();delay(15000) } }
    fun run(action:suspend()->Unit) {
        if(busy)return
        busy=true
        scope.launch {
            try { error="";action();refresh() } catch(e:Exception) { error=e.message.orEmpty() } finally { busy=false }
        }
    }
    retry?.let { choice -> AlertDialog(onDismissRequest={retry=null},title={Text("再次派发定时任务")},
        text={Text("执行结果尚未确认。你确定授权再次派发？可能重复执行。")},
        confirmButton={TextButton(onClick={retry=null;run { controller.retryScheduledJob(choice.first,choice.second).getOrThrow() }}){Text("授权重试")}},
        dismissButton={TextButton(onClick={retry=null}){Text("取消")}}) }
    Column(Modifier.fillMaxSize().statusBarsPadding().verticalScroll(rememberScrollState()).padding(16.dp),verticalArrangement=Arrangement.spacedBy(8.dp)) {
        TextButton(onClick=close){Text("返回")}
        Text("定时任务与运行时")
        Text("错过 1 小时内补跑一次，超过跳过并记录。执行结果未知时等待核查。")
        if(error.isNotBlank())Text(error,color=MaterialTheme.colorScheme.error)
        JobChoice("目标",target,mapOf("session" to "已有会话","template" to "项目＋运行时模板")){target=it}
        if(target=="session") {
            JobChoice("会话",session,state.sessions.associate { it.id to it.title }){session=it}
        } else {
            JobChoice("项目",project,state.projects.associate { it.id to it.name }){project=it;runtime=""}
            val connector=state.projects.firstOrNull { it.id==project }?.connectorId
            val runtimes=health.optJSONArray("runtimes")?.rows().orEmpty().filter { it.optString("connectorId")==connector }
            JobChoice("运行时",runtime,runtimes.associate { it.getString("runtimeId") to it.getString("name") }){runtime=it}
            JobChoice("模型与思考强度",selectedModel,models){selectedModel=it}
        }
        OutlinedTextField(content,{content=it},label={Text("指令")})
        JobChoice("计划",kind,mapOf("once" to "一次性","daily" to "每天","weekly" to "每周","interval" to "自定义间隔")){kind=it}
        OutlinedTextField(starts,{starts=it},label={Text("起始时间，如 2026-12-04T09:00:00+08:00")})
        OutlinedTextField(zone,{zone=it},label={Text("时区")})
        if(kind=="interval")OutlinedTextField(interval,{interval=it},label={Text("间隔秒数，至少 1")})
        if(kind=="weekly")JobChoice("星期",weekday,(0..6).associate { it.toString() to "星期"+listOf("一","二","三","四","五","六","日")[it] }){weekday=it}
        TextButton(enabled=!busy&&content.isNotBlank()&&(target=="session"||models.isEmpty()||selectedModel.isNotBlank()),onClick={run {
            val schedule=JSONObject().put("kind",kind).put("startsAt",starts).put("timezone",zone)
            if(kind=="interval")schedule.put("intervalSeconds",interval.toInt())
            if(kind=="weekly")schedule.put("weekday",weekday.toInt())
            val body=JSONObject().put("content",content).put("schedule",schedule)
            if(target=="session")body.put("sessionId",session) else body.put("projectId",project).put("runtimeId",runtime).put("selections",JSONObject().also { if(selectedModel.isNotBlank())it.put("model",selectedModel) })
            controller.createScheduledJob(body).getOrThrow();content=""
        }}){Text("创建定时任务")}
        jobs.rows().forEach { job ->
            HorizontalDivider()
            Text(job.getString("content"))
            val source=job.optString("sessionId").takeUnless { it=="null"||it.isBlank() }
            Text(if(source!=null)state.sessions.firstOrNull { it.id==source }?.title?:source
                else (state.projects.firstOrNull { it.id==job.optString("projectId") }?.name?:job.optString("projectId"))+" · "+job.optString("runtimeId"))
            Text((if(job.getBoolean("enabled"))"已启用" else "已停用")+" · 下次 "+(job.optString("nextRunAt").takeUnless { it=="null"||it.isBlank() }?.let { value -> runCatching { java.time.ZonedDateTime.parse(value).withZoneSameInstant(java.time.ZoneId.of(job.getJSONObject("schedule").getString("timezone"))).format(java.time.format.DateTimeFormatter.ofPattern("yyyy-MM-dd HH:mm:ss")) }.getOrDefault(value) }?:"无")+" · "+job.getJSONObject("schedule").getString("timezone"))
            Row {
                TextButton(enabled=!busy,onClick={run { controller.updateScheduledJob(job.getString("id"),!job.getBoolean("enabled")).getOrThrow() }}){Text(if(job.getBoolean("enabled"))"停用" else "启用")}
                TextButton(enabled=!busy,onClick={run { controller.deleteScheduledJob(job.getString("id")).getOrThrow() }}){Text("删除")}
            }
            job.getJSONArray("occurrences").rows().forEach { occurrence ->
                Text(occurrence.getString("scheduledAt")+" · "+scheduledStateLabel(occurrence.getString("state")))
                occurrence.optString("error").takeUnless { it.isBlank()||it=="null" }?.let { Text(it) }
                if(occurrence.getString("state")=="outcome_unknown")TextButton(onClick={retry=job.getString("id") to occurrence.getString("id")}){Text("手动决定重试")}
                state.sessions.firstOrNull { it.id==occurrence.optString("sessionId") }?.let { row ->
                    TextButton(onClick={openSession(row)}){Text("查看会话")}
                }
            }
        }
        Text("运行时心跳")
        health.optJSONArray("runtimes")?.rows()?.forEach { row ->
            val online=row.getBoolean("online")
            Surface(color=if(online)MaterialTheme.colorScheme.surfaceVariant else MaterialTheme.colorScheme.errorContainer,
                border=androidx.compose.foundation.BorderStroke(if(online)1.dp else 2.dp,if(online)MaterialTheme.colorScheme.outline else MaterialTheme.colorScheme.error)) {
                Text(row.getString("name")+" · "+(if(online)"在线" else "离线")+" · 最后心跳 "+row.optString("lastHeartbeatAt"),Modifier.padding(12.dp))
            }
        }
        health.optJSONArray("sessions")?.rows()?.filter { it.optBoolean("suspectedStuck") }?.forEach { row ->
            val sessionRow=state.sessions.firstOrNull { it.id==row.getString("sessionId") }
            TextButton(onClick={sessionRow?.let(openSession)}){Text((sessionRow?.title?:row.getString("sessionId"))+" · 疑似卡住")}
        }
    }
}

internal fun scheduledStateLabel(state:String)=mapOf("pending" to "等待执行","waiting_runtime" to "等待运行时","waiting_recovery" to "等待恢复确认",
    "dispatching" to "正在派发","outcome_unknown" to "执行结果待核查","succeeded" to "已派发","skipped" to "已跳过","failed" to "失败","skip_notice_pending" to "已跳过，正在记录")[state]?:state
