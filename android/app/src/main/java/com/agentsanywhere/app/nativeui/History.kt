package com.agentsanywhere.app.nativeui

import androidx.compose.foundation.layout.Row
import androidx.compose.material3.Checkbox
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import com.agentsanywhere.app.api.ApiException
import kotlinx.coroutines.delay

internal fun J.capability(name:String):J? =
    optJSONObject("capabilitySet")?.rows("capabilities")?.find { it.s("capabilityId")==name }

internal fun J?.usable(recover:Boolean=false):Boolean = this!=null &&
    optBoolean("supported") && optBoolean("available") &&
    (optBoolean("allowed") || (recover && s("unavailableReason")=="session_not_taken_over"))

internal fun recoveryBody(state:J?,feature:J?,op:String):J {
    fun field(key:String) = state?.s(key).orEmpty().ifBlank {feature?.s(key).orEmpty()}
    return obj("operationId" to op,"expectedGeneration" to field("ownerGeneration"),
        "sourceRevision" to field("sourceRevision"),"cliExited" to true)
}

@Composable internal fun HistoryHandoff(session:J, snapshot:J?, refresh:()->Unit):Boolean {
    val path="/sessions/"+session.id.enc()
    val metadata=snapshot?.optJSONObject("state")?.optJSONObject("metadata")
    val online=session.s("connectorStatus")=="online"
    val api=load(if(online)"$path/runtime/capabilities" else "",30000)
    val recover=api.data?.capability("session.recover")
    val native=recover?.optJSONObject("metadata")
    var pending by rememberSaveable(session.id) {mutableStateOf("")}
    if(pending.isEmpty() && (api.data?.capability("session.close").usable() ||
        (metadata?.optBoolean("nativeHistory")!=true && native?.optBoolean("nativeHistory")!=true))) return false
    val a=actions()
    var show by remember {mutableStateOf(false)}
    var outcome by remember {mutableStateOf("")}
    val title=bilingual("继续任务","Continue task")
    val unknown=bilingual("恢复结果尚未确认，请检查结果","Recovery unconfirmed. Check result.")
    val failed=bilingual("恢复失败，历史仍可查看。","Recovery failed. History remains available.")
    fun resume() {
        show=false
        outcome=""
        a.run {
            try {
                if(pending.isEmpty()) {
                    val body=recoveryBody(metadata,native,operation())
                    if(!session.optBoolean("takeover"))call("$path/takeover","POST",J())
                    pending=body.toString()
                }
                val request=J(pending)
                repeat(360) {
                    val result=call("/runtime-workflows$path/recover","POST",request)
                    when(result.s("phase")) {
                        "completed" -> {pending="";return@run}
                        "failed","rejected" -> {pending="";outcome=failed;return@run}
                        "running" -> delay(1000)
                        else -> {outcome=unknown;return@run}
                    }
                }
                outcome=unknown
            } catch(e:ApiException) {
                if((e.statusCode ?: 0) in 400..499) pending=""
                throw e
            } finally {api.refresh();refresh()}
        }
    }
    Wrap {
        Note(if(a.busy)bilingual("正在准备执行…","Preparing…") else bilingual("原生历史","Native history"))
        Act(if(pending.isBlank())title else bilingual("检查结果","Check result"), true,
            online && !a.busy && (pending.isNotBlank() || recover.usable(true))) {
            if(pending.isEmpty())show=true else resume()
        }
    }
    Note(bilingual("历史可以浏览。退出 CLI 中对应会话后，可在这里恢复原会话继续任务。",
        "You can browse history. Exit the corresponding CLI session before resuming here."))
    Status(api)
    Feedback(a)
    if(outcome.isNotEmpty())Note(outcome,red)
    if(show) Sheet(title,{show=false}) {
        var confirmed by remember {mutableStateOf(false)}
        Note(bilingual("将保留原生会话身份并写回后续历史。请先退出 CLI 中对应会话，继续期间不要在 CLI 同时打开它。",
            "New history will be written back to the same session. Exit it in the CLI first and keep it closed while running here."))
        Row(verticalAlignment=Alignment.CenterVertically) {
            Checkbox(confirmed,{confirmed=it})
            Note(bilingual("我已退出 CLI 中对应会话","I have exited this CLI session"))
        }
        Act(title,true,confirmed && online && recover.usable(true) && !a.busy){resume()}
    }
    return true
}
