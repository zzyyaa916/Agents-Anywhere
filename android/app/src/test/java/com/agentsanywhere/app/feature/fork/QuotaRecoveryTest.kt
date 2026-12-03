package com.agentsanywhere.app.feature.fork

import com.agentsanywhere.app.feature.sessiondetail.*
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.runBlocking
import org.junit.Assert.*
import org.junit.Test

class QuotaRecoveryTest {
    private fun nativeNotice() = RuntimeNotice(
        "limit", "interaction", "s", "Error", "You've hit your usage limit. Upgrade to Pro", "error", "open", "execution_error",
        RuntimeNoticeBlocking("session", "s"), false, 1, 1, emptyMap(), emptyList(), emptyMap(), emptyMap(), null, null, null, null,
    )

    @Test fun pollingClosesNativeLimitAndRestoresSendWithoutUserAction() = runBlocking {
        var tick = 0
        var quota: QuotaWait? = null
        var notices = listOf(nativeNotice())
        var refreshes = 0
        try {
            pollQuotaRecovery(
                read = {
                    tick++
                    if (tick > 4) throw CancellationException()
                    Result.success(if (tick == 1) QuotaWait("limited", "2026-12-01T00:00:00Z") else QuotaWait("ready", "2026-12-01T00:00:00Z"))
                },
                observe = {
                    quota = it
                    if (tick == 1) assertFalse(sessionQuotaAllowsSubmission(true, notices))
                },
                recover = {
                    refreshes++
                    if (refreshes == 1) false else {
                        notices = listOf(nativeNotice().copy(status = "closed", blocking = null))
                        true
                    }
                },
                intervalMillis = 1,
            )
        } catch (_: CancellationException) { }
        assertEquals(2, refreshes)
        assertFalse(quota!!.waiting())
        assertFalse(notices.single().openInteraction)
        assertTrue(sessionQuotaAllowsSubmission(quota!!.waiting(), notices.filter { it.openInteraction }))
    }

    @Test fun futureMissingAndMalformedResetRemainBlockedUntilServerCorrectsThem() = runBlocking {
        for (reset in listOf("2099-01-01T00:00:00Z", null, "invalid", "2000-01-01T00:00:00Z")) {
            var tick = 0
            var refreshes = 0
            try {
                pollQuotaRecovery(
                    read = { if (++tick > 3) throw CancellationException(); Result.success(QuotaWait("limited", reset)) },
                    observe = { assertTrue(it!!.waiting()); assertFalse(sessionQuotaAllowsSubmission(it.waiting(), listOf(nativeNotice()))) },
                    recover = { refreshes++; true }, intervalMillis = 1,
                )
            } catch (_: CancellationException) { }
            assertEquals(0, refreshes)
        }
    }
}
