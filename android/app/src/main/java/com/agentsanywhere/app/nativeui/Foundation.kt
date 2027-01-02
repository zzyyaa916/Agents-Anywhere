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

import com.agentsanywhere.app.feature.auth.AuthSessionStore
import java.time.Instant
import java.time.ZoneId
import java.time.format.DateTimeFormatter

internal typealias J = JSONObject
internal fun obj(vararg entries: Pair<String, Any?>) = J().apply {
    entries.forEach { (key,value) -> if (value != null) put(key, value) }
}
internal fun J.s(vararg names: String) = names.firstNotNullOfOrNull { key ->
    if (isNull(key)) null else optString(key).takeIf { it.isNotBlank() }
}.orEmpty()
internal fun J.rows(vararg names: String): List<J> {
    val array = names.firstNotNullOfOrNull { optJSONArray(it) } ?: return emptyList()
    return (0 until array.length()).mapNotNull(array::optJSONObject)
}
internal fun String.enc() = urlEncode()
internal fun String.localTime() = runCatching {
    Instant.parse(this).atZone(ZoneId.systemDefault()).format(DateTimeFormatter.ofPattern("MM/dd HH:mm"))
}.getOrDefault(this)
internal fun Throwable.hint(): String {
    if (this is CancellationException) throw this
    return when ((this as? ApiException)?.statusCode) {
        401 -> uiText("登录已过期，请重新登录")
        403 -> uiText("没有操作权限")
        404 -> uiText("记录不存在或已被移除")
        409 -> when {
            message?.contains("请等待来源 AI")==true -> uiText("请等待当前 AI 完成后再转发。")
            message?.contains("review requires a writable")==true -> uiText("审核需要有工作目录、已接管且未归档的会话。")
            message?.contains("无工具模型")==true || message?.contains("所选成员")==true -> uiText("成员无法参加无工具讨论。请检查设备、Connector 及 DSH Bridge 版本和模型连接。")
            message?.contains("所选模型")==true -> uiText("模型已不可用，请重新选择模型")
            message?.contains("思考强度")==true -> uiText("当前模型不支持所选思考强度")
            message?.contains("会话正在运行")==true -> uiText("设备尚未确认会话停止，已保留会话，请稍后重试。")
            else -> uiText("状态已变化，请刷新后重试")
        }
        429 -> uiText("稍后重试")
        else -> when {
            message?.contains("committee.members") == true -> uiText("该设备的连接器不支持讨论，请升级连接器。已有任务可在「干活」查看。")
            message?.contains("distinct runtime") == true -> uiText("讨论需要不同的运行实例，请检查重复成员。")
            message?.contains("无工具模型") == true -> uiText("请为讨论成员配置可用的无工具模型连接")
            this is IllegalArgumentException && message?.startsWith(uiText("请")) == true -> message.orEmpty()
            else -> uiText("请求未能确认，请检查连接并刷新核对")
        }
    }
}

