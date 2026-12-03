package com.agentsanywhere.app.feature.fork
import com.agentsanywhere.app.api.*
import okhttp3.mockwebserver.*
import org.json.JSONObject
import org.json.JSONArray
import org.junit.Assert.*
import org.junit.Test
class AutoResumeApiTest {
 @Test fun readsAvailabilityAndWritesOnlyPreferenceOrQueue(){MockWebServer().use{s->
  val api=ForkApi(ApiClient());val server=s.url("/").toString()
  s.enqueue(MockResponse().setBody("""{"enabled":true,"available":false,"reason":"DSH 余额恢复未接通","pending":null,"queue":[]}"""))
  assertFalse(api.autoResume(server,"test","same").getBoolean("available"));assertEquals("GET",s.takeRequest().method)
  s.enqueue(MockResponse().setBody("{}"));api.autoResume(server,"test","same",false)
  val request=s.takeRequest();assertEquals("PATCH",request.method);assertFalse(JSONObject(request.body.readUtf8()).getBoolean("enabled"))
  s.enqueue(MockResponse().setBody("{}"));api.syncResumeQueue(server,"test","same",JSONObject().put("origin","test-origin").put("revision",1).put("items",JSONArray()))
  val sync=s.takeRequest();assertEquals("PUT",sync.method);assertTrue(sync.path!!.endsWith("/auto-resume/queue"))
 }}
}
