package com.agentsanywhere.app.feature.review
import com.agentsanywhere.app.api.*
import okhttp3.mockwebserver.*
import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Test
class ReviewLoopApiTest {
 @Test fun getUsesServerStatesWithoutStartingReview(){MockWebServer().use{s->s.enqueue(MockResponse().setBody("""{"loop":null,"states":{"reviewing":"审中"},"reviewers":[]}"""));val result=ReviewLoopApi(ApiClient()).get(s.url("/").toString(),"test","session");assertEquals("审中",result.getJSONObject("states").getString("reviewing"));assertEquals("GET",s.takeRequest().method)}}
 @Test fun enableAndControlKeepOperationAndNeverSendMerge(){MockWebServer().use{s->val api=ReviewLoopApi(ApiClient());repeat(2){s.enqueue(MockResponse().setBody("{}"));api.post(s.url("/").toString(),"test","session","control",JSONObject().put("operationId","decision-op-001").put("action","decide").put("decision","accept"));val req=s.takeRequest();assertTrue(req.path!!.endsWith("/review-loop/control"));assertEquals("decision-op-001",JSONObject(req.body.readUtf8()).getString("operationId"))};assertThrows(IllegalArgumentException::class.java){api.post(s.url("/").toString(),"test","session","merge",JSONObject())}}}
}
