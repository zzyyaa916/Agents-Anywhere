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

import java.time.*

internal fun column(state:String)=when(state){
    "pending_review","reviewing","needs_changes","decision_required","conflict","merge_blocked"->2
    "merged"->3
    "running","stopping","waiting_approval","error","limited","blocked","merging"->1
    else->0
}
internal fun J.boardColumn()=when(s("automaticColumn")){
    "todo"->0
    "doing"->1
    "review"->2
    "done"->3
    else->column(s("state"))
}
internal fun boardCards(previous:List<J>,snapshot:J):List<J> {
    val known=previous.associateBy {it.s("kind") to it.id}
    return snapshot.rows("columns").flatMap { block ->
        block.rows("cards").map { item ->
            val before=known[item.s("kind") to item.id]
            if(before!=null && item.opt("workRevision") is Number && before.opt("workRevision") is Number &&
                item.getLong("workRevision")<before.getLong("workRevision")) before
            else J(item.toString()).put("state",block.s("state")).put("stateLabel",block.s("label"))
        }
    }
}
private val fuse=setOf("decision_required","merge_blocked","conflict")
internal fun J.strings(name:String):List<String> {
    val items=optJSONArray(name) ?: return emptyList()
    return (0 until items.length()).map { items.optString(it) }
}
internal fun forDecision(s:J):String? {
    if(s.optBoolean("archived"))return null
    return when{
        s.s("reviewState") in setOf("decision_required","pending_review")->s.s("reviewState")
        s.s("status")=="waiting_approval"->"waiting_approval"
        s.optJSONObject("quotaLimit")?.s("state")=="limited"->"limited"
        else->null
    }
}
internal fun pendingCards(sessions:List<J>,board:List<J>):List<J>{
    val pending=sessions.mapNotNull {s->forDecision(s)?.let {reason->
        obj("kind" to "sessions","id" to s.id,"title" to s.s("title","id"),"state" to reason,"runtimes" to JSONArray(listOf(s.runtime)))
    }}
    return (pending+board.filter {c->c.s("state") in fuse || c.s("state") in setOf("waiting_approval","pending_review")})
        .distinctBy {it.s("kind") to it.s("sessionId","id")}
}

