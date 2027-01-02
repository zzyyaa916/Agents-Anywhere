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

import androidx.compose.animation.core.*
import androidx.compose.ui.graphics.Brush
import java.util.UUID
import kotlin.math.roundToInt

internal fun operation()=UUID.randomUUID().toString()
internal data class Selection(val model:String,val effort:String,val id:String)
internal fun J.available()=optBoolean("enabled",optJSONObject("metadata")?.optBoolean("enabled",true) ?: true)
internal fun J.options()=rows("models").filter { it.available() }
internal fun J.efforts()=rows("reasoningItems").filter { it.available() }
internal fun J.sliderEfforts() = efforts().filterNot { it.id=="persistent" }.sortedBy { it.id=="ultra" }
private fun List<J>.preferred()=find { it.optBoolean("default") } ?: firstOrNull()
internal fun J.pick(effort:String=""):Selection {
    val chosen=efforts().find { it.id==effort } ?: efforts().preferred()
    return Selection(id,chosen?.id.orEmpty(),chosen?.s("selectionId") ?: s("selectionId"))
}
@Composable internal fun ModelChoice(models:List<J>,choice:Selection?,change:(Selection)->Unit) {
    var expanded by remember { mutableStateOf(false) }
    val m=models.find { it.id==choice?.model } ?: models.preferred()
    if(m==null){Note(uiText("暂无可用模型"),red);return}
    val current=m.pick(choice?.effort.orEmpty())
    LaunchedEffect(current,choice) { if(choice==null)change(current) }
    Row(verticalAlignment=Alignment.CenterVertically){
        Box(Modifier.width(65.dp)){Note(uiText("模型"))}
        Act(m.modelName()+"  ▾"){expanded=!expanded}
    }
    if(expanded) {
        models.forEach { candidate ->
            Row(Modifier.fillMaxWidth().clickable { change(candidate.pick());expanded=false }.padding(vertical=11.dp)) {
                Text(candidate.modelName(),Modifier.weight(1f))
                if(m.id==candidate.id) Note("✓",blue)
            }
        }
    }
    val efforts=m.sliderEfforts()
    val active=current.effort=="persistent"
    var prior by rememberSaveable(m.id) { mutableStateOf("") }
    if(m.efforts().any {it.id=="persistent"}) {
        Row(verticalAlignment=Alignment.CenterVertically) {
            Text(bilingual("∞  持续思考","∞  Persistent"),Modifier.weight(1f))
            Switch(checked=active,enabled=!active || efforts.isNotEmpty(),onCheckedChange={ enabled ->
                if(enabled) {
                    prior=current.effort
                    change(m.pick("persistent"))
                } else {
                    val restore=efforts.find {it.id==prior} ?: efforts.preferred()
                    restore?.let { change(m.pick(it.id)) }
                }
            })
        }
    }
    if(active) {
        val pulse=rememberInfiniteTransition(label="persistent").animateFloat(
            0f,1f,infiniteRepeatable(tween(1500,easing=LinearEasing)),label="spark")
        Box(Modifier.fillMaxWidth().height(28.dp).clip(RoundedCornerShape(14.dp))
            .background(Brush.horizontalGradient(listOf(Color(0xff402568),Color(0xff673ca0),Color(0xff4d2a79)))),
            contentAlignment=Alignment.CenterEnd){
            Canvas(Modifier.fillMaxSize()){
                repeat(24){n->
                    val alpha=kotlin.math.abs(kotlin.math.sin((pulse.value+n/12f)*Math.PI)).toFloat()
                    drawCircle(Color.White.copy(alpha=alpha),1.4.dp.toPx(),androidx.compose.ui.geometry.Offset(
                        (n*37%101)/101f*size.width,(n*17%29)/29f*size.height))
                }
            }
            Box(Modifier.size(26.dp).background(Color.White,RoundedCornerShape(50)),contentAlignment=Alignment.Center){
                Text("∞",color=Color(0xff542790))
            }
        }
    }
    if(!active && efforts.isNotEmpty()) {
        val index=efforts.indexOfFirst { it.id==current.effort }.coerceAtLeast(0)
        Row(verticalAlignment=Alignment.CenterVertically,horizontalArrangement=Arrangement.spacedBy(5.dp)) {
            Note(uiText("思考强度"))
            Box(Modifier.weight(1f)){
                if(efforts.size>1) Effort(index,efforts.size){change(m.pick(efforts[it].id))}
            }
            Note(efforts[index].effortName(),blue)
        }
    }
}
@Composable internal fun Effort(index:Int,count:Int,update:(Int)->Unit) {
    val last=count-1
    val max=index==last
    val fraction=index.toFloat()/last
    val color=line
    val pulse=if(max) rememberInfiniteTransition(label="spark").animateFloat(
        0f,1f,infiniteRepeatable(tween(1300,easing=LinearEasing)),label="light").value else 0f
    Box(Modifier.fillMaxWidth().height(48.dp),contentAlignment=Alignment.Center) {
        Canvas(Modifier.fillMaxWidth().padding(horizontal=2.dp).height(22.dp).clip(RoundedCornerShape(12.dp))) {
            drawRect(color)
            val start=10.dp.toPx()
            val span=size.width-2*start
            if(index>0) drawRect(Brush.horizontalGradient(listOf(blue,Color(0xffa177ff))),
                size=androidx.compose.ui.geometry.Size(start+span*fraction,size.height))
            for(i in 0..last) drawCircle(if(i<=index)Color.White else Color.Gray,2.dp.toPx(),
                androidx.compose.ui.geometry.Offset(start+span*i/last,size.height/2))
            if(max) repeat(24){n->
                drawCircle(Color.White.copy(alpha=kotlin.math.abs(kotlin.math.sin((pulse+n/12f)*Math.PI)).toFloat()),1.4.dp.toPx(),
                    androidx.compose.ui.geometry.Offset((n*37%101)/101f*size.width,(n*17%23)/23f*size.height))
            }
        }
        Slider(value=index.toFloat(),onValueChange={update(it.roundToInt())},valueRange=0f..last.toFloat(),steps=last-1,
            modifier=Modifier.fillMaxWidth(),thumb={Surface(Modifier.size(24.dp),shape=RoundedCornerShape(50),color=Color.White,border=BorderStroke(1.dp,Color(0xffdededb)),shadowElevation=2.dp){}},
            track={Spacer(Modifier.fillMaxWidth())})
    }
}
internal fun chooseAgent(current:List<String>,kind:String,team:Boolean):List<String> = when {
    kind in current -> current-kind
    !team -> listOf(kind)
    current.size<3 -> current+kind
    else -> current
}

