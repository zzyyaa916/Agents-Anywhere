package com.agentsanywhere.app.nativeui

import android.graphics.BitmapFactory
import android.util.Base64
import androidx.compose.foundation.*
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.window.Dialog
import com.agentsanywhere.app.api.FilesApi
import com.agentsanywhere.app.api.RemoteFileTransfer
import kotlinx.coroutines.*
import java.io.File

internal val imageExtensions=setOf("png","jpg","jpeg","webp","gif","avif","bmp")

// A timeline path is not a grant. Resolve against the session workdir only,
// then let the existing session-scoped file service check access and symlinks.
internal fun viewedImagePath(root:String,raw:String):String? {
    val base=root.replace('\\','/').trimEnd('/')
    val path=raw.replace('\\','/').removePrefix("./")
    if(root.isBlank() || path.isBlank() || path.contains('\u0000'))return null
    val relative=if(path.startsWith("$base/",ignoreCase=base.getOrNull(1)==':'))
        path.substring(base.length+1) else path
    return relative.takeIf {':' !in it && it.split('/').none {part->part in listOf("",".","..")} &&
        it.substringAfterLast('.',"").lowercase() in imageExtensions}
}

@Composable internal fun ViewedImages(session:J,images:List<J>){
    Row(Modifier.fillMaxWidth()){
        Box(Modifier.width(1.dp).height(96.dp).background(line))
        LazyRow(Modifier.padding(start=12.dp),horizontalArrangement=Arrangement.spacedBy(8.dp)){
            items(images,key={it.id}) {item->ViewedImage(session,item)}
        }
    }
}

private const val IMAGE_LIMIT=25L*1024*1024

@Composable private fun ViewedImage(session:J,item:J){
    val body=item.optJSONObject("content") ?: J()
    val raw=body.s("path").ifBlank {body.arguments()?.s("path","file_path").orEmpty()}
    val root=session.s("cwd")
    val path=viewedImagePath(root,raw)
    val id=body.s("fileId").takeIf {it.matches(Regex("[a-zA-Z0-9_-]+"))}
    val name=raw.replace('\\','/').substringAfterLast('/').ifBlank {body.s("name").ifBlank {uiText("图像")}}
    val api=Server.current
    val cache=LocalContext.current.cacheDir
    var open by remember {mutableStateOf(false)}
    var retry by remember {mutableIntStateOf(0)}
    var unavailable by remember(session.id,id,raw,retry){mutableStateOf(false)}
    val bitmap by produceState<android.graphics.Bitmap?>(null,session.id,id,raw,item.s("status"),retry){
        value=null
        if(item.s("status") in listOf("pending","running"))return@produceState
        try {
            check(item.s("status") !in listOf("failed","cancelled","interrupted"))
            val bytes=if(id!=null){
                val file=api.call("/sessions/"+session.id.enc()+"/attachments/"+id.enc(),"GET",J())
                val encoded=file.getString("contentBase64")
                require(encoded.length<=IMAGE_LIMIT*4/3+4)
                withContext(Dispatchers.Default){Base64.decode(encoded,Base64.DEFAULT)}
            }else{
                require(path!=null && session.id.isNotBlank() && session.cid.isNotBlank())
                val backend=api as NativeApi
                val route="/connectors/"+session.cid.enc()+"/fs/read?root="+root.enc()+"&sessionId="+session.id.enc()
                val data=backend.call(route,"POST",obj("path" to path)).getJSONObject("result")
                val transfer=RemoteFileTransfer(path,name,data.getLong("size"),data.getString("sha256"),
                    data.s("mediaType"),data.s("transferId"),data.getString("downloadUrl"))
                withContext(Dispatchers.IO){
                    val temp=File.createTempFile("activity-", ".tmp",cache)
                    try {
                        FilesApi(backend.client).downloadFile(backend.host,backend.token(),transfer,temp,IMAGE_LIMIT)
                        temp.readBytes()
                    }finally{temp.delete()}
                }
            }
            value=withContext(Dispatchers.Default){
                val opts=BitmapFactory.Options().apply {inJustDecodeBounds=true}
                BitmapFactory.decodeByteArray(bytes,0,bytes.size,opts)
                opts.inJustDecodeBounds=false
                opts.inSampleSize=1
                while(maxOf(opts.outWidth,opts.outHeight)/opts.inSampleSize>1280)opts.inSampleSize*=2
                checkNotNull(BitmapFactory.decodeByteArray(bytes,0,bytes.size,opts))
            }
        }catch(e:CancellationException){throw e}
        catch(_:Exception){unavailable=true}
    }
    val image=bitmap
    when{
        image!=null->{
            val width=(96f*image.width/image.height).coerceIn(40f,144f)
            Image(image.asImageBitmap(),name,Modifier.size(width.dp,96.dp)
                .clip(RoundedCornerShape(8.dp)).clickable {open=true})
            if(open)Dialog(onDismissRequest={open=false}){
                Image(image.asImageBitmap(),name,Modifier.fillMaxWidth().clickable {open=false})
            }
        }
        item.s("status") in listOf("pending","running")->Text(name,Modifier.widthIn(max=144.dp),fontSize=12.sp,color=chatMuted)
        unavailable->Text(name+"\n"+bilingual("无法预览 · 重试","Preview unavailable · Retry"),
            Modifier.widthIn(max=152.dp).clickable {retry++},fontSize=12.sp,color=chatMuted)
        else->Box(Modifier.size(64.dp),contentAlignment=Alignment.Center){CircularProgressIndicator(Modifier.size(16.dp))}
    }
}
