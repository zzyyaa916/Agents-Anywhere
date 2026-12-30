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
    var current by rememberSaveable {mutableIntStateOf(0)}
    val labels=settingLabels(api.store.readRole()=="admin")
    val tab=labels.getOrElse(current){labels.first()}
    val ctx=LocalContext.current
    BackHandler(tab!=uiText("账号")){current=0}
    Column(Modifier.fillMaxSize()) {
        SettingsBar(api.store.readRole()=="admin",tab){current=labels.indexOf(it).coerceAtLeast(0)}
        if(tab==uiText("已归档会话")) {
            Sessions(remember { Navigation() },true)
        } else key(tab){Page {
            when(tab) {
                uiText("账号") -> Account(api,logout)
                uiText("外观") -> Appearance(mode,setMode)
                uiText("版本与更新") -> Panel {
                    Heading("Agents Anywhere Fork · "+BuildConfig.VERSION_NAME)
                    val s=updates.state
                    Note(when {s.checking->uiText("检查中…");s.checkFailed->uiText("检查更新失败");s.release!=null->uiText("新版本 ")+s.release.versionName;s.checked->uiText("已是最新版本");else->"GitHub"})
                    val preview=com.agentsanywhere.app.BuildConfig.BUILD_TYPE=="preview"
                    if(preview)Note(bilingual("独立预览版，请从同一预览渠道获取更新。","Get updates from the same preview channel."))
                    Act(uiText("检查更新"),true,!preview && !s.checking){updates.checkForUpdate(true,true)}
                }
                uiText("此设备") -> Panel {
                    Heading(android.os.Build.MODEL)
                    Note("Android "+android.os.Build.VERSION.RELEASE)
                    Note(api.host)
                    Act(uiText("设备详情")){ctx.startActivity(Intent(SystemSettings.ACTION_APPLICATION_DETAILS_SETTINGS,android.net.Uri.parse("package:"+ctx.packageName)))}
                }
                uiText("启动与通知") -> Panel {
                    AlertPreferences(api)
                    Act(uiText("通知设置")){ctx.startActivity(Intent(SystemSettings.ACTION_APP_NOTIFICATION_SETTINGS).putExtra(SystemSettings.EXTRA_APP_PACKAGE,ctx.packageName))}
                }
                uiText("日志") -> Logs()
                uiText("概览"),uiText("使用量"),uiText("设备与 AI"),uiText("运行质量") -> if(api.store.readRole()=="admin")Report(tab)
                uiText("AI 行为") -> Preferences()
                uiText("模型配置") -> Profiles()
                "Tokens Anywhere" -> TokenLink(api.host)
                uiText("用户") -> if(api.store.readRole()=="admin")UserManagement(api.owner)
                uiText("邮件"),"OAuth",uiText("Tokens Anywhere 服务") -> if(api.store.readRole()=="admin")AdminConfig(tab)
                "MCP" -> Mcp()
                uiText("技能管理") -> Skills()
                else -> if(api.store.readRole()=="admin")Admin(tab)
            }
        }}
    }
}
internal val TextSizePreference=staticCompositionLocalOf { mutableStateOf(false) }
private fun settingLabels(admin:Boolean)=listOf(uiText("账号"),uiText("外观"),uiText("启动与通知"),uiText("已归档会话"),uiText("日志"),uiText("AI 行为"),uiText("模型配置"),"Tokens Anywhere","MCP",uiText("技能管理"),uiText("此设备"),uiText("版本与更新"))+
        if(admin)listOf(uiText("概览"),uiText("用户"),uiText("使用量"),uiText("设备与 AI"),uiText("运行质量"),uiText("公告"),uiText("服务信息"),uiText("常规"),uiText("邮件"),"OAuth",uiText("Tokens Anywhere 服务")) else emptyList()
