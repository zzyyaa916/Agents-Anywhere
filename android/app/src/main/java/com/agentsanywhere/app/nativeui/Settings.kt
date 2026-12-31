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
    val admin=api.store.readRole()=="admin"
    val ctx=LocalContext.current
    val groups=settingGroups(admin)
    val labels=groups.flatMap { it.second }
    var current by rememberSaveable(admin){mutableIntStateOf(-1)}
    val tab=labels.getOrNull(current)
    val scroll=rememberScrollState()
    if(tab==null) {
        SettingsDirectory(groups,scroll){current=labels.indexOf(it)}
        return
    }
    BackHandler {current=-1}
    Column(Modifier.fillMaxSize()) {
        Row(Modifier.fillMaxWidth().background(paper).padding(horizontal=10.dp,vertical=5.dp),
            verticalAlignment=Alignment.CenterVertically,horizontalArrangement=Arrangement.spacedBy(10.dp)) {
            ChatButton(ChatGlyph.Back,uiText("返回设置")){current=-1}
            Heading(tab)
        }
        HorizontalDivider(color=line)
        if(tab==uiText("已归档会话")) {
            Sessions(remember { Navigation() },true)
        } else key(tab){Page {
            when(tab) {
                uiText("账号") -> Account(api,logout)
                uiText("外观") -> Appearance(mode,setMode)
                uiText("关于与更新") -> Panel {
                    Heading("Agents Anywhere Fork · Android")
                    val s=updates.state
                    Note(when {s.checking->uiText("检查中…");s.checkFailed->uiText("检查更新失败");s.release!=null->uiText("新版本 ")+s.release.versionName;s.checked->uiText("已是最新版本");else->uiText("尚未检查")})
                    val preview=com.agentsanywhere.app.BuildConfig.BUILD_TYPE=="preview"
                    val latest=when {
                        s.checking -> uiText("检查中…")
                        s.checkFailed || !s.checked -> "—"
                        else -> s.release?.versionName ?: BuildConfig.VERSION_NAME
                    }
                    Row(Modifier.fillMaxWidth()){
                        Column(Modifier.weight(1f)){Note(uiText("当前版本")); Heading(BuildConfig.VERSION_NAME)}
                        Column(Modifier.weight(1f)){Note(uiText("最新版本")); Heading(latest)}
                    }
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
                uiText("概览"),uiText("使用量"),uiText("设备与 AI"),uiText("运行质量") -> if(admin)Report(tab)
                uiText("AI 行为") -> Preferences()
                uiText("模型渠道") -> Profiles()
                "Tokens Anywhere" -> TokenLink(api.host)
                uiText("用户") -> if(admin)UserManagement(api.owner)
                uiText("邮件"),"OAuth",uiText("Tokens Anywhere 服务") -> if(admin)AdminConfig(tab)
                uiText("MCP 服务器") -> Mcp()
                uiText("技能与扩展") -> Skills()
                else -> if(admin)Admin(tab)
            }
        }}
    }
}
internal val TextSizePreference=staticCompositionLocalOf { mutableStateOf(false) }
internal fun settingGroups(admin:Boolean) = buildList {
    add(uiText("个人") to listOf("账号","关于与更新","外观","启动与通知","此设备","已归档会话","日志").map(::uiText))
    add("AI" to listOf("AI 行为","模型渠道","Tokens Anywhere","MCP 服务器","技能与扩展").map(::uiText))
    if(admin) add(uiText("管理员") to listOf("概览","用户","使用量","设备与 AI","运行质量","公告","服务信息","常规","邮件","OAuth","Tokens Anywhere 服务").map(::uiText))
}