internal fun interface Service {
    suspend fun call(path: String, method: String, data: J): J
}
internal class NativeApi(val client: ApiClient, val store: AuthSessionStore): Service {
    val updates=LiveUpdates()
    val host = store.readServerUrl()
    val owner = store.readUserId()
    fun token(): String {
        check(host == store.readServerUrl() && owner == store.readUserId())
        return store.readAccessToken().also { check(it.isNotBlank()) }
    }
    override suspend fun call(path: String, method: String, data: J): J = withContext(Dispatchers.IO) {
        val auth = token()
        when(method) {
            "GET" -> client.getJson(host,path,auth)
            "POST" -> client.postJson(host,path,data,auth,readTimeoutSeconds=when {
                path.endsWith("/merge") || path.endsWith("/handoffs") || path=="/committees" || path.contains("/checkpoints") || path.contains("/review-loop") -> 190L
                path=="/account-usage/refresh" || path=="/sessions/create-and-start" -> 90L
                else -> null
            })
            "PATCH" -> client.patchJson(host,path,data,auth)
            "PUT" -> client.putJson(host,path,data,auth)
            "DELETE" -> client.deleteJson(host,path,auth)
            else -> error("Invalid method")
        }.also {
            if(method!="GET" && (path.startsWith("/task-groups/") || path.startsWith("/groups/") ||
                    path.startsWith("/sessions/"))) updates.board.trySend(Unit)
        }
    }
}
internal val Server = staticCompositionLocalOf<Service> { error("Missing API") }
internal class Actions(private val api: Service, private val scope: CoroutineScope) {
    var busy by mutableStateOf(false)
    var error by mutableStateOf("")
    fun run(task: suspend Service.() -> Unit) {
        if (busy) return
        busy = true
        error = ""
        scope.launch {
            try { api.task() }
            catch (e: Exception) { error = e.hint() }
            finally { busy = false }
        }
    }
}
@Composable internal fun actions(): Actions {
    val scope = rememberCoroutineScope()
    val api = Server.current
    return remember(api) { Actions(api, scope) }
}
@Composable internal fun Feedback(a: Actions) {
    if (a.busy) LinearProgressIndicator(Modifier.fillMaxWidth())
    if (a.error.isNotEmpty()) Row(verticalAlignment = Alignment.CenterVertically) {
        Text(a.error, Modifier.weight(1f),color = red)
        Act(uiText("关闭")) { a.error = "" }
    }
}
internal class Resource {
    var data by mutableStateOf<J?>(null)
    var error by mutableStateOf("")
    var version by mutableIntStateOf(0)
    var waiting by mutableStateOf(false)
    fun refresh() { version++ }
}
@Composable internal fun load(path: String, poll: Long = 0): Resource {
    val api = Server.current
    val resource = remember(path, api) { Resource() }
    LaunchedEffect(resource, resource.version) {
        if (path.isBlank()) return@LaunchedEffect
        do {
            resource.waiting = true
            try {
                val result = api.call(path, "GET", J())
                ensureActive()
                resource.data = result
                resource.error = ""
            } catch (e: Exception) { resource.error = e.hint() }
            finally { resource.waiting = false }
            if (poll == 0L) break
            delay(poll)
        } while (isActive)
    }
    return resource
}
@Composable internal fun Status(r: Resource) {
    if (r.error.isNotEmpty()) Row(verticalAlignment=Alignment.CenterVertically) {
        Text(r.error,Modifier.weight(1f),color=red)
        Act(uiText("重试")) { r.refresh() }
    } else if (r.data == null && r.waiting) {
        LinearProgressIndicator(Modifier.fillMaxWidth())
        Note(uiText("加载中…"))
    }
}

