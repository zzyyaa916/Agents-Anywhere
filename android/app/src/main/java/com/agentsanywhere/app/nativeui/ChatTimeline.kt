package com.agentsanywhere.app.nativeui

import androidx.compose.animation.core.*
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.foundation.*
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import kotlinx.coroutines.delay
import java.time.Instant
import java.util.Locale

internal data class ReplyClock(val start:Long,val end:Long?)
internal data class ReplyActions(val ids:List<String>, val text:String)
internal data class ChatTimeline(val rows:List<J>,val times:Map<String,ReplyClock>,val actions:Map<String,ReplyActions>,
    val activity:Map<String,List<J>>,val liveStart:Long?,val liveReplyId:String?)

internal fun J.time(field:String):Long? {
    val raw=s(field)
    return (raw.toLongOrNull() ?: runCatching {Instant.parse(raw).toEpochMilli()}.getOrNull())?.takeIf {it>=0}
}

internal fun elapsed(ms:Long):String {
    val s=ms.coerceAtLeast(0)/1000
    return if(s<3600) String.format(Locale.ROOT,"%02d:%02d",s/60,s%60)
    else String.format(Locale.ROOT,"%d:%02d:%02d",s/3600,s/60%60,s%60)
}

private fun J.bodyText()=s("text","content","message","rawText")
private fun J.turnKey()=optJSONObject("source")?.s("turnId").orEmpty().ifEmpty {optJSONObject("content")?.s("turnId").orEmpty()}

internal fun timingRows(items:List<J>,prior:J?):List<J>{
    val first=items.firstOrNull() ?: return items
    if(prior==null || prior.id.isBlank())return items
    val start=prior.time("startedAt") ?: return items
    val end=prior.time("completedAt")
    if(!prior.isNull("completedAt") && (end==null || end<start))return items
    val marker=obj("id" to prior.id,"type" to "system","content" to
        obj("kind" to "turn_timing","startedAt" to start,"completedAt" to end))
    val i=items.indexOfFirst {it.id==prior.id}
    if(i>=0){
        val old=items[i].optJSONObject("content") ?: return items
        if(old.s("kind")!="turn_timing" || end==null || !old.isNull("completedAt"))return items
        return items.toMutableList().apply {set(i,marker)}
    }
    if(prior.optLong("orderSeq",Long.MAX_VALUE)>=first.optLong("orderSeq",Long.MIN_VALUE))return items
    if(end!=null && (first.time("createdAt") ?: 0)>end)return items
    return listOf(marker)+items
}

// The platform can resume without a user echo. A later delivery receipt may
// arrive after the first native reply and must not split that turn again.
internal fun J.isResumeStart():Boolean {
    val body=optJSONObject("content") ?: return false
    return s("type")=="system" && body.s("code")=="auto_resume" && body.s("state")=="sending"
}