@Composable internal fun SettingsDirectory(groups:List<Pair<String,List<String>>>,scroll:ScrollState,select:(String)->Unit) {
    Column(Modifier.fillMaxSize().verticalScroll(scroll).padding(14.dp),verticalArrangement=Arrangement.spacedBy(10.dp)) {
        groups.forEach { (title,items)->
            Text(title,Modifier.padding(start=4.dp,top=4.dp),color=ink,fontSize=17.sp,fontWeight=FontWeight.Bold)
            Surface(Modifier.fillMaxWidth(),shape=RoundedCornerShape(16.dp),color=paper,border=BorderStroke(1.dp,line)) {
                Column {
                    items.forEachIndexed { index,label->
                        if(index>0) HorizontalDivider(Modifier.padding(start=16.dp),color=line)
                        Row(Modifier.fillMaxWidth().clickable {select(label)}.heightIn(min=48.dp)
                            .padding(horizontal=16.dp,vertical=8.dp),verticalAlignment=Alignment.CenterVertically) {
                            Text(label,Modifier.weight(1f),fontSize=14.sp,color=ink)
                            Text("›",color=dim,fontSize=20.sp)
                        }
                    }
                }
            }
        }
    }
}
@Composable internal fun Appearance(mode:String,setMode:(String)->Unit) {
    val ctx=LocalContext.current
    var language by remember {mutableStateOf(ctx.getSharedPreferences("agents_anywhere_ui",0).getString("language_mode","zh-CN"))}
    val large=TextSizePreference.current
    Panel {
        Heading(bilingual("语言","Language"))
        val languages=listOf("system","zh-CN","en")
        Segments(listOf(bilingual("跟随系统","System"),"简体中文",bilingual("英语","English")),languages.indexOf(language)) {i->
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
    Note(bilingual("保存后，支持 MCP 的 AI 实例下次启动时生效。","Changes take effect when a supported instance next starts."))
    McpEditor(r,a,path)
}
@Composable private fun SkillSelector(label:String, selected:String, items:List<Pair<String,String>>, choose:(String)->Unit) {
    var open by remember { mutableStateOf(false) }
    Column {
        Note(label)
        Box {
            OutlinedButton(onClick={open=true},modifier=Modifier.fillMaxWidth(),shape=RoundedCornerShape(12.dp),contentPadding=PaddingValues(horizontal=10.dp)) {
                Text(selected,Modifier.weight(1f),maxLines=1,overflow=TextOverflow.Ellipsis)
                Text("⌄")
            }
            DropdownMenu(expanded=open,onDismissRequest={open=false}) {
                items.forEach { (id,name) ->
                    DropdownMenuItem(text={Text(name)},onClick={open=false;choose(id)})
                }
            }
        }
    }
}
@Composable private fun Skills() {
    val choices=inventory()
    var selected by remember {mutableStateOf("")}
    val target=choices.find {it.key==selected} ?: choices.firstOrNull()
    if(target==null){Note(uiText("暂无可用设备"));return}
    fun label(i:Instance)=i.runtime.s("displayName").ifBlank { i.kind }
    Row(Modifier.fillMaxWidth(),horizontalArrangement=Arrangement.spacedBy(10.dp)) {
        Box(Modifier.weight(1f)) {
            SkillSelector(uiText("设备"),target.device.s("name"),choices.distinctBy {it.device.id}.map {it.key to it.device.s("name")}) {
                if(choices.first { i->i.key==it }.device.id!=target.device.id)selected=it
            }
        }
        Box(Modifier.weight(1f)) {
            SkillSelector("AI",label(target),choices.filter {it.device.id==target.device.id}.map {it.key to label(it)}){selected=it}
        }
    }
    key(target.key){ManageSkills(target)}
}
@Composable internal fun ManageSkills(target:Instance,existing:Resource?=null) {
    val a=actions()
    val query="connectorId="+target.device.id.enc()+"&runtimeId="+target.runtime.rid.enc()
    val skills=existing ?: load("/skills?$query")
    var tab by remember {mutableIntStateOf(0)}
    var remove by remember {mutableStateOf<String?>(null)}
    val items=skills.data?.rows("skills")
    val searchScroll=rememberScrollState()
    val installedScroll=rememberScrollState()
    Segments(listOf(uiText("搜索技能"),uiText("已安装技能")+(items?.let {"  ${it.size}"} ?: "")),tab){tab=it}
    val height=androidx.compose.ui.platform.LocalConfiguration.current.screenHeightDp.dp * .62f
    Column(Modifier.fillMaxWidth().heightIn(max=height).verticalScroll(if(tab==0)searchScroll else installedScroll),
        verticalArrangement=Arrangement.spacedBy(10.dp)) {
        ImportSkill(target,skills,tab==0,searchScroll)
        if(tab==1) {
            Note(uiText("开启后，当前设备上所选 AI 的所有会话都会默认使用该技能。"))
            Status(skills);Feedback(a)
            if(items?.isEmpty()==true)Note(uiText("暂无已安装技能"))
            items?.forEach { item ->
                val name=item.s("name")
                val active=item.optBoolean("isDefault")
                Panel {
                    Heading(name);Note(item.s("description"))
                    Row(Modifier.fillMaxWidth(),verticalAlignment=Alignment.CenterVertically,horizontalArrangement=Arrangement.spacedBy(8.dp)) {
                        Note(if(active)uiText("已开启") else uiText("已关闭"))
                        Switch(checked=active,enabled=!a.busy && !skills.waiting,onCheckedChange={on->
                            a.run {
                                val body=obj("connectorId" to target.device.id,"runtimeId" to target.runtime.rid,"isDefault" to on)
                                call("/skills/"+name.enc(),"PATCH",body);skills.refresh()
                            }
                        })
                        Spacer(Modifier.weight(1f))
                        if(!item.optBoolean("canDelete",true))Note(uiText("自带"))
                        else Act(uiText("卸载"),enabled=!a.busy,danger=true){remove=name}
                    }
                }
            }
        }
    }
    remove?.let { name -> Confirm(uiText("卸载"),name,{remove=null}){a.run {call("/skills/"+name.enc()+"?"+query,"DELETE",J());skills.refresh()}} }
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