internal val blue = Color(0xff405be3)
internal val green = Color(0xff169564)
internal val red = Color(0xffdc4747)
internal val dim @Composable get() = MaterialTheme.colorScheme.onSurfaceVariant
internal val paper @Composable get() = if(ink.red<.5f) Color.White else MaterialTheme.colorScheme.surface
internal val ink @Composable get() = MaterialTheme.colorScheme.onSurface
internal val line @Composable get() = ink.copy(alpha=.12f)
internal val ground @Composable get() = if (ink.red < .5f) Color(0xfff7f7f5) else Color(0xff141416)
@Composable internal fun Page(content: @Composable ColumnScope.() -> Unit) {
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(12.dp),
        verticalArrangement=Arrangement.spacedBy(12.dp), content=content)
}
@Composable internal fun Panel(mod: Modifier = Modifier, selected: Boolean = false, content: @Composable ColumnScope.() -> Unit) {
    Surface(mod.fillMaxWidth(), color=if(selected) blue.copy(alpha=.08f) else paper,
        shape=RoundedCornerShape(17.dp), border=BorderStroke(1.dp, if(selected) blue else line)) {
        Column(Modifier.padding(12.dp), verticalArrangement=Arrangement.spacedBy(6.dp),content=content)
    }
}
@Composable internal fun Heading(name: String, mod: Modifier = Modifier, size: Int = 16) {
    Text(name,mod,fontWeight=FontWeight.SemiBold,fontSize=size.sp,lineHeight=(size+6).sp,color=ink,maxLines=3,overflow=TextOverflow.Ellipsis)
}
@Composable internal fun Note(label: String, color: Color = dim) {
    Text(label,color=color,fontSize=12.sp,lineHeight=17.sp)
}
@Composable internal fun Wrap(content: @Composable FlowRowScope.()->Unit) {
    FlowRow(horizontalArrangement=Arrangement.spacedBy(6.dp), verticalArrangement=Arrangement.spacedBy(4.dp),content=content)
}
@Composable internal fun Act(name: String, primary: Boolean=false, enabled: Boolean=true, danger: Boolean=false, click: () -> Unit) {
    Surface(onClick=click,enabled=enabled,shape=RoundedCornerShape(12.dp),
        border=if(primary) null else BorderStroke(1.dp,line),
        color=when { !enabled -> line; danger -> red.copy(alpha=.08f); primary -> ink; else -> paper }) {
        Box(Modifier.defaultMinSize(46.dp,44.dp).padding(horizontal=12.dp,vertical=7.dp),contentAlignment=Alignment.Center) {
            Text(name,fontSize=14.sp,fontWeight=FontWeight.Medium,color=when { !enabled->dim; danger->red; primary->paper;else->ink })
        }
    }
}
@Composable internal fun Segments(labels: List<String>, current: Int, change: (Int)->Unit) {
    Row(Modifier.horizontalScroll(rememberScrollState()).background(ink.copy(alpha=.055f),RoundedCornerShape(13.dp)).padding(3.dp)) {
        labels.forEachIndexed { i,label ->
            Surface(onClick={change(i)},color=if(current==i) paper else Color.Transparent,shape=RoundedCornerShape(10.dp),
                shadowElevation=if(current==i) 1.dp else 0.dp) {
                Text(label,Modifier.padding(horizontal=11.dp,vertical=10.dp),fontSize=13.sp,color=if(current==i) ink else dim,
                    fontWeight=if(current==i) FontWeight.Bold else FontWeight.Normal)
            }
        }
    }
}
@Composable internal fun Field(label:String, value:String, lines:Int=1, change:(String)->Unit) {
    OutlinedTextField(value,change,Modifier.fillMaxWidth(),label={Text(label)},shape=RoundedCornerShape(14.dp),
        minLines=lines,singleLine=lines==1,maxLines=if(lines==1) 1 else 10)
}
@Composable internal fun Sheet(title:String,close:()->Unit,guarded:Boolean=false,content:@Composable ColumnScope.()->Unit) {
    val guard by rememberUpdatedState(guarded)
    val attempt by rememberUpdatedState(close)
    val sheet=rememberModalBottomSheetState(skipPartiallyExpanded=true,confirmValueChange={ value ->
        if(value==SheetValue.Hidden && guard){attempt();false} else true
    })
    ModalBottomSheet(onDismissRequest=close,sheetState=sheet,containerColor=paper) {
        Row(Modifier.padding(horizontal=16.dp),verticalAlignment=Alignment.CenterVertically) {
            Heading(title,Modifier.weight(1f),18)
            Act(uiText("关闭"),click=close)
        }
        Column(Modifier.fillMaxWidth().imePadding().verticalScroll(rememberScrollState()).padding(16.dp),
            verticalArrangement=Arrangement.spacedBy(12.dp),content=content)
    }
}
@Composable internal fun Confirm(title:String,body:String,close:()->Unit,approve:()->Unit) {
    AlertDialog(onDismissRequest=close,title={Heading(title)},text={
        Text(body,Modifier.heightIn(max=240.dp).verticalScroll(rememberScrollState()))
    },dismissButton={Act(uiText("取消"),click=close)},confirmButton={Act(title,danger=true){ close();approve() }})
}
internal fun aiName(id:String) = when {
    id.contains("codex",true) -> "Codex"
    id.contains("claude",true) -> "Claude Code"
    id.contains("deepseek",true) || id.contains("dsh",true) -> "DeepSeek Harness"
    else -> id
}
@Composable internal fun Mark(id:String, size:Int=24) {
    val drawable=when(aiName(id)) {
        "Codex" -> R.drawable.ic_session_agent_codex
        "Claude Code" -> R.drawable.ic_session_agent_claude
        "DeepSeek Harness" -> R.drawable.ic_session_agent_deepseek
        else -> null
    }
    if(drawable!=null) Icon(painterResource(drawable),aiName(id),Modifier.size(size.dp),tint=when(aiName(id)){
        "Claude Code"->Color(0xffda7756)
        "DeepSeek Harness"->Color(0xff4868fc)
        else->ink
    })
}
@Composable internal fun Meter(value: Float, color:Color=blue) {
    Box(Modifier.fillMaxWidth().height(9.dp).clip(RoundedCornerShape(9.dp)).background(line)) {
        if(value>0)Box(Modifier.fillMaxHeight().widthIn(min=6.dp).fillMaxWidth(value.coerceIn(0f,1f))
            .background(androidx.compose.ui.graphics.Brush.horizontalGradient(listOf(color.copy(alpha=.55f),color)),RoundedCornerShape(9.dp)))
    }
}
