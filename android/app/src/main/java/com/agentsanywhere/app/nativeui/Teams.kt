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

@Composable internal fun Speak(mode:String,select:(String)->Unit) {
    val ids=listOf("active","mention_only","silent")
    Segments(listOf(uiText("主动发言"),uiText("@ 才发言"),uiText("静默")),ids.indexOf(mode)){select(ids[it])}
}
@Composable internal fun Teams(nav:Navigation) {
    val list=load("/groups",15000)
    WatchList(list)
    Page {
        Note(uiText("同一组 AI 的两面：讨论是开会，干活是联立现场"))
        Wrap {
            Act(uiText("＋ 新建组"),true){nav.create(true)}
            Act(uiText("刷新")){list.refresh()}
        }
        Status(list)
        val groups=list.data?.rows("groups").orEmpty()
        if(list.data!=null && groups.isEmpty()) Panel { Note(uiText("暂无联立组")) }
        groups.forEach { g ->
            val team=g.optJSONObject("committee")
            val work=g.optJSONObject("taskGroup")
            Panel(Modifier.clickable {nav.team(g.s("key"))}) {
                Heading(team?.s("topic") ?: g.s("name"))
                Wrap {
                    (team?.rows("members") ?: work?.optJSONObject("request")?.rows("candidates")).orEmpty().forEach { Mark(it.runtime) }
                    Note(if(team!=null) when(team.s("status")){"finished"->uiText("讨论已结束");"running"->uiText("讨论中");else->uiText("执行结果待核查")}
                        else if(work?.s("phase")=="ready")uiText("任务组就绪") else uiText("等待启动"))
                }
                Note(g.s("lastActivityAt").localTime())
            }
        }
    }
}
@Composable internal fun Group(key:String,nav:Navigation) {
    val path="/groups/"+key.enc()
    val group=load(path)
    var tab by rememberSaveable(key){mutableIntStateOf(-1)}
    val a=actions()
    var remove by remember {mutableStateOf(false)}
    Page {
        Status(group)
        group.data?.let { g ->
            val committee=g.s("committeeId")
            val work=g.s("taskGroupId")
            val current=if(tab!=-1)tab else if(committee!="")0 else 1
            Heading(g.s("name"),size=18)
            Wrap {
                Segments(listOf(uiText("讨论"),uiText("干活")),current){tab=it}
                Act(uiText("删除组"),danger=true){remove=true}
            }
            Feedback(a)
            if(current==0 && committee!="") Discussion(committee){tab=1}
            else if(current==1 && work!="") Work(work,nav)
            else Panel {
                Heading(if(current==0)uiText("还没建立讨论") else uiText("还没建立任务组"))
                Act(if(a.error!="")uiText("重试关联") else uiText("建立关联"),true,!a.busy) {
                    a.run { call(path+if(current==0)"/committee" else "/task-group","POST",J());group.refresh() }
                }
            }
        }
    }
    if(remove) Confirm(uiText("删除联立组"),uiText("该组将从本账号所有设备的联立列表中移除。保留历史会话和项目文件，运行中的任务会继续执行。"),{remove=false}){
        a.run { call(path,"DELETE",J());nav.home(3) }
    }
}
@Composable private fun Discussion(id:String,work:()->Unit) {
    val ctx=LocalContext.current
    val path="/committees/"+id.enc()
    val r=load(path,6000)
    val a=actions()
    var message by rememberSaveable {mutableStateOf("")}
    var goal by rememberSaveable {mutableStateOf(false)}
    var plan by rememberSaveable {mutableStateOf(false)}
    var members by remember {mutableStateOf(false)}
    var conclude by remember {mutableStateOf(false)}
    val files=remember {mutableStateListOf<J>()}
    val op=rememberSaveable(message,goal,plan,files.map {it.s("fileId")}){operation()}
    Status(r)
    val team=r.data ?: return
    val list=team.rows("members")
    Wrap {
        Act(uiText("成员设置")){members=true}
        Act(uiText("结束讨论"),enabled=!a.busy){conclude=true}
    }
    if(members) Sheet(uiText("成员设置"),{members=false}) {
        Feedback(a)
        list.forEach { member ->
            val cid=member.s("connectorId").ifBlank {team.cid}
            val endpoint=path+"/members/"+member.rid.enc()
            val catalog=load("/connectors/"+cid.enc()+"/runtimes/"+member.rid.enc()+"/catalogs/model")
            val models=catalog.data?.optJSONObject("catalog")?.options().orEmpty()
            var choice by remember(member.rid){ mutableStateOf<Selection?>(null) }
            var mode by remember(member.rid){mutableStateOf(member.s("speakMode","activity").ifBlank{"active"})}
            Panel {
                Mark(member.runtime)
                Heading(member.s("name","runtime"))
                Speak(mode){mode=it}
                Status(catalog)
                val initial=models.find { it.id==member.s("model") }?.pick(member.s("effort"))
                ModelChoice(models,choice ?: initial){choice=it}
                Act(uiText("保存"),enabled=!a.busy) {
                    a.run {
                        val body=obj("speakMode" to mode)
                        choice?.let { body.put("model",it.model).put("effort",it.effort.ifBlank {null}) }
                        call(endpoint,"PATCH",body);r.refresh();members=false
                    }
                }
            }
        }
    }
    val running=team.s("status")=="running"
    Note(when(team.s("status")){
        "running"->uiText("讨论中")
        "finished"->uiText("讨论已结束")
        else->uiText("执行结果待核查")
    })
    team.rows("messages").forEach { row ->
        if(row.s("sender")=="user") Column(Modifier.fillMaxWidth(),horizontalAlignment=Alignment.End) {
            Note(listOf(uiText("我"),row.s("createdAt").localTime()).filter {it!=""}.joinToString(" · "))
            Surface(shape=RoundedCornerShape(12.dp),color=blue.copy(alpha=.12f)) {
                Column(Modifier.padding(12.dp)) {
                    Text(row.s("content"))
                    row.rows("attachments").forEach {AttachmentCard(path,it)}
                }
            }
        } else
        Panel {
            Wrap {Mark(row.s("senderRuntime"));Heading(row.s("senderName","sender"))}
            Text(row.s("content"))
            row.rows("attachments").forEach {AttachmentCard(path,it)}
            Note(row.s("createdAt").localTime())
        }
    }
    team.optJSONObject("summary")?.let { summary ->
        Panel {
            Heading(uiText("结论"))
            Wrap {
                Act(uiText("转成任务"),click=work)
                Act(uiText("复制")){
                    ctx.getSystemService(android.content.ClipboardManager::class.java)?.setPrimaryClip(
                        android.content.ClipData.newPlainText(uiText("讨论结论"),summary.s("text")))
                }
            }
            Text(summary.s("text"))
            summary.strings("consensus").forEach {Note(uiText("共识 · ")+it,green)}
            summary.rows("disagreements").forEach {Note(it.s("sender")+" · "+it.s("content"))}
            summary.rows("views").forEach {Note(it.s("name")+" · "+it.s("content"))}
        }
    }
    Feedback(a)
    Panel {
        Wrap { list.forEach {m->Act("@"+m.s("name")){message+="@"+m.s("name")+" "}} }
        Field(uiText("发言"),message,3){message=it}
        val lead=list.firstOrNull()
        val skill=SkillShortcut(lead?.cid.orEmpty().ifBlank {team.cid},lead?.rid.orEmpty(),message){message=it}
        Attach(path,a){files.addAll(it)}
        Wrap {files.toList().forEach {file->Act(file.s("name")+" ×"){files.remove(file)}}}
        Wrap {
            Act(uiText("计划模式"),plan){plan=!plan}
            Act(uiText("目标模式"),goal){goal=!goal}
            Act(uiText("发送"),true,!running && !a.busy && files.size<=10 && message.length<=8000 && (message.isNotBlank() || (!goal && files.isNotEmpty()))) {
                val text=message.trim()
                val sent=files.toList()
                val body=obj("operationId" to op,"content" to text)
                if(skill!=null)body.put("skills",JSONArray(listOf(skill)))
                if(goal) body.put("goal",text)
                if(plan) body.put("planMode",true)
                if(sent.isNotEmpty()) body.put("attachments",JSONArray(sent.map {obj("fileId" to it.s("fileId"))}))
                a.run {
                    val result=call("$path/messages","POST",body)
                    if(result.has("status")) r.data=result
                    files.removeAll(sent.toSet())
                    if(message.trim()==text) { message="";goal=false;plan=false }
                    r.refresh()
                }
            }
        }
    }
    if(conclude) Confirm(uiText("结束讨论"),uiText("结束本次讨论并生成总结？"),{conclude=false}){
        a.run {call("$path/conclude","POST",J());r.refresh()}
    }
}
@Composable internal fun Work(id:String,nav:Navigation) {
    val path="/task-groups/"+id.enc()
    val state=load(path,8000)
    val a=actions()
    var diff by remember {mutableIntStateOf(-1)}
    var merge by remember {mutableStateOf(false)}
    Status(state)
    val task=state.data ?: return
    val targets=task.optJSONObject("request")?.rows("candidates").orEmpty()
    val selected=task.optInt("selected",-1)
    val outcome=task.optJSONObject("merge")
    val merged=outcome?.s("status")=="merged"
    val cleanup=merged && outcome?.optBoolean("cleanupPending")==true
    val inflight=task.s("phase")=="merging"
    val pendingId=task.s("mergeOperationId")
    val idle=task.rows("candidates").all {c->c.s("phase")=="pending" ||
        (c.s("phase")=="sent" && c.s("status") in setOf("idle","error","limited"))}
    val base=task.s("baseBranch")
    if(base!="") Note(uiText("每个 AI 独立 worktree · 目标分支 ")+base)
    if(outcome!=null) Panel {
        Heading(when(outcome.s("status")){"merged"->uiText("已合并");"blocked"->uiText("合并受阻");else->uiText("合并冲突")})
        Note(outcome.s("message"))
        outcome.strings("conflicts").forEach {Note(it,red)}
        if(outcome.optBoolean("cleanupPending")) Note(uiText("工作区待清理"))
    }
    Feedback(a)
    task.rows("candidates").forEachIndexed { slot,c ->
        Panel(selected=selected==slot) {
            val ai=targets.getOrNull(slot)?.runtime.orEmpty()
            Wrap {Mark(ai);Heading(aiName(ai).ifBlank{"AI"}+uiText(" · 候选 ")+(slot+1))}
            Note(if(slot==0)uiText("主写") else uiText("对照"))
            task.strings("paths").getOrNull(slot)?.let {Note(it)}
            Note(when(c.s("phase")){"pending"->uiText("等待启动");"dispatching"->uiText("正在派发");"unknown"->uiText("执行结果待核查");"discarded"->uiText("已放弃");else->stateLabel(c.s("status")).ifBlank{uiText("结果待核查")}})
            c.optJSONObject("tests")?.let {Note(it.s("summary","status"))}
            Wrap {
                if(c.s("phase")=="pending") Act(uiText("启动"),enabled=!a.busy){a.run {call("$path/candidates/$slot/start","POST",J());state.refresh()}}
                if(c.s("sessionId")!="") {
                    Act(uiText("查看会话")){nav.chat(c.s("sessionId"))}
                    val stopped=c.s("phase")=="sent" && c.s("status") in setOf("idle","error","limited")
                    Act(uiText("看 diff"),enabled=stopped){diff=slot}
                    Act(if(selected==slot)uiText("已胜出") else uiText("选为胜出"),enabled=stopped && task.s("phase")=="ready" && !a.busy && !merged && selected!=slot){
                            a.run {call("$path/select","POST",obj("slot" to slot));state.refresh()}
                        }
                }
            }
        }
    }
    val label=when {cleanup->uiText("重试清理工作区");inflight->uiText("核对合并结果");else->uiText("确认合并")}
    if(!merged || cleanup) Act(label,true,selected>=0 && base!="" && !a.busy &&
        (if(inflight)pendingId!="" else cleanup || (idle && task.s("phase")=="ready"))){merge=true}
    if(merge) Confirm(label,when{
        cleanup->uiText("合并已完成，确认重新请求清理该组的候选工作区？")
        inflight->uiText("使用原操作编号查询并继续处理此次合并？")
        else->uiText("将候选 ")+(selected+1)+uiText(" 的变更合并到 ")+base+"？"
    },{merge=false}){
        a.run {
            val op=if(inflight)pendingId else operation()
            try {call("$path/merge","POST",obj("operationId" to op))} finally {state.refresh()}
        }
    }
    if(diff>=0) Sheet(uiText("查看差异"),{diff=-1}) {
        val r=load("$path/candidates/$diff/diff")
        Status(r)
        r.data?.let {
            Note(it.s("stat"))
            val diffText=it.s("diff")
            if(diffText=="")Note(uiText("暂无差异"))
            else androidx.compose.foundation.text.selection.SelectionContainer {
                Text(remember(diffText){coloredDiff(diffText)},fontFamily=androidx.compose.ui.text.font.FontFamily.Monospace,fontSize=12.sp)
            }
            if(it.optBoolean("truncated")) Note(uiText("差异过长，当前为部分内容"))
        }
    }
}