@Composable internal fun Board(nav:Navigation,decisions:Boolean) {
    val r=load("/task-groups/board",15000)
    WatchList(r)
    var filter by rememberSaveable { mutableIntStateOf(0) }
    var tab by rememberSaveable { mutableIntStateOf(0) }
    var detail by remember { mutableStateOf<J?>(null) }
    val labels=listOf(uiText("全部"),"Claude","Codex","DeepSeek Harness")
    val columns=listOf(uiText("待办"),uiText("进行中"),uiText("待审核"),uiText("已完成"))
    Page {
        val health=load("/runtime-health",30000)
        val types=health.data?.rows("runtimes").orEmpty().associate {it.rid to aiName(it.runtime)}+
            inventory().associate { it.runtime.rid to it.kind }
        if(!decisions) {
            Note(uiText("状态随真实业务进度自动更新 · 点卡片看详情"))
            Segments(labels,filter){filter=it}
        }
        Wrap {
            Act(uiText("＋ 新建"),true){nav.create()}
            Act(uiText("刷新")){r.refresh()}
        }
        Status(r)
        var latest by remember(r){mutableStateOf(emptyList<J>())}
        LaunchedEffect(r.data){r.data?.let {latest=boardCards(latest,it)}}
        val cards=if(decisions) {
            val sessions=load("/sessions?archived=false&limit=100",15000)
            Status(sessions)
            val a=actions()
            Feedback(a)
            var older by remember(sessions) {mutableStateOf(listOf<J>())}
            var nextCursor by remember(sessions){mutableStateOf<String?>(null)}
            val cursor=nextCursor ?: sessions.data?.s("nextCursor").orEmpty()
            if(cursor!="")Act(uiText("加载更多"),enabled=!a.busy){
                a.run {
                    val page=call("/sessions?archived=false&limit=100&cursor="+cursor.enc(),"GET",J())
                    older=(older+page.rows("sessions")).distinctBy {it.id};nextCursor=page.s("nextCursor")
                }
            }
            pendingCards((sessions.data?.rows("sessions").orEmpty()+older).distinctBy {it.id},latest)
        } else latest.filter { c ->
            filter==0 || c.strings("runtimes").any { (types[it] ?: aiName(it)).startsWith(labels[filter]) }
        }
        if(!decisions) Segments(columns.mapIndexed { i,label -> label+" "+cards.count { it.boardColumn()==i } },tab){tab=it}
        val show=cards.filter { decisions || it.boardColumn()==tab }
        if(show.isEmpty() && r.data!=null) Panel { Note(if(decisions)uiText("暂无待拍板事项") else uiText("暂无任务")) }
        show.forEach { c ->
            Panel(Modifier.clickable { detail=c }) {
                Heading(c.s("title"),size=15)
                Wrap {
                    c.strings("runtimes").forEach { Mark(types[it] ?: it,19) }
                    Note(c.s("project"))
                    if(c.s("state") in fuse) Note(uiText("熔断待拍板"),red)
                    else if(decisions)Note(if(c.s("state")=="pending_review")uiText("待审核") else stateLabel(c.s("state")),red)
                }
            }
        }
    }
    detail?.let { c ->
        Sheet(c.s("title"),{detail=null}) {
            Note(c.s("project")+" · "+stateLabel(c.s("stateLabel","state"))+" · "+c.s("lastActivityAt").localTime())
            if(c.s("kind")=="groups") {
                val groups=load("/groups")
                Status(groups)
                val group=groups.data?.rows("groups")?.find { it.s("taskGroupId")==c.id }
                if(group!=null) Act(uiText("打开联立组"),true){nav.team(group.s("key"))}
                Work(c.id,nav)
            } else Act(uiText("打开会话"),true){nav.chat(c.s("sessionId","id"))}
        }
    }
}

