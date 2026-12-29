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

import androidx.compose.ui.text.font.FontFamily

internal fun commentBatch(drafts:List<J>,id:String=operation()):J {
    require(drafts.size in 1..20 && drafts.distinctBy {it.id}.size==drafts.size)
    require(drafts.all {it.s("body").isNotBlank() && it.s("body").length<=2000 && it.has("anchor")})
    return obj("operationId" to id,"comments" to JSONArray(drafts))
}
internal suspend fun Service.deliverComments(path:String,batch:J):J {
    val prepared=call("$path/inline-comments/prepare","POST",batch).getJSONObject("feedback")
    check(prepared.s("operationId")==batch.s("operationId") && prepared.s("source")=="inline")
    return call("$path/review-feedback","POST",prepared)
}

@Composable internal fun InlineComments(path:String,dirty:(Boolean)->Unit) {
    val state=load("$path/inline-comments")
    val drafts=remember {mutableStateListOf<J>()}
    var pending by remember {mutableStateOf<J?>(null)}
    var anchor by remember {mutableStateOf<J?>(null)}
    var body by remember {mutableStateOf("")}
    var status by remember {mutableStateOf("")}
    val a=actions()
    LaunchedEffect(drafts.size,body,a.busy){dirty(drafts.isNotEmpty() || body!="" || a.busy)}
    val view=state.data
    val frozen=pending!=null || a.busy
    Status(state);Feedback(a)
    Act(uiText("刷新"),enabled=!a.busy){state.refresh()}
    if(view==null)return
    val delivery=view.optBoolean("deliveryAvailable")
    if(!view.optBoolean("available"))Note(view.s("reason").ifBlank{uiText("没有可评论的文本差异")})
    if(!delivery)Note(uiText("发送不可用，请检查会话写入权限和审核状态"),red)
    fun send(batch:J) {
        pending=batch
        a.run {
            val result=deliverComments(path,batch)
            if(result.s("status")=="sent"){
                val sent=batch.rows("comments").map {it.id}.toSet()
                drafts.removeAll {it.id in sent}
                pending=null
                status=uiText("已发送")
                state.refresh()
            }else status=result.s("message").ifBlank{uiText("执行结果待核查")}
        }
    }
    if(status!="")Note(status)
    pending?.let {batch->Act(uiText("重试本批"),enabled=delivery && !a.busy){send(batch)}}
    val files=view.optJSONObject("diff")?.rows("files").orEmpty()
    files.forEach {file->
        key(file.s("path")) {
            var open by remember {mutableStateOf(files.size==1)}
            Act((if(open)"▾ " else "▸ ")+file.s("path")){open=!open}
            if(open){
                val rows=file.rows("rows")
                if(rows.isEmpty())Text(coloredDiff(file.s("patch")),fontFamily=FontFamily.Monospace)
                else androidx.compose.foundation.lazy.LazyColumn(Modifier.fillMaxWidth().heightIn(max=320.dp)) {
                    items(rows.size){index->
                        val row=rows[index]
                        val point=row.optJSONObject("anchor")
                        Column(Modifier.fillMaxWidth().clickable(enabled=point!=null && !frozen && view.optBoolean("available")){
                            anchor=point
                        }.padding(vertical=5.dp)){
                            if(point!=null)Note(point.s("side")+":"+point.s("line")+uiText(" · 评论"))
                            Text(coloredDiff(row.optString("text")),fontFamily=FontFamily.Monospace,fontSize=12.sp)
                        }
                    }
                }
            }
        }
    }
    anchor?.let {at->
        Panel {
            Note(at.s("path")+" · "+at.s("side")+":"+at.s("line"))
            Text(at.s("originalLine"),fontFamily=FontFamily.Monospace)
            Field(uiText("评论正文"),body,3){if(it.length<=2000)body=it}
            Wrap {
                Act(uiText("取消")){body="";anchor=null}
                Act(uiText("加入待发送"),true,body.isNotBlank() && drafts.size<20 && !frozen){
                    drafts.add(obj("id" to operation(),"anchor" to at,"body" to body))
                    body="";anchor=null
                }
            }
        }
    }
    drafts.toList().forEach {item->
        val at=item.getJSONObject("anchor")
        Panel {
            Note(at.s("path")+":"+at.s("line"))
            Text(item.s("body"))
            Wrap {
                Act(uiText("发送"),enabled=delivery && !frozen){send(commentBatch(listOf(item)))}
                Act(uiText("移除"),enabled=!frozen){drafts.remove(item)}
            }
        }
    }
    if(drafts.isNotEmpty())Act(uiText("全部发送"),true,delivery && !frozen){send(commentBatch(drafts.toList()))}
    view.rows("batches").forEach {batch->
        Panel {
            Heading(if(batch.s("status")=="responded")uiText("已回应") else uiText("等待回应"))
            batch.rows("comments").forEach {item->
                val at=item.optJSONObject("anchor")
                Note(at?.s("path").orEmpty()+":"+at?.s("line").orEmpty()+if(item.optBoolean("expired"))uiText(" · 已过期") else "")
                Text(item.s("body"))
            }
            val feedback=batch.optJSONObject("feedback")
            if(feedback!=null && batch.s("status")!="responded" && batch.s("receipt")=="")
                Act(uiText("重试发送"),enabled=delivery && !frozen){
                    a.run {val result=call("$path/review-feedback","POST",feedback);status=result.s("message","status");state.refresh()}
                }
        }
    }
}

@Composable internal fun ProjectActions(project:J,archived:Boolean,a:Actions,done:()->Unit) {
    val path="/projects/"+project.id.enc()
    var archive by remember {mutableStateOf(false)}
    var deletion by remember {mutableStateOf(false)}
    Wrap {
        Act(if(archived)uiText("全部取消归档") else uiText("归档全部会话"),enabled=!a.busy){archive=true}
        Act(uiText("删除项目"),danger=true,enabled=!a.busy){deletion=true}
    }
    if(archive)Confirm(if(archived)uiText("全部取消归档") else uiText("归档全部会话"),uiText("确认应用到此项目中的全部")+(if(archived)uiText("已归档") else uiText("未归档"))+uiText("会话？"),{archive=false}){
        a.run {
            call("$path/sessions/archive-all","POST",obj("archived" to !archived,"scope" to if(archived)"archived" else "active"))
            done()
        }
    }
    if(deletion) {
        val preview=load("$path/deletion-preview")
        Status(preview)
        val count=preview.data?.optInt("sessionCount",-1) ?: -1
        var typed by remember(count){mutableStateOf("")}
        val name=project.s("name")
        Note(uiText("永久删除此项目及相关会话、原生记录和附件，可能涉及设备上的项目文件。此操作无法撤销。"),red)
        if(count>=0 && preview.data?.s("projectId")==project.id){
            Note(bilingual("包含 $count 个会话，输入项目名「$name」确认。","Includes $count sessions. Type “$name” to confirm."))
            Field(uiText("确认项目名称"),typed){typed=it}
            Act(uiText("永久删除"),danger=true,enabled=!a.busy && typed==name && name.isNotBlank()){
                a.run {
                    try {call("$path/contents?expectedSessionCount=$count","DELETE",J());done()}
                    finally {typed="";preview.refresh()}
                }
            }
        }
        Act(uiText("取消"),enabled=!a.busy){deletion=false}
    }
}
