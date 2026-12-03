package com.agentsanywhere.app.feature.review
import com.agentsanywhere.app.api.ReviewLoopApi
import com.agentsanywhere.app.feature.auth.AuthSessionReader
import kotlinx.coroutines.*
import org.json.JSONObject
class ReviewLoopController(private val api:ReviewLoopApi,private val auth:AuthSessionReader) {
 val scopeKey get()="${auth.readServerUrl()}:${auth.readUserId()}"
 private suspend fun request(block:(String,String)->JSONObject)=withContext(Dispatchers.IO) {
  try { val server=auth.readServerUrl();val token=auth.readAccessToken();check(token.isNotBlank());val result=block(server,token);check(server==auth.readServerUrl()&&token==auth.readAccessToken()){ "账号已切换，请刷新" };Result.success(result) }
  catch(e:CancellationException){throw e}catch(e:Exception){Result.failure(e)}
 }
 suspend fun get(id:String)=request{s,t->api.get(s,t,id)}
 suspend fun post(id:String,action:String,body:JSONObject)=request{s,t->api.post(s,t,id,action,body)}
 suspend fun restore(id:String,point:String,op:String)=request{s,t->api.restore(s,t,id,point,op)}
}
