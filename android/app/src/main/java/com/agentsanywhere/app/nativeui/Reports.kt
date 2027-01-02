@file:OptIn(androidx.compose.foundation.layout.ExperimentalLayoutApi::class, androidx.compose.material3.ExperimentalMaterial3Api::class)
package com.agentsanywhere.app.nativeui

import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.*
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.agentsanywhere.app.R
import com.agentsanywhere.app.api.*
import kotlinx.coroutines.*
import org.json.JSONArray
import org.json.JSONObject

import androidx.compose.foundation.text.selection.SelectionContainer

@Composable internal fun Logs() {
    val devices=load("/connectors")
    var device by remember {mutableStateOf("")}
    val a=actions()
    Status(devices);Feedback(a)
    val choices=devices.data?.rows("connectors").orEmpty()
    val target=device.ifBlank { choices.firstOrNull {it.online}?.id ?: choices.firstOrNull()?.id.orEmpty() }
    Wrap {choices.forEach { d->Act(d.s("name"),target==d.id){device=d.id} }}
    if(target=="")return
    val path="/connectors/"+target.enc()+"/logs"
    val logs=load(path)
    Status(logs)
    val levels=listOf("INFO","DEBUG","WARNING")
    val ctx=LocalContext.current
    val download=rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument("text/plain")) {uri->
        if(uri!=null)a.run {
            val rows=call("$path?limit=1000","GET",J()).rows("items")
            withContext(Dispatchers.IO) {
                checkNotNull(ctx.contentResolver.openOutputStream(uri)).bufferedWriter().use { writer ->
                    rows.forEach { row->
                        writer.write(listOf("time","level","name","message","exception").joinToString(" "){row.s(it)})
                        writer.newLine()
                    }
                }
            }
        }
    }
    logs.data?.let { data ->
        Segments(listOf(uiText("信息"),uiText("调试"),uiText("警告")),levels.indexOf(data.s("level"))){ i ->
            a.run {call(path,"PATCH",obj("level" to levels[i]));logs.refresh()}
        }
        Wrap {
            Act(uiText("刷新")){logs.refresh()}
            Act(uiText("下载日志")){download.launch("connector-logs.txt")}
        }
        data.rows("items").forEach { log->
            Panel {
                Note(log.s("time").localTime()+" · "+log.s("level")+" · "+log.s("name"))
                SelectionContainer {Text(log.s("message"))}
            }
        }
    }
}
@Composable internal fun Report(tab:String) {
    val report=load("/admin/usage/report")
    val live=load("/admin/usage/live",30000)
    Status(report)
    Act(uiText("刷新")){report.refresh();live.refresh()}
    report.data?.let { r->
        when(tab) {
            uiText("概览") -> {
                Status(live)
                Panel {
                    Heading(uiText("实时"))
                    live.data?.let { data ->
                        Text(uiText("在线连接器 ")+data.s("onlineConnectors")+" / "+data.s("totalConnectors"))
                        Text(uiText("运行中 ")+data.s("runningTurns")+uiText(" · 15 分钟活跃用户 ")+data.s("activeUsers15m"))
                    }
                }
                r.optJSONObject("summary")?.let { data->
                    for((label,field) in listOf(uiText("活跃用户") to "activeUsers",uiText("新增用户") to "newUsers",uiText("消息") to "messages",uiText("会话") to "sessions",uiText("运行轮次") to "turns"))
                        Panel {Note(label);Heading(data.s(field),size=24)}
                }
            }
            uiText("使用量") -> {
                val rows=r.rows("daily")
                val largest=rows.maxOfOrNull {it.optInt("messages")}?.coerceAtLeast(1) ?: 1
                Panel {
                    Heading(uiText("每日消息"))
                    rows.forEach {d->Note(d.s("date")+" · "+d.s("messages"));Meter(d.optInt("messages").toFloat()/largest)}
                }
                r.rows("runtimes").forEach { d-> Panel {
                    Mark(d.runtime);Heading(d.s("displayName"))
                    Note(uiText("消息 ")+d.s("messages")+uiText(" · 会话 ")+d.s("sessions")+uiText(" · 活跃用户 ")+d.s("activeUsers"))
                }}
            }
            uiText("设备与 AI") -> {
                r.optJSONObject("devices")?.rows("byOs")?.forEach { row ->
                    Panel {Heading(row.s("os"));Note(uiText("在线 ")+row.s("connectorsOnline")+" / "+row.s("connectors"))}
                }
                r.rows("runtimes").forEach { d -> Panel {
                    Mark(d.runtime);Heading(d.s("displayName"))
                    Note(uiText("已配置 ")+d.s("configuredConnectors")+uiText(" · 已发现 ")+d.s("discoveredConnectors"))
                }}
            }
            uiText("运行质量") -> r.optJSONObject("quality")?.let { data->
                Note(uiText("运行时错误 ")+data.s("runtimeErrors"))
                for((key,title) in listOf("turnOutcomes" to uiText("运行结果"),"approvalOutcomes" to uiText("审批结果")))Panel {
                    Heading(title)
                    data.rows(key).forEach {Text(stateLabel(it.s("outcome"))+" · "+it.s("count"))}
                }
            }
        }
    }
}
@Composable internal fun AutoReset() {
    val state=load("/preferences/ai")
    val a=actions()
    Status(state)
    state.data?.let { data->
        val toggle="autoConsumeResetCredit"
        val weekly="autoResetWeeklyRemainingPercent"
        val hours="autoResetMinHoursUntilWeeklyReset"
        val enabled=data.optBoolean(toggle)
        val supported=data.s("autoConsumeMode")=="linux-file-turn-v1"
        val restricted=!supported && data.s("autoConsumeRestriction").isNotBlank()
        fun save(key:String,value:Any) { a.run {
            state.data=call("/preferences/ai","PATCH",obj(key to value))
        }}
        Panel {
            Row(verticalAlignment=Alignment.CenterVertically) {
                Heading(uiText("自动使用 Codex 重置卡"),Modifier.weight(1f))
                Switch(enabled,{ save(toggle,it) },enabled=!a.busy && (!restricted || enabled))
            }
            Feedback(a)
            if(supported) Note(bilingual("仅在受支持的 Linux 设备核实当前任务已经使用该账号额度后，才会按下方条件自动使用一张免费重置卡。切号后重新核实，只使用实际执行账号的卡。","Only verified Codex tasks on supported Linux devices can use a free reset. After a switch, only the newly verified execution account can use its own resets."))
            if(restricted) Note(bilingual("当前 Codex 连接无法验证每次执行所用的账号。自动使用已暂停。下方条件用于上方的重置提醒，请核对账号后手动使用。","Automatic use paused. Verify the account above before manually using a reset credit."))
            for(field in listOf(weekly,hours)) {
                val isPercent=field==weekly
                val max=if(isPercent)10 else 120
                val initial=data.optInt(field,-1).takeIf {it in 0..max} ?: if(isPercent)1 else 48
                var current by remember(field,data,a.error){mutableIntStateOf(initial)}
                Note(if(isPercent)bilingual("周剩余额度不超过 $current%","Weekly balance at or below $current%") else bilingual("距离周重置至少 $current 小时","At least $current hours until weekly reset"))
                Slider(value=current.toFloat(),onValueChange={current=it.toInt()},enabled=(enabled || restricted) && !a.busy,
                    valueRange=0f..max.toFloat(),steps=max-1,onValueChangeFinished={if(current!=initial)save(field,current)})
            }
        }
    }
}
