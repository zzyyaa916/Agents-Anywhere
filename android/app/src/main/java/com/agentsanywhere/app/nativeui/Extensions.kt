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

internal fun keyValues(entries:List<Pair<String,String>>):J=J().apply {
    for((k,v) in entries) {
        val key=k.trim()
        require(key.isNotBlank() && !has(key) && !key.contains('\n') && !v.contains('\n')){uiText("请检查空白或重复的名称")}
        put(key,v)
    }
}
@Composable internal fun McpEditor(r:Resource,a:Actions,path:String) {
    val devices=load("/connectors")
    var cid by remember {mutableStateOf("")}
    var rid by remember {mutableStateOf("")}
    var name by remember {mutableStateOf("")}
    var value by remember {mutableStateOf("")}
    var kind by remember {mutableIntStateOf(0)}
    var pending by remember {mutableStateOf<J?>(null)}
    var remove by remember {mutableStateOf<J?>(null)}
    val rows=remember {mutableStateListOf<Pair<String,String>>()}
    val servers=r.data?.rows("servers").orEmpty()
    servers.forEach {s->
        Panel {
            Heading(s.s("id","key"))
            Note((devices.data?.rows("connectors")?.find {it.id==s.cid}?.s("name") ?: s.cid)+" · "+s.s("runtimeId").ifBlank{uiText("全部实例")})
            Note(if(s.optBoolean("commandConfigured"))"stdio" else "HTTP")
            Toggle(uiText("启用"),s.optBoolean("enabled",true),!a.busy){on->
                a.run {call(path+"/"+s.s("key").enc(),"PATCH",obj("enabled" to on));r.refresh()}
            }
            Act(uiText("删除"),danger=true){remove=s}
        }
    }
    remove?.let {s->Confirm(uiText("移除 MCP 服务"),s.id,{remove=null}){a.run {call(path+"/"+s.s("key").enc(),"DELETE",J());r.refresh()}}}
    Panel {
        Heading(uiText("添加 MCP 服务"))
        Status(devices)
        Wrap {devices.data?.rows("connectors")?.forEach { d->Act(d.s("name"),cid==d.id){cid=d.id;rid=""} }}
        if(cid!="") {
            val instances=load("/connectors/"+cid.enc()+"/runtimes")
            Status(instances)
            Act(uiText("全部实例"),rid==""){rid=""}
            val options=instances.data?.rows("runtimes").orEmpty()
                .filter {it.optJSONObject("capabilities")?.optBoolean("mcpManagement")==true}
                .map {Instance(obj("id" to cid),it)}
            AgentCards(options,options.find {it.runtime.rid==rid}?.key.orEmpty()){rid=it.runtime.rid}
        }
        Field(uiText("名称"),name){name=it}
        Segments(listOf("stdio","HTTP"),kind){if(kind!=it){kind=it;value="";rows.clear()}}
        Field(if(kind==0)uiText("命令") else uiText("HTTPS 地址"),value){value=it}
        rows.toList().forEachIndexed { i,row->
            Field(uiText("名称 ")+(i+1),row.first){rows[i]=it to row.second}
            Secret(uiText("值 ")+(i+1),row.second){rows[i]=row.first to it}
            Act(uiText("移除")){rows.removeAt(i)}
        }
        Act(if(kind==0)uiText("添加环境变量") else uiText("添加请求头"),enabled=rows.size<50){rows.add("" to "")}
        val exists=servers.any {it.id==name && it.cid==cid && it.s("runtimeId")==rid}
        Act(if(exists)uiText("替换") else uiText("添加"),true,!a.busy && name.isNotBlank() && value.isNotBlank() && cid!="" && r.data!=null){
            a.run {
                require(kind==0 || value.trim().startsWith("https://")){uiText("请填写 HTTPS 地址")}
                val body=obj("id" to name,"connectorId" to cid,"runtimeId" to rid.ifBlank{null})
                body.put(if(kind==0)"commandText" else "url",value.trim())
                body.put(if(kind==0)"env" else "headers",keyValues(rows))
                pending=body
            }
        }
        pending?.let { body->
            Confirm(uiText("确认配置 MCP 服务"),if(exists)uiText("将替换已有配置，包括原有环境变量和请求头。") else uiText("确认信任该服务并将其添加到所选设备？"),{pending=null}){
                a.run {call(path,"POST",body);value="";rows.clear();name="";r.refresh()}
            }
        }
    }
}
@Composable internal fun ImportSkill(target:Instance,skills:Resource,visible:Boolean,scroll:ScrollState) {
    val a=actions()
    var input by remember {mutableStateOf("")}
    var expanded by remember {mutableStateOf(false)}
    var term by remember {mutableStateOf("")}
    var query by remember {mutableStateOf("")}
    var page by remember {mutableIntStateOf(1)}
    var candidates by remember {mutableStateOf(emptyList<J>())}
    var pick by remember {mutableStateOf<J?>(null)}
    var installed by remember {mutableStateOf("")}
    val results=load(if(query.isEmpty())"" else "/skills/search?q="+query.enc()+"&page=$page&limit=10")
    fun resolve(text:String) {
        expanded=true;input=text;candidates=emptyList();installed=""
        a.run {
            scroll.scrollTo(0)
            val result=call("/skills/resolve","POST",obj("text" to text.trim()))
            if(result.s("kind")=="search"){page=1;term=text.trim();query=term}
            else {
                candidates=result.rows("candidates")
                require(candidates.isNotEmpty()){uiText("请检查技能仓库地址或安装指令")}
            }
        }
    }
    if(!visible)return
    Act((if(expanded)"−  " else "＋  ")+uiText("从链接或安装指令导入")){expanded=!expanded}
    if(expanded) Panel {
        Field(uiText("技能名称、GitHub 地址或安装指令"),input,2){input=it;candidates=emptyList()}
        Act(uiText("识别"),enabled=!a.busy && input.isNotBlank()){resolve(input)}
        if(candidates.size>1)Note(uiText("这个仓库里有多个技能，选一个"))
        candidates.forEach { candidate->
            Heading(candidate.s("name").ifBlank {candidate.s("source")})
            Act(uiText("确认安装"),true,!a.busy){pick=candidate}
        }
    }
    Feedback(a)
    if(installed!="")Note(uiText("已安装")+" · "+installed,green)
    Row(Modifier.fillMaxWidth(),verticalAlignment=Alignment.CenterVertically,horizontalArrangement=Arrangement.spacedBy(8.dp)){
        Box(Modifier.weight(1f)){
            Field(uiText("在 SkillsMP 中搜索技能"),term){term=it.take(200);query=""}
        }
        Act(uiText("搜索"),true,!results.waiting && term.isNotBlank()){
            if(page==1 && query==term.trim())results.refresh()
            page=1;query=term.trim()
        }
    }
    if(query!="") {
        Status(results)
        if(results.data!=null && results.data?.rows("skills").isNullOrEmpty())Note(uiText("没有匹配的技能"))
        results.data?.rows("skills")?.forEach { row->
            Row(verticalAlignment=Alignment.CenterVertically,horizontalArrangement=Arrangement.spacedBy(8.dp)) {
                Column(Modifier.weight(1f)){
                    Heading(listOf(row.s("name"),row.s("author")).filter {it!=""}.joinToString(" · "),size=14)
                    Text(row.s("description"),color=dim,fontSize=12.sp,maxLines=2,overflow=TextOverflow.Ellipsis)
                }
                Act(uiText("选择"),enabled=row.s("githubUrl")!="" && !a.busy){resolve(row.s("githubUrl"))}
            }
            HorizontalDivider()
        }
        val next=results.data?.optJSONObject("pagination")?.optBoolean("hasNext")==true
        if(page>1 || next)Wrap {
            Act(uiText("上一页"),enabled=page>1 && !results.waiting){page--}
            Text(bilingual("第 ${page} 页","Page $page"))
            Act(uiText("下一页"),enabled=next && !results.waiting){page++}
        }
        LaunchedEffect(page){scroll.scrollTo(0)}
    }
    pick?.let { found->
        Confirm(uiText("确认安装技能"),listOf(found.s("source"),found.s("directory","skill"),target.device.s("name"),target.kind).filter {it!=""}.joinToString(" · "),{pick=null}){
            a.run {
                val body=obj("connectorId" to target.device.id,"runtimeId" to target.runtime.rid)
                for(k in listOf("source","skill","ref","directory"))if(!found.isNull(k))body.put(k,found.get(k))
                val result=call("/skills/install","POST",body)
                if(result.s("status")=="selection_required"){
                    candidates=result.rows("candidates").map {child->
                        if(child.s("source").isBlank())child.put("source",found.s("source"))
                        if(child.isNull("ref") && !found.isNull("ref"))child.put("ref",found.get("ref"))
                        if(child.isNull("skill"))child.put("skill",child.s("name"))
                        child
                    }
                    require(candidates.isNotEmpty()){uiText("请检查技能仓库地址或安装指令")}
                } else {
                    installed=found.s("name").ifBlank {found.s("source")}
                    candidates=emptyList();input="";expanded=false;skills.refresh()
                }
            }
        }
    }
}
