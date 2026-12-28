package com.agentsanywhere.app

import android.net.Uri
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [34])
class WebWorkspaceTest {
    @Test fun onlyOfficialHttpsOriginIsInternal() {
        val base = BuildConfig.OFFICIAL_SERVER_URL
        assertTrue(isWorkspaceOrigin(Uri.parse("$base/login?next=/")))
        assertFalse(isWorkspaceOrigin(Uri.parse("$base@external.example/")))
        assertFalse(isWorkspaceOrigin(Uri.parse(base.replace("https:", "http:"))))
        assertFalse(isWorkspaceOrigin(Uri.parse("file:///android_asset/index.html")))
        assertFalse(isWorkspaceOrigin(Uri.parse("javascript:void(0)")))
    }
}
