package com.agentsanywhere.app.api

import java.io.File
import java.security.MessageDigest
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Test

class InlineCommentsTest {
    private fun fixture(): JSONObject {
        val base = generateSequence(File(requireNotNull(System.getProperty("user.dir")))) { it.parentFile }.first { File(it, "contracts/inline-comments/1.0/fixture.json").exists() }
        return JSONObject(File(base, "contracts/inline-comments/1.0/fixture.json").readText())
    }
    @Test fun sharedAnchorsRoundTripWithoutChangingPathSideLineOrFingerprint() {
        val lines = fixture().getJSONArray("lines")
        for (i in 0 until lines.length()) {
            val value = lines.getJSONObject(i)
            val anchor = DiffAnchor.parse(value)
            assertEquals(value.keys().asSequence().toSet(), anchor.json().keys().asSequence().toSet())
            value.keys().forEach { assertEquals(value.get(it).toString(), anchor.json().get(it).toString()) }
            assertEquals(4, anchor.line)
            assertEquals(MessageDigest.getInstance("SHA-256").digest(anchor.originalLine.toByteArray(Charsets.UTF_8)).joinToString("") { "%02x".format(it) }, anchor.fingerprint)
        }
    }
    @Test fun renderedRowsCarryTheSameAnchorsAsTheContract() {
        val fixture = fixture()
        val files = JSONArray().put(JSONObject().put("path", fixture.getString("path")).put("patch", fixture.getString("patch")).put("lines", fixture.getJSONArray("lines")).put("rows", fixture.getJSONArray("rows")))
        val view = InlineView.parse(JSONObject().put("available", true).put("deliveryAvailable", true).put("diff", JSONObject().put("files", files)).put("batches", JSONArray()))
        assertEquals(view.files.single().lines, view.files.single().rows.mapNotNull { it.anchor })
        assertEquals("新 value", view.files.single().rows.mapNotNull { it.anchor }.last().originalLine)
    }
    @Test fun emptyDiffHasNoCommentableAnchors() {
        val view = InlineView.parse(JSONObject().put("available", false).put("deliveryAvailable", false).put("reason", "没有差异").put("diff", JSONObject().put("files", JSONArray())).put("batches", JSONArray()))
        assertFalse(view.available)
        assertEquals(emptyList<InlineDiffFile>(), view.files)
    }
    @Test fun singleAndBatchUseExactSharedChannelAndStableRetryPayload() {
        MockWebServer().use { server ->
            server.start()
            val api = InlineCommentsApi(ApiClient())
            for (count in listOf(1, 3)) {
                val comments = JSONArray((0 until count).map { InlineDraft("comment-$it", DiffAnchor.parse(fixture().getJSONArray("lines").getJSONObject(1)), "修改").json() })
                val request = JSONObject().put("operationId", "operation-$count").put("comments", comments)
                val feedback = JSONObject().put("operationId", "operation-$count").put("source", "inline").put("content", comments.toString())
                server.enqueue(MockResponse().setBody(JSONObject().put("feedback", feedback).toString()))
                val frozen = api.prepare(server.url("/").toString(), "token", "session-1", request)
                val preparedRequest = server.takeRequest()
                assertEquals("/api/v2/sessions/session-1/inline-comments/prepare", preparedRequest.path)
                repeat(2) {
                    server.enqueue(MockResponse().setBody("{\"status\":\"sent\"}"))
                    api.send(server.url("/").toString(), "token", "session-1", frozen)
                    val sent = server.takeRequest()
                    assertEquals("/api/v2/sessions/session-1/review-feedback", sent.path)
                    val payload = JSONObject(sent.body.readUtf8())
                    feedback.keys().forEach { assertEquals(feedback.get(it).toString(), payload.get(it).toString()) }
                }
            }
        }
    }
}