internal val presets get()=listOf(uiText("每天 09:00"),uiText("每天 23:30"),uiText("每周一 10:00"),uiText("每 2 小时"),uiText("每小时"))
internal fun schedule(i:Int,zone:ZoneId,now:Instant=Instant.now()):J {
    require(i in presets.indices)
    val local=now.atZone(zone)
    if(i>=3) return obj("kind" to "interval","timezone" to zone.id,"startsAt" to now.toString(),"intervalSeconds" to if(i==3)7200 else 3600)
    val time=listOf(LocalTime.of(9,0),LocalTime.of(23,30),LocalTime.of(10,0))[i]
    var next=local.toLocalDate().atTime(time).atZone(zone)
    while(!next.isAfter(local) || (i==2 && next.dayOfWeek!=DayOfWeek.MONDAY)) next=next.plusDays(1)
    return obj("kind" to if(i==2)"weekly" else "daily","timezone" to zone.id,
        "startsAt" to next.toInstant().toString(),"weekday" to if(i==2)0 else null)
}
internal fun retryableOccurrence(state:String)=state in setOf("outcome_unknown","result_unknown")
internal fun occurrenceLabel(state:String)=when(state) {
    "pending"->uiText("等待执行");"waiting_runtime"->uiText("等待运行时");"waiting_recovery"->uiText("等待恢复确认")
    "dispatching"->uiText("正在派发");"succeeded"->uiText("已派发");"skipped"->uiText("已跳过");"failed"->uiText("失败")
    "skip_notice_pending"->uiText("已跳过，正在记录");else->if(retryableOccurrence(state))uiText("执行结果待核查") else state
}
@Composable internal fun Jobs(nav:Navigation) {
    val health=load("/runtime-health",30000)
    var showHealth by rememberSaveable {mutableStateOf(false)}
    val jobs=load("/scheduled-jobs",20000)
    var editing by remember { mutableStateOf<J?>(null) }
    var confirm by remember { mutableStateOf<Pair<String,J>?>(null) }
    val a=actions()
    Page {
        Wrap {
            Act(uiText("＋ 新建定时任务"),true){editing=J()}
            Act(uiText("刷新")){jobs.refresh();health.refresh()}
            Act(uiText("运行状态"),showHealth){showHealth=!showHealth}
        }
        if(showHealth){
            Status(health)
            health.data?.let { h->
                h.rows("connectors").forEach {d->Panel {
                    Heading(d.s("name"))
                    Note(if(d.optBoolean("online"))uiText("在线") else uiText("离线"))
                    Note(uiText("上次心跳 ")+d.s("lastHeartbeatAt").localTime().ifBlank{"—"})
                    h.rows("runtimes").filter {it.cid==d.cid}.forEach {rt->
                        Note(rt.s("name","displayName","runtimeType")+" · "+if(rt.optBoolean("online"))uiText("在线") else uiText("离线"))
                    }
                }}
                h.rows("sessions").filter {it.optBoolean("suspectedStuck")}.forEach {s->
                    Act(uiText("疑似卡住 · ")+s.s("sessionId")){nav.chat(s.s("sessionId"))}
                }
            }
        }
        Feedback(a);Status(jobs)
        val rows=jobs.data?.rows("jobs").orEmpty()
        if(jobs.data!=null && rows.isEmpty()) Panel { Note(uiText("暂无定时任务")) }
        rows.forEach { j ->
            val enabled=j.optBoolean("enabled")
            Panel {
                Row(verticalAlignment=Alignment.CenterVertically) {
                    Mark(j.runtime)
                    Heading(j.s("name","content"),Modifier.weight(1f).padding(horizontal=8.dp))
                    Switch(enabled,{ next->a.run {
                        call("/scheduled-jobs/"+j.id.enc(),"PATCH",obj("enabled" to next))
                        jobs.refresh()
                    } },enabled=!a.busy)
                }
                Text(j.s("content"),maxLines=4,overflow=TextOverflow.Ellipsis)
                val plan=j.optJSONObject("schedule") ?: J()
                Note(when(plan.s("kind")){"daily"->uiText("每天");"weekly"->uiText("每周");"interval"->uiText("每 ")+plan.s("intervalSeconds")+uiText(" 秒");else->uiText("一次性")}+" · "+plan.s("timezone"))
                Note(if(enabled)uiText("下次触发 ")+j.s("nextRunAt").localTime().ifBlank{"—"} else uiText("已停用"),if(enabled)green else dim)
                Wrap {
                    Act(uiText("立即运行"),enabled=!a.busy){confirm=uiText("立即运行") to j}
                    Act(uiText("编辑")){editing=j}
                    Act(uiText("删除"),danger=true){confirm=uiText("删除") to j}
                    if(j.s("sessionId")!="") Act(uiText("查看会话")){nav.chat(j.s("sessionId"))}
                }
                j.rows("occurrences").forEach { occ ->
                    val state=occ.s("state","status")
                    Note(occ.s("scheduledAt").localTime()+" · "+occurrenceLabel(state))
                    if(occ.s("error")!="")Note(occ.s("error"),red)
                    if(occ.s("sessionId").isNotEmpty()) Act(uiText("打开执行会话")){nav.chat(occ.s("sessionId"))}
                    if(retryableOccurrence(state))
                        Act(uiText("手动决定重试")){confirm=uiText("重试") to obj("id" to j.id,"occurrenceId" to occ.id)}
                }
            }
        }
    }
    editing?.let { job -> Sheet(if(job.id.isEmpty())uiText("新建定时任务") else uiText("编辑定时任务"),{editing=null}) {
        JobForm(job){editing=null;jobs.refresh()}
    } }
    confirm?.let { (label,j) -> Confirm(label,if(label==uiText("重试"))uiText("执行结果尚未确认，重试可能重复执行。") else j.s("name","content"),{confirm=null}) {
        a.run {
            val path="/scheduled-jobs/"+j.id.enc()
            when(label) {
                uiText("删除")->call(path,"DELETE",J())
                uiText("重试")->call("$path/occurrences/"+j.s("occurrenceId").enc()+"/retry","POST",J())
                else->call("$path/run","POST",J())
            }
            jobs.refresh()
        }
    } }
}
internal fun customPlan(kind:String,day:String,time:String,zone:String,interval:String):J {
    require(kind in listOf("once","daily","weekly","interval"))
    val local=LocalDate.parse(day).atTime(LocalTime.parse(time))
    val tz=ZoneId.of(zone)
    require(tz.id in ZoneId.getAvailableZoneIds())
    val start=local.atZone(tz)
    require(start.toLocalDateTime()==local)
    return obj("kind" to kind,"timezone" to zone,"startsAt" to start.toInstant().toString(),
        "weekday" to if(kind=="weekly")local.dayOfWeek.value-1 else null,
        "intervalSeconds" to if(kind=="interval")interval.toInt().also {require(it>0)} else null)
}

