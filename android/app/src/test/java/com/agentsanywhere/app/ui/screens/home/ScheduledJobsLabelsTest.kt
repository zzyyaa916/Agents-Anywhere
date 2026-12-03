package com.agentsanywhere.app.ui.screens.home

import org.junit.Assert.assertEquals
import org.junit.Test

class ScheduledJobsLabelsTest {
    @Test fun timelineLinkIdentifiesOnlyScheduledJobs() {
        val id="a".repeat(32)
        assertEquals(id,com.agentsanywhere.app.ui.screens.sessiondetail.scheduledJobLinkId("/?scheduledJob="+id))
        assertEquals(null,com.agentsanywhere.app.ui.screens.sessiondetail.scheduledJobLinkId("https://external.example/?scheduledJob="+id))
    }
    @Test fun waitingAndUnknownRemainDistinct() {
        assertEquals("等待恢复确认",scheduledStateLabel("waiting_recovery"))
        assertEquals("执行结果待核查",scheduledStateLabel("outcome_unknown"))
        assertEquals("已跳过",scheduledStateLabel("skipped"))
    }
}
