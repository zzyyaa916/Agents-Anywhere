package com.agentsanywhere.app.nativeui

import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

internal fun J.effortName(): String {
    val name=s("displayName","id")
    if(englishUI) return name
    return when(id.lowercase().ifEmpty { name.lowercase() }){
        "none" -> "无"
        "off" -> "关闭"
        "minimal" -> "最低"
        "low" -> "低"
        "medium" -> "中"
        "high" -> "高"
        "xhigh" -> "很高"
        "max" -> "最高"
        "ultra" -> "极高"
        "persistent" -> "持续思考"
        "default" -> "默认"
        "auto" -> "自动"
        else -> name
    }
}

internal fun J.modelName():String {
    val name=s("displayName","id")
    if(englishUI) return name
    return name.replace(Regex("^Default(?=\\s|$)",RegexOption.IGNORE_CASE),"默认")
}

internal data class PermissionChoice(val key:String,val label:String,val description:String,
    val enabled:Boolean,val selected:Boolean)

private fun J.permissionText(runtime:String):Pair<String,String> {
    val meta=optJSONObject("metadata")
    val key=meta?.optJSONObject("i18n")?.s("labelKey").orEmpty()
        .substringAfter("permissionModes.").removeSuffix(".label")
    val raw=s("displayName","id")
    if(englishUI)return raw to s("description")
    val mode=key.ifEmpty { meta?.s("preset").orEmpty() }.ifEmpty { id }.ifEmpty { raw }
    return when(mode.lowercase().replace(Regex("[-_ ]"),"")){
        "requestapproval" -> "请求批准" to "编辑外部文件和使用互联网时始终询问"
        "autoreview" -> "自动审核" to "仅对检测到的风险操作请求批准"
        "fullaccess" -> "完全访问权限" to "可不受限制地访问互联网和您电脑上的任何文件"
        "claude.default","default" -> "询问权限" to "使用 Claude Code 默认的高风险工具确认方式。"
        "claude.acceptedits","acceptedits" -> "接受编辑" to "自动接受文件编辑，其他高风险工具仍会询问。"
        "claude.plan","plan" -> "计划模式" to "允许规划，但不执行写入或命令。"
        "claude.auto" -> "自动模式" to "使用 Claude Code 的自动分类器判断高风险操作。"
        "claude.dontask","dontask" -> "不询问" to "拒绝未获批准的工具，不再弹出权限确认。"
        "claude.bypasspermissions","bypasspermissions" -> "完全访问权限" to "跳过权限确认，允许不受限制地使用工具。"
        "dsh.readonly","readonly" -> "仅可查看" to ""
        "dsh.workspacewrite","workspacewrite" -> "工作区内修改" to ""
        "dsh.fullaccess","dangerfullaccess" -> "完全权限" to ""
        "dsh.auto","auto" -> (if(runtime=="dsh")"自动审核" else "自动模式") to ""
        else -> if(raw.equals("Auto review",true)) "自动审核" to "" else raw to s("description")
    }
}

// Resolve in the same order as the web workspace, never inherit another instance’s grants.
internal fun permissionCapability(capabilities:J?, session:J)=sessionCapability(capabilities,session,"catalog.permission")

internal fun sessionCapability(capabilities:J?, session:J, name:String):J? {
    val matches=capabilities?.rows("capabilities").orEmpty().filter { it.s("capabilityId")==name }
    val instance=session.s("runtimeId","runtime")
    val runtime=session.s("runtimeType","runtime")
    return matches.find { instance.isNotBlank() && it.s("runtimeId")==instance }
        ?: matches.find { runtime.isNotBlank() && it.s("runtime")==runtime && it.s("runtimeId").isBlank() }
        ?: matches.find { it.s("runtime","runtimeId").isBlank() }
}

internal fun permissionChoices(catalog:J?,state:J?):List<PermissionChoice>{
    val rows=catalog?.rows("permissions").orEmpty()
    val selection=state?.optJSONObject("selections")?.s("permission").orEmpty()
    val preset=state?.optJSONObject("metadata")?.optJSONObject("permissionPreset")?.s("id").orEmpty()
    val current=when {
        selection.isNotBlank() -> rows.find {it.s("selectionId")==selection}
        preset.isNotBlank() -> rows.find {it.id==preset || it.optJSONObject("metadata")?.s("preset")==preset}
        else -> rows.find {it.optBoolean("default") && it.available()}
    }
    return rows.map {item->
        val (label,description)=item.permissionText(catalog?.s("runtime").orEmpty())
        val key=item.s("selectionId")
        PermissionChoice(key,label,description,key.isNotBlank() && item.available(),item===current)
    }
}

@Composable internal fun PermissionMenu(choices:List<PermissionChoice>,enabled:Boolean,select:(String)->Unit){
    if(choices.isEmpty()) return
    var expanded by remember {mutableStateOf(false)}
    val current=choices.find {it.selected}
    Box(Modifier.widthIn(max=130.dp)){
        TextButton(onClick={expanded=true},enabled=enabled,contentPadding=PaddingValues(horizontal=4.dp),
            modifier=Modifier.heightIn(min=32.dp)){
            Text((current?.label ?: bilingual("选择权限","Select permissions"))+" ▾",
                color=if(enabled)ink else chatMuted,fontSize=12.sp,lineHeight=16.sp,maxLines=1,overflow=TextOverflow.Ellipsis)
        }
        DropdownMenu(expanded=expanded && enabled,onDismissRequest={expanded=false},
            modifier=Modifier.widthIn(max=292.dp),containerColor=paper) {
            choices.forEach { option->
                DropdownMenuItem(enabled=option.enabled,text={
                    Column {
                        Text(option.label,fontSize=14.sp)
                        if(option.description.isNotBlank())Text(option.description,color=chatMuted,fontSize=12.sp,lineHeight=17.sp)
                    }
                },trailingIcon={if(option.selected)Text("✓",color=blue)},onClick={
                    expanded=false
                    if(!option.selected)select(option.key)
                })
            }
        }
    }
}
