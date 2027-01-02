package com.agentsanywhere.app.nativeui

import androidx.compose.foundation.*
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.selection.toggleable
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.*
import androidx.compose.ui.graphics.*
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.semantics.*
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

internal enum class ChatGlyph { Back, Copy, Share, Folder, Sliders, Plus, Send, Check, Forward, Stop, Bolt, Search, Terminal, Images }

@Composable internal fun ChatIcon(glyph:ChatGlyph,tint:Color=chatMuted) {
    Canvas(Modifier.size(16.dp)) {
        val u=size.width/24f
        val stroke=Stroke(2*u,cap=StrokeCap.Round,join=StrokeJoin.Round)
        fun path(vararg xy:Int){
            val p=Path().apply {
                moveTo(xy[0]*u,xy[1]*u)
                for(i in 2 until xy.size step 2)lineTo(xy[i]*u,xy[i+1]*u)
            }
            drawPath(p,tint,style=stroke)
        }
        when(glyph){
            ChatGlyph.Copy->{
                drawRoundRect(tint,Offset(8*u,8*u),Size(14*u,14*u),CornerRadius(2*u),style=stroke)
                path(5,16,3,16,2,15,2,4,4,2,15,2,16,3,16,5)
            }
            ChatGlyph.Share->{path(12,4,5,4,3,6,3,19,5,21,18,21,20,19,20,12);path(11,13,21,3);path(15,3,21,3,21,9)}
            ChatGlyph.Back->{path(20,12,4,12);path(11,5,4,12,11,19)}
            ChatGlyph.Folder->path(2,6,4,4,10,4,13,7,20,7,22,9,22,18,20,20,4,20,2,18,2,6)
            ChatGlyph.Sliders->{path(12,2,12,9);path(12,15,12,22);drawCircle(tint,3*u,style=stroke)}
            ChatGlyph.Plus->{path(4,12,20,12);path(12,4,12,20)}
            ChatGlyph.Send->{path(12,20,12,4);path(5,11,12,4,19,11)}
            ChatGlyph.Check->path(4,12,10,18,21,6)
            ChatGlyph.Forward->{path(9,4,4,9,9,14);path(4,9,14,9,18,10,20,13,20,19)}
            ChatGlyph.Stop->drawRoundRect(tint,Offset(5*u,5*u),Size(14*u,14*u),CornerRadius(2*u))
            ChatGlyph.Bolt->path(14,2,4,14,11,14,10,22,20,10,13,10,14,2)
            ChatGlyph.Images->{
                drawRoundRect(tint,Offset(6*u,3*u),Size(15*u,15*u),CornerRadius(3*u),style=stroke)
                path(2,7,2,19,4,22,16,22);path(7,15,11,11,15,15,17,13,20,16)
                drawCircle(tint,1.3f*u,Offset(16*u,8*u))
            }
            ChatGlyph.Terminal->{
                drawRoundRect(tint,Offset(2*u,3*u),Size(20*u,18*u),CornerRadius(4*u),style=stroke)
                path(6,9,9,12,6,15);path(12,15,17,15)
            }
            ChatGlyph.Search->{drawCircle(tint,7*u,Offset(10*u,10*u),style=stroke);path(15,15,21,21)}
        }
    }
}

@Composable internal fun ChatButton(glyph:ChatGlyph,label:String,filled:Boolean=false,outlined:Boolean=false,
    enabled:Boolean=true,onClick:()->Unit){
    val shape=if(outlined || filled)CircleShape else RoundedCornerShape(8.dp)
    Box(Modifier.size(32.dp).clip(shape).then(when {
        filled->Modifier.background(if(enabled)ink else ink.copy(alpha=.45f))
        outlined->Modifier.border(1.dp,line,shape)
        else->Modifier
    }).clickable(enabled=enabled,role=Role.Button,onClick=onClick)
        .semantics {contentDescription=label},contentAlignment=Alignment.Center){
        ChatIcon(glyph,if(filled)paper else chatMuted)
    }
}