// Keep timeline offsets in the original list. Only the presentation layer consumes metadata.
internal fun chatTimeline(items:List<J>,running:Boolean):ChatTimeline {
    val rows=mutableListOf<J>()
    val times=mutableMapOf<String,ReplyClock>()
    val buttons=mutableMapOf<String,ReplyActions>()
    val replies=mutableListOf<J>()
    val activity=mutableMapOf<String,MutableList<J>>()
    var group:String?=null
    var groupKind:ActivityKind?=null
    var clock:J?=null
    var awaitingEcho=true
    fun finish(live:Boolean){
        val reply=replies.lastOrNull()
        if(reply==null){
            val record=clock ?: return
            val body=record.optJSONObject("content") ?: return
            val start=body.time("startedAt") ?: return
            val end=body.time("completedAt") ?: return
            if(body.optBoolean("interrupted") && end>=start){
                rows.add(record)
                times[record.id]=ReplyClock(start,end)
            }
            return
        }
        if(!live) buttons[rows.last().id]=ReplyActions(replies.map {it.id},replies.map {
            it.optJSONObject("content")?.bodyText().orEmpty().trim()
        }.filter {it.isNotEmpty()}.joinToString("\n\n"))
        val record=clock ?: return
        if(record.turnKey()!="" && reply.turnKey()!="" && record.turnKey()!=reply.turnKey())return
        val body=record.optJSONObject("content") ?: return
        val start=body.time("startedAt") ?: return
        val end=body.time("completedAt")
        if(end!=null && end>=start || end==null && live && body.isNull("completedAt"))
            times[reply.id]=ReplyClock(start,end)
    }
    for(item in items){
        val body=item.optJSONObject("content") ?: J()
        val source=item.optJSONObject("source")
        val type=item.s("type")
        val text=body.bodyText().trim()
        if(item.isResumeStart()){
            finish(false)
            replies.clear()
            clock=null
            awaitingEcho=true
            group=null
            groupKind=null
        }
        if(type in listOf("marker","system") && (body.s("kind")=="turn_timing" || source?.s("itemType")=="turn_timing")){
            group=null
            val priorEnd=replies.lastOrNull()?.time("completedAt")
            val start=body.time("startedAt")
            if(clock!=null && clock.id!=item.id || priorEnd!=null && start!=null && start>priorEnd){
                finish(false)
                replies.clear()
                awaitingEcho=true
            }
            clock=item
            continue
        }
        if(type=="marker" && item.s("status")=="done" && body.s("kind") in listOf("","marker") &&
            body.keys().asSequence().none {it!="kind" && body.s(it)!=""})continue
        if(item.isActivity()){
            // Break the run on a change of activity, including a return to a previous kind.
            val kind=item.activityKind()
            if(group==null || kind!=null && groupKind!=null && groupKind!=kind){
                group=null
                groupKind=null
            }
            if(kind!=null)groupKind=kind
            val first=group ?: item.id.also {group=it;rows.add(item)}
            activity.getOrPut(first){mutableListOf()}.add(item)
            continue
        }
        group=null
        if(type=="message"){
            val role=item.s("role")
            if(source?.s("runtime")=="claude" &&
                (role=="assistant" && text=="No response requested." ||
                role=="user" && text in listOf("[Request interrupted by user]","[Request interrupted by user for tool use]")))continue
            if(role=="user"){
                val marker=clock?.optJSONObject("content")
                val start=marker?.time("startedAt")
                val end=marker?.time("completedAt")
                val at=item.time("createdAt")
                val supplement=!awaitingEcho && start!=null && (
                    end==null && running && marker.isNull("completedAt") ||
                    end!=null && at!=null && at in start..end)
                if(supplement){ rows.add(item);continue }
                if(!awaitingEcho || replies.isNotEmpty()){
                    finish(false)
                    clock=null
                }
                replies.clear()
                awaitingEcho=false
            }else if(role=="assistant"){
                if(text.isEmpty() && body.rows("attachments").isEmpty())continue
                replies.add(item)
                awaitingEcho=false
            }
        }
        rows.add(item)
    }
    finish(running)
    val liveStart=clock?.optJSONObject("content")?.takeIf { running && it.isNull("completedAt") }?.time("startedAt")
    val liveReply=replies.lastOrNull()?.takeIf { running && times[it.id]?.end==null }
    return ChatTimeline(rows,times,buttons,activity,liveStart,liveReply?.id)
}

internal val chatMuted @Composable get()=if(ink.red<.5f)Color(0xff82837e) else Color(0xffa1a1a1)
internal val chatSecondary @Composable get()=if(ink.red<.5f)Color(0xfff0f0ee) else Color(0xff262626)
private fun J.isReasoning()=optJSONObject("content")?.s("kind")=="reasoning" ||
    optJSONObject("source")?.s("itemType")=="reasoning"
private fun J.isActivity():Boolean {
    val kind=optJSONObject("content")?.s("kind")
    return when(s("type")){
        "tool"->true
        "system","marker"->isReasoning() || kind=="command" || isImageView()
        "artifact"->kind!="diff"
        else->false
    }
}
internal fun J.arguments():J? = optJSONObject("input") ?: optJSONObject("arguments")
    ?: ((opt("input") ?: opt("arguments")) as? String)?.let { runCatching { J(it) }.getOrNull() }

internal fun J.isCommand():Boolean {
    val body=optJSONObject("content") ?: return false
    return !isReasoning() && (body.s("kind")=="command" || optJSONObject("source")?.s("itemType")=="commandExecution" ||
        body.s("tool","toolName","name","function").lowercase(Locale.ROOT) in
            setOf("bash","shell","exec_command","shell_command","powershell","pwsh","run_command"))
}

private enum class ActivityKind { Command, Image, Tool }

internal fun J.isImageView():Boolean {
    val body=optJSONObject("content") ?: return false
    val source=optJSONObject("source")
    val tool=body.s("tool","toolName","name","function").lowercase(Locale.ROOT)
    if(tool in setOf("read","read_file")){
        val path=body.s("path").ifBlank {body.arguments()?.s("path","file_path").orEmpty()}
        if(path.substringAfterLast('.',"").lowercase(Locale.ROOT) in imageExtensions)return true
    }
    return body.s("kind") in setOf("image","image_view","imageView") ||
        source?.s("rawType","itemType")=="imageView" || tool in setOf("view_image","image_view")
}

private fun J.activityKind()=when{
    isReasoning()->null
    isImageView()->ActivityKind.Image
    isCommand()->ActivityKind.Command
    else->ActivityKind.Tool
}

