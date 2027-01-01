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

import com.agentsanywhere.app.feature.realtime.*
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.repeatOnLifecycle
import kotlinx.coroutines.channels.Channel
import java.util.concurrent.atomic.AtomicReference

internal class LiveUpdates {
    // The board has one consumer. Coalesce bursts, including changes during a slow GET.
    val board=Channel<Unit>(Channel.CONFLATED)
    val events=kotlinx.coroutines.flow.MutableSharedFlow<Unit>(
        extraBufferCapacity=1,onBufferOverflow=kotlinx.coroutines.channels.BufferOverflow.DROP_OLDEST)
}
internal val LocalUpdates=staticCompositionLocalOf<LiveUpdates?>{null}

@Composable internal fun liveBoard(decisionsOpen:Boolean):Resource {
    val api=Server.current
    val lifecycle=LocalLifecycleOwner.current.lifecycle
    val signals=LocalUpdates.current?.board ?: remember(api){Channel<Unit>(Channel.CONFLATED)}
    val resource=remember(api){Resource()}
    val open by rememberUpdatedState(decisionsOpen)
    LaunchedEffect(resource,signals,lifecycle) {
        lifecycle.repeatOnLifecycle(Lifecycle.State.STARTED) {
            // Initial emission also catches a return from the background.
            launch { snapshotFlow {resource.version}.collect {signals.trySend(Unit)} }
            signals.receive()
            while(isActive){
                resource.waiting=true
                try {
                    val result=api.call("/task-groups/board","GET",J())
                    ensureActive()
                    resource.data=result
                    resource.error=""
                } catch(e:CancellationException){
                    throw e
                } catch(e:Exception){
                    resource.error=e.hint()
                } finally {
                    resource.waiting=false
                }
                // Some group-only decisions have no session event. Recover those
                // and missed pushes silently without restarting an in-flight read.
                delay(400)
                withTimeoutOrNull(if(open || resource.error.isNotEmpty()) 4600L else 14600L) {
                    signals.receive()
                }
            }
        }
    }
    return resource
}

@Composable internal fun WatchList(resource:Resource){
    val updates=LocalUpdates.current ?: return
    LaunchedEffect(resource,updates){
        updates.events.collect {
            delay(700)
            while(resource.waiting)delay(150)
            resource.refresh()
            delay(1200)
        }
    }
}

@Composable internal fun WatchChat(id:String,r:Resource) {
    val api=Server.current as? NativeApi ?: return
    val start=r.data?.s("eventCursor").orEmpty()
    val ctx=LocalContext.current.applicationContext
    if(start=="")return
    var reconnecting by remember(id){mutableStateOf(false)}
    var controller by remember(id){mutableStateOf<SessionRealtimeController?>(null)}
    LaunchedEffect(api,r,id){
        val stream=SessionRealtimeController(RealtimeApi(api.client),api.store,RealtimeClientIdStore(ctx).readOrCreate()).independent(id)
        controller=stream
        val cursor=AtomicReference(start)
        val signals=Channel<Unit>(Channel.CONFLATED)
        fun refresh(){signals.trySend(Unit)}
        val job=stream.start(this,id,{cursor.get()},
            onEvents={events->if(events.any {it.sessionId==id})refresh()},
            onCursorAdvanced={cursor.set(it)},
            onSnapshotRequired={
                val next=api.call("/sessions/"+id.enc()+"/snapshot?limit=100","GET",J())
                withContext(Dispatchers.Main){
                    cursor.set(next.s("eventCursor").ifBlank {cursor.get()})
                    if(!r.waiting)r.data=next else refresh()
                }
            },
            onRuntimeRefreshRequired={_,_->refresh()},
            onConnectionChanged={connected,recovering,attempt,_->
                launch(Dispatchers.Main){reconnecting=!connected && (recovering || attempt>0)}
                if(connected)refresh()
            })
        try {
            for(event in signals){
                delay(400)
                while(r.waiting)delay(100)
                r.refresh()
                delay(500)
            }
        } finally {job.cancel();signals.close()}
    }
    if(reconnecting)Wrap {
        Note(bilingual("正在重连，保留上次同步内容","Reconnecting. Showing last synced data."))
        Act(uiText("重试")){controller?.requestImmediateReconnect()}
    }
}
internal fun mergeTimeline(previous:List<J>,next:List<J>):List<J>{
    if(previous.isEmpty() || next.isEmpty())return next
    val first=next.first().optLong("orderSeq",Long.MIN_VALUE)
    if(first==Long.MIN_VALUE)return next
    val ids=next.map {it.id}.toSet()
    return (previous.filter {it.optLong("orderSeq",Long.MAX_VALUE)<first && it.id !in ids}+next).distinctBy {it.id}
}
