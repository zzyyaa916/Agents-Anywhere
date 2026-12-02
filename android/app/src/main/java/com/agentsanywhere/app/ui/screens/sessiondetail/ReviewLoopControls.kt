package com.agentsanywhere.app.ui.screens.sessiondetail
import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import com.agentsanywhere.app.feature.review.ReviewLoopController
import kotlinx.coroutines.*
import org.json.JSONArray
import org.json.JSONObject
import java.util.UUID
@Composable internal fun ReviewLoopControls(id:String,controller:ReviewLoopController, requestOpen:Int=0) {
 val scope=rememberCoroutineScope();var data by remember{mutableStateOf(JSONObject())};var open by remember{mutableStateOf(false)};var busy by remember{mutableStateOf(false)};var error by remember{mutableStateOf("")};var command by remember{mutableStateOf("")};var reviewer by remember{mutableStateOf<JSONObject?>(null)};var rounds by remember{mutableStateOf("3")};var limit by remember{mutableStateOf("10")};var timeout by remember{mutableStateOf("120")};var decision by remember{mutableStateOf("")};var restore by remember{mutableStateOf<String?>(null)}
 LaunchedEffect(requestOpen){if(requestOpen>0)open=true}
 val ops=remember{mutableMapOf<String,String>()}
 suspend fun refresh(){controller.get(id).onSuccess{data=it}.onFailure{error=it.message.orEmpty()}}
 LaunchedEffect(id,controller.scopeKey){while(isActive){refresh();delay(5000)}}
 fun run(key:String,action:suspend(String)->Result<JSONObject>){if(busy)return;busy=true;error="";val op=ops.getOrPut(key){UUID.randomUUID().toString()};scope.launch{try{val result=action(op).getOrThrow();if(result.optString("status")!="partial")ops.remove(key);error=result.optString("message");refresh()}catch(e:CancellationException){throw e}catch(e:Exception){error=e.message.orEmpty()}finally{busy=false}}}
 val loop=data.optJSONObject("loop")
 fun target(row:JSONObject?,modelValue:String?=null)=JSONObject().put("runtime",row?.optString("runtime")).put("runtimeId",row?.optString("runtimeId")).put("selections",JSONObject().also{if(modelValue!=null)it.put("model",modelValue)})
 fun control(action:String){run(action){op-> val body=JSONObject().put("operationId",op).put("action",action);if(action=="decide")body.put("decision",decision);if(action=="upgrade")body.put("reviewer",target(reviewer?:run { val choices=data.optJSONArray("reviewers"); (0 until (choices?.length()?:0)).map { choices!!.getJSONObject(it) }.firstOrNull { it.optString("runtime")!="dsh" } }));controller.post(id,"control",body)}}
 Column(Modifier.fillMaxWidth()) {
  TextButton(onClick={open=!open}){Text("自动审核 · "+(if(loop?.optString("outcome")=="pass")"PASS（未合并）" else data.optJSONObject("states")?.optString(loop?.optString("state").orEmpty()).orEmpty()))}
  if(error.isNotBlank())Text(error)
  if(open){Text("跨 AI 审核会实际测试并产生用量；PASS 永不自动合并。")
   val choices=data.optJSONArray("reviewers")?:JSONArray();TextButton(onClick={reviewer=null}){Text("请选择审核 AI")};for(i in 0 until choices.length()){val item=choices.getJSONObject(i);TextButton(onClick={reviewer=item}){Text(item.optString("label")+if(reviewer?.optString("runtimeId")==item.optString("runtimeId"))" ✓" else "")}}
   if(loop==null||loop.optString("outcome")=="pass"||loop.optString("pauseReason")=="interruption_cancelled"){OutlinedTextField(command,{command=it},label={Text("受影响测试命令（输出用临时目录）")});OutlinedTextField(timeout,{timeout=it},label={Text("测试超时秒 1–600")});OutlinedTextField(rounds,{rounds=it},label={Text("轮数 1–10")});OutlinedTextField(limit,{limit=it},label={Text("连续自动往返上限")});TextButton(enabled=!busy&&command.isNotBlank()&&reviewer!=null,onClick={run("enable"){op->controller.post(id,"enable",JSONObject().put("operationId",op).put("authorization","button").put("tests",JSONArray().put(JSONObject().put("command",command).put("timeoutSeconds",timeout.toIntOrNull()?:120))).put("maxRounds",rounds.toIntOrNull()?:3).put("maxExchanges",limit.toIntOrNull()?:10).also{if(reviewer!=null)it.put("reviewer",target(reviewer))})}}){Text("开启自动审核")}}
   else {Text("连续完整轮数 ${loop.optInt("segmentRounds")} · 连续往返 ${loop.optInt("exchanges")} · 本周期轮次序号 ${loop.optInt("round")}");Text(loop.optString("error"));if(loop.optJSONObject("interruption")!=null){
      Text(loop.optString("question"));TextButton(enabled=!busy&&reviewer!=null,onClick={run("replace"){op->controller.post(id,"control",JSONObject().put("operationId",op).put("action","replace").put("reviewer",target(reviewer)))}}){Text("从当前轮换人继续")};TextButton(onClick={control("stop")}){Text("暂停本轮")}
    }else if(loop.optString("stage")=="awaiting_tests"&&loop.optBoolean("enabled")){
      OutlinedTextField(command,{command=it},label={Text("本轮测试命令")});TextButton(enabled=command.isNotBlank(),onClick={run("confirm_tests"){op->controller.post(id,"control",JSONObject().put("operationId",op).put("action","confirm_tests").put("tests",JSONArray().put(JSONObject().put("command",command).put("timeoutSeconds",120))))}}){Text("确认测试并开始")}
    }else if(loop.optBoolean("enabled")){TextButton(enabled=!busy,onClick={control("stop")}){Text("停止自动审核")}}else if(loop.optString("outcome")!="pass"){Text(loop.optString("question"));OutlinedTextField(decision,{decision=it},label={Text("争议裁决")});TextButton(enabled=!busy&&decision.isNotBlank(),onClick={control("decide")}){Text("提交裁决并继续")};if(loop.optJSONObject("reviewer")?.optString("runtime")=="dsh"){TextButton(enabled=!busy&&reviewer?.optString("runtime")!="dsh",onClick={control("upgrade")}){Text("换更强一家继续")}};TextButton(enabled=!busy,onClick={control("resume")}){Text("明确继续审核")}}
    val history=loop.optJSONArray("history")?:JSONArray();for(i in 0 until history.length()){val round=history.getJSONObject(i);Text("第 ${round.optInt("round")} 轮 · ${round.optString("summary")}");Text("共识：${round.optJSONArray("consensus")}\n争议（不阻塞）：${round.optJSONArray("disputes")}");TextButton(enabled=!busy,onClick={restore=round.optString("checkpointId")}){Text("回退本轮文件")}}
   }
  }
 }
 restore?.let{point->AlertDialog(onDismissRequest={restore=null},title={Text("回退审核轮次文件")},text={Text("恢复文件并删除之后新增的非忽略文件；全部对话保留，给 AI 发送系统提示。")},confirmButton={TextButton(enabled=!busy,onClick={restore=null;run("restore:$point"){op->controller.restore(id,point,op)}}){Text("确认回退")}},dismissButton={TextButton(onClick={restore=null}){Text("取消")}})}
}
