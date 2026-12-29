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

import android.content.Intent
import android.provider.Settings as SystemSettings
import androidx.compose.ui.text.input.PasswordVisualTransformation
import com.agentsanywhere.app.BuildConfig
import com.agentsanywhere.app.feature.auth.AuthController
import com.agentsanywhere.app.feature.update.AppUpdateViewModel

@Composable internal fun Settings(api:NativeApi,mode:String,setMode:(String)->Unit,updates:AppUpdateViewModel,logout:()->Unit) {
    var tab by rememberSaveable {mutableStateOf("账号")}
    val ctx=LocalContext.current
    BackHandler(tab!="账号"){tab="账号"}
    Column(Modifier.fillMaxSize()) {
        SettingsBar(api.store.readRole()=="admin",tab){tab=it}
        if(tab=="已归档会话") {
            Sessions(remember { Navigation() },true)
        } else key(tab){Page {
            when(tab) {
                "账号" -> Account(api,logout)
                "外观" -> Appearance(mode,setMode)
                "版本与更新" -> Panel {
                    Heading("Agents Anywhere Fork · "+BuildConfig.VERSION_NAME)
                    val s=updates.state
                    Note(when {s.checking->"检查中…";s.checkFailed->"检查更新失败";s.release!=null->"新版本 "+s.release.versionName;s.checked->"已是最新版本";else->"GitHub"})
                    Act("检查更新",true,!s.checking){updates.checkForUpdate(true,true)}
                }
                "此设备" -> Panel {
                    Heading(android.os.Build.MODEL)
                    Note("Android "+android.os.Build.VERSION.RELEASE)
                    Note(api.host)
                    Act("设备详情"){ctx.startActivity(Intent(SystemSettings.ACTION_APPLICATION_DETAILS_SETTINGS,android.net.Uri.parse("package:"+ctx.packageName)))}
                }
                "启动与通知" -> Panel {
                    AlertPreferences(api)
                    Act("通知设置"){ctx.startActivity(Intent(SystemSettings.ACTION_APP_NOTIFICATION_SETTINGS).putExtra(SystemSettings.EXTRA_APP_PACKAGE,ctx.packageName))}
                }
                "日志" -> Logs()
                "概览","使用量","设备与 AI","运行质量" -> if(api.store.readRole()=="admin")Report(tab)
                "AI 行为" -> Preferences()
                "模型配置" -> Profiles()
                "MCP" -> Mcp()
                "技能管理" -> Skills()
                else -> if(api.store.readRole()=="admin")Admin(tab)
            }
        }}
    }
}
internal val TextSizePreference=staticCompositionLocalOf { mutableStateOf(false) }
@Composable internal fun SettingsBar(admin:Boolean,tab:String,select:(String)->Unit) {
    val sections=listOf("账号","外观","启动与通知","已归档会话","日志","AI 行为","模型配置","MCP","技能管理","此设备","版本与更新")+
        if(admin)listOf("概览","用户","使用量","设备与 AI","运行质量","公告","服务信息","常规") else emptyList()
    Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()).padding(10.dp),horizontalArrangement=Arrangement.spacedBy(6.dp)) {
        sections.forEach { name->Act(name,tab==name){select(name)} }
    }
}
@Composable internal fun Appearance(mode:String,setMode:(String)->Unit) {
    val ctx=LocalContext.current
    val large=TextSizePreference.current
    Panel {
        Row(verticalAlignment=Alignment.CenterVertically) {
            Text("主题",Modifier.weight(1f))
            val modes=listOf("light","dark","system")
            Segments(listOf("浅色","深色","跟随系统"),modes.indexOf(mode)){setMode(modes[it])}
        }
        HorizontalDivider(color=line)
        Row(verticalAlignment=Alignment.CenterVertically) {
            Text("字号",Modifier.weight(1f))
            Segments(listOf("标准","大"),if(large.value)1 else 0){
                large.value=it==1
                ctx.getSharedPreferences("agents_anywhere_ui",0).edit().putBoolean("large_type",large.value).apply()
            }
        }
    }
}
@Composable private fun Secret(label:String,value:String,change:(String)->Unit) {
    OutlinedTextField(value,change,Modifier.fillMaxWidth(),label={Text(label)},singleLine=true,visualTransformation=PasswordVisualTransformation())
}
@Composable private fun Account(api:NativeApi,logout:()->Unit) {
    val a=actions()
    val profile=load("/auth/me")
    val auth=remember(api){AuthController(AuthApi(api.client),api.store)}
    var signOut by remember {mutableStateOf(false)}
    var password by remember {mutableStateOf("")}
    var email by remember {mutableStateOf("")}
    var code by remember {mutableStateOf("")}
    var status by remember {mutableStateOf("")}
    Status(profile);Feedback(a)
    profile.data?.let { user ->
        var name by remember(user){mutableStateOf(user.s("displayName"))}
        Panel {
            Avatar(auth,a,user,profile::refresh)
            Note(user.s("email"))
            Field("显示名称",name){name=it}
            Act("保存",true,!a.busy && name.isNotBlank()){a.run {auth.updateDisplayName(name).getOrThrow();profile.refresh()}}
        }
        Panel {
            Field("邮箱",email){email=it}
            Act("发送验证码",enabled=!a.busy && email.isNotBlank()){a.run {auth.sendEmailCode(email).getOrThrow();status="验证码已发送"}}
            Field("验证码",code){code=it}
            Act("绑定邮箱",enabled=!a.busy && email.isNotBlank()){a.run {auth.bindEmail(email,code.ifBlank{null}).getOrThrow();profile.refresh()}}
            Secret("新密码",password){password=it}
            Act("修改密码",enabled=!a.busy && password.length>=8){a.run {auth.changePassword(password).getOrThrow();password="";status="密码已修改"}}
            if(status!="") Note(status,green)
        }
    }
    Act("退出登录",danger=true){signOut=true}
    if(signOut) Confirm("退出","退出当前设备上的登录？",{signOut=false},logout)
}
@Composable private fun Preferences() {
    val r=load("/preferences/ai")
    val a=actions()
    Status(r);Feedback(a)
    fun save(name:String,value:Any){a.run {call("/preferences/ai","PATCH",obj(name to value));r.refresh()}}
    r.data?.let { p ->
        Panel {
            Heading("默认 AI")
            val choices=inventory().distinctBy {it.kind}
            Wrap { choices.forEach { d -> Act(d.kind,p.s("defaultRuntime")==d.runtime.runtime){save("defaultRuntime",d.runtime.runtime)} } }
            Heading("发送方式")
            Segments(listOf("排队","引导"),if(p.s("enterMode")=="steer")1 else 0){save("enterMode",if(it==0)"queue" else "steer")}
            Heading("讨论轮数")
            val rounds=listOf(5,10,20)
            Segments(rounds.map { it.toString() },rounds.indexOf(p.optInt("committeeMaxRounds"))){save("committeeMaxRounds",rounds[it])}
            listOf("自动续跑" to "autoResume","自动审核" to "reviewLoopDefault").forEach { (name,key) ->
                Row(verticalAlignment=Alignment.CenterVertically) {
                    Heading(name,Modifier.weight(1f))
                    Switch(p.optBoolean(key),{save(key,it)},enabled=!a.busy)
                }
            }
        }
    }
}
@Composable private fun Profiles() {
    val r=load("/model-profiles")
    val a=actions()
    Status(r);Feedback(a)
    var remove by remember {mutableStateOf<J?>(null)}
    r.data?.rows("profiles")?.forEach { p ->
        Panel {
            Heading(p.s("name"));Note(p.s("provider"))
            Act("删除",danger=true){remove=p}
        }
    }
    remove?.let { p -> Confirm("删除",p.s("name"),{remove=null}){a.run {call("/model-profiles/"+p.id.enc(),"DELETE",J());r.refresh()}} }
    var name by remember {mutableStateOf("")}
    var url by remember {mutableStateOf("")}
    var secret by remember {mutableStateOf("")}
    Panel {
        Heading("添加模型配置")
        Field("名称",name){name=it};Field("Base URL",url){url=it}
        Secret("API Key",secret){secret=it}
        Act("保存",true,!a.busy && name.isNotBlank() && url.isNotBlank() && secret.isNotBlank()){
            a.run {call("/model-profiles","POST",obj("name" to name,"baseUrl" to url,"apiKey" to secret));secret="";r.refresh()}
        }
    }
}
@Composable private fun Mcp() {
    val path="/extensions/mcp"
    val r=load(path)
    val a=actions()
    Status(r);Feedback(a)
    r.data?.rows("servers")?.forEach { s ->
        Panel {
            Heading(s.s("id","key"))
            Switch(s.optBoolean("enabled",true),{ on ->
                a.run {call(path+"/"+s.s("key").enc(),"PATCH",obj("enabled" to on));r.refresh()}
            })
        }
    }
    val devices=load("/connectors")
    var cid by remember {mutableStateOf("")}
    var name by remember {mutableStateOf("")}
    var value by remember {mutableStateOf("")}
    var kind by remember {mutableIntStateOf(0)}
    Panel {
        Heading("添加 MCP 服务")
        Status(devices)
        Wrap {devices.data?.rows("connectors")?.forEach { d->Act(d.s("name"),cid==d.id){cid=d.id} }}
        Field("名称",name){name=it}
        Segments(listOf("stdio","HTTP"),kind){kind=it;value=""}
        Field(if(kind==0)"命令" else "URL",value){value=it}
        Act("添加",true,!a.busy && name.isNotBlank() && value.isNotBlank() && cid!=""){
            a.run {call(path,"POST",obj("id" to name,"connectorId" to cid,(if(kind==0)"commandText" else "url") to value));value="";r.refresh()}
        }
    }
}
@Composable private fun Skills() {
    val choices=inventory()
    var key by remember {mutableStateOf("")}
    val target=choices.find {it.key==key}
    Wrap { choices.forEach { i->Act(i.device.s("name")+" · "+i.kind,key==i.key){key=i.key} } }
    if(target==null)return
    val a=actions()
    val query="connectorId="+target.device.id.enc()+"&runtimeId="+target.runtime.rid.enc()
    val skills=load("/skills?$query")
    val suggested=load("/skills/recommendations?$query")
    Status(skills);Feedback(a)
    var remove by remember {mutableStateOf<String?>(null)}
    fun body()=obj("connectorId" to target.device.id,"runtimeId" to target.runtime.rid)
    skills.data?.rows("skills")?.forEach { item ->
        val name=item.s("name")
        Panel {
            Heading(name);Note(item.s("description"))
            val active=item.optBoolean("isDefault")
            Wrap {
                Act(if(active)"取消默认" else "默认开启"){a.run {call("/skills/"+name.enc(),"PATCH",body().put("isDefault",!active));skills.refresh()}}
                Act("卸载",danger=true){remove=name}
            }
        }
    }
    remove?.let { name -> Confirm("卸载",name,{remove=null}){a.run {call("/skills/"+name.enc()+"?"+query,"DELETE",J());skills.refresh()}} }
    Heading("推荐技能")
    Status(suggested)
    suggested.data?.rows("recommendations")?.forEach { item ->
        Panel {
            Heading(item.s("name"));Note(item.s("description"))
            Act("安装",enabled=!a.busy){a.run {
                val request=body()
                for(k in listOf("source","skill","ref","directory")) if(!item.isNull(k))request.put(k,item.get(k))
                call("/skills/install","POST",request);skills.refresh()
            }}
        }
    }
}
@Composable private fun Admin(tab:String) {
    val path=when(tab){"用户"->"users";"公告"->"announcement";"常规"->"settings";else->"service"}
    val r=load("/admin/$path")
    val a=actions()
    Status(r);Feedback(a)
    Act("刷新"){r.refresh()}
    r.data?.let { data ->
        if(path=="users") data.rows("users").forEach { user->Panel {Heading(user.s("displayName","email"));Note(user.s("role"))} }
        else if(path=="announcement") {
            var markdown by remember(data){mutableStateOf(data.s("markdown"))}
            var enabled by remember(data){mutableStateOf(data.optBoolean("enabled"))}
            Field("公告内容",markdown,6){markdown=it}
            Act(if(enabled)"已启用" else "已停用",enabled){enabled=!enabled}
            Act("保存",true,!a.busy){a.run {call("/admin/announcement","PUT",obj("enabled" to enabled,"markdown" to markdown));r.refresh()}}
        } else Panel {
            for(k in listOf("version","serverTime","endpoint","database","startedAt","uptimeSeconds"))
                if(data.s(k)!="") Text(data.s(k))
            if(path=="settings") for(k in listOf("registrationOpen","oauthRegistrationOpen")) if(data.has(k)) {
                Row {
                    Text(if(k=="registrationOpen")"开放注册" else "开放 OAuth 注册",Modifier.weight(1f))
                    Switch(data.optBoolean(k),{ on->a.run {call("/admin/settings","PATCH",obj(k to on));r.refresh()}})
                }
            }
        }
    }
}
