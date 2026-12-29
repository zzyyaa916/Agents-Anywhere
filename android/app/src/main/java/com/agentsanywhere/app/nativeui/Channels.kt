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

import android.net.Uri
import androidx.browser.customtabs.CustomTabsIntent

internal fun checkedLink(origin:String,start:String):Uri {
    val uri=Uri.parse(start)
    require(uri.scheme=="https" && uri.userInfo==null && uri.host!=null && uri.encodedAuthority==Uri.parse(origin).encodedAuthority &&
        Uri.parse(origin).scheme==uri.scheme && uri.path=="/api/v2/integrations/tokens/start" && !uri.getQueryParameter("ticket").isNullOrBlank()){
        "请检查服务端授权回调地址"
    }
    return uri
}
private const val tokensPath="/integrations/tokens"
@Composable internal fun TokenLink(host:String) {
    val ctx=LocalContext.current
    val status=load(tokensPath)
    val a=actions()
    var confirm by remember {mutableStateOf(false)}
    var days by remember {mutableIntStateOf(30)}
    Status(status);Feedback(a)
    val data=status.data ?: return
    val link=data.optJSONObject("link")
    val bound=link?.s("status")=="linked"
    Panel {
        Heading("Tokens Anywhere")
        Note(data.s("tokensUrl").ifBlank{"服务未配置"})
        Note(when {bound->"已绑定";link!=null->"需要重新授权";else->"未绑定"})
        if(link?.optBoolean("relinkSoon")==true) Note("授权即将到期，请重新绑定",red)
        Wrap {
            Act(if(link==null)"绑定账号" else "重新绑定",true,!a.busy && data.optBoolean("available") && data.optBoolean("secretConfigured")){
                a.run {
                    val result=call("$tokensPath/link","POST",J())
                    CustomTabsIntent.Builder().build().launchUrl(ctx,checkedLink(host,result.s("startUrl")))
                }
            }
            Act("刷新"){status.refresh()}
            if(bound)Act("同步模型",enabled=!a.busy){a.run {call("$tokensPath/sync","POST",J());status.refresh()}}
            if(link!=null)Act("解除绑定",danger=true){confirm=true}
        }
        Note("在系统浏览器完成授权后，返回这里刷新。")
    }
    if(confirm)Confirm("解除绑定","请先将所有使用该账号的运行实例切换到其他通道。",{confirm=false}){
        a.run {call("$tokensPath/link","DELETE",J());status.refresh()}
    }
    if(!bound)return
    key(data){
        val account=load("$tokensPath/account")
        Status(account)
        account.data?.let { info->
            val balance=info.optJSONObject("balance")
            Panel {
                Heading(info.optJSONObject("account")?.s("name","email").orEmpty().ifBlank{"账户余额"})
                Note("可用 "+balance?.s("available").orEmpty()+" · 冻结 "+balance?.s("held").orEmpty())
                Note("余额 "+balance?.s("balance").orEmpty()+" · 赠送 "+balance?.s("bonus").orEmpty())
            }
        }
        Segments(listOf("近 7 天","近 30 天"),if(days==7)0 else 1){days=if(it==0)7 else 30}
        val usage=load("$tokensPath/usage?days=$days")
        Status(usage)
        val rows=usage.data?.rows("items").orEmpty()
        var count by remember(days){mutableIntStateOf(20)}
        if(usage.data!=null && rows.isEmpty())Note("暂无数据")
        rows.take(count).forEach { item->
            Panel {
                Heading(item.s("model"))
                Note(item.s("date")+" · 请求 "+item.s("requests")+" · 费用 "+item.s("amountCharged"))
                Note("输入 "+item.s("inputTokens")+" · 输出 "+item.s("outputTokens")+" · 缓存读取 "+item.s("cacheReadTokens"))
            }
        }
        if(rows.size>count)Act("加载更多"){count+=20}
    }
}
internal fun channelChange(channel:String?,runtime:Boolean,confirmed:Boolean=false):J {
    require(runtime || !channel.isNullOrBlank())
    return obj("channel" to (channel ?: J.NULL),"confirmNativeGlobal" to if(runtime && confirmed)true else null)
}

