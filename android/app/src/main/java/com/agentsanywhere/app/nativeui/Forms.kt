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

internal fun typedValue(field:J,text:String):Any?=when(field.s("type")) {
    "integer"->text.toLongOrNull()
    "number"->text.toDoubleOrNull()?.takeIf {it.isFinite()}
    "array"->runCatching {JSONArray(text)}.getOrNull()
    "object"->runCatching {J(text)}.getOrNull()
    else->text
}
internal fun fits(field:J,value:Any):Boolean {
    if(value is Number && (value.toDouble()<field.optDouble("minimum",Double.NEGATIVE_INFINITY) ||
            value.toDouble()>field.optDouble("maximum",Double.POSITIVE_INFINITY)))return false
    if(value is String && value.length !in field.optInt("minLength",0)..field.optInt("maxLength",Int.MAX_VALUE))return false
    if(value is JSONArray && value.length() !in field.optInt("minItems",0)..field.optInt("maxItems",Int.MAX_VALUE))return false
    val options=field.optJSONArray("enum")
    return options==null || (0 until options.length()).any {options.opt(it)==value}
}
@Composable internal fun SchemaFields(schema:J,initial:J=J(),ui:J=J(),secrets:J=J(),prefix:String="",depth:Int=0):J? {
    val props=schema.optJSONObject("properties") ?: return if(schema.s("type")=="object" && !schema.has("required"))initial else null
    val required=schema.strings("required")
    val result=J(initial.toString())
    val order=(ui.strings("order")+props.keys().asSequence().toList()).distinct().filter {props.has(it)}
    var valid=true
    for(k in order)key(k){
        val field=props.optJSONObject(k) ?: J()
        val view=ui.optJSONObject(k)
        val saved=secrets.optJSONObject(prefix+k)?.optBoolean("set")==true
        val secret=field.optBoolean("writeOnly") || field.s("format")=="password" || view?.s("widget")=="password" ||
            k.lowercase().endsWith("apikey") || k.lowercase() in listOf("token","password","secret","clientsecret","access_token")
        val title=(view?.s("label")?.ifBlank {null} ?: field.s("title").ifBlank {k})+if(k in required)" *" else ""
        val initialValue=if(secret)null else initial.opt(k) ?: field.opt("default")
        val type=field.s("type")
        val option=field.optJSONArray("enum")
        val sub=field.optJSONObject("items")
        val names=field.strings("enumNames")
        val mandatory=k in required && !saved
        var error=false
        val value:Any?=when {
            field.optBoolean("readOnly")-> {Note(title+" · "+if(secret)uiText("已配置") else initialValue?.toString().orEmpty());initialValue}
            type=="object" && field.has("properties") && depth<5-> {
                var opened by remember {mutableStateOf(mandatory || initialValue is J || secrets.keys().asSequence().any {it.startsWith(prefix+k+".")})}
                if(!mandatory)Toggle(title,opened){opened=it} else Heading(title)
                if(opened){
                    val nested=SchemaFields(field,initialValue as? J ?: J(),view ?: J(),secrets,prefix+k+".",depth+1)
                    if(nested==null)error=true
                    nested
                }else null
            }
            type=="boolean"->{
                var v by remember {mutableStateOf(initialValue as? Boolean)}
                Toggle(title,v==true){v=it}
                v ?: if(mandatory)false else null
            }
            option!=null-> {
                var index by remember {mutableIntStateOf((0 until option.length()).indexOfFirst {option.get(it)==initialValue})}
                Heading(title,size=14)
                Wrap {
                    if(!mandatory)Act(uiText("默认"),index<0){index=-1}
                    for(i in 0 until option.length())Act(names.getOrNull(i) ?: option.get(i).toString(),index==i){index=i}
                }
                if(index<0)null else option.get(index)
            }
            type=="array" && sub?.has("enum")==true->{
                val values=remember {mutableStateListOf<String>().apply {
                    val arr=initialValue as? JSONArray
                    if(arr!=null)for(i in 0 until arr.length())add(arr.getString(i))
                }}
                Heading(title,size=14)
                Wrap {sub.strings("enum").forEach { o->Act(o,o in values){if(!values.remove(o))values.add(o)} }}
                JSONArray(values.toList())
            }
            else->{
                var text by remember {mutableStateOf(initialValue?.takeUnless {it==J.NULL}?.toString().orEmpty())}
                if(secret)Secret(title+if(saved)uiText("（留空保留）") else "",text){text=it}
                else Field(title,text,if(type in listOf("object","array") || view?.s("widget")=="textarea")3 else 1){text=it}
                if(text.isEmpty())null else typedValue(field,text).also {if(it==null)error=true}
            }
        }
        if(value==null)result.remove(k) else result.put(k,value)
        if(field.s("description")!="")Note(field.s("description"))
        if(error || (mandatory && value==null) || (value!=null && !fits(field,value))){
            valid=false
            Note(if(value==null && !error)uiText("请填写必填项") else uiText("请检查格式或取值范围"),red)
        }
    }
    return result.takeIf {valid && required.all {k->it.has(k) || secrets.optJSONObject(prefix+k)?.optBoolean("set")==true}}
}

