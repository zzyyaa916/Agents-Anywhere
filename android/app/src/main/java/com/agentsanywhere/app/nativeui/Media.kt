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

import android.provider.OpenableColumns
import android.util.Base64
import android.graphics.BitmapFactory
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.foundation.text.selection.SelectionContainer

internal fun creationExtras(op:String,mode:Int,files:List<J>):J {
    require(mode in 0..2 && files.size<=10)
    val data=obj("attachments" to JSONArray(files))
    if(mode==1)data.put("planningIntent",obj("mode" to "plan","operationId" to op))
    if(mode==2)data.put("goalIntent",obj("mode" to "goal","operationId" to op))
    return data
}

@Composable internal fun PickFirstFiles(files:MutableList<J>,a:Actions) {
    val resolver=LocalContext.current.contentResolver
    val picker=rememberLauncherForActivityResult(ActivityResultContracts.OpenMultipleDocuments()){uris->
        if(uris.isNotEmpty())a.run {
            require(files.size+uris.size<=10){uiText("请最多选择 10 个附件")}
            val used=files.sumOf {it.optInt("size")}
            val result=withContext(Dispatchers.IO){
                var total=used
                uris.map {uri->
                    val name=resolver.query(uri,arrayOf(OpenableColumns.DISPLAY_NAME),null,null,null)?.use {
                        if(it.moveToFirst())it.getString(0) else null
                    } ?: "attachment"
                    val bytes=checkNotNull(resolver.openInputStream(uri)).use {input->
                        val out=java.io.ByteArrayOutputStream()
                        val buf=ByteArray(32768)
                        while(true){
                            val n=input.read(buf)
                            if(n<0)break
                            total+=n
                            require(total<=16*1024*1024){uiText("请将首条消息附件总量控制在 16 MB 内")}
                            out.write(buf,0,n)
                        }
                        out.toByteArray()
                    }
                    require(bytes.isNotEmpty()){uiText("请选择非空附件")}
                    obj("fileId" to "inline_"+operation(),"name" to name,"size" to bytes.size,
                        "mediaType" to (resolver.getType(uri) ?: "application/octet-stream"),"contentBase64" to Base64.encodeToString(bytes,Base64.NO_WRAP))
                }
            }
            files.addAll(result)
        }
    }
    Wrap {
        Act(uiText("添加附件"),enabled=!a.busy && files.size<10){picker.launch(arrayOf("*/*"))}
        files.toList().forEach { file->Act(file.s("name")+" ×",enabled=!a.busy){files.remove(file)} }
    }
}

@Composable internal fun SkillShortcut(cid:String,rid:String,draft:String,set:(String)->Unit):String? {
    if(cid=="" || rid=="")return null
    var expanded by remember(cid,rid){mutableStateOf(false)}
    val slash=draft.startsWith("/")
    val endpoint="/skills?connectorId="+cid.enc()+"&runtimeId="+rid.enc()
    val r=load(if(expanded || slash)endpoint else "")
    val names=r.data?.rows("skills").orEmpty().map {it.s("name")}.filter {it!=""}
    val prefix=if(slash)draft.substringBefore(' ').drop(1) else ""
    Act(uiText("/ 技能"),expanded){expanded=!expanded}
    if(expanded || (slash && !draft.contains(" "))){
        Status(r)
        if(r.data!=null && names.isEmpty())Note(uiText("暂无已安装技能"))
        Wrap {names.filter {it.contains(prefix,true)}.forEach {name->
            Act("/"+name){set("/"+name+" "+if(slash)draft.substringAfter(' ',"") else draft);expanded=false}
        }}
    }
    return names.find {it==prefix}
}

@Composable internal fun AttachmentCard(path:String,file:J) {
    val name=file.s("name").ifBlank{uiText("附件")}
    val id=file.s("fileId","id")
    var preview by remember(id){mutableStateOf(false)}
    Act(name,enabled=id!=""){preview=true}
    if(!preview)return
    val api=Server.current
    val ctx=LocalContext.current
    val a=actions()
    var bytes by remember(id){mutableStateOf<ByteArray?>(null)}
    var media by remember(id){mutableStateOf(file.s("mediaType"))}
    val save=rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument("application/octet-stream")) {uri->
        val content=bytes
        if(uri!=null && content!=null)a.run {withContext(Dispatchers.IO){checkNotNull(ctx.contentResolver.openOutputStream(uri)).use {it.write(content)}}}
    }
    fun fetch(){a.run {
        val item=api.call(path+"/attachments/"+id.enc(),"GET",J())
        media=item.s("mediaType").ifBlank {media}
        bytes=withContext(Dispatchers.Default){Base64.decode(item.getString("contentBase64"),Base64.DEFAULT)}
    }}
    LaunchedEffect(id){fetch()}
    Sheet(name,{preview=false}){
        Feedback(a)
        val data=bytes
        if(data!=null) {
            Note(media+" · "+data.size+" B")
            if(media.startsWith("image/")){
                val image by produceState<android.graphics.Bitmap?>(null,data){
                    value=withContext(Dispatchers.Default){
                        val options=BitmapFactory.Options().apply {inJustDecodeBounds=true}
                        BitmapFactory.decodeByteArray(data,0,data.size,options)
                        options.inJustDecodeBounds=false
                        options.inSampleSize=1
                        while(maxOf(options.outWidth,options.outHeight)/options.inSampleSize>1600)options.inSampleSize*=2
                        BitmapFactory.decodeByteArray(data,0,data.size,options)
                    }
                }
                image?.let {Image(it.asImageBitmap(),name,Modifier.fillMaxWidth())}
            }else if(media.startsWith("text/") || media=="application/json") {
                SelectionContainer {Text(String(data,0,minOf(data.size,65536),Charsets.UTF_8))}
                if(data.size>65536)Note(uiText("仅显示前 64 KB，下载可查看完整内容"))
            }else Note(uiText("下载后在系统应用中查看"))
            Act(uiText("下载"),true,!a.busy){save.launch(name.substringAfterLast('/'))}
        }else if(!a.busy)Act(uiText("重试")){fetch()}
    }
}
