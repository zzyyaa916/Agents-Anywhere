package com.agentsanywhere.app.nativeui

import android.graphics.Bitmap
import androidx.compose.foundation.layout.*
import androidx.compose.material3.Surface
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.ui.Modifier
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.test.platform.app.InstrumentationRegistry
import com.agentsanywhere.app.ui.designsystem.AgentsAnywhereTheme
import org.junit.*
import java.io.File

/** Uses the production navigation and controls with an isolated data source. */
class NativeFlowTest {
    @get:Rule val c = createComposeRule()
    private val fixture = NativeFixtures()

    @Before fun open() {
        englishUI = false
        val nav = Navigation()
        c.setContent {
            AgentsAnywhereTheme {
                CompositionLocalProvider(Server provides fixture.service) {
                    Surface(Modifier.fillMaxSize().safeDrawingPadding().imePadding(), color = ground) {
                        Desk(nav) {
                            Column {
                                SettingsBar(false, "外观") {}
                                Page { Appearance("light") {} }
                            }
                        }
                    }
                }
            }
        }
    }

    private fun click(label: String) {
        c.onNodeWithText(label).assertIsDisplayed().performClick()
    }

    private fun capture(name: String, label: String) {
        c.onNodeWithText(label).assertIsDisplayed()
        c.waitForIdle()
        val inst = InstrumentationRegistry.getInstrumentation()
        // A sheet can already have semantics while its separate window is still being drawn.
        inst.waitForIdleSync()
        android.os.SystemClock.sleep(650)
        c.onNodeWithText(label).assertIsDisplayed()
        val image = checkNotNull(inst.uiAutomation.takeScreenshot())
        File(inst.targetContext.filesDir, "flow-$name.png").outputStream().use {
            check(image.compress(Bitmap.CompressFormat.PNG, 100, it))
        }
        image.recycle()
    }

    @Test fun chat() {
        click("示例会话")
        capture("chat", "Codex · 用时 01:14")
        val model = c.onNodeWithText("Runtime 默认值", substring = true).fetchSemanticsNode().boundsInRoot
        val send = c.onNodeWithContentDescription("发送").fetchSemanticsNode().boundsInRoot
        Assert.assertTrue(model.right <= send.left)
        Assert.assertEquals(model.center.y, send.center.y, 2f)
        c.onNodeWithText("Codex · 用时 00:08").assertIsDisplayed()
        c.onNodeWithText("本轮用时").assertDoesNotExist()
        c.onNodeWithContentDescription("返回").performClick()
        c.onNodeWithText("搜索会话").assertIsDisplayed()
        click("＋ 新建")
        click("Codex")
        capture("wizard", "Low")
        click("Claude")
        c.onNodeWithText("普通会话 · Claude Code").assertExists()
        c.onNodeWithText("下一步").performScrollTo().performClick()
        c.onNodeWithText("Mate 80 Demo").performScrollTo().assertIsDisplayed()
    }

    @Test fun board() {
        click("看板")
        click("Codex")
        capture("board", "示例会话")
        click("会话")
        c.onNodeWithText("搜索会话").assertIsDisplayed()
    }

    @Test fun schedule() {
        click("更多")
        click("定时任务")
        click("编辑")
        capture("job", "每天 09:00")
        c.onNodeWithText("自定义").performScrollTo().performClick()
        c.onNodeWithText("时区").assertExists()
    }

    @Test fun group() {
        click("联立")
        click("双人协作")
        capture("group", "查看会话")
        click("讨论")
        c.onNodeWithText("建立关联").assertExists()
        click("删除组")
        click("取消")
        Assert.assertTrue(fixture.calls.all { it.startsWith("GET ") })
    }

    @Test fun cost() {
        click("用量")
        click("成本")
        click("近 7 天")
        capture("cost", "1,040,847,160")
        Assert.assertTrue(fixture.calls.contains("GET /cost-stats?range=7d"))
    }

    @Test fun device() {
        click("更多")
        click("设备")
        click("Mate 80 Demo")
        capture("device", "19%")
        click("重命名")
        c.onNodeWithText("设备名称").assertIsDisplayed()
    }

    @Test fun settings() {
        click("更多")
        click("设置")
        capture("settings", "主题")
        c.onNodeWithText("字号").assertIsDisplayed()
    }
}