@Composable internal fun SettingsBar(admin:Boolean,tab:String,select:(String)->Unit) {
    val sections=settingLabels(admin)
    Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()).padding(10.dp),horizontalArrangement=Arrangement.spacedBy(6.dp)) {
        sections.forEach { name->Act(name,tab==name){select(name)} }
    }
}
@Composable internal fun Appearance(mode:String,setMode:(String)->Unit) {
    val ctx=LocalContext.current
    var language by remember {mutableStateOf(ctx.getSharedPreferences("agents_anywhere_ui",0).getString("language_mode","system"))}
    val large=TextSizePreference.current
    Panel {
        Heading(bilingual("语言","Language"))
        val languages=listOf("system","zh-CN","en")
        Segments(listOf(bilingual("跟随系统","System"),"简体中文","English"),languages.indexOf(language)) {i->
            val next=languages[i]
            ctx.getSharedPreferences("agents_anywhere_ui",0).edit().putString("language_mode",next).apply()
            language=next
            englishUI=next=="en" || (next=="system" && android.content.res.Resources.getSystem().configuration.locales[0].language=="en")
        }
        HorizontalDivider(color=line)
        Row(verticalAlignment=Alignment.CenterVertically) {
            Text(uiText("主题"),Modifier.weight(1f))
            val modes=listOf("light","dark","system")
            Segments(listOf(uiText("浅色"),uiText("深色"),uiText("跟随系统")),modes.indexOf(mode)){setMode(modes[it])}
        }
        HorizontalDivider(color=line)
        Row(verticalAlignment=Alignment.CenterVertically) {
            Text(uiText("字号"),Modifier.weight(1f))
            Segments(listOf(uiText("标准"),uiText("大")),if(large.value)1 else 0){
                large.value=it==1
                ctx.getSharedPreferences("agents_anywhere_ui",0).edit().putBoolean("large_type",large.value).apply()
            }
        }
    }
}
@Composable internal fun Secret(label:String,value:String,change:(String)->Unit) {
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
            Field(uiText("显示名称"),name){name=it}
            Act(uiText("保存"),true,!a.busy && name.isNotBlank()){a.run {auth.updateDisplayName(name).getOrThrow();profile.refresh()}}
        }
        Panel {
            Field(uiText("邮箱"),email){email=it}
            Act(uiText("发送验证码"),enabled=!a.busy && email.isNotBlank()){a.run {auth.sendEmailCode(email).getOrThrow();status=uiText("验证码已发送")}}
            Field(uiText("验证码"),code){code=it}
            Act(uiText("绑定邮箱"),enabled=!a.busy && email.isNotBlank()){a.run {auth.bindEmail(email,code.ifBlank{null}).getOrThrow();profile.refresh()}}
            Secret(uiText("新密码"),password){password=it}
            Act(uiText("修改密码"),enabled=!a.busy && password.length>=8){a.run {auth.changePassword(password).getOrThrow();password="";status=uiText("密码已修改")}}
            if(status!="") Note(status,green)
        }
    }
    Act(uiText("退出登录"),danger=true){signOut=true}
    if(signOut) Confirm(uiText("退出"),uiText("退出当前设备上的登录？"),{signOut=false},logout)
}
@Composable private fun Preferences() {
    val r=load("/preferences/ai")
    val a=actions()
    Status(r);Feedback(a)
    fun save(name:String,value:Any){a.run {call("/preferences/ai","PATCH",obj(name to value));r.refresh()}}
    r.data?.let { p ->
        Panel {
            Heading(uiText("默认 AI"))
            val choices=inventory().distinctBy {it.kind}
            Wrap { choices.forEach { d -> Act(d.kind,p.s("defaultRuntime")==d.runtime.runtime){save("defaultRuntime",d.runtime.runtime)} } }
            Heading(uiText("发送方式"))
            Segments(listOf(uiText("排队"),uiText("引导")),if(p.s("enterMode")=="steer")1 else 0){save("enterMode",if(it==0)"queue" else "steer")}
            Heading(uiText("讨论轮数"))
            val rounds=listOf(5,10,20)
            Segments(rounds.map { it.toString() },rounds.indexOf(p.optInt("committeeMaxRounds"))){save("committeeMaxRounds",rounds[it])}
            listOf(uiText("自动续跑") to "autoResume",uiText("自动审核") to "reviewLoopDefault").forEach { (name,key) ->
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
    var editing by remember {mutableStateOf<J?>(null)}
    Act(uiText("刷新")){r.refresh()}
    r.data?.let {Channels(it.rows("profiles"))}
    editing?.let {ProfileEditor(it){editing=null;r.refresh()}}
    r.data?.rows("profiles")?.forEach { p ->
        Panel {
            Heading(p.s("name"));Note(p.s("originHost","provider"))
            Wrap {
                Act(uiText("编辑")){editing=p}
                if(p.s("source")!="tokens")Act(uiText("删除"),danger=true){remove=p}
            }
        }
    }
    remove?.let { p -> Confirm(uiText("删除"),p.s("name"),{remove=null}){a.run {call("/model-profiles/"+p.id.enc(),"DELETE",J());r.refresh()}} }
    var name by remember {mutableStateOf("")}
    var url by remember {mutableStateOf("")}
    var secret by remember {mutableStateOf("")}
    Panel {
        Heading(uiText("添加模型配置"))
        Field(uiText("名称"),name){name=it};Field("Base URL",url){url=it}
        Secret("API Key",secret){secret=it}
        Act(uiText("保存"),true,!a.busy && name.isNotBlank() && url.isNotBlank() && secret.isNotBlank()){
            a.run {call("/model-profiles","POST",obj("name" to name,"baseUrl" to url,"apiKey" to secret));secret="";r.refresh()}
        }
    }
}
@Composable private fun Mcp() {
    val path="/extensions/mcp"
    val r=load(path)
    val a=actions()
    Status(r);Feedback(a)
    McpEditor(r,a,path)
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
    ImportSkill(target,skills)
    skills.data?.rows("skills")?.forEach { item ->
        val name=item.s("name")
        Panel {
            Heading(name);Note(item.s("description"))
            val active=item.optBoolean("isDefault")
            Wrap {
                Act(if(active)uiText("取消默认") else uiText("默认开启")){a.run {call("/skills/"+name.enc(),"PATCH",body().put("isDefault",!active));skills.refresh()}}
                Act(uiText("卸载"),danger=true){remove=name}
            }
        }
    }
    remove?.let { name -> Confirm(uiText("卸载"),name,{remove=null}){a.run {call("/skills/"+name.enc()+"?"+query,"DELETE",J());skills.refresh()}} }
    Heading(uiText("推荐技能"))
    Status(suggested)
    suggested.data?.rows("recommendations")?.forEach { item ->
        Panel {
            Heading(item.s("name"));Note(item.s("description"))
            Act(uiText("安装"),enabled=!a.busy){a.run {
                val request=body()
                for(k in listOf("source","skill","ref","directory")) if(!item.isNull(k))request.put(k,item.get(k))
                call("/skills/install","POST",request);skills.refresh()
            }}
        }
    }
}
@Composable private fun Admin(tab:String) {
    val path=when(tab){uiText("公告")->"announcement";uiText("常规")->"settings";else->"service"}
    val r=load(if(path=="service")"/service" else "/admin/$path")
    val a=actions()
    Status(r);Feedback(a)
    Act(uiText("刷新")){r.refresh()}
    r.data?.let { data ->
        if(path=="announcement") {
            var markdown by remember(data){mutableStateOf(data.s("markdown"))}
            var enabled by remember(data){mutableStateOf(data.optBoolean("enabled"))}
            Field(uiText("公告内容"),markdown,6){markdown=it}
            Act(if(enabled)uiText("已启用") else uiText("已停用"),enabled){enabled=!enabled}
            Act(uiText("保存"),true,!a.busy){a.run {call("/admin/announcement","PUT",obj("enabled" to enabled,"markdown" to markdown));r.refresh()}}
        } else Panel {
            for(k in listOf("version","serverTime","endpoint","database","startedAt","uptimeSeconds"))
                if(data.s(k)!="") Text(data.s(k))
            if(path=="settings") for(k in listOf("registrationOpen","oauthRegistrationOpen","passwordResetEnabled")) if(data.has(k)) {
                Row {
                    Text(when(k){"registrationOpen"->uiText("开放注册");"passwordResetEnabled"->uiText("允许重置密码");else->uiText("开放 OAuth 注册")},Modifier.weight(1f))
                    Switch(data.optBoolean(k),{ on->a.run {call("/admin/settings","PATCH",obj(k to on));r.refresh()}})
                }
            }
        }
    }
}