@Composable internal fun Wizard(nav:Navigation) {
    key(nav.multi) { SessionWizard(nav) }
}
@Composable private fun SessionWizard(nav:Navigation) {
    val a=actions()
    var step by rememberSaveable {mutableIntStateOf(0)}
    var device by rememberSaveable {mutableStateOf(nav.fixed?.cid.orEmpty())}
    var project by remember {mutableStateOf<J?>(nav.fixed)}
    var draft by rememberSaveable {mutableStateOf("")}
    var selected by remember { mutableStateOf(listOf<String>()) }
    val choices=remember { mutableStateMapOf<String,Selection>() }
    val modes=remember { mutableStateMapOf<String,String>() }
    var mode by rememberSaveable {mutableIntStateOf(0)}
    val files=remember {mutableStateListOf<J>()}
    val op=rememberSaveable(draft,device,project?.id,selected,choices.toMap(),mode,files.map {it.s("fileId")}){operation()}
    val prefs=load("/preferences/ai")
    var chose by remember {mutableStateOf(false)}
    var creating by rememberSaveable {mutableStateOf("")}
    fun previous(){if(creating.isNotEmpty())return;step=if(nav.fixed!=null && step==3)0 else step-1}
    BackHandler(step>0 && !a.busy){previous()}
    Column {
        Box(Modifier.weight(1f)) {
            Page {
                val instances=inventory().filter { nav.fixed==null || it.device.id==nav.fixed?.cid }
                val kinds=instances.map { it.kind }.distinct()
                LaunchedEffect(kinds,prefs.data) {
                    if(!chose && step==0) {
                        val default=aiName(prefs.data?.s("defaultRuntime").orEmpty())
                        selected=when {
                            nav.multi -> kinds.take(3)
                            default in kinds -> listOf(default)
                            else -> emptyList()
                        }
                    }
                }
                val capabilities=mutableMapOf<String,Resource>()
                val catalogs=mutableMapOf<String,Resource>()
                instances.filter { it.kind in selected }.forEach { i ->
                    key(i.key){
                        if(selected.size==1) capabilities[i.key]=load(i.path+"/capabilities")
                        catalogs[i.key]=load(i.path+"/catalogs/model")
                    }
                }
                fun needsPreparation(i:Instance)=capabilities[i.key]?.data?.capability("runtime.workspace.prepare")?.optBoolean("supported")==true
                fun models(i:Instance)=catalogs[i.key]?.data?.optJSONObject("catalog")?.options().orEmpty()
                fun resolved(i:Instance):Selection? {
                    val choice=choices[i.kind] ?: return null
                    val m=models(i).find { it.id==choice.model } ?: return null
                    return m.pick(choice.effort).takeIf { it.effort==choice.effort && it.id!="" }
                }
                val compatible=instances.map { it.device }.distinctBy { it.id }.mapNotNull { d ->
                    val matches=selected.mapNotNull { ai -> instances.find { it.device.id==d.id && it.kind==ai && (needsPreparation(it) || resolved(it)!=null) } }
                    if(matches.size==selected.size && selected.isNotEmpty()) d to matches else null
                }
                val picked=compatible.find { it.first.id==device }?.second.orEmpty()
                val preparing=picked.singleOrNull()?.let {needsPreparation(it)}==true || creating.isNotEmpty()
                var preparedBody by remember(device,project?.id,step,creating,picked.singleOrNull()?.key){
                    mutableStateOf<String?>(null)
                }
                var skill by remember {mutableStateOf<String?>(null)}
                Row(Modifier.fillMaxWidth(),horizontalArrangement=Arrangement.SpaceBetween) {
                    listOf(uiText("选 AI"),uiText("选设备"),uiText("选文件夹"),uiText("第一条消息")).forEachIndexed { i,text ->
                        Column(Modifier.weight(1f).clickable(enabled=i<step && creating.isEmpty() && !a.busy && (nav.fixed==null || i==0)){step=i}.padding(vertical=6.dp),
                            horizontalAlignment=Alignment.CenterHorizontally,verticalArrangement=Arrangement.spacedBy(5.dp)) {
                            Box(Modifier.size(22.dp).background(if(i<=step)ink else line,RoundedCornerShape(50)),contentAlignment=Alignment.Center){
                                Text((i+1).toString(),fontSize=12.sp,color=if(i<=step)paper else dim)
                            }
                            Text(text,fontSize=12.sp,color=if(i==step)ink else dim)
                        }
                    }
                }
                when(step) {
                    0 -> {
                        Heading(uiText("用谁来做？"),size=20)
                        Note(when {
                            nav.multi && selected.size<2 -> bilingual("讨论至少要 2 个 AI","A discussion needs at least 2 AIs")
                            nav.multi -> bilingual("讨论组 · ${selected.size} 个 AI，默认全选，点卡片可以去掉","Discussion group · ${selected.size} AIs, all selected by default; click a card to remove")
                            selected.isEmpty() -> bilingual("请选择一个 AI","Choose one AI")
                            else -> bilingual("普通会话 · ","Normal session · ")+selected.single()
                        })
                        Row(horizontalArrangement=Arrangement.spacedBy(7.dp)) {
                            kinds.forEach { kind ->
                                val on=kind in selected
                                Surface(Modifier.weight(1f).clickable {chose=true;selected=chooseAgent(selected,kind,nav.multi);device=nav.fixed?.cid.orEmpty();project=nav.fixed},
                                    color=if(on)blue.copy(alpha=.09f) else paper,border=BorderStroke(1.dp,if(on)blue else line),shape=RoundedCornerShape(16.dp)) {
                                    Column(Modifier.padding(vertical=14.dp,horizontal=3.dp),horizontalAlignment=Alignment.CenterHorizontally,
                                        verticalArrangement=Arrangement.spacedBy(8.dp)) {
                                        Mark(kind,34)
                                        Text(when(kind){"Claude Code"->"Claude";"DeepSeek Harness"->"DeepSeek";else->kind},
                                            fontSize=12.sp,fontWeight=FontWeight.Bold,maxLines=1,overflow=TextOverflow.Ellipsis)
                                        Note((if(on)"✓ " else "")+instances.filter { it.kind==kind }.distinctBy {it.device.id}.size+uiText(" 台设备"),if(on)blue else dim)
                                    }
                                }
                            }
                        }
                        Heading(uiText("模型与思考强度"))
                        selected.forEach { kind ->
                            key(kind) {
                                val matches=instances.filter { it.kind==kind }
                                val list=matches.flatMap(::models).distinctBy { it.id }
                                Panel {
                                    Row(verticalAlignment=Alignment.CenterVertically,horizontalArrangement=Arrangement.spacedBy(7.dp)) {
                                        Mark(kind);Heading(kind,Modifier.weight(1f),14)
                                        Act(uiText("刷新模型")){matches.forEach { catalogs[it.key]?.refresh() }}
                                    }
                                    if(list.isEmpty()) matches.forEach { catalogs[it.key]?.let { r->Status(r) } }
                                    if(list.isNotEmpty() || matches.none(::needsPreparation))
                                        ModelChoice(list,choices[kind]){choices[kind]=it}
                                    if(matches.any(::needsPreparation))
                                        Note(bilingual("部分运行实例需要选定项目后配置模型","Some runtimes configure the model after project selection."))
                                    if(nav.multi) Speak(modes[kind] ?: "active"){modes[kind]=it}
                                }
                            }
                        }
                        if(selected.isNotEmpty() && compatible.isEmpty()) Note(uiText("请选择支持所选模型与思考强度的在线设备"))
                    }
                    1 -> {
                        Heading(uiText("选设备"))
                        compatible.forEach { (d,items) ->
                            Panel(Modifier.clickable { if(device!=d.id)project=null;device=d.id },device==d.id) {
                                Heading(d.s("name"))
                                Note(uiText("在线 · ")+d.s("deviceOs"),green)
                                Wrap { items.forEach {Mark(it.kind)} }
                            }
                        }
                    }
                    2 -> Folder(device,project){project=it}
                    else -> {
                        Wrap {
                            Heading(uiText("第一条消息"))
                            if(nav.fixed!=null && creating.isEmpty()) Act(uiText("换位置")){nav.fixed=null;project=null;step=1}
                        }
                        Panel {
                            Wrap { picked.forEach {Mark(it.kind)} }
                            Note(project?.s("workspacePath").orEmpty())
                            if(preparing && picked.size==1 && project!=null) {
                                val instance=picked.single()
                                val prepared=key(instance.key,project?.id){
                                    PreparedWorkspace(instance,checkNotNull(project).id,choices[instance.kind],
                                        creating,{nav.chat(it)},{creating=""})
                                }
                                SideEffect { preparedBody=prepared?.toString() }
                            }
                            if(creating.isEmpty()) Field(uiText("给 AI 发消息"),draft,5){draft=it}
                            if(picked.size==1) {
                                if(!preparing) Segments(listOf(uiText("普通"),uiText("计划模式"),uiText("目标模式")),mode){mode=it}
                                if(creating.isEmpty()) PickFirstFiles(files,a)
                            }else if(files.isNotEmpty()) {
                                Note(uiText("讨论组首条消息不支持附件，请先移除附件，建组后再发送。"),red)
                                files.toList().forEach {file->Act(file.s("name")+" ×"){files.remove(file)}}
                            }
                            val match=if(preparing)null else SkillShortcut(device,picked.firstOrNull()?.runtime?.rid.orEmpty(),draft){draft=it}
                            SideEffect {skill=match}
                        }
                    }
                }
                Feedback(a)
                val validSelection=if(nav.multi)selected.size in 2..3 else selected.size==1
                val ready=validSelection && when(step) {
                    0 -> compatible.isNotEmpty()
                    1 -> picked.isNotEmpty()
                    2 -> project?.cid==device && picked.isNotEmpty()
                    else -> creating.isEmpty() && (!preparing || preparedBody!=null) && picked.isNotEmpty() && draft.isNotBlank() && project?.cid==device && (picked.size==1 || (files.isEmpty() && draft.trim().length<=8000))
                }
                if(step==3 && picked.size>1 && draft.trim().length>8000) Note(uiText("讨论主题最多 8000 字"),red)
                Row(Modifier.fillMaxWidth(),horizontalArrangement=Arrangement.SpaceBetween) {
                    Act(uiText("上一步"),enabled=step>0 && creating.isEmpty() && !a.busy){previous()}
                    Act(if(step<3)uiText("下一步") else if(nav.multi)uiText("新建组") else uiText("开始会话"),true,ready && !a.busy) {
                        if(step<3) { if(nav.fixed!=null && step==0)step=3 else step++ } else a.run {
                            val p=checkNotNull(project)
                            require(if(nav.multi)picked.size in 2..3 else picked.size==1)
                            if(preparing) {
                                val body=J(checkNotNull(preparedBody))
                                val createId=operation()
                                body.put("clientMessageId",op).put("createOperationId",createId)
                                    .put("content",draft.trim()).put("title",draft.trim().take(40))
                                    .put("attachments",JSONArray(files.toList()))
                                try {
                                    val result=call("/runtime-workflows/creations","POST",body)
                                    creating=result.id.ifBlank {createId}
                                } catch(e:Exception){
                                    if(e !is ApiException || (e.statusCode ?: 0) !in 400..499)creating=createId
                                    throw e
                                }
                            } else if(nav.multi) {
                                val members=picked.map { i ->
                                    val choice=checkNotNull(resolved(i))
                                    obj("connectorId" to device,"runtimeId" to i.runtime.rid,"speakMode" to (modes[i.kind] ?: "active"),
                                        "model" to choice.model,"effort" to choice.effort.ifBlank { null })
                                }
                                val result=call("/committees","POST",obj("connectorId" to device,"projectId" to p.id,"topic" to draft.trim(),"members" to JSONArray(members),"skills" to JSONArray(listOfNotNull(skill)),"maxRounds" to (prefs.data?.optInt("committeeMaxRounds",2) ?: 2).coerceIn(1,20)))
                                nav.team("c:"+result.getString("id"))
                            } else {
                                val i=picked.single()
                                val body=creationExtras(op,mode,files.toList())
                                    .put("connectorId",device).put("projectId",p.id)
                                    .put("runtime",i.runtime.runtime).put("runtimeId",i.runtime.rid).put("cwd",p.s("workspacePath"))
                                    .put("title",draft.trim().take(40)).put("content",draft.trim()).put("clientMessageId",op)
                                    .put("skills",JSONArray(listOfNotNull(skill)))
                                    .put("selections",obj("model" to checkNotNull(resolved(i)).id))
                                val result=call("/sessions/create-and-start","POST",body)
                                nav.chat(result.getJSONObject("session").getString("id"))
                            }
                        }
                    }
                }
            }
        }
    }
}
@Composable internal fun AgentCards(options:List<Instance>,selected:String,enabled:(Instance)->Boolean={true},choose:(Instance)->Unit){
    options.chunked(3).forEach { row ->
        Row(Modifier.fillMaxWidth(),horizontalArrangement=Arrangement.spacedBy(7.dp)){
            row.forEach { i ->
                val on=i.key==selected
                Surface(Modifier.weight(1f).clickable(enabled=enabled(i)) {choose(i)},shape=RoundedCornerShape(16.dp),
                    color=if(on)blue.copy(alpha=.09f) else paper,border=BorderStroke(1.dp,if(on)blue else line)){
                    Column(Modifier.padding(vertical=12.dp,horizontal=3.dp),horizontalAlignment=Alignment.CenterHorizontally,
                        verticalArrangement=Arrangement.spacedBy(6.dp)){
                        Mark(i.kind,34)
                        val label=if(i.runtime.rid.isBlank())i.runtime.s("displayName","runtimeType") else when(i.kind){"Claude Code"->"Claude";"DeepSeek Harness"->"DeepSeek";else->i.kind}
                        Text((if(on)"✓ " else "")+label,fontSize=12.sp,color=if(on)blue else ink,fontWeight=FontWeight.Bold)
                        if(!enabled(i)) Note(uiText("不可用"))
                        if(options.count {it.kind==i.kind}>1) Note(i.runtime.s("displayName").ifBlank {i.runtime.rid})
                    }
                }
            }
            repeat(3-row.size){Spacer(Modifier.weight(1f))}
        }
    }
}

