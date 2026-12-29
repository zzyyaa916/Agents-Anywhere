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
    @Test fun packageMapsStaticUiOnlyAndNeverShadowsApiRequests() {
        val base = BuildConfig.OFFICIAL_SERVER_URL
        fun path(value: String, method: String = "GET") = workspacePath(Uri.parse(base + value), method)
        assertEquals("workspace/p-index.html", path("/#/usage"))
        assertEquals("workspace/p-login/p-index.html", path("/login/?return=/"))
        assertEquals("workspace/p-_next/p-static/p-chunks/p-screen.js", path("/_next/static/chunks/screen.js?x=1"))
        assertNull(path("/api/v2/files/preview.html"))
        assertNull(path("/_next/%2e%2e/index.html"))
        assertNull(path("/index.html", "POST"))
        assertNull(workspacePath(Uri.parse("https://example.org/index.html"), "GET"))
    }

    @Test fun onlyOfficialHttpsOriginIsInternal() {
        val base = BuildConfig.OFFICIAL_SERVER_URL
        assertTrue(isWorkspaceOrigin(Uri.parse("$base/login?next=/")))
        assertFalse(isWorkspaceOrigin(Uri.parse("$base@external.example/")))
        assertFalse(isWorkspaceOrigin(Uri.parse(base.replace("https:", "http:"))))
        assertFalse(isWorkspaceOrigin(Uri.parse("file:///android_asset/index.html")))
        assertFalse(isWorkspaceOrigin(Uri.parse("javascript:void(0)")))
    }
}
