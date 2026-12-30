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

internal fun noticeBody(n:J,id:String,response:J?,op:String):J {
    val meta=n.optJSONObject("metadata")
    val owner=meta?.s("ownerGeneration").orEmpty()
    val revision=meta?.opt("requestRevision") as? Number
    val data=if(owner!="" && revision!=null)
        obj("ownerGeneration" to owner,"requestRevision" to revision,"responseOperationId" to op,"response" to response)
    else response
    return obj("actionId" to id,"input" to data)
}

@Composable private fun Questions(ui:J):J? {
    val questions=ui.rows("questions")
    if(ui.optInt("version")!=1 || questions.isEmpty() || questions.distinctBy {it.id}.size!=questions.size)return null
    var complete=true
    val answers=J()
    for(q in questions) key(q.id) {
        val multiple=q.optBoolean("multiple")
        val picks=remember {mutableStateListOf<String>()}
        var custom by remember {mutableStateOf("")}
        if(q.s("header")!="")Heading(q.s("header"))
        Text(q.s("prompt"))
        for(o in q.rows("options")) {
            Act(o.s("label"),o.id in picks){
                if(!picks.remove(o.id)) {
                    if(!multiple) { picks.clear();custom="" }
                    picks.add(o.id)
                }
            }
            if(o.s("description")!="")Note(o.s("description"))
        }
        if(q.optBoolean("allowCustom",true))Field(uiText("其他"),custom){
            if(!multiple && it.isNotBlank())picks.clear()
            custom=it
        }
        if(q.id.isBlank() || q.s("prompt")=="" || (picks.isEmpty() && custom.isBlank()))complete=false
        answers.put(q.id,obj("optionIds" to JSONArray(picks.toList()),"customText" to custom.trim().ifBlank{null}))
    }
    return if(complete)obj("answers" to answers) else null
}

@Composable internal fun RuntimeDialog(ui:J,meta:J?):J? {
    val kind=ui.s("kind")
    val result=obj("kind" to kind,"status" to "submitted")
    return when(kind) {
        "select" -> {
            var value by remember {mutableStateOf("")}
            Wrap {ui.rows("options").forEach { option->Act(option.s("label"),value==option.id){value=option.id} }}
            if(value=="")null else result.put("optionId",value)
        }
        "confirm" -> {
            var confirmed by remember {mutableStateOf(false)}
            Row(verticalAlignment=Alignment.CenterVertically) {
                Checkbox(confirmed,{confirmed=it})
                Text(uiText("确认"))
            }
            result.put("value",confirmed)
        }
        "input","editor" -> {
            var text by remember {mutableStateOf(ui.s("initialValue"))}
            Field(uiText("回复"),text,if(kind=="editor")5 else 1){text=it}
            result.put("text",text)
        }
        "form" -> {
            val schema=meta?.optJSONObject("formSchema") ?: ui.optJSONObject("formSchema")
            if(schema==null){Note(uiText("缺少表单定义"),red);null}
            else SchemaFields(schema)?.let {obj("kind" to "form","values" to it)}
        }
        else -> {Note(uiText("无法识别该操作，请更新客户端"),red);null}
    }
}

@Composable internal fun Respond(n:J,path:String,a:Actions,refresh:()->Unit) {
    val choices=n.rows("actions")
    val meta=n.optJSONObject("metadata")
    val form=choices.mapNotNull {it.optJSONObject("input")?.optJSONObject("uiSchema")}
        .find {it.s("component")=="runtimeDialog"} ?: if(meta?.s("kind")=="form")meta else null
    key(n.s("noticeId"),n.optInt("revision"),meta?.s("ownerGeneration"),meta?.s("requestRevision")) {
        var sent by remember {mutableStateOf(false)}
        val dialog=form?.let {RuntimeDialog(it,meta)}
        for(choice in choices) key(choice.s("actionId")) {
            val id=choice.s("actionId")
            val input=choice.optJSONObject("input")
            val ui=input?.optJSONObject("uiSchema")
            val question=ui?.s("component")=="inputRequest"
            val accepts=form!=null && id in setOf("accept","submit")
            val answer=when {
                question->Questions(requireNotNull(ui))
                accepts->dialog
                else->null
            }
            val valid=answer!=null || (!question && !accepts && input?.optBoolean("required")!=true)
            val op=remember(answer?.toString()){operation()}
            Act(choice.s("label","actionId"),choice.s("style")=="primary",valid && !sent && !a.busy,choice.s("style")=="destructive") {
                a.run {
                    call("$path/runtime/notices/"+n.s("noticeId").enc()+"/respond","POST",noticeBody(n,id,answer,op))
                    sent=true
                    refresh()
                }
            }
        }
        if(sent)Note(uiText("已提交，等待同步"))
    }
}
