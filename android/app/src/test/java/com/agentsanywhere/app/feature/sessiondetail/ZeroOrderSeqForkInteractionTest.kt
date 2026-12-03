package com.agentsanywhere.app.feature.sessiondetail

import com.agentsanywhere.app.api.SessionsApi
import com.agentsanywhere.app.api.RemoteTimelineItem
import com.agentsanywhere.app.feature.auth.AuthSessionReader
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Test

/** Regression for #639 combined with fork 794bde30's optimistic ordering. */
class ZeroOrderSeqForkInteractionTest {
    @Test fun emptySessionZeroPlaceholderIsReplacedOnlyByMatchingClientMessageId() {
        val controller = SessionDetailController(SessionsApi(), object : AuthSessionReader {
            override fun readServerUrl() = "https://test.invalid"
            override fun readAccessToken() = "test"
        })
        val sent = controller.addOptimisticMessage("empty", SessionDetailState(), "question", "local-user")
        assertEquals(0, sent.messages.single().orderSeq)
        fun remote(id: String, role: String, order: Int, client: String? = null) = RemoteTimelineItem(
            id = id, sessionId = "empty", type = "message", status = "done", role = role,
            text = "question", content = JSONObject().put("text", "question"),
            source = JSONObject().apply { if (client != null) put("clientMessageId", client) },
            orderSeq = order, revision = 1, updatedSeq = order + 10, createdAt = "", updatedAt = null,
        )
        val unrelated = mergeRemoteTimelineItems(emptyList(), emptyList(), listOf(remote("other", "user", 0, "other-client")), true)
        val stillPending = mergeOptimisticTimelineMessages(unrelated.messages, sent.messages, controller.optimisticMessages("empty"), unrelated.orderingItems)
        assertEquals(listOf("local-user"), stillPending.pending.map { it.id })
        val reply = remote("reply", "assistant", 1)
        val streaming = mergeRemoteTimelineItems(emptyList(), emptyList(), listOf(reply), true)
        val pending = mergeOptimisticTimelineMessages(streaming.messages, sent.messages, controller.optimisticMessages("empty"), streaming.orderingItems)
        assertEquals(listOf("local-user", "reply"), pending.messages.map { it.sourceItemId ?: it.id })
        val echo = remote("echo", "user", 0, "local-user")
        val acknowledged = mergeRemoteTimelineItems(streaming.orderingItems, streaming.messages, listOf(echo), false)
        val merged = mergeOptimisticTimelineMessages(acknowledged.messages, pending.messages, controller.optimisticMessages("empty"), acknowledged.orderingItems)
        assertEquals(listOf("echo", "reply"), merged.messages.map { it.sourceItemId ?: it.id })
        assertEquals(0, merged.pending.size)
        val repeated = mergeRemoteTimelineItems(acknowledged.orderingItems, merged.messages, listOf(echo), false)
        assertEquals(listOf("echo", "reply"), repeated.messages.map { it.sourceItemId ?: it.id })
    }
}
