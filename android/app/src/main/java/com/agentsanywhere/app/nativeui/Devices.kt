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

import android.content.ClipData
import android.content.ClipboardManager
import java.util.Locale

internal val J.online get()=s("status")=="online"
internal val J.id get()=s("id")
internal val J.runtime get()=s("runtimeType","runtime","runtimeId")
internal val J.rid get()=s("runtimeId","id")
internal val J.cid get()=s("connectorId")
internal data class Instance(val device:J,val runtime:J) {
    val key=device.id+"/"+runtime.rid
    val kind=aiName(runtime.runtime)
    val path="/connectors/"+device.id.enc()+"/runtimes/"+runtime.rid.enc()
}
@Composable internal fun inventory():List<Instance> {
    val devices=load("/connectors")
    Status(devices)
    val result=mutableListOf<Instance>()
    devices.data?.rows("connectors")?.filter { it.online }?.forEach { d ->
        key(d.id) {
            val r=load("/connectors/"+d.id.enc()+"/runtimes")
            if(r.error!="") { Note(d.s("name"));Status(r) }
            if(r.waiting) Note(d.s("name")+" · 加载中…")
            r.data?.rows("runtimes")?.filter { it.s("status")=="running" }?.forEach { result+=Instance(d,it) }
        }
    }
    return result
}
@Composable internal fun Devices() {
    val devices=load("/connectors",30000)
    val service=load("/service/status")
    var selected by remember { mutableStateOf<J?>(null) }
    val api=Server.current as? NativeApi
    var linking by remember {mutableStateOf(false)}
    var adding by rememberSaveable { mutableStateOf(false) }
    var backup by remember { mutableStateOf(false) }
    val a=actions()
    Page {
        Wrap {
            Act("＋ 添加设备",true){adding=true}
            Act("刷新"){devices.refresh();service.refresh()}
        }
        Note("点设备看连接器和资源占用")
        Status(devices)
        val list=devices.data?.rows("connectors").orEmpty()
        if(devices.data!=null && list.isEmpty()) Note("暂无设备，添加设备后即可连接")
        list.forEach { d ->
            key(d.id) {
                Panel(Modifier.clickable { selected=d }) {
                    Row {
                        Heading(d.s("name"),Modifier.weight(1f))
                        if(d.online) Note("● 在线", green) else Note("离线")
                    }
                    Note(listOf(d.s("deviceOs"),d.s("lastSeenAt").localTime()).filter(String::isNotBlank).joinToString(" · "))
                    if(d.online) {
                        val runs=load("/connectors/"+d.id.enc()+"/runtimes")
                        Wrap { runs.data?.rows("runtimes")?.forEach { Mark(it.runtime) } }
                    }
                }
            }
        }
        Panel {
            Heading("中枢服务")
            Status(service)
            service.data?.let { s ->
                Note("版本 "+s.s("version").ifBlank{"—"}+" · 健康检查 "+when(s.s("health")){"error"->"异常";""->"读取失败";else->"正常"})
                Note("在线连接器 "+s.s("online").ifBlank{"—"}+" / "+s.s("total").ifBlank{"—"})
                Note("上次备份 "+s.s("lastBackup").localTime().ifBlank{"暂无记录"})
                if(s.optBoolean("canBackup")) Act("立即备份",enabled=!a.busy){backup=true}
            }
            Feedback(a)
        }
        if(api!=null) Panel {
            Heading("手机连接")
            Note("打开 Agents Anywhere，用另一台手机扫码连接")
            Act("显示二维码"){linking=true}
        }
    }
    if(linking && api!=null) MobileLink(api.host,api.owner){linking=false}
    if(backup) Confirm("立即备份","确认在中枢服务创建备份？",{backup=false}) {
        a.run { call("/service/backups","POST",J());service.refresh() }
    }
    selected?.let { d -> DeviceSheet(d){ selected=null;devices.refresh() } }
    if(adding) Enrollment {adding=false;devices.refresh()}
}
@Composable private fun Enrollment(close:()->Unit) {
    val ctx=LocalContext.current
    var ticket by remember { mutableStateOf<J?>(null) }
    val a=actions()
    Sheet("添加设备",close) {
        Note("在目标设备执行一次性安装命令。请勿将命令分享给他人。")
        val path="/connectors/enrollment-tokens"
        Act("生成安装命令",true,!a.busy) {a.run {ticket=call(path,"POST",J())}}
        Feedback(a)
        ticket?.let { t ->
            val r=load(path+"/"+t.s("enrollmentId").enc(),4000)
            Status(r)
            when(r.data?.s("status")) {
                "registered" -> {Note("设备已连接",green);Act("完成",click=close)}
                "expired" -> Note("已过期，请重新生成",red)
                else -> {
                    Note("等待设备连接 · "+t.s("expiresAt").localTime()+" 到期")
                    Act("复制安装命令"){
                        val clip=ClipData.newPlainText("AA",t.s("installCommand"))
                        if(android.os.Build.VERSION.SDK_INT>=33)
                            clip.description.extras=android.os.PersistableBundle().apply { putBoolean("android.content.extra.IS_SENSITIVE",true) }
                        ctx.getSystemService(ClipboardManager::class.java)?.setPrimaryClip(clip)
                    }
                }
            }
        }
    }
}
private fun gb(n:Long)=String.format(Locale.US,"%.1f GB",n/1073741824.0)
@Composable private fun DeviceSheet(device:J,close:()->Unit) {
    val path="/connectors/"+device.id.enc()
    val sys=load("$path/system")
    val runs=load("$path/runtimes")
    val a=actions()
    var remove by remember { mutableStateOf(false) }
    var rename by remember { mutableStateOf(false) }
    var name by remember { mutableStateOf(device.s("name")) }
    Sheet(device.s("name"),close) {
        Feedback(a)
        if(rename) {
            Field("设备名称",name){name=it}
            Act("保存",true,!a.busy && name.isNotBlank()){a.run {call(path,"PATCH",obj("name" to name.trim()));close()}}
        } else Act("重命名"){rename=true}
        Heading("连接器")
        Status(runs)
        Panel {
            runs.data?.rows("runtimes")?.forEach { r ->
                Row(verticalAlignment=Alignment.CenterVertically,horizontalArrangement=Arrangement.spacedBy(9.dp)) {
                    Mark(r.runtime)
                    Column(Modifier.weight(1f)) {
                        Heading(r.s("displayName").ifBlank { aiName(r.runtime) },size=14)
                        Note(if(!device.online)"连接器离线" else when(r.s("status")){"running"->"已连接";"error"->"出错";else->"未启动"})
                    }
                    Act("重启",enabled=device.online && !a.busy) {
                        a.run {
                            val endpoint="$path/runtimes/"+r.rid.enc()+"/active"
                            withContext(NonCancellable) {
                                call(endpoint,"PUT",obj("active" to false))
                                call(endpoint,"PUT",obj("active" to true))
                            }
                            runs.refresh()
                        }
                    }
                }
            }
        }
        Row(verticalAlignment=Alignment.CenterVertically) {
            Heading("资源占用",Modifier.weight(1f))
            Act("刷新资源",enabled=!sys.waiting){sys.refresh()}
        }
        Status(sys)
        sys.data?.let { ResourcePanel(it,device.online) }
        Act("移除设备",danger=true,enabled=!a.busy){remove=true}
    }
    if(remove) Confirm("移除设备","连接器会被注销，设备上的文件不受影响。",{remove=false}){
        a.run { call(path,"DELETE",J());close() }
    }
}
@Composable internal fun ResourcePanel(sys:J,online:Boolean) {
    val mem=sys.optJSONObject("memory")
    val disk=sys.optJSONObject("disk")
    val cpu=sys.optDouble("cpuPercent")
    Note(listOf(sys.s("os"),sys.s("architecture"),sys.s("cpuCount").let { if(it=="")"" else it+" 核" },sys.s("connectorVersion")).filter(String::isNotBlank).joinToString(" · "))
    if(sys.optBoolean("stale")) Note("上次读取："+sys.s("sampledAt").localTime()+" · 数据已过期",red)
    if(!cpu.isFinite() && mem==null && disk==null) Note(if(online)"未取得资源数据，请检查连接器版本和连接状态" else "设备离线，暂无缓存",red)
    Panel {
        listOf(Triple("CPU",cpu,sys.s("cpuPercent")+"%"),
            Triple("内存",mem?.optDouble("percent"),mem?.let {gb(it.optLong("used"))+" / "+gb(it.optLong("total"))}),
            Triple("磁盘",disk?.optDouble("percent"),disk?.let {it.s("percent")+"% · 剩余 "+gb(it.optLong("free"))})).forEach { (label,pct,text) ->
            Row {
                Text(label,Modifier.weight(1f))
                Note(if(pct?.isFinite()==true) text ?: "—" else "—")
            }
            Meter(if(pct?.isFinite()==true) pct.toFloat()/100 else 0f)
        }
    }
}
