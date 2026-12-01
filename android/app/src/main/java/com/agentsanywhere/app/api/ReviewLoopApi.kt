package com.agentsanywhere.app.api
import org.json.JSONObject
class ReviewLoopApi(private val client: ApiClient) {
 fun get(server:String,token:String,id:String)=client.getJson(server,"/sessions/${id.urlEncode()}/review-loop",token)
 fun post(server:String,token:String,id:String,action:String,body:JSONObject):JSONObject {
  require(action in listOf("enable","control"))
  return client.postJson(server,"/sessions/${id.urlEncode()}/review-loop"+if(action=="control")"/control" else "",body,token,readTimeoutSeconds=180)
 }
 fun restore(server:String,token:String,id:String,point:String,operation:String)=client.postJson(server,"/sessions/${id.urlEncode()}/checkpoints/${point.urlEncode()}/restore",JSONObject().put("operationId",operation),token,readTimeoutSeconds=190)
}