@Composable private fun ChatChip(label:String,glyph:ChatGlyph,click:()->Unit){
    Row(Modifier.heightIn(min=32.dp).border(1.dp,line,RoundedCornerShape(12.dp))
        .clickable(role=Role.Button,onClick=click).padding(horizontal=8.dp),
        horizontalArrangement=Arrangement.spacedBy(3.dp),verticalAlignment=Alignment.CenterVertically){
        ChatIcon(glyph,ink)
        Text(label,fontSize=13.sp,color=ink,maxLines=1)
    }
}

internal fun resumeStatusLabel(status:String, data:J?):String? {
    if(status !in setOf("idle","limited","error","stalled","suspected_stuck"))return null
    if(data?.optBoolean("enabled")!=true || !data.optBoolean("available"))return null
    val pending=data.optJSONObject("pending") ?: return null
    return when(pending.s("state")){
        "waiting","claimed" -> if(pending.s("type")=="balance") bilingual("余额不足","Insufficient balance")
            else bilingual("等待额度恢复","Waiting for quota")
        "sending" -> bilingual("正在续跑","Resuming")
        else -> null
    }
}

@Composable internal fun ChatHeader(
    session:J, status:String, resume:Resource, resumeActions:Actions, toggleResume:()->Unit,
    back:()->Unit, tool:(String)->Unit,
){
    val projects=load("/projects")
    val devices=load("/connectors")
    val project=projects.data?.rows("projects")?.find {it.id==session.s("projectId")}
    val device=devices.data?.rows("connectors")?.find {it.id==session.cid}
    val available=resume.data?.optBoolean("available")==true
    val active=available && resume.data?.optBoolean("enabled")==true
    val recovery=resumeStatusLabel(status,resume.data.takeIf {resume.error.isEmpty()})
    Column(Modifier.fillMaxWidth().background(paper).padding(horizontal=8.dp,vertical=9.dp)){
        Row(Modifier.fillMaxWidth(),verticalAlignment=Alignment.CenterVertically,horizontalArrangement=Arrangement.spacedBy(4.dp)){
            ChatButton(ChatGlyph.Back,uiText("返回"),onClick=back)
            var expanded by remember(session.id){mutableStateOf(false)}
            Text(session.s("title").ifBlank {uiText("新会话")},Modifier.weight(1f).clickable {expanded=!expanded},
                color=ink,fontWeight=FontWeight.SemiBold,fontSize=16.sp,lineHeight=21.sp,maxLines=if(expanded)6 else 2,overflow=TextOverflow.Ellipsis)
            ChatButton(ChatGlyph.Sliders,uiText("会话工具")){tool(uiText("会话工具"))}
        }
        Row(Modifier.fillMaxWidth().padding(horizontal=6.dp,vertical=4.dp),verticalAlignment=Alignment.CenterVertically,
            horizontalArrangement=Arrangement.spacedBy(6.dp)){
            Text(recovery ?: if(status=="running")bilingual("运行中","Running") else stateLabel(status),fontSize=12.sp, color=when {
                recovery!=null -> Color(0xff23689e)
                status=="running" -> green
                status in setOf("stalled","suspected_stuck") -> Color(0xff9a6a08)
                else -> chatMuted
            })
            Text(listOf(session.s("runtimeName").ifBlank {aiName(session.runtime)},
                project?.s("name").orEmpty().ifBlank {session.s("projectName")},
                device?.s("name","displayName").orEmpty().ifBlank {session.s("connectorName")})
                .filter {it.isNotBlank()}.joinToString(" · "),fontSize=12.sp,lineHeight=16.sp,color=chatMuted,
                maxLines=1,overflow=TextOverflow.Ellipsis)
        }
        Row(Modifier.fillMaxWidth().padding(horizontal=4.dp),verticalAlignment=Alignment.CenterVertically,
            horizontalArrangement=Arrangement.spacedBy(6.dp)){
            Row(Modifier.weight(1f),verticalAlignment=Alignment.CenterVertically,horizontalArrangement=Arrangement.spacedBy(8.dp)){
                Text(uiText("自动续跑"),Modifier.weight(1f,fill=false).clickable {tool(uiText("自动续跑"))},fontSize=13.sp,color=ink)
                Box(Modifier.size(32.dp,18.dp).clip(CircleShape).background(if(active)blue else chatSecondary)
                    .toggleable(value=active,enabled=available && !resumeActions.busy,role=Role.Switch){
                        toggleResume()
                    }.semantics {contentDescription=uiText("自动续跑")}.padding(2.dp),
                    contentAlignment=if(active)Alignment.CenterEnd else Alignment.CenterStart) {
                    Box(Modifier.size(14.dp).background(Color.White,CircleShape))
                }
            }
            ChatChip(uiText("审核"),ChatGlyph.Check){tool(uiText("审核"))}
            ChatChip(uiText("转发"),ChatGlyph.Forward){tool(uiText("转发"))}
        }
        Feedback(resumeActions)
    }
    HorizontalDivider(color=line)
}

