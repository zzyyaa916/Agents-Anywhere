package com.agentsanywhere.app.nativeui

import androidx.compose.foundation.layout.*
import androidx.compose.material3.Surface
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.asAndroidBitmap
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.unit.dp
import com.agentsanywhere.app.ui.designsystem.AgentsAnywhereTheme
import android.graphics.Bitmap
import org.json.JSONArray
import org.junit.*
import org.junit.Assert.*
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode
import java.io.File
import java.time.*

class NativeLogicTest {
    @Test fun weeklyBoundary() {
        val monday=Instant.parse("2026-12-28T02:00:00Z")
        val plan=schedule(2,ZoneId.of("Asia/Shanghai"),monday)
        assertEquals("2027-01-04T02:00:00Z",plan.s("startsAt"))
        assertEquals(0,plan.optInt("weekday"))
        assertEquals(7200,schedule(3,ZoneOffset.UTC,monday).getInt("intervalSeconds"))
    }
    @Test fun groupedCosts() {
        fun wallet(unit:String)=obj("accountKey" to unit,"balances" to JSONArray(listOf(obj("currency" to unit,"total" to "13.57"))))
        assertEquals("13.57",balance(listOf(wallet("CNY"),wallet("CNY"),wallet("USD"))).toString())
        assertNull(balance(listOf(wallet("USD"))))
        val csv=costCsv(obj("byProject" to JSONArray(listOf(obj("label" to "=1,2","tokens" to 4000000000L)))))
        assertTrue(csv.contains("'=1,2"))
        assertTrue(csv.contains("4000000000"))
    }
    @Test fun reviewColumn() {
        assertEquals(2,column("decision_required"))
        assertEquals(1,column("waiting_approval"))
        assertEquals(3,column("merged"))
        assertEquals(0,column("idle"))
    }
    @Test fun modelUsesInstanceSelection() {
        val model=obj("id" to "m","reasoningItems" to JSONArray(listOf(obj("id" to "low","selectionId" to "low-id"),
            obj("id" to "high","selectionId" to "high-id","default" to true))))
        assertEquals("high-id",model.pick().id)
        assertEquals("low-id",model.pick("low").id)
    }
}

@RunWith(RobolectricTestRunner::class)
@Config(sdk=[34],qualifiers="w400dp-h885dp-mdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
class NativeTest {
    @get:Rule val c=createComposeRule()
    private val nav=Navigation()
    private val calls=mutableListOf<String>()
    private val service=Service { path,method,_ ->
        calls.add(method+" "+path)
        when {
            path.startsWith("/cost-stats") -> J("""{"currency":"CNY","priceCurrency":"USD","exchangeRate":"6.67","totals":{"tokens":1040847160,"cost":"2246.03"},"byAI":[{"key":"claude_code","cost":"2245.64","tokens":1038085744},{"key":"dsh","cost":"0.39","tokens":2761416}],"byProject":[{"label":"测试项目","cost":"2246.03","tokens":1040847160}]}""")
            path=="/connectors" -> J("""{"connectors":[{"id":"d","name":"Mate 80 Demo","status":"online","deviceOs":"Linux"}]}""")
            path.endsWith("/runtimes") -> J("""{"runtimes":[{"runtimeId":"instance","runtimeType":"codex","status":"running","displayName":"Codex"}]}""")
            path.endsWith("/catalogs/model") -> J("""{"catalog":{"models":[{"id":"m","displayName":"Example Model","reasoningItems":[{"id":"low","displayName":"Low","selectionId":"L"},{"id":"high","displayName":"High","selectionId":"H"}]}]}}""")
            path=="/groups" -> J("""{"groups":[{"key":"t:1","name":"双人协作","taskGroupId":"1"}]}""")
            path=="/groups/t%3A1" -> J("""{"name":"双人协作","taskGroupId":"1"}""")
            path=="/task-groups/1" -> J("""{"candidates":[{"phase":"sent","sessionId":"s"}]}""")
            path=="/projects" -> J("""{"projects":[{"connectorId":"d","id":"p","name":"测试项目","workspacePath":"/demo"}]}""")
            path.endsWith("/fs/list") -> J("""{"result":{"path":"/demo","entries":[]}}""")
            path.startsWith("/sessions?") -> J("""{"sessions":[{"id":"s","title":"示例会话","runtime":"codex","projectId":"p","status":"idle"}]}""")
            path=="/task-groups/board" -> J("""{"columns":[{"state":"idle","cards":[{"title":"示例会话","project":"测试项目","kind":"sessions","id":"s","runtimes":["instance"]}]}]}""")
            path=="/scheduled-jobs" -> J("""{"jobs":[{"id":"j","name":"例行检查","content":"检查项目进度","runtime":"codex","enabled":true,"schedule":{"kind":"daily","timezone":"Asia/Shanghai"}}]}""")
            else -> J()
        }
    }
    private fun show() {
        c.setContent {
            AgentsAnywhereTheme {
                CompositionLocalProvider(Server provides service) {
                    Surface(Modifier.fillMaxSize(),color=ground) { Desk(nav) { Page { SettingsIndex(false){} } } }
                }
            }
        }
    }
    private fun capture(name:String) {
        c.waitForIdle()
        val image=c.onRoot().captureToImage().asAndroidBitmap()
        val dir=File("build/reports/native").apply { mkdirs() }
        File(dir,name+".png").outputStream().use {assertTrue(image.compress(Bitmap.CompressFormat.PNG,95,it))}
    }
    @Test fun pages() {
        show()
        for((index,text) in listOf("示例会话","示例会话","例行检查","双人协作","剩余额度","Mate 80 Demo","账号").withIndex()) {
            c.runOnIdle {nav.home(index)}
            c.onNodeWithText(text).assertExists()
            capture("page-"+index)
        }
        assertTrue(calls.all {it.startsWith("GET ")})
    }
    @Test fun cost() {
        nav.home(4);show()
        c.onNodeWithText("成本").performClick()
        c.onNodeWithText("1,040,847,160").assertExists()
        c.onNodeWithText("近 7 天").performClick()
        c.waitForIdle()
        assertTrue(calls.contains("GET /cost-stats?range=7d"))
        capture("cost")
    }
    @Test fun newSession() {
        nav.create();show()
        c.onNodeWithText("Codex").performClick()
        c.onNodeWithText("Low").assertExists()
        capture("models")
        c.onNodeWithText("下一步").performScrollTo().performClick()
        c.onNodeWithText("Mate 80 Demo").performClick()
        c.onNodeWithText("下一步").performScrollTo().performClick()
        c.onNodeWithText("测试项目").performClick()
        c.onNodeWithText("下一步").performScrollTo().performClick()
        c.onNodeWithText("开始会话").assertExists()
        capture("first-message")
        assertFalse(calls.any {it.contains("create-and-start")})
    }
}
