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

import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.ui.text.font.FontFamily
import java.io.File

internal fun J.updateText(content:String):J {
    require(!optBoolean("truncated") && !optBoolean("binary") && s("sha256").isNotEmpty() && s("path").isNotBlank())
    return obj("path" to s("path"),"content" to content,"ifMatch" to s("sha256"))
}
@Composable internal fun Files(session:J,insert:((String)->Unit)?=null,setDirty:(Boolean)->Unit) {
    val path="/sessions/"+session.id.enc()+"/file-grants"
    val r=load(path)
    val a=actions()
    var selected by remember {mutableStateOf("")}
    var draft by remember {mutableStateOf("")}
    var pending by remember {mutableStateOf<J?>(null)}
    var revoke by remember {mutableStateOf<J?>(null)}
    var access by remember {mutableStateOf(false)}
    var locked by remember {mutableStateOf(false)}
    Status(r);Feedback(a)
    val data=r.data ?: return
    val grants=data.rows("grants")
    val cwd=data.s("sessionCwd")
    val work=data.optBoolean("workdirAuthorized")
    val allowed=(grants.map {it.s("root")}+listOfNotNull(cwd.takeIf {work})).distinct().filter(String::isNotBlank)
    val root=selected.takeIf {it in allowed} ?: allowed.firstOrNull().orEmpty()
    fun grant(request:J) {
        a.run {
            try {
                call(path,"POST",request)
                selected=request.s("root");draft="";r.refresh()
            } catch(e:ApiException) {
                if(e.statusCode==428 && !request.optBoolean("confirmBroad"))pending=request else throw e
            }
        }
    }
    Act(uiText("文件访问授权"),enabled=!locked){access=!access}
    if(access || root=="") Panel {
        if(!work && cwd!="") {
            Note(cwd)
            Act(uiText("授权工作目录"),enabled=!a.busy){grant(obj("kind" to "workdir","root" to cwd))}
        }
        grants.forEach { g->
            Row(verticalAlignment=Alignment.CenterVertically){
                Text(g.s("root"),Modifier.weight(1f))
                Act(uiText("撤销"),danger=true,enabled=!a.busy){revoke=g}
            }
        }
        Field(uiText("额外目录"),draft){draft=it}
        Act(uiText("添加授权"),true,!a.busy && draft.isNotBlank()){grant(obj("kind" to "extra","root" to draft.trim()))}
    }
    pending?.let { body->Confirm(uiText("确认授权"),uiText("授权范围较大。请确认允许本会话访问 ")+body.s("root"),{pending=null}){
        grant(body.put("confirmBroad",true))
    }}
    revoke?.let { g-> Confirm(uiText("撤销授权"),g.s("root"),{revoke=null}){
        a.run {call(path+"/"+g.id.enc(),"DELETE",J());selected="";r.data=null;r.refresh()}
    }}
    if(root!="") {
        Wrap {allowed.forEach {dir->Act(dir,dir==root,!locked){selected=dir}}}
        if(!access)key(root) { Browser(session,root,if(root==cwd)insert else null){locked=it;setDirty(it)} }
    }
}
@Composable private fun Browser(session:J,root:String,insert:((String)->Unit)?,dirty:(Boolean)->Unit) {
    val base="/connectors/"+session.cid.enc()+"/fs/"
    val query="?root="+root.enc()+"&sessionId="+session.id.enc()
    val stack=remember {mutableStateListOf(".")}
    val path=stack.last()
    var listing by remember {mutableStateOf<J?>(null)}
    var document by remember {mutableStateOf<J?>(null)}
    var save by remember {mutableStateOf(false)}
    var editing by remember {mutableStateOf(false)}
    var draft by remember {mutableStateOf("")}
    var message by remember {mutableStateOf("")}
    var refresh by remember {mutableIntStateOf(0)}
    val api=Server.current
    val ctx=LocalContext.current
    val a=actions()
    var download by remember {mutableStateOf<J?>(null)}
    val target=rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument("application/octet-stream")){uri->
        val file=download
        if(file!=null && uri!=null) a.run {
            val data=call(base+"read"+query,"POST",obj("path" to file.s("path"))).getJSONObject("result")
            val transfer=RemoteFileTransfer(file.s("path"),file.s("name"),data.getLong("size"),data.getString("sha256"),
                data.s("mediaType"),data.s("transferId"),data.getString("downloadUrl"))
            val backend=this as NativeApi
            withContext(Dispatchers.IO) {
                val temp=File(ctx.cacheDir,operation())
                try {
                    FilesApi(backend.client).downloadFile(backend.host,backend.token(),transfer,temp)
                    checkNotNull(ctx.contentResolver.openOutputStream(uri)).use {out->temp.inputStream().use {it.copyTo(out)}}
                } finally {temp.delete()}
            }
            message=uiText("下载完成")
        }
        download=null
    }
    LaunchedEffect(path,refresh) {
        listing=null;a.error=""
        try {
            listing=api.call(base+"list?sessionId="+session.id.enc(),"POST",obj("root" to root,"path" to path)).getJSONObject("result")
        } catch(e:Exception){a.error=e.hint()}
    }
    Feedback(a)
    if(message!="")Note(message)
    val file=document
    if(file!=null) {
        Heading(file.s("name"))
        val editable=!file.optBoolean("binary") && !file.optBoolean("truncated") && file.s("sha256")!=""
        if(editing) {
            Field(uiText("文件内容"),draft,8){draft=it;dirty(it!=file.optString("content"))}
            Wrap {
                Act(uiText("取消"),enabled=!a.busy){editing=false;dirty(false)}
                Act(uiText("保存"),true,!a.busy && draft!=file.optString("content")){save=true}
            }
            if(save) Confirm(uiText("保存文件"),file.s("path"),{save=false}) {
                val value=draft
                a.run {
                    try {
                        val result=call(base+"write"+query,"POST",file.updateText(value)).getJSONObject("result")
                        document=J(file.toString()).put("content",value).put("sha256",result.getString("sha256"))
                        editing=value!=draft;dirty(editing);message=uiText("已保存")
                    } catch(e:ApiException) {
                        if(e.statusCode==409 || e.statusCode==412)message=uiText("远端文件已更改。已保留编辑内容，请复制后重新读取。")
                        else throw e
                    }
                }
            }
        } else {
            Wrap {
                Act(uiText("返回文件列表")){document=null}
                if(editable) Act(uiText("编辑")){draft=file.optString("content");editing=true}
            }
            if(file.optBoolean("truncated"))Note(uiText("文件过大，仅预览部分内容"))
            if(file.optBoolean("binary"))Note(uiText("二进制文件，请下载查看"))
            else SelectionContainer {Text(file.optString("content"),fontFamily=FontFamily.Monospace,fontSize=13.sp)}
        }
    } else {
        Wrap {
            if(stack.size>1) Act(uiText("上一级"),enabled=!a.busy){stack.removeAt(stack.lastIndex)}
            Act(uiText("刷新"),enabled=!a.busy){refresh++}
        }
        if(listing==null && a.error=="")Note(uiText("加载中…"))
        listing?.rows("entries")?.forEach { row->
            val dir=row.s("type")=="directory"
            Row(verticalAlignment=Alignment.CenterVertically) {
                if(dir)Symbol(9)
                Text(row.s("name"),Modifier.weight(1f).clickable(enabled=!a.busy) {
                    if(dir)stack.add(row.s("path"))
                    else a.run {document=call(base+"readText"+query,"POST",obj("path" to row.s("path"),"maxBytes" to 1048576))}
                }.padding(12.dp))
                if(!dir && insert!=null) Act(uiText("用 @ 引用"),enabled=!a.busy){insert(row.s("path"))}
                if(!dir)Act(uiText("下载"),enabled=!a.busy){download=row;target.launch(row.s("name"))}
            }
        }
    }
}