@Composable internal fun ChatComposer(path:String,actions:Actions,draft:String,update:(String)->Unit,
    add:(List<J>)->Unit,model:String,tool:(String)->Unit,showStop:Boolean,canSend:Boolean,
    installed:List<J>,insertSkill:(String)->Unit,
    permissions:List<PermissionChoice>,canChangePermission:Boolean,onPermission:(String)->Unit,
    stop:()->Unit,send:()->Unit){
    Surface(Modifier.fillMaxWidth().padding(10.dp),color=paper,shape=RoundedCornerShape(14.dp),
        border=BorderStroke(1.dp,line),shadowElevation=1.dp){
        Column(Modifier.padding(horizontal=14.dp,vertical=12.dp),verticalArrangement=Arrangement.spacedBy(8.dp)){
            BasicTextField(draft,update,Modifier.fillMaxWidth().heightIn(min=44.dp).padding(horizontal=4.dp,vertical=4.dp),
                textStyle=TextStyle(color=ink,fontSize=14.sp,lineHeight=20.sp),maxLines=5,cursorBrush=SolidColor(ink),
                decorationBox={field->
                    Box {
                        if(draft.isEmpty())Text(uiText("给 AI 发消息"),fontSize=14.sp,lineHeight=20.sp,color=chatMuted)
                        field()
                    }
                })
            Row(Modifier.fillMaxWidth(),verticalAlignment=Alignment.CenterVertically,horizontalArrangement=Arrangement.spacedBy(6.dp)){
                val pick=rememberAttachmentPicker(path,actions,add)
                ComposerMenu(!actions.busy,installed,pick,insertSkill,tool)
                Row(Modifier.weight(1f),verticalAlignment=Alignment.CenterVertically,
                    horizontalArrangement=Arrangement.spacedBy(6.dp)){
                    Row(Modifier.weight(1f,fill=false).clickable {tool(uiText("模型与思考强度"))}.heightIn(min=32.dp),
                        verticalAlignment=Alignment.CenterVertically,horizontalArrangement=Arrangement.spacedBy(3.dp)){
                        ChatIcon(ChatGlyph.Bolt)
                        Text(model.ifBlank {bilingual("默认模型","Runtime default")}+" ▾",fontSize=12.sp,
                            lineHeight=16.sp,maxLines=1,overflow=TextOverflow.Ellipsis,color=ink)
                    }
                    PermissionMenu(permissions,canChangePermission && !actions.busy,onPermission)
                }
                if(showStop)ChatButton(ChatGlyph.Stop,uiText("停止"),filled=true,enabled=!actions.busy,onClick=stop)
                else ChatButton(ChatGlyph.Send,uiText("发送"),filled=true,enabled=canSend,onClick=send)
            }
        }
    }
}
