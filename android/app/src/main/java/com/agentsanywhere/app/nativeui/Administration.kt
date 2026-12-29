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

@Composable internal fun Toggle(label:String,value:Boolean,enabled:Boolean=true,change:(Boolean)->Unit) {
    Row(Modifier.fillMaxWidth(),verticalAlignment=Alignment.CenterVertically) {
        Text(label,Modifier.weight(1f))
        Switch(value,change,enabled=enabled)
    }
}

@Composable internal fun UserManagement(owner:String) {
    val path="/admin/users"
    var offset by rememberSaveable {mutableIntStateOf(0)}
    val r=load("$path?limit=50&offset=$offset")
    val a=actions()
    var editing by remember {mutableStateOf<J?>(null)}
    var removing by remember {mutableStateOf<J?>(null)}
    Feedback(a);Status(r)
    Wrap {
        Act("添加用户",true){editing=J()}
        Act("刷新"){r.refresh()}
    }
    val total=r.data?.optInt("total") ?: 0
    Note("共 $total 位用户")
    r.data?.rows("users")?.forEach { u->
        Panel {
            Heading(u.s("displayName","email"))
            Note(u.s("email")+" · "+(if(u.s("role")=="admin")"管理员" else "成员")+" · "+if(u.optBoolean("disabled"))"已停用" else "已启用")
            Wrap {
                Act("编辑"){editing=u}
                if(u.s("userId")!=owner && owner!="")Act("删除用户",danger=true){removing=u}
            }
        }
    }
    if(offset>0 || total>50)Wrap {
        Act("上一页",enabled=offset>0){offset-=50}
        Act("下一页",enabled=offset+50<total){offset+=50}
    }
    editing?.let { u->
        val uid=u.s("userId")
        val fresh=uid==""
        var name by remember {mutableStateOf(u.s("displayName"))}
        var email by remember {mutableStateOf(u.s("email"))}
        var pwd by remember {mutableStateOf("")}
        var admin by remember {mutableStateOf(u.s("role")=="admin")}
        var disabled by remember {mutableStateOf(u.optBoolean("disabled"))}
        var skip by remember {mutableStateOf(false)}
        var code by remember {mutableStateOf("")}
        var confirm by remember {mutableStateOf(false)}
        Sheet(if(fresh)"添加用户" else "编辑用户",{if(!a.busy)editing=null}) {
            Feedback(a)
            Field("显示名称",name){name=it}
            if(fresh) {
                Field("邮箱",email){email=it}
                Toggle("跳过邮箱验证",skip){skip=it}
                if(!skip)Field("邮箱验证码",code){code=it}
            } else Note(email)
            Secret(if(fresh)"密码" else "新密码（留空保留原密码）",pwd){pwd=it}
            if(fresh || uid!=owner) {
                Toggle("管理员",admin){admin=it}
                if(!fresh)Toggle("停用账号",disabled){disabled=it}
            }
            Act("保存",true,!a.busy && name.trim().length in 1..64 && (!fresh || email.contains("@")) &&
                ((!fresh && pwd=="") || pwd.length>=8)){confirm=true}
        }
        if(confirm) Confirm("确认保存","$email · $name · "+(if(admin)"管理员" else "成员")+(if(disabled)" · 停用" else "")+(if(skip)" · 跳过验证" else ""),{confirm=false}) {
            a.run {
                val data=obj("displayName" to name.trim(),"password" to pwd.ifBlank{null})
                if(fresh || uid!=owner)data.put("role",if(admin)"admin" else "member")
                if(fresh){
                    data.put("email",email.trim()).put("skipEmailVerification",skip)
                    if(!skip && code!="")data.put("code",code.trim())
                    call(path,"POST",data)
                }else {
                    if(uid!=owner)data.put("disabled",disabled)
                    call(path+"/"+uid.enc(),"PATCH",data)
                }
                pwd="";editing=null;r.refresh()
            }
        }
    }
    removing?.let { u->
        var typed by remember {mutableStateOf("")}
        val check=u.s("email","userId")
        Sheet("删除用户",{if(!a.busy)removing=null}){
            Feedback(a)
            Note("将永久删除该用户及其关联数据。输入 $check 确认。",red)
            Field("确认账号",typed){typed=it}
            Act("永久删除",danger=true,enabled=!a.busy && typed==check && check!="" && owner!=u.s("userId")){
                a.run {call(path+"/"+u.s("userId").enc(),"DELETE",J());removing=null;offset=0;r.refresh()}
            }
        }
    }
}

