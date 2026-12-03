package com.agentsanywhere.app.feature.taskgroups

import com.agentsanywhere.app.api.ApiClient
import com.agentsanywhere.app.api.ProjectGitApi
import com.agentsanywhere.app.api.ProjectGitPreview
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Test

class ProjectGitApiTest {
    @Test fun statusReadsOnlyAndArchiveSendsTheExactConsentToken() {
        MockWebServer().use { server ->
            server.start()
            val api = ProjectGitApi(ApiClient())
            server.enqueue(MockResponse().setBody("""{"kind":"folder","managed":false,"enabled":true,"eligible":true,"needsBaseline":false}"""))
            val status = api.status(server.url("/").toString(), "test-token", "project-1")
            assertEquals("普通文件夹", status.label)
            assertEquals("GET", server.takeRequest().method)
            val token = "a".repeat(64)
            val preview = ProjectGitPreview.parse(JSONObject("""{"purpose":"baseline","token":"$token","files":[{"path":"src/a.kt","status":"A","bytes":12}],"excluded":["large.data"]}"""))
            assertTrue(preview.files.single().contains("src/a.kt"))
            assertEquals(listOf("large.data"), preview.excluded)
            server.enqueue(MockResponse().setBody("""{"commit":"commit","changed":true}"""))
            api.action(server.url("/").toString(), "test-token", "project-1", "archive", JSONObject().put("purpose", preview.purpose).put("token", preview.token))
            val request = server.takeRequest()
            assertEquals("/api/v2/projects/project-1/git/archive", request.path)
            val body = JSONObject(request.body.readUtf8())
            assertEquals(token, body.getString("token"))
            assertFalse(body.has("root"))
        }
    }
    @Test fun invalidPreviewCannotProduceAConsentToken() {
        for (text in listOf("""{"purpose":"turn","token":"a","files":[],"excluded":[]}""", """{"purpose":"baseline","token":"invalid","files":[],"excluded":[]}""")) {
            try { ProjectGitPreview.parse(JSONObject(text)); fail("Must reject invalid preview") }
            catch (_: IllegalArgumentException) { }
        }
    }
}