@Composable internal fun RuntimeManager(path:String,instances:Resource,online:Boolean) {
    var open by remember {mutableStateOf(false)}
    val a=actions()
    Act(uiText("管理运行实例"),enabled=online){open=!open}
    if(!open)return
    val types=load("$path/runtime-types")
    var choice by remember {mutableStateOf<Pair<J,Boolean>?>(null)}
    var remove by remember {mutableStateOf<J?>(null)}
    Feedback(a);Status(types)
    Panel {
        Heading(uiText("添加 AI"))
        Act(uiText("重新检测"),enabled=!a.busy){a.run {call("$path/runtime-types/discover","POST",J());types.refresh();instances.refresh()}}
        Wrap {
            types.data?.rows("runtimeTypes")?.forEach { t->
                Act(t.s("displayName","runtimeType"),enabled=t.optBoolean("available") && !a.busy){choice=t to true}
            }
        }
    }
    for(runtime in instances.data?.rows("runtimes").orEmpty()){
        val url="$path/runtimes/"+runtime.rid.enc()
        Panel {
            Heading(runtime.s("name","displayName","runtimeType"))
            if(runtime.s("reason")!="")Note(runtime.s("reason"))
            Toggle(uiText("启用"),runtime.optBoolean("active"),!a.busy && online){on->
                a.run {call("$url/active","PUT",obj("active" to on));instances.refresh()}
            }
            Wrap {
                Act(uiText("配置")){choice=runtime to false}
                if(runtime.optBoolean("configured"))Act(uiText("删除实例配置"),danger=true){remove=runtime}
            }
        }
    }
    choice?.let { (item,fresh)->
        val url="$path/runtimes"+if(fresh)"" else "/"+item.rid.enc()
        val detail=load(if(fresh)"" else url)
        val runtime=if(fresh)item else detail.data
        Sheet(if(fresh)uiText("添加 AI") else uiText("运行实例配置"),{if(!a.busy)choice=null}){
            Feedback(a);Status(detail)
            if(runtime!=null)key(runtime) {
                var name by remember {mutableStateOf(runtime.s("name","displayName"))}
                var active by remember {mutableStateOf(false)}
                var reset by remember {mutableStateOf(false)}
                Field(uiText("实例名称"),name){name=it}
                if(fresh)Toggle(uiText("立即启用"),active){active=it}
                else Act(uiText("重命名"),enabled=!a.busy && name.isNotBlank() && name!=runtime.s("name")){
                    a.run {call(url,"PATCH",obj("name" to name.trim()));instances.refresh();choice=null}
                }
                val schema=runtime.optJSONObject("schema")
                if(schema==null && !fresh)Note(uiText("该实例未提供配置表单"))
                else {
                    val initial=(if(reset || fresh)null else runtime.optJSONObject("config")) ?: runtime.optJSONObject("defaults") ?: J()
                    val fields=key(reset){if(schema==null)initial else SchemaFields(schema,initial,runtime.optJSONObject("uiSchema") ?: J(),runtime.optJSONObject("secretFields") ?: J())}
                    Act(if(reset)uiText("恢复原值") else uiText("使用默认值")){reset=!reset}
                    Act(uiText("保存配置"),true,fields!=null && name.isNotBlank() && online && !a.busy){
                        a.run {
                            if(fresh)call(url,"POST",obj("runtimeType" to runtime.s("runtimeType"),"name" to name.trim(),"config" to fields,"active" to active))
                            else call("$url/config","PUT",obj("config" to fields))
                            instances.refresh();choice=null
                        }
                    }
                }
            }
        }
    }
    remove?.let {item->
        val name=item.s("name","displayName")
        var typed by remember {mutableStateOf("")}
        Sheet(uiText("删除实例配置"),{if(!a.busy)remove=null}){
            Feedback(a)
            Note(bilingual("将停止实例并删除关联会话及文件，无法撤销。输入实例名称「$name」确认。","This stops the instance and deletes related sessions and files permanently. Type “$name” to confirm."),red)
            Field(uiText("确认实例名称"),typed){typed=it}
            Act(uiText("确认删除"),danger=true,enabled=typed==name && name!="" && online && !a.busy) {
                a.run {call("$path/runtimes/"+item.rid.enc()+"/config","DELETE",J());remove=null;instances.refresh()}
            }
        }
    }
}
