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
import androidx.compose.ui.text.font.FontFamily
import com.agentsanywhere.app.feature.sessions.toAgentSession
import com.agentsanywhere.app.feature.terminal.*

@Composable internal fun Terminal(session:J) {
    val api=Server.current as NativeApi
    val model=remember {SessionsApi(api.client).parseSession(session).toAgentSession(emptyMap())}
    val terminal=remember {RemoteTerminalController(TerminalController(TerminalApi(api.client),api.store,AuthApi(api.client)))}
    DisposableEffect(terminal){onDispose {terminal.disposeLocal()}}
    val state by terminal.state.collectAsState()
    var lines by remember {mutableStateOf("")}
    var text by remember {mutableStateOf("")}
    val scope=rememberCoroutineScope()
    val scroll=rememberScrollState()
    LaunchedEffect(terminal) {
        terminal.redraws.collect {
            lines=terminal.emulator.screen.transcriptText.takeLast(100000)
        }
    }
    LaunchedEffect(lines){scroll.scrollTo(scroll.maxValue)}
    Note(model.cwd.orEmpty())
    val connected=state.status==RemoteTerminalStatus.Open
    if(!connected) Act(if(state.status==RemoteTerminalStatus.Connecting)uiText("连接中…") else uiText("连接终端"),true,state.status!=RemoteTerminalStatus.Connecting){
        scope.launch {terminal.ensureStarted(model)}
    }
    Box(Modifier.fillMaxWidth().height(270.dp).background(Color(0xff151519)).verticalScroll(scroll).horizontalScroll(rememberScrollState()).padding(8.dp)) {
        SelectionContainer {Text(lines,color=Color.White,fontSize=12.sp,lineHeight=17.sp,fontFamily=FontFamily.Monospace)}
    }
    if(connected) {
        Row(Modifier.horizontalScroll(rememberScrollState())) {
            for(key in listOf(TerminalShortcut.Tab,TerminalShortcut.Esc,TerminalShortcut.Up,TerminalShortcut.Down,TerminalShortcut.Left,TerminalShortcut.Right))
                Act(key.label){terminal.sendShortcut(key)}
            Act("Ctrl+C"){terminal.sendRawText("\u0003")}
        }
        Field(uiText("终端输入"),text){text=it}
        Wrap {
            Act(uiText("发送"),true){terminal.sendRawText(text+"\r");text=""}
            Act(uiText("断开连接")){terminal.detach()}
        }
    }
}
@Composable internal fun Git(project:String) {
    if(project==""){Note(uiText("未关联项目"));return}
    val path="/projects/"+project.enc()+"/git"
    val repo=load(path)
    val a=actions()
    Status(repo);Feedback(a)
    val data=repo.data ?: return
    val enabled=data.optBoolean("enabled")
    var preview by remember {mutableStateOf<ProjectGitPreview?>(null)}
    var action by remember {mutableStateOf("")}
    Heading(if(data.s("kind")=="folder")uiText("普通文件夹") else uiText("Git 仓库"))
    if(data.s("kind")=="folder") Act(uiText("初始化 Git"),enabled=data.optBoolean("eligible") && !a.busy){action="initialize"}
    else if(data.optBoolean("managed")) {
        Act(if(enabled)uiText("停用") else uiText("启用"),enabled=!a.busy){action="settings"}
        val purpose=if(data.optBoolean("needsBaseline"))"baseline" else "accepted"
        Act(uiText("预览变更"),enabled=!a.busy){a.run {
            preview=ProjectGitPreview.parse(call("$path/preview","POST",obj("purpose" to purpose)))
        }}
        preview?.let { p ->
            Heading(uiText("将归档 ")+p.files.size+uiText(" 个文件"))
            p.files.forEach {Note(it)}
            p.excluded.forEach {Note(uiText("已排除 · ")+it)}
            Act(uiText("归档"),enabled=!a.busy && p.files.isNotEmpty()){action="archive"}
        }
    }
    if(action.isNotEmpty()) {
        val kind=action
        Confirm(when(kind){"archive"->uiText("归档");"initialize"->uiText("初始化 Git");else->uiText("保存设置")},uiText("将修改当前项目，确认继续？"),{action=""}){
            a.run {
                val body=when(kind) {
                    "settings"->obj("enabled" to !enabled)
                    "archive"->checkNotNull(preview).let { obj("token" to it.token,"purpose" to it.purpose) }
                    else->J()
                }
                call("$path/$kind","POST",body);preview=null;repo.refresh()
            }
        }
    }
}
@Composable internal fun Plan(path:String,goal:Boolean) {
    val url=path+if(goal)"/goal" else "/planning"
    val state=load(url)
    val a=actions()
    var content by remember {mutableStateOf("")}
    var pending by remember {mutableStateOf("")}
    Status(state);Feedback(a)
    Act(uiText("刷新")){state.refresh()}
    val data=state.data ?: return
    val allowed=data.optJSONObject("capabilities")?.strings("actions").orEmpty()
    val proposal=data.optJSONObject("proposal")
    val review=data.optJSONObject("review")
    val objective=data.optJSONObject("goal")?.s("objective").orEmpty()
    if(objective!="")Panel {Text(objective)}
    proposal?.let {Panel {Heading(it.s("title"));SelectionContainer {Text(it.s("markdown"))}}}
    if(data.s("freshness")!="fresh" || allowed.isEmpty()){Note(uiText("暂无可用操作"));return}
    val names=if(goal)mapOf("set" to uiText("设置目标"),"edit" to uiText("修改目标"),"pause" to uiText("暂停"),"resume" to uiText("继续"),"clear" to uiText("清除目标"))
        else mapOf("enter_plan" to uiText("进入计划模式"),"exit_plan" to uiText("退出计划模式"),"submit_task" to uiText("提交任务"),
            "approve_and_execute" to uiText("批准并执行"),"request_revision" to uiText("请求修改"),"dismiss_review" to uiText("暂不处理"))
    Field(if(goal)uiText("目标") else uiText("任务或修改意见"),content,3){content=it}
    Wrap {
        allowed.forEach { id ->
            names[id]?.let { label->
                Act(label,enabled=!a.busy && (id !in listOf("set","edit","submit_task","request_revision") || content.isNotBlank())){ pending=id }
            }
        }
    }
    if(pending in allowed && pending in names) {
        val command=pending
        Confirm(names.getValue(command),content.ifBlank {uiText("确认执行当前操作？")},{pending=""}){
            a.run {
                val body=obj("operationId" to operation(),"expectedRevision" to data.opt("revision"))
                if(goal) {
                    body.put("action",command)
                    if(command=="set" || command=="edit")body.put("objective",content.trim())
                } else {
                    body.put("command",command).put("epoch",data.opt("epoch"))
                    if(command=="submit_task")body.put("content",content.trim())
                    if(command=="request_revision")body.put("feedback",content.trim())
                    if(command in listOf("approve_and_execute","request_revision","dismiss_review")) {
                        check(proposal!=null && review!=null && proposal.s("contentHash")==review.s("contentHash"))
                        body.put("planId",proposal.s("planId")).put("planRevision",proposal.opt("revision"))
                            .put("contentHash",proposal.s("contentHash")).put("reviewId",review.s("reviewId"))
                    }
                }
                call(url,"POST",body);content="";state.refresh()
            }
        }
    }
}
