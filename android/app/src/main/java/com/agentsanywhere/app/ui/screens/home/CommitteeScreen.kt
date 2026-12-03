package com.agentsanywhere.app.ui.screens.home

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.agentsanywhere.app.feature.fork.ForkController
import com.agentsanywhere.app.feature.sessions.SessionsState
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import org.json.JSONArray
import org.json.JSONObject
import java.util.UUID

@Composable
internal fun CommitteeScreen(controller:ForkController,state:SessionsState,close:()->Unit){
 BackHandler(onBack=close)
 val scope=rememberCoroutineScope()
 var connector by remember{mutableStateOf("")};var members by remember{mutableStateOf(JSONArray())};var chosen by remember{mutableStateOf<Map<String,String>>(emptyMap())}
 var chosenConnectors by remember{mutableStateOf<Map<String,String>>(emptyMap())}
 var rows by remember{mutableStateOf(JSONArray())};var topic by remember{mutableStateOf("")};var rounds by remember{mutableStateOf("2")};var drafts by remember{mutableStateOf<Map<String,String>>(emptyMap())};var error by remember{mutableStateOf("")};var busy by remember{mutableStateOf(false)}
 suspend fun refresh(){controller.committees().onSuccess{rows=it.getJSONArray("committees")}.onFailure{error=it.message.orEmpty()}}
 LaunchedEffect(controller.scopeKey){while(true){refresh();delay(3000)}}
 LaunchedEffect(connector){members=JSONArray();if(connector.isNotBlank())controller.committeeMembers(connector).onSuccess{members=it.getJSONArray("members")}.onFailure{error=it.message.orEmpty()}}
 fun run(action:suspend()->Unit){if(busy)return;busy=true;scope.launch{try{error="";action();refresh()}catch(e:Exception){error=e.message.orEmpty()}finally{busy=false}}}
 Column(Modifier.fillMaxSize().statusBarsPadding().verticalScroll(rememberScrollState()).padding(16.dp),verticalArrangement=Arrangement.spacedBy(8.dp)){
  TextButton(onClick=close){Text("返回")};Text("临时委员会");Text("仅原生 OAuth 成员暂不可参加；请先配置可用的无工具模型连接。");Text("只讨论委员会记录，结束后由你决定后续行动。")
  if(error.isNotBlank())Text(error,color=MaterialTheme.colorScheme.error)
  state.devices.forEach{device->TextButton(onClick={connector=device.id}){Text(device.name+if(connector==device.id)" ✓" else "")}}
  repeat(members.length()){i->val m=members.getJSONObject(i);val id=m.getString("runtimeId")
   Row{Checkbox(checked=id in chosen,enabled=m.optBoolean("available"),onCheckedChange={checked->if(checked)chosenConnectors=chosenConnectors+(id to connector);chosen=if(checked)chosen+(id to "mentioned") else chosen-id});Text(m.getString("name"))}
   if(!m.optBoolean("available"))Text(m.optString("reason"))
   if(id in chosen)Row{mapOf("silent" to "静默","mentioned" to "被@才发言","active" to "积极参与").forEach{(key,label)->TextButton(onClick={chosen=chosen+(id to key)}){Text(label+if(chosen[id]==key)" ✓" else "")}}}
  }
  Text("已选成员 · "+chosen.keys.joinToString("、"))
  OutlinedTextField(topic,{topic=it},label={Text("议题")});OutlinedTextField(rounds,{rounds=it},label={Text("轮数 1–5，默认 2")})
  TextButton(enabled=!busy&&chosen.size in 2..3&&topic.isNotBlank(),onClick={run{
   val list=JSONArray();chosen.forEach{(id,activity)->list.put(JSONObject().put("runtimeId",id).put("activity",activity).put("connectorId",chosenConnectors[id]?:connector))}
   controller.createCommittee(JSONObject().put("connectorId",connector).put("topic",topic).put("members",list).put("maxRounds",rounds.toInt())).getOrThrow()
  }}){Text("建立委员会并提交议题")}
  repeat(rows.length()){i->val row=rows.getJSONObject(i);val id=row.getString("id");HorizontalDivider();Text(row.getString("topic"))
   Text("第 ${row.getInt("group")} 组 · 第 ${row.getInt("round")}/${row.getInt("maxRounds")} 轮 · "+row.getString("status"))
   val people=row.getJSONArray("members");repeat(people.length()){j->val m=people.getJSONObject(j);Text(m.getString("name")+" · @"+m.getString("runtimeId"))};Text("@all 通知全体")
   val messages=row.getJSONArray("messages");repeat(messages.length()){j->val m=messages.getJSONObject(j);Text(m.getString("sender")+" → "+m.getJSONArray("mentions").toString());Text(m.getString("content"))}
   row.optJSONObject("summary")?.let{Text(it.getString("text"))}
   Text("committeeId · "+id);Text("调用用量（价格统计待成本组件集成）")
   val links=row.getJSONArray("usageLinks");repeat(links.length()){j->val link=links.getJSONObject(j);Text(link.getString("runtimeId")+" · "+link.optString("usage","待核查"))}
   OutlinedTextField(drafts[id].orEmpty(),{drafts=drafts+(id to it)},label={Text("用户发言")})
   TextButton(enabled=!busy&&row.getString("status")!="running"&&!drafts[id].isNullOrBlank(),onClick={run{controller.committeeMessage(id,JSONObject().put("operationId",UUID.randomUUID().toString()).put("content",drafts[id])).getOrThrow();drafts=drafts-id}}){Text("发言并授权新轮次组")}
  }
 }
}