@Composable internal fun Folder(device:String,selected:J?,select:(J?)->Unit) {
    val projects=load("/projects")
    val a=actions()
    var path by rememberSaveable(device) { mutableStateOf("~") }
    var folder by rememberSaveable(device) { mutableStateOf("") }
    var result by remember { mutableStateOf<J?>(null) }
    val api=Server.current
    var error by remember {mutableStateOf("")}
    var refresh by remember {mutableIntStateOf(0)}
    LaunchedEffect(device,path,refresh) {
        result=null;error=""
        try { result=api.call("/connectors/"+device.enc()+"/fs/list","POST",obj("root" to path,"path" to ".")).getJSONObject("result") }
        catch(e:Exception){error=e.hint()}
    }
    Heading(uiText("选文件夹"))
    Status(projects)
    val list=projects.data?.rows("projects").orEmpty().filter {it.cid==device}
    Wrap { list.forEach { p -> Act(p.s("name"),selected?.id==p.id){select(p)} } }
    selected?.let { Note("✓ "+it.s("workspacePath"),green) }
    val root=result?.s("path").orEmpty()
    if(error!="") {Note(error,red);Act(uiText("重试")){refresh++}}
    else if(result==null) Note(uiText("加载中…"))
    else Panel {
        Note(root)
        Field(uiText("新建文件夹名称（可选）"),folder){folder=it;select(null)}
        Note(uiText("留空使用所选目录"))
        Wrap {
            Act(uiText("主目录")){path="~";select(null)}
            Act(uiText("上一级")){path=root.replace('\\','/').substringBeforeLast('/').ifEmpty {"/"};select(null)}
            Act(uiText("选择此目录"),true,!a.busy && root!=""){
                a.run {
                    val name=folder.trim()
                    require(name !in listOf(".","..") && name.none {it=='/' || it=='\\'}){uiText("请输入单个文件夹名称")}
                    val known=list.find { it.s("workspacePath")==root && name=="" }
                    val p=known ?: call("/projects","POST",obj("connectorId" to device,"workspacePath" to root,
                        "name" to name.ifEmpty {root.replace('\\','/').substringAfterLast('/').ifBlank{uiText("项目")}},"manuallyCreated" to name.isNotBlank())).getJSONObject("project")
                    select(p);projects.refresh();folder=""
                }
            }
        }
        Feedback(a)
        result?.rows("entries")?.filter {it.s("type")=="directory" && !it.s("name").startsWith(".")}?.forEach { d ->
            Text("▸  "+d.s("name"),Modifier.fillMaxWidth().clickable {path=d.s("path");select(null)}.padding(vertical=12.dp))
        }
    }
}