internal fun activityLabel(items:List<J>,live:Boolean=false):String {
    val commands=items.count {it.isCommand()}
    val images=items.count {it.isImageView()}
    val tools=items.count {!it.isReasoning()}-commands-images
    val active=live && items.any {!it.isReasoning() && !it.failedCommand() && it.s("status") in listOf("pending","running")}
    return listOfNotNull(
        if(tools>0)if(active)bilingual("正在调用 $tools 次工具","Calling $tools tools")
            else bilingual("调用了 $tools 次工具","$tools tool calls") else null,
        if(commands>0)if(active)bilingual("正在执行 $commands 条命令","Running $commands commands")
            else bilingual("已运行 $commands 条命令","Ran $commands commands") else null,
        if(images>0)if(active)bilingual("正在查看 $images 张图像","Viewing $images images")
            else bilingual("已查看 $images 张图像","Viewed $images images") else null
    ).joinToString(" · ").ifEmpty {bilingual("查看摘要","View summary")}
}

private fun J.commandLine():String {
    for(key in listOf("command","cmd")) {
        when(val value=opt(key)){
            is String -> if(value.isNotBlank())return value
            is org.json.JSONArray -> return (0 until value.length()).mapNotNull {value.opt(it) as? String}.joinToString(" ")
        }
    }
    return ""
}

internal fun J.failedCommand()=s("status")=="failed" || optJSONObject("content")?.optBoolean("isError")==true ||
    (isCommand() && (optJSONObject("content")?.opt("exitCode") as? Number)?.toInt()?.let {it!=0}==true)

internal fun activityText(item:J):String {
    val body=item.optJSONObject("content") ?: return ""
    if(item.isReasoning()){
        val parts=body.optJSONArray("summaries")
        val summary=(0 until (parts?.length() ?: 0)).mapNotNull {
            when(val value=parts?.opt(it)){ is String->value; is J->value.s("text");else->null }
        }.filter {it.isNotBlank()}.joinToString("\n")
        return summary.ifBlank {body.s("summary","text")}.ifBlank {bilingual("未提供思考摘要","No thinking summary available")}
    }
    if(item.isCommand()){
        val line=body.commandLine().ifBlank {body.arguments()?.commandLine().orEmpty()}.ifBlank {bilingual("命令","Command")}
        val code=(body.opt("exitCode") as? Number)?.toInt()
        val status=when(item.s("status")){
            "cancelled","canceled","interrupted"->bilingual("已中止","Stopped")
            "running"->bilingual("执行中","Running")
            "waiting_approval"->bilingual("等待批准","Awaiting approval")
            "pending"->bilingual("等待执行","Pending")
            else->when{
                item.failedCommand()->bilingual("执行失败","Failed")
                code==0 || item.s("status") in listOf("done","completed")->bilingual("已完成","Completed")
                else->bilingual("状态未知","Unknown status")
            }
        }
        val result=listOf("output","aggregatedOutput","outputText","stdout","result","outputPreview").mapNotNull { body.opt(it) as? String }.firstOrNull {it.isNotBlank()}
        return listOfNotNull(line,status+(code?.let {bilingual(" · 退出码 $it"," · Exit code $it")} ?: ""),
            result,body.opt("stderr") as? String,body.opt("error") as? String).filter {it.isNotBlank()}.distinct().joinToString("\n")
    }
    return body.s("title","label","toolName","tool","name","path","text","description")
        .ifBlank {body.optJSONObject("input")?.s("path","query").orEmpty()}
        .ifBlank {bilingual("工具调用","Tool call")}
}

@Composable internal fun ChatActivity(items:List<J>,live:Boolean,session:J){
    var expanded by rememberSaveable(items.first().id){mutableStateOf(false)}
    val failed=items.any {it.failedCommand()}
    val images=items.filter {it.isImageView()}
    val color=if(failed)red else chatMuted
    Column(Modifier.padding(start=38.dp),verticalArrangement=Arrangement.spacedBy(6.dp)){
        if(live && items.all {it.isReasoning()}){
            ThinkingIndicator(Modifier.clickable {expanded=!expanded})
        }else Row(Modifier.clickable {expanded=!expanded}.padding(vertical=6.dp),
            horizontalArrangement=Arrangement.spacedBy(8.dp),verticalAlignment=Alignment.CenterVertically){
            val glyph=when {
                images.isNotEmpty()->ChatGlyph.Images
                items.any {it.isCommand()}->ChatGlyph.Terminal
                else->ChatGlyph.Sliders
            }
            ChatIcon(glyph,color)
            Text(activityLabel(items,live)+(if(failed)bilingual(" · 有失败"," · Failed") else ""),fontSize=14.sp,color=color)
            if(images.isNotEmpty())Text(if(expanded)"⌃" else "⌄",color=color)
        }
        if(expanded && images.isNotEmpty()) {
            ViewedImages(session,images)
            items.filter {it.isReasoning()}.forEach { Note(activityText(it)) }
        }else if(expanded)Panel {
            items.forEachIndexed { i,item ->
                SelectionContainer {Text("${i+1}. "+activityText(item),
                    Modifier.heightIn(max=280.dp).verticalScroll(rememberScrollState()),
                    fontSize=12.sp,lineHeight=18.sp,color=if(item.failedCommand())red else dim)}
            }
        }
    }
}

