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

import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import androidx.compose.ui.window.SecureFlagPolicy
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import com.google.zxing.qrcode.QRCodeWriter
import com.google.zxing.BarcodeFormat

internal fun linkPayload(host:String,owner:String,ticket:J):String {
    require(host.isNotBlank() && owner.isNotBlank() && owner==ticket.s("userId"))
    require(ticket.s("loginToken").isNotBlank() && ticket.s("expiresAt").isNotBlank())
    return obj("type" to "agents-anywhere.mobile-login","version" to 1,"webUrl" to host,
        "userId" to owner,"loginToken" to ticket.s("loginToken"),"expiresAt" to ticket.s("expiresAt")).toString()
}

@Composable internal fun MobileLink(host:String,owner:String,close:()->Unit) {
    val api=Server.current
    val a=actions()
    val path="/auth/mobile-login/"
    var cycle by remember {mutableIntStateOf(0)}
    var state by remember(cycle){mutableStateOf<J?>(null)}
    var ticket by remember(cycle){mutableStateOf<J?>(null)}
    var failed by remember(cycle){mutableStateOf(false)}
    val status=state?.s("status")
    LaunchedEffect(cycle) {
        try {
            val created=api.call(path+"qr","POST",J())
            linkPayload(host,owner,created)
            ticket=created
        } catch(e:Exception){a.error=e.hint()}
    }
    LaunchedEffect(ticket,status,a.busy) {
        val qr=ticket ?: return@LaunchedEffect
        if(a.busy || status !in listOf(null,"pending_scan","pending_web_confirm","approved"))return@LaunchedEffect
        while(isActive) {
            delay(1600)
            try {
                val next=api.call(path+"status","POST",obj("loginToken" to qr.s("loginToken")))
                ensureActive()
                state=next
                failed=false
            } catch(e:CancellationException){throw e}
            catch(e:Exception){failed=true}
        }
    }
    Dialog(onDismissRequest={if(!a.busy)close()},properties=DialogProperties(securePolicy=SecureFlagPolicy.SecureOn)) {
        Surface(shape=RoundedCornerShape(20.dp),color=paper) {
            Column(Modifier.fillMaxWidth().verticalScroll(rememberScrollState()).padding(18.dp),
                horizontalAlignment=Alignment.CenterHorizontally,verticalArrangement=Arrangement.spacedBy(12.dp)) {
                Heading(uiText("手机连接"))
                Feedback(a)
                if(failed)Note(uiText("连接暂时中断，正在重试"),red)
                val qr=ticket
                if(qr==null && a.error.isEmpty()) Note(uiText("正在生成二维码…"))
                if(qr!=null) when(status) {
                    null,"pending_scan" -> {
                        Note(uiText("打开 Agents Anywhere，用另一台手机扫码连接"))
                        val matrix=remember(qr) {runCatching {
                            QRCodeWriter().encode(linkPayload(host,owner,qr),BarcodeFormat.QR_CODE,0,0)
                        }.getOrNull()}
                        if(matrix==null)Note(uiText("二维码生成失败"),red)
                        else Canvas(Modifier.fillMaxWidth().aspectRatio(1f).background(Color.White)){
                            val step=kotlin.math.floor(size.minDimension/matrix.width)
                            val start=(size.minDimension-step*matrix.width).toInt()/2
                            for(y in 0 until matrix.height)for(x in 0 until matrix.width) if(matrix[x,y])
                                drawRect(Color.Black,Offset(start+x*step,start+y*step),Size(step,step))
                        }
                        Note(qr.s("expiresAt").localTime()+uiText(" 到期"))
                    }
                    "pending_web_confirm" -> {
                        Heading(state?.s("deviceName").orEmpty().ifBlank{uiText("未知设备")})
                        Note(uiText("确认允许这台设备登录你的账号？"))
                        fun decide(ok:Boolean) {
                            a.run {
                                state=call(path+"confirm","POST",obj("loginToken" to qr.s("loginToken"),"approved" to ok))
                            }
                        }
                        Wrap {
                            Act(uiText("拒绝"),enabled=!a.busy,danger=true){decide(false)}
                            Act(uiText("确认登录"),true,!a.busy){decide(true)}
                        }
                    }
                    "approved" -> Note(uiText("已确认，等待手机连接"))
                    "consumed" -> Note(uiText("手机已连接"),green)
                    "expired" -> Note(uiText("二维码已过期"))
                    "rejected" -> Note(uiText("已拒绝登录"))
                    else -> Note(uiText("无法确认连接状态"),red)
                }
                Wrap {
                    if(status !in listOf("approved","pending_web_confirm","consumed"))
                        Act(uiText("刷新二维码"),enabled=!a.busy && (qr!=null || a.error!="")){a.error="";cycle++}
                    Act(uiText("关闭"),enabled=!a.busy,click=close)
                }
            }
        }
    }
}
