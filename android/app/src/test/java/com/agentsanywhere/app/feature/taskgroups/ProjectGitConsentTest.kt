package com.agentsanywhere.app.feature.taskgroups

import com.agentsanywhere.app.api.ApiClient
import com.agentsanywhere.app.api.ProjectGitApi
import com.agentsanywhere.app.feature.auth.AuthSessionReader
import kotlinx.coroutines.runBlocking
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import org.junit.Assert.*
import org.junit.Test

class ProjectGitConsentTest {
    private fun controller(server: MockWebServer) = ProjectGitController(ProjectGitApi(ApiClient()), object : AuthSessionReader {
        override fun readServerUrl() = server.url("/").toString()
        override fun readAccessToken() = "test"
    })
    private fun preview() = MockResponse().setBody("""{"purpose":"baseline","token":"${"a".repeat(64)}","files":[{"path":"safe.kt","status":"A","bytes":1}],"excluded":[".env"]}""")
    private fun status() = MockResponse().setBody("""{"kind":"folder","managed":false,"enabled":true,"eligible":true,"needsBaseline":true}""")
    @Test fun skipKeepsSingleAiAvailableWithoutInitializeOrArchive() = runBlocking {
        MockWebServer().use { server ->
            server.enqueue(status()); server.enqueue(preview())
            var asked = false
            controller(server).prepareBaseline("project") { value -> asked = true; assertEquals(listOf(".env"), value.excluded); false }
            assertTrue(asked)
            assertEquals(2, server.requestCount)
            assertEquals("GET", server.takeRequest().method)
            assertTrue(server.takeRequest().path!!.endsWith("/preview"))
        }
    }
    @Test fun onlyConfirmationSendsArchiveWithExactToken() = runBlocking {
        MockWebServer().use { server ->
            server.enqueue(status()); server.enqueue(preview()); server.enqueue(MockResponse().setBody("{}"))
            controller(server).prepareBaseline("project") { assertEquals(2, server.requestCount); true }
            server.takeRequest(); server.takeRequest()
            val archive = server.takeRequest()
            assertTrue(archive.path!!.endsWith("/archive"))
            assertTrue(archive.body.readUtf8().contains("a".repeat(64)))
        }
    }
    @Test fun unavailableGitDoesNotRejectCreation() = runBlocking {
        MockWebServer().use { server ->
            server.enqueue(MockResponse().setResponseCode(500).setBody("{}"))
            controller(server).prepareBaseline("project") { fail("no preview available"); false }
            assertEquals(1, server.requestCount)
        }
    }
}
