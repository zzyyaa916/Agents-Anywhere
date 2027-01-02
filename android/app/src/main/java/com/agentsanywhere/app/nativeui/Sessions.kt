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
import kotlinx.coroutines.flow.drop
import org.json.JSONArray
import org.json.JSONObject

import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.ui.text.TextStyle
import android.provider.OpenableColumns

internal fun stateLabel(s:String)=when(s) {
    "idle"->uiText("空闲");"running"->uiText("正在工作");"pending"->uiText("等待中");"stopping"->uiText("停止中");"waiting_approval"->uiText("等待批准")
    "error"->uiText("出错");"limited"->uiText("额度受限");"blocked"->uiText("已阻塞");"stalled","suspected_stuck"->uiText("疑似卡住");"completed","done","success","finished"->uiText("已完成")
    "pending_review"->uiText("待审核");"failed"->uiText("失败");"cancelled","canceled"->uiText("已取消")
    "queued"->uiText("排队中");"paused"->uiText("已暂停");"offline"->uiText("离线");"online"->uiText("在线")
    "ready"->uiText("已就绪");"todo"->uiText("待办");"in_progress"->uiText("进行中");"review"->uiText("待审核")
    "" -> ""
    else->if(englishUI || s.any {it.code in 0x4e00..0x9fff})s else "状态待确认"
}
@Composable internal fun Sessions(nav:Navigation,archived:Boolean=false) {
    val endpoint="/sessions?archived=$archived&limit=100"
    val sessions=load(endpoint,20000)
    WatchList(sessions)
    var extra by remember(archived){mutableStateOf(listOf<J>())}
    var next by remember(archived){mutableStateOf<String?>(null)}
    fun reload(){ extra=emptyList();next=null;sessions.refresh() }
    val cursor=next ?: sessions.data?.s("nextCursor").orEmpty()
    val projects=load("/projects")
    var query by rememberSaveable {mutableStateOf("")}
    var edit by remember {mutableStateOf<J?>(null)}
    val collapsed=remember {mutableStateListOf<String>()}
    var editingProject by remember {mutableStateOf<J?>(null)}
    val names=projects.data?.rows("projects").orEmpty().associate { it.id to it.s("name") }
    val rows=(sessions.data?.rows("sessions").orEmpty()+extra).distinctBy {it.id}.filter {
        (it.s("title")+" "+names[it.s("projectId")].orEmpty()+" "+aiName(it.runtime)).contains(query,true)
    }.sortedByDescending { it.optBoolean("pinned") }
    val a=actions()
    LazyColumn(Modifier.fillMaxSize().background(paper),contentPadding=PaddingValues(horizontal=8.dp,vertical=10.dp),verticalArrangement=Arrangement.spacedBy(2.dp)) {
        item {
            Row(Modifier.padding(bottom=7.dp),verticalAlignment=Alignment.CenterVertically,horizontalArrangement=Arrangement.spacedBy(6.dp)) {
                val shape=RoundedCornerShape(12.dp)
                BasicTextField(query,{query=it},Modifier.weight(1f).background(chatSecondary,shape).heightIn(min=32.dp),
                    textStyle=TextStyle(color=ink,fontSize=13.sp,lineHeight=18.sp),singleLine=true,decorationBox={field->
                        Row(Modifier.padding(horizontal=9.dp),verticalAlignment=Alignment.CenterVertically,horizontalArrangement=Arrangement.spacedBy(4.dp)){
                            ChatIcon(ChatGlyph.Search)
                            Box(Modifier.weight(1f)){
                                if(query.isEmpty())Text(uiText("搜索会话"),fontSize=13.sp,lineHeight=18.sp,color=chatMuted)
                                field()
                            }
                        }
                    })
                if(!archived) Box(Modifier.border(1.dp,line,shape).clickable {nav.create()}.heightIn(min=32.dp)
                    .padding(horizontal=10.dp),contentAlignment=Alignment.Center) {
                    Text(uiText("＋ 新建"),fontSize=13.sp,lineHeight=18.sp,color=ink)
                }
            }
        }
        item {
            Status(sessions);Status(projects);Feedback(a)
            if(rows.isEmpty() && sessions.data!=null) Note(uiText("暂无会话"))
        }
        val grouped=rows.groupBy {it.s("projectId")}
        val ids=(grouped.keys+if(!archived && query.isBlank()) names.keys else emptySet<String>())
        for(pid in ids) {
            val group=grouped[pid].orEmpty()
            val project=projects.data?.rows("projects")?.find {it.id==pid}
            item(key="folder:$pid"){
                Row(Modifier.padding(start=8.dp),verticalAlignment=Alignment.CenterVertically,horizontalArrangement=Arrangement.spacedBy(6.dp)) {
                    ChatIcon(ChatGlyph.Folder)
                    Text(names[pid] ?: uiText("未分组"),Modifier.weight(1f).clickable {
                        if(pid in collapsed)collapsed.remove(pid) else collapsed.add(pid)
                    }.padding(vertical=8.dp),fontSize=13.sp,lineHeight=18.sp,maxLines=1,overflow=TextOverflow.Ellipsis,color=ink)
                    Text(group.size.toString(),fontSize=12.sp,color=chatMuted)
                    if(project!=null) {
                        if(!archived)ChatButton(ChatGlyph.Plus,uiText("新建会话")){nav.create(project=project)}
                        IconButton(modifier=Modifier.size(32.dp),onClick={editingProject=project}){Symbol(-1,label=uiText("项目设置"))}
                    }
                }
            }
            if(pid !in collapsed) items(group,key={it.id}) { r ->
                val pinned=r.optBoolean("pinned")
                fun patch(change:J){a.run {call("/sessions/"+r.id.enc()+"/meta","PATCH",change);reload()}}
                Row(Modifier.fillMaxWidth().padding(start=24.dp),verticalAlignment=Alignment.CenterVertically) {
                    Row(Modifier.weight(1f).clickable {if(archived)edit=r else nav.chat(r.id)}.padding(vertical=6.dp),
                        horizontalArrangement=Arrangement.spacedBy(10.dp)){
                        Box(Modifier.padding(top=2.dp)){Mark(r.runtime,20)}
                        Column {
                            Text(r.s("title").ifBlank{uiText("新会话")},fontSize=13.sp,lineHeight=18.sp,color=ink,maxLines=1,overflow=TextOverflow.Ellipsis)
                            Row(verticalAlignment=Alignment.CenterVertically,horizontalArrangement=Arrangement.spacedBy(6.dp)){
                                Box(Modifier.size(7.dp).background(when(r.s("status")){"running"->blue;"error"->red;else->chatMuted.copy(.44f)},RoundedCornerShape(50)))
                                Text(stateLabel(r.s("status"))+" · "+r.s("lastActivityAt").localTime().ifBlank{uiText("现在")},
                                    fontSize=12.sp,lineHeight=17.sp,maxLines=1,overflow=TextOverflow.Ellipsis,color=chatMuted)
                            }
                        }
                    }
                    IconButton(modifier=Modifier.size(32.dp),enabled=!a.busy,onClick={patch(obj("pinned" to !pinned))}){Symbol(7,if(pinned)blue else dim,if(pinned)uiText("取消置顶") else uiText("置顶"))}
                    IconButton(modifier=Modifier.size(32.dp),enabled=!a.busy,onClick={patch(obj("archived" to !archived))}){Symbol(8,label=if(archived)uiText("取消归档") else uiText("归档"))}
                    IconButton(modifier=Modifier.size(32.dp),onClick={edit=r}){Symbol(-1,label=uiText("会话设置"))}
                }
            }
        }
        if(cursor.isNotEmpty()) item{
            Act(uiText("加载更多"),enabled=!a.busy){a.run {
                val result=call(endpoint+"&cursor="+cursor.enc(),"GET",J())
                extra=extra+result.rows("sessions")
                next=result.s("nextCursor")
            }}
        }
    }
    editingProject?.let { p->
        var name by remember {mutableStateOf(p.s("name"))}
        Sheet(uiText("项目设置"),{editingProject=null}) {
            Feedback(a);Note(p.s("workspacePath"))
            Field(uiText("项目名称"),name){name=it}
            fun change(body:J) {a.run {call("/projects/"+p.id.enc(),"PATCH",body);projects.refresh();editingProject=null}}
            Wrap {
                Act(uiText("重命名"),enabled=name.isNotBlank() && !a.busy){change(obj("name" to name.trim()))}
                Act(if(p.optBoolean("pinned"))uiText("取消置顶") else uiText("置顶")){change(obj("pinned" to !p.optBoolean("pinned")))}
            }
            ProjectActions(p,archived,a){projects.refresh();reload();editingProject=null}
            Git(p.id)
        }
    }
    edit?.let { s ->
        val path="/sessions/"+s.id.enc()
        var title by remember {mutableStateOf(s.s("title"))}
        var confirm by remember {mutableStateOf(false)}
        fun change(body:J) {a.run {call("$path/meta","PATCH",body);edit=null;reload()}}
        Sheet(uiText("会话设置"),{edit=null}) {
            Feedback(a)
            Field(uiText("会话名称"),title){title=it}
            Wrap {
                Act(uiText("重命名"),enabled=!a.busy && title.isNotBlank()){change(obj("title" to title))}
                Act(if(s.optBoolean("pinned"))uiText("取消置顶") else uiText("置顶")){change(obj("pinned" to !s.optBoolean("pinned")))}
                Act(if(archived)uiText("取消归档") else uiText("归档")){change(obj("archived" to !archived))}
                Act(uiText("删除会话"),enabled=!a.busy,danger=true){confirm=true}
                var force by remember(s.id){mutableStateOf(false)}
                if(archived || s.s("status") in listOf("running","stopping","pending","waiting","waiting_approval")){
                    Act(uiText("强制终止并删除"),enabled=!a.busy,danger=true){force=true}
                }
                if(force) Confirm(uiText("强制终止并删除"),uiText("将中止「")+s.s("title").take(60)+uiText("」并永久删除其历史、附件及专属文件。共享项目保留。设备无法确认已停止时不会删除。"),{force=false}){
                    force=false
                    a.run {
                        call("$path/runtime/interrupt","POST",J())
                        call("$path/contents?forceStop=true","DELETE",J())
                        edit=null;reload()
                    }
                }
            }
        }
        if(confirm) Confirm(uiText("删除会话"),uiText("将永久删除「")+s.s("title").take(80)+uiText("」在服务端和设备上的会话数据、原生聊天历史、上传附件及专属文件。共享项目文件夹保留，此操作无法撤销。"),{confirm=false}) {
            a.run {call("$path/contents","DELETE",J());edit=null;reload()}
        }
    }
}
@Composable internal fun Chat(id:String,nav:Navigation) {
    val path="/sessions/"+id.enc()
    val r=load("$path/snapshot?limit=100",5000)
    val resume=load("$path/auto-resume",15000)
    val resumeActions=actions()
    fun toggleResume(){
        if(resume.data?.optBoolean("available")!=true)return
        val enabled=resume.data?.opt("enabled") as? Boolean ?: return
        resumeActions.run {
            resume.data=call("$path/auto-resume","PATCH",obj("enabled" to !enabled))
            resume.refresh()
        }
    }
    var draft by rememberSaveable(id){mutableStateOf("")}
    var tool by rememberSaveable(id) {mutableStateOf("")}
    var replyIds by rememberSaveable(id) {mutableStateOf(arrayListOf<String>())}
    val context=LocalContext.current
    val a=actions()
    val session=r.data?.optJSONObject("session")
    val runtime=session?.s("runtimeId","runtime").orEmpty()
    val cid=session?.cid.orEmpty()
    val skills=load(if(cid!="" && runtime!="")"/skills?connectorId="+cid.enc()+"&runtimeId="+runtime.enc() else "")
    val skillSettings=load("$path/skill-settings")
    val installed=skills.data?.rows("skills").orEmpty().filter {it.s("name").isNotBlank()}
    val disabled=skillSettings.data?.strings("disabledSkills").orEmpty()
    val defaults=if(skillSettings.data==null)emptyList() else installed.filter {
        it.optBoolean("isDefault") && it.s("name") !in disabled
    }.map {it.s("name")}
    fun insertSkill(name:String) {
        draft=skillDraft(draft,name,installed)
        tool=""
    }
    val history=remember(id){mutableStateListOf<J>()}
    val timeline=r.data?.optJSONObject("timeline")
    var recent by remember(id){mutableStateOf(emptyList<J>())}
    val currentItems=remember(timeline){mergeTimeline(recent,timeline?.rows("items").orEmpty())}
    LaunchedEffect(currentItems){recent=currentItems.takeLast(500)}
    val raw=(history+currentItems).distinctBy {it.id}
    var older by remember {mutableStateOf(true)}
    val queue=outbox(path,a)
    val list=rememberLazyListState()
    val files=remember {mutableStateListOf<J>()}
    val sendId=rememberSaveable(id,draft,files.map {it.s("fileId")}){operation()}
    val state=r.data?.optJSONObject("state")
    val status=state?.s("status").orEmpty().ifBlank {session?.s("status").orEmpty()}
    LaunchedEffect(id,status) {
        if(status.isNotBlank() && !resume.waiting && !resumeActions.busy)resume.refresh()
    }
    val running=status in listOf("running","waiting","pending","waiting_approval","stopping","blocked")
    val capabilities=r.data?.optJSONObject("effectiveCapabilities")
    val direct=status=="running" && session!=null && sessionCapability(capabilities,session,"session.steer").usable()
    var submitted by rememberSaveable(id){mutableStateOf<Long?>(null)}
    val snapshot=r.data
    LaunchedEffect(running,snapshot,a.busy){
        if(!running && !a.busy && !r.waiting && snapshot!=null)submitted=null
    }
    val priorTiming=state?.optJSONObject("metadata")?.optJSONObject("precedingTurnTiming")
    val view=remember(raw,running,priorTiming){chatTimeline(timingRows(raw,priorTiming),running)}
    val msgs=view.rows
    val active=running || submitted!=null
    // Anchor the clock to the turn, not a message that may be replaced as the AI replies.
    val mounted=remember(id,active){System.currentTimeMillis()}
    val offset=remember(id,active){snapshot?.time("serverTime")?.let {mounted-it} ?: 0L}
    val meta=state?.optJSONObject("metadata")
    val start=view.liveStart ?: meta?.time("activeRunStartedAt")
        ?: meta?.takeIf {it.isNull("turnCompletedAt")}?.time("turnStartedAt")
    val clock=ReplyClock(submitted ?: start?.plus(offset) ?: mounted,null)
    val awaiting=active && view.liveReplyId==null
    val headingAfter=if(awaiting)msgs.lastOrNull {it.s("role")=="user" || it.isResumeStart()}?.id else null
    val thinking=status in listOf("running","waiting","pending") || (submitted!=null && !running)
    val tail=msgs.lastOrNull()?.id
    Column(Modifier.fillMaxSize().background(ground)) {
        Status(r)
        if(session==null){
            ChatButton(ChatGlyph.Back,uiText("返回")){nav.home()}
            return@Column
        }
        ChatHeader(session,status,resume,resumeActions,::toggleResume,{nav.home()}){tool=it}
        WatchChat(id,r)
        val browsing=HistoryHandoff(session,r.data,r::refresh)
        LazyColumn(Modifier.weight(1f).fillMaxWidth(),state=list,verticalArrangement=Arrangement.spacedBy(12.dp),
            contentPadding=PaddingValues(start=16.dp,end=16.dp,top=20.dp,bottom=32.dp)) {
            if(older && timeline?.optBoolean("hasMore")==true && raw.isNotEmpty()) item {
                Act(uiText("加载更早的消息"),enabled=!a.busy) {
                    a.run {
                        val seq=raw.first().getLong("orderSeq")
                        val result=call("$path/timeline?mode=history&beforeOrderSeq=$seq&limit=100","GET",J())
                        val rows=result.rows("items")
                        history.addAll(0,rows)
                        older=rows.isNotEmpty() && result.optBoolean("hasMore")
                    }
                }
            }
            if(awaiting && headingAfter==null)item {PendingReply(session,clock)}
            items(msgs,key={it.id}) { item ->
                Column(Modifier.fillMaxWidth()) {
                    val activity=view.activity[item.id]
                    if(activity!=null) ChatActivity(activity,thinking && item.id==tail,session)
                    else MessageRow(item,session,path,if(item.id==view.liveReplyId)clock else view.times[item.id])
                    if(awaiting && item.id==headingAfter){
                        Spacer(Modifier.height(12.dp))
                        PendingReply(session,clock)
                    }
                    view.actions[item.id]?.let { reply ->
                        Row(Modifier.padding(top=16.dp)){
                            ChatButton(ChatGlyph.Copy,uiText("复制"),enabled=reply.text.isNotEmpty()){
                                context.getSystemService(android.content.ClipboardManager::class.java)?.setPrimaryClip(
                                    android.content.ClipData.newPlainText(uiText("回复"),reply.text))
                            }
                            ChatButton(ChatGlyph.Share,uiText("分享回复")){
                                replyIds=ArrayList(reply.ids)
                                tool=uiText("分享回复")
                            }
                        }
                    }
                }
            }
            if(thinking && tail !in view.activity)item {ThinkingIndicator()}
            r.data?.rows("notices")?.filter {it.s("status")=="open"}?.forEach { n ->
                item {
                    Panel {
                        Heading(n.s("title"));Text(n.s("message"))
                        Respond(n,path,a,r::refresh)
                    }
                }
            }
        }
        // A new reply can make canScrollForward true before this effect runs.
        // Remember whether the reader chose to scroll away from the live end.
        var follow by remember(id){mutableStateOf(true)}
        LaunchedEffect(id,list){
            snapshotFlow { list.isScrollInProgress }.drop(1).collect { moving ->
                if(!moving)follow=!list.canScrollForward
            }
        }
        LaunchedEffect(id,tail,thinking,view.liveReplyId,headingAfter,view.activity[tail]?.size){
            if(follow && !list.isScrollInProgress && (msgs.isNotEmpty() || thinking))
                list.scrollToItem((list.layoutInfo.totalItemsCount-1).coerceAtLeast(0))
        }
        Feedback(a)
        Wrap { files.toList().forEach { file ->Act(file.s("name")+" ×"){files.remove(file)} } }
        if(!browsing) QueueBar(queue,path,a,status=="idle",r.data?.s("serverTime").orEmpty()){r.refresh()}
        val selection=state?.optJSONObject("selections")?.s("model").orEmpty()
        val catalog=r.data?.optJSONObject("catalogs")?.optJSONObject("model")
        val model=catalog?.options()?.find {m->m.id==selection || m.s("selectionId")==selection ||
            m.efforts().any {it.s("selectionId")==selection}}?.modelName().orEmpty()
        val permissions=permissionChoices(r.data?.optJSONObject("catalogs")?.optJSONObject("permission"),state)
        val permissionCapability=permissionCapability(r.data?.optJSONObject("effectiveCapabilities"),session)
        val canChangePermission=!browsing && session.s("connectorStatus")!="offline" && permissionCapability.usable()
        if(!browsing && defaults.isNotEmpty())Wrap {
            defaults.forEach { name ->
                Act("/$name ×",enabled=!a.busy) { a.run {
                    call("$path/skill-settings","PATCH",obj("disabledSkills" to JSONArray(disabled+name)))
                    skillSettings.refresh()
                } }
            }
        }
        ChatComposer(path,a,draft,{draft=it},{files.addAll(it)},model,{tool=it},running && draft.isBlank() && files.isEmpty(),
            installed=installed,insertSkill=::insertSkill,
            canSend=!browsing && !a.busy && session.s("connectorStatus")!="offline" && (draft.isNotBlank() || files.isNotEmpty()) && (!running || direct || (queue.ready && queue.synced)),
            permissions=permissions,canChangePermission=canChangePermission,onPermission={key->
                if(canChangePermission && permissions.any {it.key==key && it.enabled && !it.selected})a.run {
                    call("$path/runtime/selections","PATCH",obj("selections" to obj("permission" to key)))
                    r.refresh()
                }
            },
            stop={a.run {call("$path/runtime/interrupt","POST",J());r.refresh()}}){
                val original=draft
                val text=draft.ifBlank { bilingual("请查看附件","Please review the attachments") }
                val selectedSkills=JSONArray(messageSkills(text,installed,defaults))
                val refs=files.map { obj("fileId" to it.s("fileId")) }
                a.run {
                    if(running && !direct) {
                        require(text.length<=32000 && refs.size<=10){uiText("请将排队消息限制在 32000 字、10 个附件以内")}
                        val next=obj("id" to sendId,"content" to text,"attachments" to JSONArray(refs),"skills" to selectedSkills)
                        try { queue.sync(this,path,queue.items+next) }
                        finally {
                            if(queue.items.any {it.id==sendId}) {
                                if(draft==original)draft=""
                                files.clear()
                            }
                        }
                    } else {
                        if(!running)submitted=System.currentTimeMillis()
                        val result=call("$path/runtime/"+if(direct)"steer" else "messages","POST",
                            obj("content" to text,"clientMessageId" to sendId,"attachments" to JSONArray(refs),"skills" to selectedSkills))
                        require(result.optBoolean("ok",true) && result.optJSONObject("result")?.optBoolean("ok",true)!=false){
                            bilingual("消息未被接受，已保留草稿","Message rejected. Draft retained.")
                        }
                    }
                    if(original==draft) draft=""
                    files.clear();r.refresh()
                }
        }
    }
    var dirty by remember {mutableStateOf(false)}
    var discard by remember {mutableStateOf(false)}
    if(discard)Confirm(uiText("放弃更改"),uiText("编辑内容尚未保存。"),{discard=false}){dirty=false;tool=""}
    if(tool!="" && session!=null) Sheet(tool,{if(dirty)discard=true else tool=""},guarded=dirty) {
        Feedback(a)
        when(tool) {
            uiText("会话工具") -> {
                Wrap { listOf(uiText("审核"),uiText("转发"),uiText("项目文件"),uiText("自动续跑"),uiText("检查点"),uiText("目标"),uiText("计划"),uiText("终端"),uiText("项目 Git"),uiText("查看差异 / 行内评论"),uiText("分享会话")).forEach { label->Act(label){tool=label} } }
                Note(session.s("cwd"))
            }
            uiText("自动续跑") -> {
                Status(resume)
                Feedback(resumeActions)
                if(session?.s("runtime")=="codex") Note(bilingual(
                    "额度耗尽后暂停。原账号恢复或你在同一设备切换到有额度的 Codex 账号后，核实通过会在原会话继续。",
                    "After a limit, resume this conversation when the account recovers or you sign in to another verified Codex account with quota on this device."
                ),dim)
                if(session?.s("runtime")=="claude") Note(bilingual(
                    "检测到原账号额度恢复后，Claude Code 会在原会话继续。",
                    "Claude Code resumes this conversation when the original account's quota recovers."
                ),dim)
                if(session?.s("runtime")=="dsh") Note(bilingual(
                    "确认原账号余额恢复后，DeepSeek Harness 会在原会话继续。",
                    "DeepSeek Harness resumes this conversation when the original account's balance recovers."
                ),dim)
                resume.data?.let { data ->
                    if(!data.optBoolean("available")){
                        Note(data.s("reason").ifBlank {bilingual("当前会话暂不可续跑","Auto resume unavailable")},dim)
                    }else{
                        val enabled=data.optBoolean("enabled")
                        if(enabled)when(data.optJSONObject("pending")?.s("state")){
                            "waiting" -> Note(if(session?.s("runtime")=="dsh")bilingual("余额不足","Insufficient balance")
                                else bilingual("等待可用额度","Waiting for quota"),dim)
                            "claimed" -> Note(bilingual("正在核实","Checking quota"),dim)
                            "sending" -> Note(bilingual("正在投递","Sending"),dim)
                            "sent" -> Note(bilingual("续跑消息已投递","Continuation sent"),dim)
                            "unknown" -> Note(bilingual("投递结果待核查，已停止自动重发","Delivery unconfirmed. Automatic retries stopped."),dim)
                            "expired" -> Note(bilingual("等待已过期","Wait expired"),dim)
                            "capped" -> Note(bilingual("已达续跑上限","Resume limit reached"),dim)
                            "cancelled" -> Note(bilingual("已取消","Cancelled"),dim)
                            "unsupported" -> Note(bilingual("暂不支持","Unsupported"),dim)
                        }
                        Act(if(enabled)uiText("关闭自动续跑") else uiText("开启自动续跑"),
                            enabled=!resumeActions.busy && data.has("enabled"),click=::toggleResume)
                    }
                }
            }
            uiText("项目文件") -> Files(session,insert={ref->
                draft=listOf(draft.trimEnd(),"@$ref ").filter {it.isNotEmpty()}.joinToString(" ")
                tool=""
            }){dirty=it}
            uiText("全部技能") -> {
                Status(skills)
                Status(skillSettings)
                ChatSkills(installed,skills.data!=null,::insertSkill) { tool=uiText("技能管理") }
                if(cid.isBlank() || runtime.isBlank())Note(uiText("暂无已安装技能"))
            }
            uiText("技能管理") -> {
                val device=obj("id" to cid,"name" to session.s("connectorName").ifBlank { cid })
                val target=Instance(device,obj("runtimeId" to runtime,"runtimeType" to session.runtime))
                if(cid.isNotBlank() && runtime.isNotBlank()) ManageSkills(target,skills) else Note(uiText("暂无已安装技能"))
            }
            uiText("终端") -> Terminal(session)
            uiText("项目 Git") -> Git(session.s("projectId"))
            uiText("查看差异 / 行内评论") -> InlineComments(path){dirty=it}
            uiText("目标"),uiText("计划"),uiText("目标模式"),uiText("计划模式") -> Plan(path,tool==uiText("目标") || tool==uiText("目标模式"))
            uiText("分享会话"),uiText("分享回复") -> {
                val partial=tool==uiText("分享回复")
                val ids=if(partial)replyIds.toList() else emptyList()
                if(partial && ids.isEmpty())return@Sheet
                val ctx=LocalContext.current
                Note(if(partial)uiText("仅分享这条 AI 回复和会话基本信息，请确认不含敏感信息。") else uiText("持有链接的人可查看整个会话。请确认不含敏感信息。"))
                Act(uiText("创建分享链接"),enabled=!a.busy){a.run {
                    val result=call("$path/shares","POST",shareItems(ids))
                    val send=android.content.Intent(android.content.Intent.ACTION_SEND).setType("text/plain")
                        .putExtra(android.content.Intent.EXTRA_TEXT,result.getString("shareUrl"))
                    ctx.startActivity(android.content.Intent.createChooser(send,uiText("分享会话")))
                }}
            }
            uiText("检查点") -> Checkpoints(path)
            uiText("审核"),uiText("转发") -> Review(session,tool==uiText("审核"),nav)
            uiText("模型与思考强度") -> {
                val catalog=load("$path/runtime/catalogs/model")
                Status(catalog)
                Act(uiText("刷新")){catalog.refresh()}
                catalog.data?.optJSONObject("catalog")?.let { data ->
                    val active=r.data?.optJSONObject("state")?.optJSONObject("selections")?.s("model").orEmpty()
                    var selected by remember(active){mutableStateOf<Selection?>(null)}
                    val models=data.options()
                    val current=models.firstNotNullOfOrNull {m->
                        val effort=m.efforts().find {it.s("selectionId")==active}
                        if(active.isNotBlank() && (effort!=null || m.s("selectionId")==active || m.id==active))
                            m.pick(effort?.id.orEmpty()) else null
                    }
                    ModelChoice(models,selected ?: current){selected=it}
                    Act(uiText("保存"),true,selected?.id?.isNotBlank()==true && !a.busy){
                        val key=selected!!.id
                        a.run {
                            call("$path/runtime/selections","PATCH",obj("selections" to obj("model" to key)))
                            tool="";r.refresh()
                        }
                    }
                }
            }
        }
    }
}
@Composable internal fun Attach(path:String,a:Actions,add:(List<J>)->Unit) {
    val pick=rememberAttachmentPicker(path,a,add)
    Act("＋",enabled=!a.busy,click=pick)
}
@Composable internal fun rememberAttachmentPicker(path:String,a:Actions,add:(List<J>)->Unit):()->Unit {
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
                        require(buffer.size()+read<=16*1024*1024){uiText("请选择 16 MB 以内的附件")}
                        buffer.write(block,0,read)
                    }
                    buffer.toByteArray()
                }
                api.client.postMultipart(api.host,"$path/attachments",listOf(UploadFilePart(name,resolver.getType(uri) ?: "application/octet-stream",bytes)),api.token())
            }
            add(result.rows("attachments"))
        }
    }
    return {picker.launch(arrayOf("*/*"))}
}
@Composable private fun Review(session:J,review:Boolean,nav:Navigation) {
    val path="/sessions/"+session.id.enc()+"/review-loop"
    val state=load(if(review)path else "",10000)
    val a=actions()
    val eligible=state.data?.rows("reviewers").orEmpty().map {it.rid}.toSet()
    val instances=inventory().filter {it.device.id==session.cid && it.runtime.rid!=session.rid && (!review || it.runtime.rid in eligible)}
    var selected by remember {mutableStateOf("")}
    val target=instances.find {it.key==selected}
    var instruction by rememberSaveable {mutableStateOf("")}
    val op=rememberSaveable(selected,instruction){operation()}
    var model by remember(selected){mutableStateOf<Selection?>(null)}
    val reviewer=target?.let {obj("runtime" to it.runtime.runtime,"runtimeId" to it.runtime.rid,"selections" to obj("model" to model?.id))}
    Status(state);Feedback(a)
    if(instances.isEmpty() && (!review || state.data!=null)) Note(uiText("当前设备没有其他可用的 AI，请先检查设备与模型连接。"))
    AgentCards(instances,selected){selected=it.key}
    target?.let {i->
        val catalog=load(i.path+"/catalogs/model")
        Status(catalog)
        catalog.data?.optJSONObject("catalog")?.let {ModelChoice(it.options(),model){v->model=v}}
    }
    if(review) {
        val loop=state.data?.optJSONObject("loop")
        val enabled=loop?.optBoolean("enabled")==true
        val start=loop==null || loop.s("outcome")=="pass" || loop.s("pauseReason")=="interruption_cancelled"
        var rounds by rememberSaveable {mutableStateOf("3")}
        var exchanges by rememberSaveable {mutableStateOf("3")}
        var timeout by rememberSaveable {mutableStateOf("300")}
        var decision by rememberSaveable {mutableStateOf("")}
        val validated=instruction.isNotBlank() && instruction.length<=2000 && (timeout.toIntOrNull() ?: 0) in 1..600
        val tests=JSONArray(listOf(obj("command" to instruction,"timeoutSeconds" to timeout.toIntOrNull())))
        val batch=rememberSaveable(op,model?.id,rounds,exchanges,timeout,decision,loop?.s("stage"),loop?.s("state")){operation()}
        Note(if(loop?.s("outcome")=="pass")bilingual("通过（未合并）","Passed (not merged)")
            else state.data?.optJSONObject("states")?.s(loop?.s("state").orEmpty()).orEmpty().ifBlank{uiText("未开启")})
        if(start || loop?.s("stage")=="awaiting_tests"){
            Field(uiText("测试命令"),instruction){instruction=it}
            Field(bilingual("超时秒数（1–600）","Timeout (1–600 s)"),timeout){timeout=it}
        }
        if(start){
            Field(bilingual("最大轮数（1–10）","Rounds (1–10)"),rounds){rounds=it}
            Field(bilingual("连续自动往返上限（1–10）","Exchanges (1–10)"),exchanges){exchanges=it}
            Act(uiText("开启自动审核"),true,reviewer!=null && validated && !a.busy &&
                (rounds.toIntOrNull() ?: 0) in 1..10 && (exchanges.toIntOrNull() ?: 0) in 1..10) {
                a.run {call(path,"POST",obj("operationId" to batch,"authorization" to "button","tests" to tests,
                    "maxRounds" to rounds.toInt(),"maxExchanges" to exchanges.toInt(),"reviewer" to reviewer));state.refresh()}
            }
        }
        if(loop!=null) {
            if(!enabled && !start){
                Text(loop.s("question"))
                Field(bilingual("争议裁决","Decision"),decision,3){decision=it}
            }
            val controls=buildList {
                if(enabled) add("stop" to uiText("停止自动审核"))
                if(enabled && loop.s("stage")=="awaiting_tests")add("confirm_tests" to uiText("确认测试并开始"))
                if(!enabled && !start){
                    add("resume" to uiText("明确继续本次审核"))
                    add("decide" to bilingual("提交裁决并继续","Submit decision and resume"))
                    if(loop.optJSONObject("reviewer")?.s("runtime")=="dsh")add("upgrade" to bilingual("换更强一家继续","Upgrade reviewer"))
                }
                if(loop.optJSONObject("interruption")!=null)add("replace" to uiText("从当前轮换人继续"))
            }
            Wrap {
                controls.forEach { (type,label) ->
                    val switch=type=="upgrade" || type=="replace"
                    val controlId=rememberSaveable(batch,type){operation()}
                    Act(label,enabled=!a.busy && (!switch || reviewer!=null) && (type!="upgrade" || reviewer?.runtime!="dsh") &&
                        (type!="decide" || decision.isNotBlank() && decision.length<=8000) && (type!="confirm_tests" || validated)){
                        a.run {call("$path/control","POST",obj("operationId" to controlId,"action" to type,
                            "decision" to decision.takeIf {type=="decide"},"reviewer" to reviewer.takeIf {switch},
                            "tests" to tests.takeIf {type=="confirm_tests"}));state.refresh()}
                    }
                }
            }
            loop.rows("history").forEach {row->Panel {
                Heading("#"+row.s("round")+" · "+row.optJSONObject("report")?.s("verdict").orEmpty())
                Text(row.s("summary"))
                row.optJSONObject("report")?.rows("findings")?.forEach {item->
                    Note(item.s("file")+":"+item.s("line"));Text(item.s("summary"))
                }
            }}
        }
    } else {
        var transfer by rememberSaveable {mutableIntStateOf(0)}
        val files=remember {mutableStateListOf<J>()}
        val transferId=rememberSaveable(op,transfer,model?.id,files.map {it.s("fileId")}){operation()}
        Segments(listOf(uiText("继续执行"),uiText("审核")),transfer){transfer=it}
        Field(uiText("转发说明"),instruction,3){instruction=it}
        Attach("/sessions/"+session.id.enc(),a){files.addAll(it)}
        files.toList().forEach {file->Act(file.s("name")+" ×"){files.remove(file)}}
        val waiting=session.s("status") in setOf("pending","running","waiting","waiting_approval","stopping","blocked")
        Note(if(waiting)uiText("请等待当前 AI 完成后再转发。") else uiText("转发将创建独立工作区，需在目标任务中点击启动。"))
        Act(uiText("转发"),true,!waiting && reviewer!=null && !a.busy && files.size<=10 && instruction.length<=8000){
            a.run {
                val sent=call("/task-groups/from-session/"+session.id.enc()+"/handoffs","POST",obj("operationId" to transferId,"slot" to 0,"mode" to if(transfer==0)"continue" else "review","target" to reviewer,"instructions" to instruction,"attachments" to JSONArray(files.map {obj("fileId" to it.s("fileId"))})))
                nav.team("t:"+sent.getString("id"))
            }
        }
    }
}
@Composable private fun Checkpoints(path:String) {
    val r=load("$path/checkpoints")
    val a=actions()
    var chosen by remember {mutableStateOf("")}
    Status(r);Feedback(a)
    var name by remember {mutableStateOf("")}
    var deleting by remember {mutableStateOf<J?>(null)}
    Field(uiText("检查点名称"),name){name=it}
    Act(uiText("创建检查点"),true,!a.busy){a.run {
        call("$path/checkpoints","POST",obj("name" to name.trim().ifBlank {null},"operationId" to operation()))
        name="";r.refresh()
    }}
    deleting?.let { c->Confirm(uiText("删除检查点"),c.s("name","createdAt"),{deleting=null}){a.run {
        call("$path/checkpoints/"+c.id.enc(),"DELETE",J());r.refresh()
    }} }
    r.data?.rows("checkpoints")?.forEach { c ->
        Panel {
            var label by remember(c.id){mutableStateOf(c.s("name"))}
            Field(uiText("名称"),label){label=it}
            Note(c.s("createdAt").localTime()+" · "+c.s("bytes")+" B")
            Wrap {
                Act(uiText("重命名"),enabled=!a.busy && label.isNotBlank() && label!=c.s("name")){
                    a.run {call("$path/checkpoints/"+c.id.enc(),"PATCH",obj("name" to label.trim()));r.refresh()}
                }
                Act(uiText("恢复"),enabled=!a.busy){chosen=c.id}
                Act(uiText("删除"),danger=true,enabled=!a.busy){deleting=c}
            }
        }
    }
    if(chosen!="") {
        val id=chosen
        Confirm(uiText("恢复检查点"),uiText("会更改项目工作区，确认继续？"),{chosen=""}){a.run {
            call("$path/checkpoints/"+id.enc()+"/restore","POST",obj("operationId" to operation()));r.refresh()
        }}
    }
}
