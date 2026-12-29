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

import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.text.selection.SelectionContainer
import android.provider.OpenableColumns

internal fun stateLabel(s:String)=when(s) {
    "idle"->"空闲";"running"->"正在工作";"pending"->"等待中";"stopping"->"停止中";"waiting_approval"->"等待批准"
    "error"->"出错";"limited"->"额度受限";"blocked"->"已阻塞";"stalled"->"疑似卡住";else->s
}
@Composable internal fun Sessions(nav:Navigation,archived:Boolean=false) {
    val sessions=load("/sessions?archived=$archived&limit=200",20000)
    val projects=load("/projects")
    var query by rememberSaveable {mutableStateOf("")}
    var edit by remember {mutableStateOf<J?>(null)}
    var folder by rememberSaveable {mutableStateOf("")}
    val names=projects.data?.rows("projects").orEmpty().associate { it.id to it.s("name") }
    val rows=sessions.data?.rows("sessions").orEmpty().filter {
        (folder.isBlank() || folder==it.s("projectId")) &&
            (it.s("title")+" "+names[it.s("projectId")].orEmpty()+" "+aiName(it.runtime)).contains(query,true)
    }.sortedByDescending { it.optBoolean("pinned") }
    val a=actions()
    LazyColumn(Modifier.fillMaxSize(),contentPadding=PaddingValues(13.dp),verticalArrangement=Arrangement.spacedBy(10.dp)) {
        item {
            Row(verticalAlignment=Alignment.CenterVertically,horizontalArrangement=Arrangement.spacedBy(8.dp)) {
                Box(Modifier.weight(1f)){Field("搜索会话",query){query=it}}
                if(!archived) Act("＋ 新建",true){nav.create()}
            }
        }
        item {
            Segments(listOf("全部")+names.values,(names.keys.indexOf(folder)+1)){folder=names.keys.elementAtOrNull(it-1).orEmpty()}
            Status(sessions);Feedback(a)
            if(rows.isEmpty() && sessions.data!=null) Note("暂无会话")
        }
        items(rows,key={it.id}) { r ->
            Panel(Modifier.clickable {if(archived)edit=r else nav.chat(r.id)}) {
                Row(verticalAlignment=Alignment.CenterVertically,horizontalArrangement=Arrangement.spacedBy(9.dp)) {
                    Mark(r.runtime)
                    Column(Modifier.weight(1f)) {
                        Heading((if(r.optBoolean("pinned"))"置顶 · " else "")+r.s("title").ifBlank{"新会话"},size=15)
                        Note(listOf(names[r.s("projectId")].orEmpty(),stateLabel(r.s("status")),r.s("lastActivityAt").localTime()).filter(String::isNotEmpty).joinToString(" · "))
                    }
                    Act("···"){edit=r}
                }
            }
        }
    }
    edit?.let { s ->
        val path="/sessions/"+s.id.enc()
        var title by remember {mutableStateOf(s.s("title"))}
        var confirm by remember {mutableStateOf(false)}
        fun change(body:J) {a.run {call("$path/meta","PATCH",body);edit=null;sessions.refresh()}}
        Sheet("会话设置",{edit=null}) {
            Feedback(a)
            Field("会话名称",title){title=it}
            Wrap {
                Act("重命名",enabled=!a.busy && title.isNotBlank()){change(obj("title" to title))}
                Act(if(s.optBoolean("pinned"))"取消置顶" else "置顶"){change(obj("pinned" to !s.optBoolean("pinned")))}
                Act(if(archived)"取消归档" else "归档"){change(obj("archived" to !archived))}
                Act("删除会话",enabled=!a.busy,danger=true){confirm=true}
            }
        }
        if(confirm) Confirm("删除会话","将永久删除「"+s.s("title").take(80)+"」在服务端和设备上的会话数据、原生聊天历史、上传附件及专属文件。共享项目文件夹保留，此操作无法撤销。",{confirm=false}) {
            a.run {call("$path/contents","DELETE",J());edit=null;sessions.refresh()}
        }
    }
}
@Composable internal fun Chat(id:String,nav:Navigation) {
    val path="/sessions/"+id.enc()
    val r=load("$path/snapshot?limit=100",5000)
    var draft by rememberSaveable(id){mutableStateOf("")}
    var tool by rememberSaveable {mutableStateOf("")}
    val a=actions()
    val session=r.data?.optJSONObject("session")
    val history=remember(id){mutableStateListOf<J>()}
    val timeline=r.data?.optJSONObject("timeline")
    val msgs=(history+timeline?.rows("items").orEmpty()).distinctBy {it.id}
    var older by remember {mutableStateOf(true)}
    val queue=outbox(path,a)
    val prefs=load("/preferences/ai")
    var steer by rememberSaveable {mutableStateOf<Boolean?>(null)}
    val direct=steer ?: (prefs.data?.s("enterMode")=="steer")
    val list=rememberLazyListState()
    val files=remember {mutableStateListOf<J>()}
    val sendId=rememberSaveable(id,draft,files.map {it.s("fileId")}){operation()}
    val running=session?.s("status")=="running"
    Column(Modifier.fillMaxSize().padding(horizontal=12.dp)) {
        Status(r)
        if(session==null)return@Column
        Row(verticalAlignment=Alignment.CenterVertically,horizontalArrangement=Arrangement.spacedBy(8.dp)) {
            Mark(session.runtime)
            Heading(session.s("title").ifBlank{"新会话"},Modifier.weight(1f))
            Note(stateLabel(session.s("status")))
            Act("···"){tool="会话工具"}
        }
        LazyColumn(Modifier.weight(1f),state=list,verticalArrangement=Arrangement.spacedBy(10.dp),contentPadding=PaddingValues(vertical=12.dp)) {
            if(older && timeline?.optBoolean("hasMore")==true && msgs.isNotEmpty()) item {
                Act("加载更早的消息",enabled=!a.busy) {
                    a.run {
                        val seq=msgs.first().getLong("orderSeq")
                        val result=call("$path/timeline?mode=history&beforeOrderSeq=$seq&limit=100","GET",J())
                        val rows=result.rows("items")
                        history.addAll(0,rows)
                        older=rows.isNotEmpty() && result.optBoolean("hasMore")
                    }
                }
            }
            items(msgs,key={it.id}) { item ->
                val content=item.optJSONObject("content") ?: J()
                val text=content.s("text","message","description","summary","title")
                val mine=item.s("role")=="user"
                var open by remember(item.id) {mutableStateOf(false)}
                Column(Modifier.fillMaxWidth(),horizontalAlignment=if(mine)Alignment.End else Alignment.Start) {
                    if(!mine) Wrap {Mark(session.runtime,19);Note(aiName(session.runtime))}
                    Surface(color=if(mine)blue.copy(alpha=.09f) else Color.Transparent,shape=RoundedCornerShape(16.dp)) {
                        Column(Modifier.padding(if(mine)12.dp else 4.dp)) {
                            SelectionContainer { Text(text.ifEmpty {item.s("type")},maxLines=if(open) Int.MAX_VALUE else 16,overflow=TextOverflow.Ellipsis) }
                            if(text.length>280 || text.count {it=='\n'}>=15) Act(if(open)"收起" else "展开"){open=!open}
                            content.rows("attachments").forEach {Note(it.s("name"))}
                        }
                    }
                }
            }
            r.data?.rows("notices")?.filter {it.s("status")=="open"}?.forEach { n ->
                item {
                    Panel {
                        Heading(n.s("title"));Text(n.s("message"))
                        Wrap { n.rows("actions").forEach { choice ->
                            Act(choice.s("label"),enabled=!a.busy && choice.optJSONObject("input")?.optBoolean("required")!=true) {
                                a.run {call("$path/runtime/notices/"+n.s("noticeId").enc()+"/respond","POST",obj("actionId" to choice.s("actionId")));r.refresh()}
                            }
                        } }
                    }
                }
            }
        }
        LaunchedEffect(msgs.lastOrNull()?.id) {
            if(msgs.isNotEmpty() && (list.firstVisibleItemIndex==0 && list.firstVisibleItemScrollOffset==0 || !list.canScrollForward))list.scrollToItem(msgs.lastIndex)
        }
        Feedback(a)
        Wrap { files.toList().forEach { file ->Act(file.s("name")+" ×"){files.remove(file)} } }
        QueueBar(queue,path,a,session.s("status")=="idle",r.data?.s("serverTime").orEmpty()){r.refresh()}
        if(running) Segments(listOf("排队","引导"),if(direct)1 else 0){steer=it==1}
        Field("给 AI 发消息",draft,2){draft=it}
        Row(Modifier.fillMaxWidth().padding(vertical=6.dp),horizontalArrangement=Arrangement.spacedBy(6.dp)) {
            Attach(path,a){files.addAll(it)}
            Act("模型"){tool="模型与思考强度"}
            Act("权限"){tool="权限"}
            if(running) Act("停止",danger=true){a.run {call("$path/runtime/interrupt","POST",J());r.refresh()}}
            Spacer(Modifier.weight(1f))
            Act(if(running){if(direct)"引导" else "排队"} else "发送",true,!a.busy && draft.isNotBlank() && (!running || direct || queue.ready)){
                val text=draft
                val refs=files.map { obj("fileId" to it.s("fileId")) }
                a.run {
                    if(running && !direct) {
                        require(text.length<=32000 && refs.size<=10){"请将排队消息限制在 32000 字、10 个附件以内"}
                        val next=obj("id" to sendId,"content" to text,"attachments" to JSONArray(refs))
                        try { queue.sync(this,path,queue.items+next) }
                        finally {
                            if(queue.items.any {it.id==sendId}) {
                                if(draft==text)draft=""
                                files.clear()
                            }
                        }
                    } else call("$path/runtime/"+if(running)"steer" else "messages","POST",obj("content" to text,"clientMessageId" to sendId,"attachments" to JSONArray(refs)))
                    if(text==draft) draft=""
                    files.clear();r.refresh()
                }
            }
        }
    }
    if(tool!="" && session!=null) Sheet(tool,{tool=""}) {
        Feedback(a)
        when(tool) {
            "会话工具" -> {
                Wrap { listOf("审核","转发","项目文件","自动续跑","检查点").forEach { label->Act(label){tool=label} } }
                Note(session.s("cwd"))
            }
            "自动续跑" -> {
                val state=load("$path/auto-resume")
                Status(state)
                state.data?.let { data ->
                    val enabled=data.optBoolean("enabled")
                    Act(if(enabled)"关闭自动续跑" else "开启自动续跑"){a.run {call("$path/auto-resume","PATCH",obj("enabled" to !enabled));state.refresh()}}
                }
            }
            "项目文件" -> Files(session)
            "检查点" -> Checkpoints(path)
            "审核","转发" -> Review(session,tool=="审核",nav)
            else -> {
                val model=tool!="权限"
                val scope=if(model)"model" else "permission"
                val catalog=load("$path/runtime/catalogs/$scope")
                Status(catalog)
                fun save(selection:String) {a.run {
                    call("$path/runtime/selections","PATCH",obj("selections" to obj(scope to selection)))
                    tool="";r.refresh()
                }}
                Act("刷新"){catalog.refresh()}
                catalog.data?.optJSONObject("catalog")?.let { data ->
                    if(model) {
                        var selected by remember {mutableStateOf<Selection?>(null)}
                        ModelChoice(data.options(),selected){selected=it}
                        Act("保存",true,selected?.id?.isNotBlank()==true && !a.busy){save(selected!!.id)}
                    } else data.rows("permissions").forEach { p ->
                        Act(p.s("displayName","id"),enabled=p.optBoolean("enabled",true)){save(p.s("selectionId"))}
                    }
                }
            }
        }
    }
}
@Composable internal fun Attach(path:String,a:Actions,add:(List<J>)->Unit) {
    val resolver=LocalContext.current.contentResolver
    val picker=rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()){uri ->
        if(uri!=null) a.run {
            val api=this as NativeApi
            val result=withContext(Dispatchers.IO) {
                val name=resolver.query(uri,arrayOf(OpenableColumns.DISPLAY_NAME),null,null,null)?.use {
                    if(it.moveToFirst())it.getString(0) else null
                } ?: "attachment"
                val bytes=checkNotNull(resolver.openInputStream(uri)).use { input ->
                    val buffer=java.io.ByteArrayOutputStream()
                    val block=ByteArray(8192)
                    while(true) {
                        val read=input.read(block)
                        if(read<0)break
                        require(buffer.size()+read<=16*1024*1024){"请选择 16 MB 以内的附件"}
                        buffer.write(block,0,read)
                    }
                    buffer.toByteArray()
                }
                api.client.postMultipart(api.host,"$path/attachments",listOf(UploadFilePart(name,resolver.getType(uri) ?: "application/octet-stream",bytes)),api.token())
            }
            add(result.rows("attachments"))
        }
    }
    Act("＋",enabled=!a.busy){picker.launch(arrayOf("*/*"))}
}
@Composable private fun Review(session:J,review:Boolean,nav:Navigation) {
    val path="/sessions/"+session.id.enc()+"/review-loop"
    val state=load(if(review)path else "")
    val a=actions()
    val instances=inventory().filter {it.device.id==session.cid && it.runtime.rid!=session.rid}
    var selected by remember {mutableStateOf("")}
    val target=instances.find {it.key==selected}
    var instruction by rememberSaveable {mutableStateOf("")}
    val op=rememberSaveable(selected,instruction){operation()}
    val reviewer=target?.let {obj("runtime" to it.runtime.runtime,"runtimeId" to it.runtime.rid,"selections" to J())}
    Status(state);Feedback(a)
    instances.forEach {i->Panel(Modifier.clickable {selected=i.key},i.key==selected){
        Wrap {Mark(i.kind);Heading(i.runtime.s("displayName","runtimeType"))}
    }}
    if(review) {
        val loop=state.data?.optJSONObject("loop")
        Note(loop?.s("state") ?: "未开启")
        Field("测试命令",instruction){instruction=it}
        val tests=JSONArray(listOf(obj("command" to instruction,"timeoutSeconds" to 300)))
        Act("开启自动审核",true,reviewer!=null && instruction.isNotBlank() && !a.busy) {
            a.run {call(path,"POST",obj("operationId" to op,"authorization" to "button","tests" to tests,"maxRounds" to 3,"maxExchanges" to 3,"reviewer" to reviewer));state.refresh()}
        }
        if(loop!=null) Wrap {
            listOf("stop" to "停止自动审核","resume" to "明确继续本次审核","replace" to "从当前轮换人继续","confirm_tests" to "确认测试并开始").forEach { (type,label) ->
                Act(label,enabled=!a.busy && (type!="replace" || reviewer!=null) && (type!="confirm_tests" || instruction.isNotBlank())){
                    a.run {call("$path/control","POST",obj("operationId" to operation(),"action" to type,
                        "reviewer" to reviewer.takeIf { type=="replace" },"tests" to tests.takeIf {type=="confirm_tests"}));state.refresh()}
                }
            }
        }
    } else {
        Field("转发说明",instruction,3){instruction=it}
        Act("转发",true,reviewer!=null && !a.busy){
            a.run {
                call("/task-groups/from-session/"+session.id.enc()+"/handoffs","POST",obj("operationId" to op,"slot" to 0,"mode" to "continue","target" to reviewer,"instructions" to instruction))
                nav.home(3)
            }
        }
    }
}
@Composable private fun Files(session:J) {
    val api=Server.current
    val base="/connectors/"+session.cid.enc()+"/fs/"
    var path by remember {mutableStateOf(".")}
    val root=session.s("cwd")
    var result by remember {mutableStateOf<J?>(null)}
    var text by remember {mutableStateOf("")}
    val a=actions()
    LaunchedEffect(path) {
        result=null;text=""
        try {result=api.call(base+"list?sessionId="+session.id.enc(),"POST",obj("root" to root,"path" to path)).getJSONObject("result")}
        catch(e:Exception){a.error=e.hint()}
    }
    Feedback(a)
    Note(root+" / "+path)
    if(path!=".") Act("返回根目录"){path="."}
    if(text.isNotEmpty()) { Act("返回文件列表"){text=""};SelectionContainer {Text(text)} }
    else result?.rows("entries")?.forEach { file ->
        val dir=file.s("type")=="directory"
        Act((if(dir)"▸ " else "")+file.s("name")){
            if(dir)path=file.s("path") else a.run {
                text=call(base+"readText?root="+root.enc()+"&sessionId="+session.id.enc(),"POST",
                    obj("path" to file.s("path"),"maxBytes" to 1048576)).s("content").ifBlank{"文件为空或无法预览"}
            }
        }
    }
}
@Composable private fun Checkpoints(path:String) {
    val r=load("$path/checkpoints")
    val a=actions()
    var chosen by remember {mutableStateOf("")}
    Status(r);Feedback(a)
    r.data?.rows("checkpoints")?.forEach { c ->
        Panel {Note(c.s("title","createdAt"));Act("恢复"){chosen=c.s("id","checkpointId")}}
    }
    if(chosen!="") {
        val id=chosen
        Confirm("恢复检查点","会更改项目工作区，确认继续？",{chosen=""}){a.run {
            call("$path/checkpoints/"+id.enc()+"/restore","POST",obj("operationId" to operation()));r.refresh()
        }}
    }
}
