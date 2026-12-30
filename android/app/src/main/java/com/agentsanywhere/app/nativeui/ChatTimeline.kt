package com.agentsanywhere.app.nativeui

import androidx.compose.foundation.*
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.material3.*
import androidx.compose.runtime.*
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
internal data class ChatTimeline(val rows:List<J>,val times:Map<String,ReplyClock>,val actions:Map<String,ReplyActions>)

private fun J.time(field:String):Long? {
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

// Keep timeline offsets in the original list. Only the presentation layer consumes metadata.
internal fun chatTimeline(items:List<J>,running:Boolean):ChatTimeline {
    val rows=mutableListOf<J>()
    val times=mutableMapOf<String,ReplyClock>()
    val buttons=mutableMapOf<String,ReplyActions>()
    val replies=mutableListOf<J>()
    var clock:J?=null
    var awaitingEcho=true
    fun finish(live:Boolean){
        val reply=replies.lastOrNull() ?: return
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
        if(type in listOf("marker","system") && (body.s("kind")=="turn_timing" || source?.s("itemType")=="turn_timing")){
            val priorEnd=replies.lastOrNull()?.time("completedAt")
            val start=body.time("startedAt")
            if(replies.isNotEmpty() && (clock!=null && clock.id!=item.id || priorEnd!=null && start!=null && start>priorEnd)){
                finish(false)
                replies.clear()
                awaitingEcho=true
            }
            clock=item
            continue
        }
        if(type=="marker" && item.s("status")=="done" && body.s("kind") in listOf("","marker") &&
            body.keys().asSequence().none {it!="kind" && body.s(it)!=""})continue
        if(type=="message"){
            val role=item.s("role")
            if(source?.s("runtime")=="claude" &&
                (role=="assistant" && text=="No response requested." ||
                role=="user" && text in listOf("[Request interrupted by user]","[Request interrupted by user for tool use]")))continue
            if(role=="user"){
                finish(false)
                if(!awaitingEcho || replies.isNotEmpty())clock=null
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
    return ChatTimeline(rows,times,buttons)
}

internal val chatMuted @Composable get()=if(ink.red<.5f)Color(0xff82837e) else Color(0xffa1a1a1)
internal val chatSecondary @Composable get()=if(ink.red<.5f)Color(0xfff0f0ee) else Color(0xff262626)
@Composable private fun ReplyHeading(name:String, clock:ReplyClock?) {
    val label=if(clock==null) name else {
        val end=clock.end ?: produceState(System.currentTimeMillis(),clock.start) {
            while(true){
                value=System.currentTimeMillis()
                delay(1000)
            }
        }.value
        name+" · "+bilingual("用时 ","Elapsed ")+elapsed(end-clock.start)
    }
    // One text layout keeps Latin names and CJK timing labels on the same baseline.
    Text(label,color=chatMuted,fontSize=12.sp,letterSpacing=0.sp,lineHeight=15.6.sp)
}

@Composable internal fun MessageRow(item:J,session:J,path:String,clock:ReplyClock?) {
    val body=item.optJSONObject("content") ?: J()
    val text=body.bodyText()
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
        if(assistant)Box(Modifier.padding(top=2.dp).size(28.dp).background(paper,CircleShape)
            .border(1.dp,line,CircleShape),contentAlignment=Alignment.Center){Mark(session.runtime,17)}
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