@Composable internal fun ThinkingIndicator(modifier:Modifier=Modifier.padding(start=38.dp)){
    val transition=rememberInfiniteTransition(label="thinking")
    val light by transition.animateFloat(.55f,1f,infiniteRepeatable(tween(1100),RepeatMode.Reverse),label="breath")
    Text(bilingual("正在思考","Thinking"),modifier.graphicsLayer { alpha=light },
        fontSize=14.sp,color=chatMuted)
}

@Composable private fun ReplyHeading(name:String,clock:ReplyClock?) {
    val label=if(clock==null)name else {
        val end=clock.end ?: run {
            val now by produceState(System.currentTimeMillis(),clock.start) {
                while(true){value=System.currentTimeMillis();delay(250)}
            }
            now
        }
        name+" · "+bilingual("用时 ","Elapsed ")+elapsed(end-clock.start)
    }
    Text(label,color=chatMuted,fontSize=12.sp,letterSpacing=0.sp,lineHeight=15.6.sp)
}

@Composable private fun ChatAvatar(session:J){
    Box(Modifier.padding(top=2.dp).size(28.dp).background(paper,CircleShape)
        .border(1.dp,line,CircleShape),contentAlignment=Alignment.Center){Mark(session.runtime,17)}
}

@Composable internal fun PendingReply(session:J,clock:ReplyClock){
    Row(horizontalArrangement=Arrangement.spacedBy(10.dp),verticalAlignment=Alignment.CenterVertically){
        ChatAvatar(session)
        ReplyHeading(session.s("runtimeName").ifBlank {aiName(session.runtime)},clock)
    }
}

@Composable internal fun MessageRow(item:J,session:J,path:String,clock:ReplyClock?) {
    val body=item.optJSONObject("content") ?: J()
    val text=body.bodyText()
    if(clock!=null && body.s("kind")=="turn_timing"){
        PendingReply(session,clock)
        return
    }
    val user=item.s("role")=="user"
    val assistant=item.s("role")=="assistant"
    val files=body.rows("attachments")
    if(item.s("type")!="message" || (!user && !assistant)){
        val label=body.s("label","title","text","message","summary","description","rawText","name","kind")
        if(label.isNotBlank()){
            var expanded by remember(item.id){mutableStateOf(false)}
            Text(label,Modifier.fillMaxWidth().clickable {expanded=!expanded}.padding(vertical=4.dp),
                color=if(item.s("status")=="failed")red else chatMuted,fontSize=14.sp,lineHeight=22.75.sp,
                maxLines=if(expanded)Int.MAX_VALUE else 2,overflow=TextOverflow.Ellipsis)
        }
        return
    }
    Row(Modifier.fillMaxWidth(),horizontalArrangement=if(user)Arrangement.End else Arrangement.spacedBy(10.dp)){
        if(assistant)ChatAvatar(session)
        Column(if(assistant)Modifier.weight(1f) else Modifier.fillMaxWidth(.88f),
            horizontalAlignment=if(user)Alignment.End else Alignment.Start,
            verticalArrangement=Arrangement.spacedBy(8.dp)){
            if(assistant)ReplyHeading(session.s("runtimeName").ifBlank { aiName(session.runtime) },clock)
            if(user)files.forEach {AttachmentCard(path,it)}
            if(text.isNotBlank()){
                var open by remember(item.id){mutableStateOf(false)}
                var clipped by remember(item.id,text){mutableStateOf(false)}
                val chunks=remember(text){parts(text)}
                val style=LocalTextStyle.current.copy(letterSpacing=0.sp,fontSize=14.sp,lineHeight=22.75.sp,color=ink)
                Column(if(user)Modifier.background(chatSecondary,RoundedCornerShape(18.dp)).padding(horizontal=16.dp,vertical=12.dp)
                    else Modifier.padding(top=2.dp,bottom=4.dp)) {
                    ProvideTextStyle(style){
                        if(chunks.isNotEmpty()) RichReply(chunks)
                        else SelectionContainer {
                            Text(remember(text){replyText(text)},maxLines=if(!user || open)Int.MAX_VALUE else 10,
                                overflow=TextOverflow.Ellipsis,onTextLayout={if(!open)clipped=it.hasVisualOverflow})
                        }
                    }
                    if(user && (open || clipped))Act(if(open)uiText("收起") else uiText("展开")){open=!open}
                }
            }
            if(assistant)files.forEach {AttachmentCard(path,it)}
            if(user && item.s("status")=="failed")Note(uiText("失败"),red)
        }
    }
}
