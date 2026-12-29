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

import android.app.NotificationChannel
import android.app.NotificationManager
import android.content.Context
import android.content.pm.PackageManager
import android.os.Build
import androidx.core.app.NotificationCompat
import androidx.core.content.ContextCompat
import com.agentsanywhere.app.feature.realtime.*

private fun Context.preferences()=getSharedPreferences("native-notifications",Context.MODE_PRIVATE)
private fun NativeApi.pref(key:String)="$host|$owner|$key"
private fun Context.permitted()=Build.VERSION.SDK_INT<33 || ContextCompat.checkSelfPermission(this,
    android.Manifest.permission.POST_NOTIFICATIONS)==PackageManager.PERMISSION_GRANTED

@Composable internal fun AlertPreferences(api:NativeApi) {
    val ctx=LocalContext.current
    val prefs=ctx.preferences()
    for((key,label) in listOf("complete" to uiText("AI 完成时通知"),"decision" to uiText("需要拍板时通知"),"sound" to uiText("通知声音"))) {
        var enabled by remember {mutableStateOf(prefs.getBoolean(api.pref(key),false))}
        fun save(on:Boolean){prefs.edit().putBoolean(api.pref(key),on).apply();enabled=on}
        val request=rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()){save(it)}
        Row(verticalAlignment=Alignment.CenterVertically){
            Text(label,Modifier.weight(1f))
            Switch(enabled,{ on->
                if(!on || key=="sound" || ctx.permitted())save(on)
                else if(Build.VERSION.SDK_INT>=33)request.launch(android.Manifest.permission.POST_NOTIFICATIONS)
            })
        }
    }
    Note(uiText("应用连接中枢时接收提醒。后台运行受系统电池策略限制。"))
}
internal fun alertKind(before:RemoteSession,after:RemoteSession):String? {
    val decisions=setOf("waiting_approval","limited","decision_required","pending_review","merge_blocked","conflict")
    fun need(s:RemoteSession)=s.reviewState in decisions || s.status in decisions
    return when {
        need(after) && !need(before) -> "decision"
        before.status=="running" && after.status=="idle" && !need(after) -> "complete"
        else -> null
    }
}
@Composable internal fun DashboardAlerts(api:NativeApi) {
    val ctx=LocalContext.current.applicationContext
    val changes=LocalUpdates.current
    LaunchedEffect(api) {
        val prefs=ctx.preferences()
        val manager=ctx.getSystemService(NotificationManager::class.java) ?: return@LaunchedEffect
        val controller=DashboardRealtimeController(RealtimeApi(api.client),api.store,RealtimeClientIdStore(ctx).readOrCreate())
        var previous=emptyMap<String,RemoteSession>()
        controller.start(this,onSnapshot={snapshot->
            if(api.owner==api.store.readUserId() && api.host==api.store.readServerUrl()) {
                for(row in snapshot.sessions) {
                    val before=previous[row.id] ?: continue
                    val kind=alertKind(before,row) ?: continue
                    if(!prefs.getBoolean(api.pref(kind),false) || !ctx.permitted())continue
                    val sound=prefs.getBoolean(api.pref("sound"),false)
                    val channel=if(sound)"events" else "quiet"
                    manager.createNotificationChannel(NotificationChannel(channel,if(sound)uiText("会话通知") else uiText("静默提醒"),
                        if(sound)NotificationManager.IMPORTANCE_DEFAULT else NotificationManager.IMPORTANCE_LOW).apply {
                        if(!sound)setSound(null,null)
                    })
                    val alert=NotificationCompat.Builder(ctx,channel).setSmallIcon(R.drawable.ic_session_agent_codex)
                        .setContentTitle("Agents Anywhere").setAutoCancel(true)
                        .setContentText(if(kind=="decision")uiText("需要拍板") else uiText("AI 已完成本轮工作"))
                        .setVisibility(NotificationCompat.VISIBILITY_PRIVATE).build()
                    try {manager.notify(row.id.hashCode(),alert)}catch(_:SecurityException){ /* permission revoked */ }
                }
                val current=snapshot.sessions.associateBy {it.id}
                if(current!=previous)changes?.events?.tryEmit(Unit)
                if(changes!=null)changes.decisions=current.values.count {!it.archived &&
                    (it.reviewState=="decision_required" || it.reviewState=="pending_review" || it.status=="waiting_approval" || it.status=="limited")}
                previous=current
            }
        }).join()
    }
}