internal val oauthFields=linkedMapOf("provider" to "提供方","label" to "登录按钮名称","authorizeUrl" to "授权地址",
    "tokenUrl" to "令牌地址","userInfoUrl" to "用户信息地址","clientId" to "客户端 ID","scopes" to "请求范围",
    "usernameClaim" to "用户名字段","subjectClaim" to "用户 ID 字段","emailClaim" to "邮箱字段","nameClaim" to "姓名字段")
internal fun providerUpdate(values:Map<String,String>,on:Boolean,secret:String)=J().apply {
    put("enabled",on)
    oauthFields.keys.forEach {k->values[k]?.let {put(k,it.trim())}}
    if(secret.isNotBlank())put("clientSecret",secret)
}
@Composable internal fun AdminConfig(type:String) {
    val tokens=type=="Tokens Anywhere 服务"
    val path=if(tokens)"/admin/integrations/tokens" else "/admin/settings"
    val r=load(path)
    val a=actions()
    Status(r);Feedback(a)
    var saved by remember {mutableStateOf(false)}
    if(saved)Note("已保存",green)
    val data=r.data ?: return
    key(type,data) {
        var confirm by remember {mutableStateOf(false)}
        var secret by remember {mutableStateOf("")}
        var enabled by remember {mutableStateOf(data.optJSONObject(if(type=="邮件")"email" else "oauth")?.optBoolean("enabled")==true)}
        val oauth=data.optJSONObject("oauth") ?: J()
        val values=remember {mutableStateMapOf<String,String>().apply {
            for(k in oauthFields.keys)if(oauth.has(k))put(k,oauth.s(k))
        }}
        var address by remember {mutableStateOf(if(tokens)data.s("tokensUrl") else data.optJSONObject("email")?.s("fromAddress").orEmpty())}
        var clear by remember {mutableStateOf(false)}
        Panel {
            Heading(type)
            when(type) {
                "邮件" -> {
                    Toggle("启用邮件",enabled){enabled=it}
                    Field("发件地址",address){address=it}
                    if(data.optJSONObject("email")?.optBoolean("apiKeyConfigured")==true)Toggle("清除已配置的 API Key",clear){clear=it;secret=""}
                    if(!clear)Secret("API Key（留空保留）",secret){secret=it}
                }
                "OAuth" -> {
                    Toggle("启用 OAuth",enabled){enabled=it}
                    oauthFields.forEach { (k,label)->Field(label,values[k].orEmpty()){values[k]=it} }
                    Secret("客户端密钥（留空保留）",secret){secret=it}
                }
                else -> Field("Tokens Anywhere 地址",address){address=it}
            }
            Act("保存",true,!a.busy){confirm=true}
        }
        if(confirm)Confirm("保存设置","本次更改将影响整个服务的 $type 配置。"+if(clear || tokens && address.isBlank())"将清除已保存的配置。" else "",{confirm=false}){
            a.run {
                val body=when(type){
                    "邮件"->obj("email" to obj("enabled" to enabled,"fromAddress" to address.trim(),"clearApiKey" to clear,"apiKey" to secret.ifBlank{null}))
                    "OAuth"->obj("oauth" to providerUpdate(values,enabled,secret))
                    else->obj("tokensUrl" to address.trim().ifBlank{J.NULL})
                }
                call(path,if(tokens)"PUT" else "PATCH",body)
                saved=true;secret="";r.refresh()
            }
        }
    }
}
