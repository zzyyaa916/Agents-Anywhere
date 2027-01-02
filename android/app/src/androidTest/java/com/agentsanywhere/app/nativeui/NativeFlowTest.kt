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
    private val updates = LiveUpdates()

    @Before fun open() {
        englishUI = false
        val nav = Navigation()
        c.setContent {
            AgentsAnywhereTheme {
                CompositionLocalProvider(Server provides fixture.service, LocalUpdates provides updates) {
                    Surface(Modifier.fillMaxSize().safeDrawingPadding().imePadding(), color = ground) {
                        Desk(nav) { OfflineSettings("light") {} }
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
        val model = c.onNodeWithText("默认模型", substring = true).fetchSemanticsNode().boundsInRoot
        val send = c.onNodeWithContentDescription("发送").fetchSemanticsNode().boundsInRoot
        Assert.assertTrue(model.right <= send.left)
        Assert.assertEquals(model.center.y, send.center.y, 2f)
        c.onNodeWithText("Codex · 用时 00:08").assertIsDisplayed()
        c.onNodeWithText("本轮用时").assertDoesNotExist()
        c.onNodeWithText("权限").assertDoesNotExist()
        click("请求批准 ▾")
        capture("permission","自动审核")
        click("自动审核")
        c.waitUntil(5000){fixture.permission=="review-id"}
        c.onNodeWithText("自动审核 ▾").assertIsDisplayed()
        c.onNodeWithContentDescription("返回").performClick()
        c.onNodeWithText("搜索会话").assertIsDisplayed()
        click("＋ 新建")
        click("Codex")
        capture("wizard", "低")
        click("Claude")
        c.onNodeWithText("普通会话 · Claude Code").assertExists()
        c.onNodeWithText("下一步").performScrollTo().performClick()
        c.onNodeWithText("Mate 80 Demo").performScrollTo().assertIsDisplayed()
    }

    @Test fun autoResumeSwitchAndDetailsStayInSync() {
        click("示例会话")
        val switch=c.onNodeWithContentDescription("自动续跑")
        switch.assertIsOff()
        click("自动续跑")
        c.onNodeWithText("额度耗尽后暂停。",substring=true).assertIsDisplayed()
        click("开启自动续跑")
        capture("resume","等待可用额度")
        click("关闭")
        switch.assertIsOn().performClick()
        c.waitUntil(5000){!fixture.autoResume}
        switch.assertIsOff()
        click("自动续跑")
        c.onNodeWithText("开启自动续跑").assertIsDisplayed()
        c.onNodeWithText("等待可用额度").assertDoesNotExist()
        Assert.assertEquals(2,fixture.calls.count {it=="PATCH /sessions/s/auto-resume"})
    }

    @Test fun unavailableAutoResumeDoesNotShowAsActive() {
        fixture.autoResume=true
        fixture.resumeAvailable=false
        click("示例会话")
        c.onNodeWithContentDescription("自动续跑").assertIsOff().assertIsNotEnabled()
        click("自动续跑")
        c.onNodeWithText("会话尚不可续跑").assertIsDisplayed()
        c.onNodeWithText("等待可用额度").assertDoesNotExist()
        Assert.assertFalse(fixture.calls.contains("PATCH /sessions/s/auto-resume"))
    }

    @Test fun runningComposer() {
        fixture.liveChat=true
        click("示例会话")
        fun supplement(stage:Int,text:String,expected:String){
            fixture.activityStage=stage
            c.onNodeWithContentDescription("停止").assertIsDisplayed()
            c.onNodeWithContentDescription("发送").assertDoesNotExist()
            c.onNode(hasSetTextAction()).performTextInput(text)
            c.onNodeWithContentDescription("停止").assertDoesNotExist()
            c.onNodeWithContentDescription("发送").assertIsDisplayed().performClick()
            c.waitUntil(5000){c.onAllNodesWithText(expected).fetchSemanticsNodes().isNotEmpty()}
            c.onNodeWithContentDescription("停止").assertIsDisplayed()
            Assert.assertEquals(text,fixture.posted?.s("content"))
        }
        capture("thinking-first","正在思考")
        supplement(1,"检查目录","正在执行 2 条命令")
        capture("running","正在执行 2 条命令")
        val dir=InstrumentationRegistry.getInstrumentation().targetContext.filesDir
        listOf("thinking-first","running").forEachIndexed {i,name->
            fixture.activityImages["file_test"+(i+1)]=android.util.Base64.encodeToString(
                File(dir,"flow-$name.png").readBytes(),android.util.Base64.NO_WRAP)
        }
        supplement(2,"检查图像","已查看 2 张图像")
        c.onNodeWithText("Codex · 用时 ",substring=true).assertIsDisplayed()
        c.onNodeWithText("正在思考").assertDoesNotExist()
        c.onNodeWithText("正在工作",substring=true).assertDoesNotExist()
        c.onNodeWithText("pwd",substring=true).assertDoesNotExist()
        click("已运行 2 条命令")
        c.onNodeWithText("先查看目录",substring=true).assertIsDisplayed()
        c.onNodeWithText("pwd",substring=true).assertIsDisplayed()
        c.onNodeWithText("/workspace/demo",substring=true).assertIsDisplayed()
        capture("running-details","已运行 2 条命令")
        click("已运行 2 条命令")
        Assert.assertFalse(fixture.calls.any {it.contains("/attachments/file_test")})
        click("已查看 2 张图像")
        c.waitUntil(5000){fixture.calls.count {it.contains("/attachments/file_test")}>=2}
        capture("activity-images","已查看 2 张图像")
        c.onNodeWithContentDescription("preview2.png").assertIsDisplayed()
        c.onNodeWithContentDescription("preview1.png").assertIsDisplayed().performClick()
        c.onNode(isDialog()).assertExists()
        c.onNode(hasAnyAncestor(isDialog()) and hasContentDescription("preview1.png")).performClick()
        supplement(3,"补充说明","已找到一处修改，我会继续检查。")
        capture("thinking","正在思考")
        c.onNodeWithText("Codex · 用时 ",substring=true).assertIsDisplayed()
        c.onNodeWithText("Codex · 用时 00:00").assertDoesNotExist()
        supplement(4,"继续","正在执行 1 条命令")
        c.onNodeWithText("已运行 2 条命令").assertIsDisplayed()
        capture("activity-stages","正在执行 1 条命令")
        Assert.assertEquals(4,fixture.calls.count { it=="POST /sessions/s/runtime/steer" })
        Assert.assertFalse(fixture.calls.any { it.contains("interrupt") || it.contains("auto-resume/queue") })
    }

    @Test fun composerMenu() {
        click("示例会话")
        fun plus() { c.onNodeWithContentDescription("添加与模式").performClick() }
        plus()
        capture("plus","文件和图片")
        c.onNodeWithText("项目文件").assertIsDisplayed()
        c.onNodeWithText("review").assertIsDisplayed()
        click("目标模式")
        c.onNodeWithText("设置目标").assertExists()
        click("关闭")
        plus()
        click("计划模式")
        c.onNodeWithText("进入计划模式").assertExists()
        click("关闭")
        plus()
        click("全部技能")
        capture("skills","搜索技能")
        click("/review")
        c.onNodeWithText("/review ").assertExists()
        c.onNodeWithContentDescription("发送").performClick()
        c.waitUntil(5000){ fixture.posted!=null }
        Assert.assertEquals(listOf("review"),fixture.posted!!.strings("skills"))
    }

    @Test fun boardDistinguishesWaitingFromRunning() {
        fixture.autoResume=true
        fixture.resumeStage="waiting_quota"
        updates.board.trySend(Unit)
        click("看板")
        capture("board-wait","待办 1")
        c.onNodeWithText("等待额度恢复").assertDoesNotExist()
        fixture.resumeStage="running"
        updates.board.trySend(Unit)
        c.waitUntil(5000){c.onAllNodesWithText("进行中 1").fetchSemanticsNodes().isNotEmpty()}
        click("进行中 1")
        capture("board-run","运行中")
        click("示例会话")
        click("打开会话")
        c.onNodeWithText("运行中").assertIsDisplayed()
    }

    @Test fun waitingCardOpensOriginalChatAndFollowsAutomaticStart() {
        fixture.autoResume=true
        fixture.resumeStage="waiting_quota"
        updates.board.trySend(Unit)
        click("看板")
        click("示例会话")
        click("打开会话")
        capture("chat-wait","等待额度恢复")
        c.onNodeWithText("疑似卡住").assertDoesNotExist()
        fixture.resumeStage="running"
        c.waitUntil(9000){c.onAllNodesWithText("运行中").fetchSemanticsNodes().isNotEmpty()}
        capture("chat-run","正在思考")
        c.onNodeWithText("等待额度恢复").assertDoesNotExist()
        c.onNodeWithText("限额恢复后自动续跑").assertIsDisplayed()
        fixture.resumeStage="command"
        c.waitUntil(10000){c.onAllNodesWithText("正在执行 1 条命令").fetchSemanticsNodes().isNotEmpty()}
        capture("chat-command","正在执行 1 条命令")
        c.onNodeWithText("正在思考").assertDoesNotExist()
        fixture.resumeStage="reply"
        c.waitUntil(10000){c.onAllNodesWithText("已继续处理原任务").fetchSemanticsNodes().isNotEmpty()}
        capture("chat-reply","已继续处理原任务")
        c.onNodeWithText("正在思考").assertIsDisplayed()
        c.onNodeWithText("已运行 1 条命令").assertIsDisplayed()
        fixture.resumeStage="finished"
        c.waitUntil(10000){c.onAllNodesWithText("空闲").fetchSemanticsNodes().isNotEmpty()}
        c.onNodeWithText("正在思考").assertDoesNotExist()
        capture("chat-finished","已继续处理原任务")
        Assert.assertNull(fixture.posted)
    }

    @Test fun balanceWaitAndStuckAreDistinct() {
        fixture.autoResume=true
        fixture.resumeStage="waiting_balance"
        click("示例会话")
        capture("chat-balance","余额不足")
        c.onNodeWithText("疑似卡住").assertDoesNotExist()
        val data=obj("enabled" to true,"available" to true,"pending" to obj("state" to "claimed","type" to "quota"))
        Assert.assertEquals("等待额度恢复",resumeStatusLabel("stalled",data))
        for(state in listOf("running","waiting_approval","stopping"))Assert.assertNull(resumeStatusLabel(state,data))
        data.put("enabled",false)
        Assert.assertNull(resumeStatusLabel("stalled",data))
        Assert.assertEquals("疑似卡住",stateLabel("stalled"))
    }

    @Test fun board() {
        click("看板")
        click("Codex")
        capture("board", "示例会话")
        click("待拍板")
        capture("pending", "待审核 · 2")
        c.onNodeWithText("刷新").assertDoesNotExist()
        fun update(count:Int,label:String) {
            fixture.pendingCount=count
            updates.board.trySend(Unit)
            c.waitUntil(3000){c.onAllNodesWithText(label).fetchSemanticsNodes().isNotEmpty()}
        }
        update(1,"待审核 · 1")
        c.onNodeWithText("确认客户端升级方案").assertDoesNotExist()
        update(-1,"同步暂时中断，正在自动重试")
        c.onNodeWithText("部署前确认备份范围").assertIsDisplayed()
        c.onNodeWithText("重试").assertDoesNotExist()
        update(0,"暂无待拍板事项")
        c.onNodeWithText("部署前确认备份范围").assertDoesNotExist()
        capture("pending-empty", "暂无待拍板事项")
        // A group-only change may arrive without a session notification.
        fixture.pendingCount=1
        c.waitUntil(8000){ c.onAllNodesWithText("待审核 · 1").fetchSemanticsNodes().isNotEmpty() }
        update(2,"待审核 · 2")
        click("部署前确认备份范围")
        c.onNodeWithText("Codex · 用时 01:14").assertIsDisplayed()
        c.onNodeWithContentDescription("返回").performClick()
        c.onNodeWithText("搜索会话").assertIsDisplayed()
    }

    @Test fun schedule() {
        click("更多")
        click("定时任务")
        click("编辑")
        click("测试项目")
        click("Codex")
        capture("job", "✓ Codex")
        click("新建项目")
        c.onNodeWithText("选设备").assertExists()
        click("取消")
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
        c.onAllNodesWithText("7天").assertCountEquals(2)
        c.onNodeWithText("weekly").assertDoesNotExist()
        capture("quota","Codex")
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
        capture("settings", "MCP 服务器")
        click("外观")
        capture("appearance", "主题")
        c.onNodeWithText("字号").assertIsDisplayed()
        c.onNodeWithContentDescription("返回设置").performClick()
        click("MCP 服务器")
        capture("mcp","docs-demo")
        c.onNodeWithText("添加 MCP 服务").assertExists()
        click("Mate 80 Demo")
        c.onNodeWithText("Codex").assertExists()
        c.onNodeWithText("Claude").assertExists()
        c.onNodeWithText("DeepSeek Harness").assertDoesNotExist()
        c.onNodeWithContentDescription("返回设置").performClick()
        c.onNodeWithText("技能与扩展").performScrollTo().performClick()
        c.onNodeWithText("在 SkillsMP 中搜索技能").performTextInput("docs")
        click("搜索")
        c.onNodeWithText("docs-example").assertExists()
        click("已安装技能  2")
        capture("skills-installed","review")
        c.onNodeWithText("docs").assertExists()
        click("搜索技能")
        c.onNodeWithText("docs-example").assertExists()
        c.onNodeWithContentDescription("返回设置").performClick()
        c.onNodeWithText("管理员").performScrollTo().assertIsDisplayed()
        c.onNodeWithText("Tokens Anywhere 服务").performScrollTo()
        capture("admin","管理员")
        for(label in settingGroups(true).flatMap { it.second }) {
            c.onNodeWithText(label).performScrollTo().performClick()
            c.onNodeWithContentDescription("返回设置").assertIsDisplayed().performClick()
        }
        Assert.assertTrue(fixture.calls.all { it.startsWith("GET ") })
    }
}
