package com.agentsanywhere.app.feature.sessiondetail

import com.agentsanywhere.app.api.ApiClient
import com.agentsanywhere.app.api.SessionsApi
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import org.junit.Assert.*
import org.junit.Test

class TimelineOrderSeqParsingTest {
    @Test fun explicitZeroIsKeptAndOnlyMissingOrNullUseMinusOne() {
        MockWebServer().use { server ->
            server.enqueue(MockResponse().setBody("""{"items":[{"id":"zero","orderSeq":0},{"id":"missing"},{"id":"null","orderSeq":null}]}"""))
            val page = SessionsApi(ApiClient()).getSessionTimelineHistory(server.url("/").toString(), "test", "session", 1)
            assertEquals(listOf(0, -1, -1), page.items.map { it.orderSeq })
            assertTrue(server.takeRequest().path!!.contains("beforeOrderSeq=1"))
        }
    }
}
