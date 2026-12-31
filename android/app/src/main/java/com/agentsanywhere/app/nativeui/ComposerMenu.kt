package com.agentsanywhere.app.nativeui

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

private val skillPrefix=Regex("""^/([\w.-]+)(?:\s+|$)""")

private fun installedPrefix(text:String,installed:List<J>)=skillPrefix.find(text)?.takeIf { match ->
    installed.any {it.s("name")==match.groupValues[1]}
}

internal fun skillDraft(text:String,name:String,installed:List<J>):String {
    val rest=installedPrefix(text,installed)?.let { text.drop(it.value.length) } ?: text
    return "/$name $rest"
}

internal fun messageSkills(text:String,installed:List<J>,defaults:List<String>):List<String> {
    val selected=installedPrefix(text,installed)?.groupValues?.get(1)
    return (listOfNotNull(selected)+defaults).distinct()
}

@Composable internal fun ComposerMenu(enabled:Boolean,installed:List<J>,pick:()->Unit,
    insertSkill:(String)->Unit,tool:(String)->Unit) {
    var open by remember {mutableStateOf(false)}
    Box {
        ChatButton(ChatGlyph.Plus,uiText("添加与模式"),outlined=true,enabled=enabled){open=true}
        DropdownMenu(expanded=open,onDismissRequest={open=false},containerColor=paper,
            shape=RoundedCornerShape(14.dp),modifier=Modifier.width(280.dp)) {
            @Composable fun section(label:String) {
                Text(label,Modifier.padding(horizontal=14.dp,vertical=5.dp),fontSize=12.sp,color=chatMuted)
            }
            @Composable fun option(label:String,hint:String="",action:()->Unit) {
                Row(Modifier.fillMaxWidth().clickable { open=false;action() }.heightIn(min=40.dp)
                    .padding(horizontal=14.dp,vertical=8.dp),horizontalArrangement=Arrangement.spacedBy(12.dp)) {
                    Text(label,Modifier.weight(1f,fill=false),color=ink,fontSize=14.sp,maxLines=1,overflow=TextOverflow.Ellipsis)
                    if(hint.isNotBlank())Text(hint,Modifier.widthIn(max=144.dp),fontSize=12.sp,color=chatMuted,
                        maxLines=1,overflow=TextOverflow.Ellipsis)
                }
            }
            section(uiText("添加"))
            option(uiText("文件和图片"),action=pick)
            option(uiText("项目文件")){tool(uiText("项目文件"))}
            HorizontalDivider(color=line)
            section(uiText("模式"))
            option(uiText("计划模式"),bilingual("先出方案，同意后执行","Plan before executing")){tool(uiText("计划模式"))}
            option(uiText("目标模式"),bilingual("持续追到完成为止","Work toward a goal")){tool(uiText("目标模式"))}
            HorizontalDivider(color=line)
            if(installed.isNotEmpty()){
                section(uiText("常用技能"))
                installed.sortedWith(compareByDescending<J>{it.optInt("useCount",0)}.thenBy {it.s("name")})
                    .take(4).forEach { skill ->
                        option(skill.s("name"),skill.s("description")){insertSkill(skill.s("name"))}
                    }
            }
            option(uiText("全部技能"),installed.size.toString()){tool(uiText("全部技能"))}
        }
    }
}

@Composable internal fun ChatSkills(installed:List<J>,ready:Boolean,select:(String)->Unit,manage:()->Unit) {
    var query by remember { mutableStateOf("") }
    Field(uiText("搜索技能"),query){query=it}
    val matches=installed.filter {
        it.s("name").contains(query.trim(),true) || it.s("description").contains(query.trim(),true)
    }
    if(ready && matches.isEmpty())Note(uiText(if(installed.isEmpty())"暂无已安装技能" else "没有匹配的技能"))
    matches.forEach {skill->
        Column(Modifier.fillMaxWidth().clickable { select(skill.s("name")) }.padding(vertical=6.dp)) {
            Text("/"+skill.s("name"),color=ink)
            if(skill.s("description").isNotBlank()) Note(skill.s("description"))
        }
    }
    Act(uiText("技能管理"),click=manage)
}