@Composable private fun SessionTarget(selected:String,select:(String)->Unit) {
    val path="/sessions?archived=false&limit=100"
    val data=load(path)
    val a=actions()
    var query by rememberSaveable {mutableStateOf("")}
    var next by remember {mutableStateOf<String?>(null)}
    val extra=remember {mutableStateListOf<J>()}
    val cursor=next ?: data.data?.s("nextCursor").orEmpty()
    Field(uiText("搜索会话"),query){query=it}
    Status(data);Feedback(a)
    val rows=(data.data?.rows("sessions").orEmpty()+extra).distinctBy {it.id}
    val current=rows.find {it.id==selected}
    if(selected!="") Note(uiText("已选 · ")+(current?.s("title")?.ifBlank{selected} ?: selected))
    Column(Modifier.fillMaxWidth().heightIn(max=200.dp).verticalScroll(rememberScrollState())) {
        rows.filter {it.s("title","id").contains(query,true)}.forEach { s->
            Row(Modifier.fillMaxWidth().clickable {select(s.id)}.padding(vertical=10.dp),
                verticalAlignment=Alignment.CenterVertically,horizontalArrangement=Arrangement.spacedBy(8.dp)) {
                Mark(s.runtime,18)
                Text(s.s("title","id"),color=if(selected==s.id)blue else ink,maxLines=2,overflow=TextOverflow.Ellipsis)
            }
        }
        if(cursor!="") Act(uiText("加载更多"),enabled=!a.busy) {
            a.run {
                val result=call(path+"&cursor="+cursor.enc(),"GET",J())
                extra.addAll(result.rows("sessions"));next=result.s("nextCursor")
            }
        }
    }
}
@Composable private fun JobForm(job:J,done:()->Unit) {
    val a=actions()
    val old=job.optJSONObject("schedule")
    var name by rememberSaveable { mutableStateOf(job.s("name")) }
    var content by rememberSaveable { mutableStateOf(job.s("content")) }
    var preset by rememberSaveable { mutableIntStateOf(if(old==null)0 else -1) }
    var project by rememberSaveable { mutableStateOf(job.s("projectId")) }
    var runtime by rememberSaveable { mutableStateOf(job.s("runtimeId")) }
    var bound by rememberSaveable {mutableStateOf(job.s("sessionId")!="")}
    var target by rememberSaveable {mutableStateOf(job.s("sessionId"))}
    var model by remember(runtime,project){mutableStateOf<Selection?>(null)}
    var customize by remember(runtime,project){mutableStateOf(false)}
    if(name.length>120 || content.length>32000)Note(uiText("名称最多 120 字，指令最多 32000 字"),red)
    Field(uiText("任务名称"),name){name=it}
    Field(uiText("指令"),content,4){content=it}
    val projects=load("/projects")
    Status(projects)
    val devices=inventory()
    val list=projects.data?.rows("projects").orEmpty()
    val matches=devices.filter { d->d.device.id==list.find { it.id==project }?.cid }
    Segments(listOf(uiText("项目与 AI"),uiText("已有会话")),if(bound)1 else 0){bound=it==1}
    if(!bound) {
        Heading(uiText("项目"))
        Wrap { list.forEach { p -> Act(p.s("name"),project==p.id){project=p.id; runtime=""} } }
        Heading(uiText("选择 AI"))
        Wrap { matches.forEach { r -> Act(r.runtime.s("displayName","runtimeType"),r.runtime.rid==runtime){runtime=r.runtime.rid} } }
        matches.find {it.runtime.rid==runtime}?.let { selected ->
            Act(uiText("选择模型"),customize){customize=!customize}
            if(customize) {
                val r=load(selected.path+"/catalogs/model")
                Status(r)
                r.data?.optJSONObject("catalog")?.let {ModelChoice(it.options(),model){choice->model=choice}}
            } else if(job.s("runtimeId")==runtime && job.optJSONObject("selections")?.has("model")==true) Note(uiText("保留原模型"))
        }
    } else SessionTarget(target){target=it}
    val zone=old?.s("timezone")?.let { runCatching {ZoneId.of(it)}.getOrNull() } ?: ZoneId.systemDefault()
    val ctx=LocalContext.current
    val start=remember { runCatching {Instant.parse(old?.s("startsAt")).atZone(zone)}.getOrNull() ?: ZonedDateTime.now(zone).plusHours(1) }
    var day by rememberSaveable {mutableStateOf(start.toLocalDate().toString())}
    var time by rememberSaveable {mutableStateOf(start.toLocalTime().withNano(0).withSecond(0).toString())}
    var tz by rememberSaveable {mutableStateOf(zone.id)}
    var interval by rememberSaveable {mutableStateOf(old?.s("intervalSeconds").orEmpty().ifBlank{"3600"})}
    val kinds=listOf("once","daily","weekly","interval")
    var kind by rememberSaveable {mutableStateOf(old?.s("kind").orEmpty().ifBlank{"once"})}
    Heading(uiText("计划"))
    Note(zone.id)
    Wrap {
        if(old!=null) Act(uiText("保持当前计划"),preset==-1){preset=-1}
        presets.forEachIndexed { i,label -> Act(label,preset==i){preset=i} }
        Act(uiText("自定义"),preset==-2){preset=-2}
    }
    Feedback(a)
    val custom=if(preset==-2)runCatching {customPlan(kind,day,time,tz,interval)}.getOrNull() else null
    if(preset==-2) {
        Segments(listOf(uiText("一次性"),uiText("每天"),uiText("每周"),uiText("间隔")),kinds.indexOf(kind)){kind=kinds[it]}
        Wrap {
            Act(day){
                val date=LocalDate.parse(day)
                android.app.DatePickerDialog(ctx,{_,y,m,d->day=LocalDate.of(y,m+1,d).toString()},date.year,date.monthValue-1,date.dayOfMonth).show()
            }
            Act(time){
                val at=LocalTime.parse(time)
                android.app.TimePickerDialog(ctx,{_,h,m->time=LocalTime.of(h,m).toString()},at.hour,at.minute,true).show()
            }
        }
        if(kind=="weekly")Note(uiText("每周")+uiText("一二三四五六日")[LocalDate.parse(day).dayOfWeek.value-1])
        Field(uiText("时区"),tz){tz=it.trim()}
        if(kind=="interval")Field(uiText("间隔秒数"),interval){interval=it}
        if(custom==null) Note(uiText("请检查时区、开始时间和间隔"),red)
    }
    val valid=if(bound)target!="" else matches.any {it.runtime.rid==runtime} && (!customize || !model?.id.isNullOrBlank())
    Act(uiText("保存"),true,!a.busy && name.length<=120 && content.isNotBlank() && content.length<=32000 && valid && (preset!=-2 || custom!=null)) {
        a.run {
            val body=if(bound)obj("sessionId" to target) else obj("projectId" to project,"runtimeId" to runtime,
                "selections" to if(customize)obj("model" to model?.id) else if(runtime==job.s("runtimeId"))job.optJSONObject("selections") ?: J() else J())
            body.put("content",content.trim()).put("name",name.trim()).put("schedule",when(preset){-2->custom;-1->old;else->schedule(preset,zone)})
            if(job.id.isEmpty()) call("/scheduled-jobs","POST",body) else call("/scheduled-jobs/"+job.id.enc(),"PUT",body)
            done()
        }
    }
}
