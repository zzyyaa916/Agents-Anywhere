package com.agentsanywhere.app.ui.screens.home

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.compose.ui.text.input.PasswordVisualTransformation
import com.agentsanywhere.app.feature.fork.ForkController
import com.agentsanywhere.app.feature.sessions.SessionsState
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import org.json.JSONArray
import org.json.JSONObject

@Composable
internal fun ExtensionsScreen(controller:ForkController,state:SessionsState,close:()->Unit){
 BackHandler(onBack=close)
 val scope=rememberCoroutineScope()
 var connector by remember{mutableStateOf("")};var runtime by remember{mutableStateOf("")};var runtimes by remember{mutableStateOf(JSONArray())}
 var id by remember{mutableStateOf("")};var command by remember{mutableStateOf("[]")};var url by remember{mutableStateOf("")};var env by remember{mutableStateOf("{}")};var headers by remember{mutableStateOf("{}")}
 var servers by remember{mutableStateOf(JSONArray())};var requests by remember{mutableStateOf(JSONArray())};var credential by remember{mutableStateOf("")};var busy by remember{mutableStateOf(false)};var error by remember{mutableStateOf("")}
 var approval by remember{mutableStateOf<JSONObject?>(null)};var reviewers by remember{mutableStateOf(JSONArray())};var reviewer by remember{mutableStateOf<JSONObject?>(null)};var tests by remember{mutableStateOf("")}
 suspend fun refresh(){controller.extensionGet("/extensions/mcp").onSuccess{servers=it.getJSONArray("servers")}.onFailure{error=it.message.orEmpty()};controller.extensionGet("/extensions/review-requests").onSuccess{requests=it.getJSONArray("requests")}.onFailure{error=it.message.orEmpty()}}
 LaunchedEffect(controller.scopeKey){while(true){refresh();delay(5000)}}
 LaunchedEffect(connector){runtime="";runtimes=JSONArray();if(connector.isNotBlank())controller.extensionGet("/connectors/"+connector+"/runtimes").onSuccess{runtimes=it.getJSONArray("runtimes")}.onFailure{error=it.message.orEmpty()}}
 fun run(action:suspend()->Unit){if(busy)return;busy=true;scope.launch{try{error="";action();refresh()}catch(e:Exception){error=e.message.orEmpty()}finally{busy=false}}}
 Column(Modifier.fillMaxSize().statusBarsPadding().verticalScroll(rememberScrollState()).padding(16.dp),verticalArrangement=Arrangement.spacedBy(8.dp)){
  TextButton(onClick=close){Text("返回")};Text("MCP 与扩展");Text("CLI 注册使用 Connector 的 AA_CUSTOM_RUNTIMES_FILE。MCP 变更下次启动生效。")
  if(error.isNotBlank())Text(error,color=MaterialTheme.colorScheme.error)
  state.devices.forEach{d->TextButton(onClick={connector=d.id}){Text(d.name+if(connector==d.id)" ✓" else "")}}
  TextButton(onClick={runtime=""}){Text("此设备全局"+if(runtime.isEmpty())" ✓" else "")};repeat(runtimes.length()){i->val r=runtimes.getJSONObject(i);if(r.optJSONObject("capabilities")?.optBoolean("mcpManagement")==true)TextButton(onClick={runtime=r.getString("runtimeId")}){Text(r.optString("name")+if(runtime==r.optString("runtimeId"))" ✓" else "")}}
  OutlinedTextField(id,{id=it},label={Text("服务名")});OutlinedTextField(command,{command=it},label={Text("stdio 启动 argv JSON")});OutlinedTextField(url,{url=it},label={Text("或 HTTPS URL")})
  OutlinedTextField(env,{env=it},label={Text("环境变量 JSON")},visualTransformation=PasswordVisualTransformation());OutlinedTextField(headers,{headers=it},label={Text("请求头 JSON")},visualTransformation=PasswordVisualTransformation())
  TextButton(enabled=!busy&&connector.isNotBlank()&&id.isNotBlank(),onClick={run{
   val body=JSONObject().put("id",id).put("connectorId",connector).put("runtimeId",runtime.takeIf{it.isNotEmpty()}?:JSONObject.NULL).put("env",JSONObject(env)).put("headers",JSONObject(headers))
   if(url.isNotBlank())body.put("url",url) else body.put("command",JSONArray(command))
   controller.extensionPost("/extensions/mcp",body).getOrThrow();env="{}";headers="{}"
  }}){Text("添加服务")}
  repeat(servers.length()){i->val row=servers.getJSONObject(i);HorizontalDivider();Text(row.getString("id")+" · "+row.optString("runtimeId","全局"));Text("环境变量键："+row.getJSONArray("envKeys"));TextButton(enabled=!busy,onClick={run{controller.extensionDelete("/extensions/mcp/"+row.getString("key")).getOrThrow()}}){Text("移除服务")}}
  Text("外部 Agent 专用凭据 · /api/v2/mcp");TextButton(enabled=!busy,onClick={run{credential=controller.extensionPost("/extensions/credentials",JSONObject()).getOrThrow().getString("token")}}){Text("生成专用凭据")}
  TextButton(enabled=!busy,onClick={run{controller.extensionDelete("/extensions/credentials").getOrThrow();credential=""}}){Text("撤销全部凭据")}
  if(credential.isNotEmpty()){Text("仅显示一次，请妥善保管");OutlinedTextField(credential,{},readOnly=true,label={Text("专用凭据")});TextButton(onClick={credential=""}){Text("关闭显示")}}
  Text("待处理审核请求");repeat(requests.length()){i->val row=requests.getJSONObject(i);Text(row.getString("content"));Text(row.getString("status"))
   if(row.getString("status")=="pending")TextButton(enabled=!busy,onClick={run{val result=controller.extensionGet("/sessions/"+row.getString("sessionId")+"/review-loop").getOrThrow();reviewers=result.getJSONArray("reviewers");approval=row;reviewer=null}}){Text("选择审核方")}
  }
  approval?.let{row->repeat(reviewers.length()){i->val r=reviewers.getJSONObject(i);TextButton(onClick={reviewer=r}){Text(r.getString("label")+if(reviewer?.getString("runtimeId")==r.getString("runtimeId"))" ✓" else "")}}
   OutlinedTextField(tests,{tests=it},label={Text("测试命令")});TextButton(enabled=!busy&&reviewer!=null&&tests.isNotBlank(),onClick={run{
    val target=JSONObject().put("runtime",reviewer!!.getString("runtime")).put("runtimeId",reviewer!!.getString("runtimeId")).put("selections",JSONObject())
    controller.extensionPost("/extensions/review-requests/"+row.getString("id")+"/approve",JSONObject().put("reviewer",target).put("tests",JSONArray().put(JSONObject().put("command",tests).put("timeoutSeconds",120)))).getOrThrow();approval=null
   }}){Text("批准并按授权路径开审")};TextButton(onClick={approval=null}){Text("取消")}
  }
 }
}
