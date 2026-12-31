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

import android.content.Context
import java.security.MessageDigest

// Store in no-backup storage, keyed by service, user and session. Never replace another client's origin.
internal class Outbox(private val file:java.io.File) {
    private val disk=android.util.AtomicFile(file)
    var items by mutableStateOf(listOf<J>())
        private set
    var synced by mutableStateOf(false)
        private set
    var ready by mutableStateOf(false)
        private set
    private var origin=operation()
    private var rev=0L
    suspend fun open() {
        val state=withContext(Dispatchers.IO) { if(file.exists())J(String(disk.readFully(),Charsets.UTF_8)) else null }
        if(state!=null) {
            origin=state.getString("origin")
            rev=state.getLong("revision")
            items=state.rows("items")
        }
        synced=state==null
        ready=true
    }
    suspend fun sync(api:Service,path:String,next:List<J>) {
        check(ready)
        require(next.size<=100){uiText("请先处理排队中的消息")}
        synced=false
        val body=obj("origin" to origin,"revision" to ++rev,"items" to JSONArray(next))
        val bytes=body.toString().toByteArray()
        withContext(Dispatchers.IO) {
            val out=disk.startWrite()
            try {out.write(bytes);disk.finishWrite(out)}
            catch(e:Exception){disk.failWrite(out);throw e}
        }
        items=next
        val response=api.call("$path/auto-resume/queue","PUT",body)
        val known=response.rows("queue").associate {it.id to it.s("state")}
        items=next.filterNot { known[it.id]=="sent" }
        synced=items.all {known[it.id]=="queued"}
    }
}
@Composable internal fun outbox(path:String,a:Actions):Outbox {
    val api=Server.current as? NativeApi
    val ctx=LocalContext.current
    val queue=remember(api,path) {
        val scope=listOf(api?.host,api?.owner,path).joinToString("\u0000")
        val id=MessageDigest.getInstance("SHA-256").digest(scope.toByteArray()).joinToString("") { "%02x".format(it) }
        Outbox(java.io.File(ctx.noBackupFilesDir,"queue-$id.json"))
    }
    LaunchedEffect(queue) {
        try {
            queue.open()
            if(!queue.synced)a.run {queue.sync(this,path,queue.items)}
        } catch(e:Exception) {a.error=e.hint()}
    }
    return queue
}
@Composable internal fun QueueBar(queue:Outbox,path:String,a:Actions,idle:Boolean,version:String,refresh:()->Unit) {
    var expand by remember {mutableStateOf(false)}
    val first=queue.items.firstOrNull()
    var sent by remember {mutableStateOf<String?>(null)}
    LaunchedEffect(idle,first?.id,queue.synced,version) {
        if(idle && queue.synced && first!=null && !a.busy && sent!=version) {
            sent=version
            a.run {
                call("$path/runtime/messages","POST",obj("clientMessageId" to first.id,"content" to first.s("content"),
                    "skills" to first.optJSONArray("skills"),"attachments" to first.optJSONArray("attachments")))
                queue.sync(this,path,queue.items.drop(1))
                refresh()
            }
        }
    }
    if(!queue.synced && queue.ready && !a.busy) {
        Note(uiText("队列未同步，自动投递暂停，等待同步恢复。"),red)
        Act(uiText("重试")){a.run {queue.sync(this,path,queue.items)}}
    }
    if(first!=null) {
        Act(uiText("排队中 · ")+queue.items.size){expand=true}
        if(expand) Sheet(uiText("消息队列"),{expand=false}) {
            Feedback(a)
            queue.items.forEach {item ->
                Panel {
                    Text(item.s("content"),maxLines=5,overflow=TextOverflow.Ellipsis)
                    Act(uiText("移出队列"),enabled=!a.busy){a.run {queue.sync(this,path,queue.items-item)}}
                }
            }
        }
    }
}
