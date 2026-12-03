package com.agentsanywhere.app.feature.checkpoints

import com.agentsanywhere.app.api.*
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Test

class CheckpointsApiTest {
    private val point = """{"id":"point-1","sessionId":"session","name":"baseline","createdAt":"2026-12-01","bytes":12,"position":{"itemId":"first","orderSeq":0,"updatedSeq":1}}"""
    @Test fun zeroSequenceIsPreservedAndListDoesNotWrite() {
        MockWebServer().use { server ->
            server.enqueue(MockResponse().setBody("""{"checkpoints":[$point]}"""))
            val points = CheckpointsApi(ApiClient()).list(server.url("/").toString(), "test", "session a")
            assertEquals(0, points.single().orderSeq)
            val request = server.takeRequest()
            assertEquals("GET", request.method)
            assertEquals("Bearer test", request.getHeader("Authorization"))
            assertTrue(request.path!!.contains("checkpoints"))
        }
    }
    @Test fun createRenameRestoreAndForkUseTheSameContractWithoutPaths() {
        MockWebServer().use { server ->
            val api = CheckpointsApi(ApiClient()); val url = server.url("/").toString()
            server.enqueue(MockResponse().setBody(point)); api.create(url, "test", "session", "point-op-001", "named")
            assertEquals("named", JSONObject(server.takeRequest().body.readUtf8()).getString("name"))
            server.enqueue(MockResponse().setBody(point)); api.rename(url, "test", "session", "point-1", "renamed")
            assertEquals("PATCH", server.takeRequest().method)
            repeat(2) {
                server.enqueue(MockResponse().setBody("{}"));api.action(url, "test", "session", "point-1", "restore", "restore-op-001")
                val request = server.takeRequest(); val body = JSONObject(request.body.readUtf8())
                assertTrue(request.path!!.endsWith("/restore")); assertEquals("restore-op-001", body.getString("operationId")); assertEquals(1, body.length())
            }
            server.enqueue(MockResponse().setBody("{}")); api.action(url, "test", "session", "point-1", "fork", "fork-op-001", JSONObject().put("runtime", "claude").put("runtimeId", "claude-1").put("selections", JSONObject()))
            val fork = server.takeRequest();assertEquals("claude-1", JSONObject(fork.body.readUtf8()).getJSONObject("target").getString("runtimeId"))
        }
    }
}