@Composable internal fun Channels(profiles:List<J>) {
    val path="/model-config/channel"
    val r=load(path,15000)
    val a=actions()
    var change by remember {mutableStateOf<Pair<J?,String>?>(null)}
    val choices=linkedMapOf("native" to "原生配置")
    for(p in profiles.filter {it.s("state")=="active"})choices[if(p.s("source")=="tokens")"tokens" else p.id]=p.s("name")
    Status(r);Feedback(a)
    val info=r.data ?: return
    val devices=load("/connectors")
    Panel {
        Heading("当前通道")
        Wrap {choices.forEach { (key,label)->Act(label,info.s("channel")==key,!a.busy){change=null to key} }}
    }
    info.rows("runtimes").forEach { item->
        val device=devices.data?.rows("connectors")?.find {it.id==item.cid}
        Panel {
            Heading((device?.s("name") ?: item.cid)+" · "+item.rid, size=14)
            val state=when(item.s("state")){
                "applied"->"已应用";"waiting_online"->"等待上线";"pending"->"等待中"
                "failed"->"失败";"restored"->"已恢复";"unsupported"->"不支持";"restoring"->"正在恢复";else->"切换中"
            }
            Note(state+" · "+(choices[item.s("actual")] ?: item.s("actual")))
            Wrap {
                Act("跟随当前通道",item.isNull("override"),!a.busy){change=item to ""}
                choices.forEach { (key,label)-> Act(label,item.s("override")==key,!a.busy){change=item to key} }
                if(item.s("state") in listOf("failed","restored")) Act("重试",enabled=!a.busy){
                    a.run {call("$path/retry","POST",obj("connectorId" to item.cid,"runtimeId" to item.rid));r.refresh()}
                }
            }
        }
    }
    change?.let { (item,channel)->
        val label=choices[channel] ?: "跟随当前通道"
        val global=item!=null && channel=="native"
        Confirm("切换通道","切换为「$label」可能重启"+(if(item==null)"跟随当前通道的所有实例。" else "该实例。")+
            (if(global)"该操作可能更改设备的原生全局配置。" else ""),{change=null}){
            a.run {
                val url=if(item==null)path else "$path/runtimes/"+item.cid.enc()+"/"+item.rid.enc()
                call(url,"PUT",channelChange(channel.ifBlank{null},item!=null,global));r.refresh()
            }
        }
    }
}
@Composable internal fun ProfileEditor(p:J,close:()->Unit) {
    val a=actions()
    val tokens=p.s("source")=="tokens"
    val prefs=p.optJSONObject("preferences") ?: J()
    val disabled=remember {mutableStateListOf<String>().apply {addAll(prefs.strings("disabled"))}}
    val aliases=remember {mutableStateMapOf<String,String>().apply {
        val names=prefs.optJSONObject("names") ?: J()
        names.keys().forEach {put(it,names.s(it))}
    }}
    var name by remember {mutableStateOf(p.s("name"))}
    var secret by remember {mutableStateOf("")}
    var rotate by remember {mutableStateOf(false)}
    val path="/model-profiles/"+p.id.enc()
    Sheet("编辑模型配置",{if(!a.busy)close()}){
        Feedback(a)
        if(tokens){
            val models=p.rows("offers").flatMap {it.rows("models")}.distinctBy {it.id}
            models.forEach { m->
                Toggle(m.s("name","id"),m.id !in disabled){if(it)disabled.remove(m.id) else disabled.add(m.id)}
                Field("显示名称",aliases[m.id].orEmpty()){if(it.isBlank())aliases.remove(m.id) else aliases[m.id]=it}
            }
            Act("轮换密钥",enabled=!a.busy){rotate=true}
            Act("保存",true,!a.busy && models.isNotEmpty()){
                a.run {call("$tokensPath/models","PUT",obj("disabled" to JSONArray(disabled.toList()),"names" to J(aliases.toMap())));close()}
            }
        }else{
            Field("名称",name){name=it}
            Secret("新 API Key（留空保留）",secret){secret=it}
            val offers=remember {mutableStateListOf<String>().apply {addAll(p.rows("offers").map {it.s("baseUrl")})}}
            p.rows("offers").forEachIndexed { i,o ->Field(o.s("format")+" · Base URL",offers[i]){offers[i]=it}}
            Act("保存",true,!a.busy && name.isNotBlank()){
                a.run {
                    val body=obj("name" to name.trim(),"apiKey" to secret.ifBlank{null})
                    if(offers.toList()!=p.rows("offers").map {it.s("baseUrl")})
                        body.put("offers",JSONArray(p.rows("offers").mapIndexed {i,o->J(o.toString()).put("baseUrl",offers[i].trim())}))
                    call(path,"PATCH",body);secret="";close()
                }
            }
        }
    }
    if(rotate)Confirm("轮换密钥","为此配置请求新密钥。运行中的任务可能阻止轮换。",{rotate=false}){
        a.run {call("$path/rotate-key","POST",obj("allowInterrupt" to false));close()}
    }
}
