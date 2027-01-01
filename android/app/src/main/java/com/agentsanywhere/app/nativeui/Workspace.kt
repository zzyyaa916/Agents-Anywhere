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
import com.agentsanywhere.app.feature.auth.*
import com.agentsanywhere.app.feature.update.AppUpdateViewModel
import java.io.File

internal val pages get()=listOf(uiText("会话"),uiText("看板"),uiText("定时任务"),uiText("联立/讨论"),uiText("用量统计"),uiText("设备"),uiText("设置"))
internal class Navigation {
    var tab by mutableIntStateOf(0)
    var session by mutableStateOf("")
    var group by mutableStateOf("")
    var creating by mutableStateOf(false)
    var fixed by mutableStateOf<J?>(null)
    var multi by mutableStateOf(false)
    var decisions by mutableStateOf(false)
    fun home(index:Int=0) {
        session="";group="";creating=false;multi=false;decisions=false;tab=index
    }
    fun chat(id:String) { home();session=id }
    fun team(id:String) { home(3);group=id }
    fun create(team:Boolean=false,project:J?=null) { creating=true;multi=team;fixed=project }
}
@Composable internal fun Workspace(login: WebLoginViewModel, updates: AppUpdateViewModel, install:(File)->Unit,
    callback: Uri?, clear:()->Unit, mode:String, setMode:(String)->Unit) {
    val context=LocalContext.current
    val store=remember { AuthSessionStore(context) }
    val refresher=remember { MobileAuthSessionRefresher(store) }
    var signedIn by remember { mutableStateOf(store.hasAuthSession()) }
    val scope=rememberCoroutineScope()
    val client=remember {
        ApiClient(onUnauthorized={ token -> scope.launch {
            if(store.clearAuthSessionIfTokenMatches(token)) { signedIn=false;login.resetForSignedOutEntry() }
        } },refreshAccessToken=refresher::refreshAccessToken)
    }
    LaunchedEffect(callback) { callback?.let { login.handleCallback(it.toString());clear() } }
    LaunchedEffect(signedIn) {
        updates.syncSession(signedIn)
        if(signedIn && com.agentsanywhere.app.BuildConfig.BUILD_TYPE!="preview") updates.checkForUpdate(showPrompt=true)
    }
    val update=updates.state
    LaunchedEffect(update.installFile) { update.installFile?.let(install) }
    Surface(Modifier.fillMaxSize(),color=ground) {
        Box(Modifier.windowInsetsPadding(WindowInsets.safeDrawing).imePadding()) {
            if(!signedIn) {
                Page {
                    Spacer(Modifier.height(52.dp))
                    Heading("Agents Anywhere",size=28)
                    Note("Fork · Android")
                    when(val state=login.state) {
                        is WebLoginState.HostChoice -> Panel {
                            Heading(uiText("登录"))
                            Act(uiText("连接中枢服务"),true,!state.isBusy) { login.startOfficialLogin() }
                            Field(uiText("自托管服务器"),state.serverUrl,change=login::updateServerUrl)
                            Act(uiText("登录自托管服务器"),enabled=!state.isBusy && state.serverUrl.isNotBlank()) {login.start(state.serverUrl)}
                            if(state.isBusy) LinearProgressIndicator(Modifier.fillMaxWidth())
                            else ScanLogin(store,state.serverUrl){signedIn=store.hasAuthSession()}
                            state.errorMessage?.let { Note(it,red) }
                        }
                        is WebLoginState.WebLogin -> {
                            LaunchedEffect(state.session) {
                                try { CustomTabsIntent.Builder().build().launchUrl(context, Uri.parse(state.session.authorizeUrl)) }
                                catch(e:android.content.ActivityNotFoundException) {login.reportWebError(uiText("未找到系统浏览器"))}
                            }
                            Note(uiText("请在系统浏览器完成账号授权"))
                            Act(uiText("返回"),click=login::returnFromWebLogin)
                        }
                        WebLoginState.Success -> LaunchedEffect(Unit) { signedIn=store.hasAuthSession() }
                        is WebLoginState.Exchanging -> Note(uiText("登录中…"))
                    }
                }
            } else {
                val api=remember { NativeApi(client,store) }
                val density=androidx.compose.ui.platform.LocalDensity.current
                val large=remember {mutableStateOf(context.getSharedPreferences("agents_anywhere_ui",0).getBoolean("large_type",false))}
                CompositionLocalProvider(LocalUpdates provides api.updates,Server provides api,TextSizePreference provides large,
                    androidx.compose.ui.platform.LocalDensity provides androidx.compose.ui.unit.Density(density.density,density.fontScale*if(large.value)1.15f else 1f)) {
                    DashboardAlerts(api)
                    Desk {
                        Settings(api,mode,setMode,updates) {
                            store.clearAuthSession()
                            login.resetForSignedOutEntry()
                            signedIn=false
                        }
                    }
                }
            }
        }
    }
    if(update.promptVisible && update.release!=null) {
        Sheet(uiText("发现新版本 ")+update.release.versionName,{updates.ignoreVersion()}) {
            if(update.downloadFailed || update.downloadUnavailable) Note(uiText("下载失败，请重试"),red)
            if(update.downloading) {
                Meter(update.downloadedBytes.toFloat()/update.release.size.coerceAtLeast(1))
                Act(uiText("取消下载"),click=updates::cancelDownload)
            } else Wrap {
                Act(uiText("忽略此版本"),click=updates::ignoreVersion)
                Act(uiText("立即更新"),true,click=updates::downloadUpdate)
            }
        }
    }
}
@Composable internal fun Desk(nav:Navigation=remember { Navigation() }, settings:@Composable ()->Unit) {
    var menu by remember { mutableStateOf(false) }
    val board=liveBoard(nav.decisions)
    var cards by remember(board){mutableStateOf(emptyList<J>())}
    LaunchedEffect(board.data){board.data?.let {cards=boardCards(cards,it)}}
    val pending=remember(cards){pendingCards(cards)}
    val detail=nav.creating || nav.session!="" || nav.group!="" || nav.decisions
    fun back() {
        when {
            nav.creating -> nav.creating=false
            nav.decisions -> nav.decisions=false
            else -> nav.home(if(detail)nav.tab else 0)
        }
    }
    val sessionsTab=nav.tab==0 && !nav.decisions && !nav.creating
    BackHandler(detail || nav.tab!=0) {back()}
    Column(Modifier.fillMaxSize()) {
        Row(Modifier.fillMaxWidth().background(paper).heightIn(min=if(sessionsTab)49.dp else 0.dp).padding(horizontal=12.dp,vertical=3.dp),
            verticalAlignment=Alignment.CenterVertically,horizontalArrangement=Arrangement.spacedBy(10.dp)) {
            if(detail && (nav.session=="" || nav.decisions || nav.creating)) Act(uiText("返回")){back()}
            Heading(when {nav.creating -> if(nav.multi)uiText("新建组") else uiText("新建会话"); nav.decisions->uiText("待拍板");else->pages[nav.tab]},Modifier.weight(1f),if(sessionsTab)15 else 18)
            if(!nav.decisions) {
                Row(Modifier.border(1.dp,line,RoundedCornerShape(50)).clickable {
                    nav.decisions=true
                    board.refresh()
                }.padding(horizontal=12.dp,vertical=7.dp),verticalAlignment=Alignment.CenterVertically,
                    horizontalArrangement=Arrangement.spacedBy(7.dp)){
                    Text(uiText("待拍板"),fontSize=13.sp,lineHeight=18.sp,color=ink)
                    if(pending.isNotEmpty()) Box(Modifier.defaultMinSize(minWidth=19.dp,minHeight=19.dp)
                        .background(red,RoundedCornerShape(50)).padding(horizontal=5.dp),
                        contentAlignment=Alignment.Center){
                        Text(pending.size.toString(),fontSize=12.sp,lineHeight=16.sp,
                            color=Color.White,fontWeight=FontWeight.SemiBold)
                    }
                }
            }
        }
        HorizontalDivider(color=line)
        Box(Modifier.weight(1f).fillMaxWidth()) {
            when {
                nav.decisions -> Board(nav,true,board,pending)
                nav.creating -> Wizard(nav)
                nav.session!="" -> Chat(nav.session,nav)
                nav.group!="" -> Group(nav.group,nav)
                nav.tab==0 -> Sessions(nav)
                nav.tab==1 -> Board(nav,false,board,cards)
                nav.tab==2 -> Jobs(nav)
                nav.tab==3 -> Teams(nav)
                nav.tab==4 -> Usage()
                nav.tab==5 -> Devices()
                else -> settings()
            }
        }
        if(!nav.decisions || nav.creating || nav.group!="") Row(Modifier.fillMaxWidth().background(ground)) {
            listOf(0,1,3,4,-1).forEach { i ->
                val label=when(i){3->uiText("联立");4->uiText("用量");-1->uiText("更多");else->pages[i]}
                val selected=if(i<0) nav.tab in listOf(2,5,6) else i==nav.tab
                Box(Modifier.weight(1f).clickable { if(i<0)menu=true else nav.home(i) }.padding(vertical=7.dp),contentAlignment=Alignment.Center) {
                    Column(horizontalAlignment=Alignment.CenterHorizontally,verticalArrangement=Arrangement.spacedBy(3.dp)) {
                        Symbol(i,if(selected)ink else dim)
                        Text(label,fontSize=12.sp,lineHeight=17.sp,fontWeight=if(selected)FontWeight.Bold else FontWeight.Normal,color=if(selected)ink else dim)
                    }
                }
            }
        }
    }
    if(menu) Sheet("Agents Anywhere",{menu=false}) {
        pages.forEachIndexed { i,name ->
            Panel(Modifier.clickable { menu=false;nav.home(i) },selected=i==nav.tab){Heading(name)}
        }
    }
}
