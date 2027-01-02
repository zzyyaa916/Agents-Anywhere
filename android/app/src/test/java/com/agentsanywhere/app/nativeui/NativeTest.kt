package com.agentsanywhere.app.nativeui

import androidx.compose.foundation.layout.*
import androidx.compose.material3.Surface
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalView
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
    @Test fun settingsGroupsFollowRole() {
        val member=settingGroups(false)
        assertEquals(12,member.flatMap { it.second }.distinct().size)
        assertEquals(2,member.size)
        assertEquals(member,settingGroups(true).take(2))
        assertEquals(11,settingGroups(true).last().second.size)
    }

    @Test fun slashSkillsAreScopedAndKeepDraft() {
        val list=listOf(obj("name" to "abc"),obj("name" to "docs"))
        assertEquals("/abc 继续检查",skillDraft("/docs 继续检查","abc",list))
        assertEquals("/abc /tmp/file",skillDraft("/tmp/file","abc",list))
        assertEquals(listOf("abc","docs"),messageSkills("/abc 帮忙",list,listOf("docs","abc")))
        assertTrue(messageSkills("/other",list,emptyList()).isEmpty())
    }

    @Test fun localizedWindowsAndPermissionScope() {
        val old=englishUI
        try {
            englishUI=false
            for(kind in listOf("weekly","seven_day","weekly_scoped","7d"))
                assertEquals("7天",quotaWindowName(kind,null))
            val catalog=NativeFixtures().permissionCatalog
            val entries=permissionChoices(catalog,obj("selections" to obj("permission" to "review-id")))
            assertEquals("自动审核",entries.single { it.selected }.label)
            assertFalse(entries.last().enabled)
            assertTrue(permissionChoices(null,null).isEmpty())
            val caps=J("""{"capabilities":[
              {"runtime":"codex","runtimeId":"other","capabilityId":"catalog.permission","allowed":true},
              {"runtimeId":"this","capabilityId":"catalog.permission","allowed":false}]}""")
            assertFalse(permissionCapability(caps,obj("runtimeId" to "this","runtime" to "codex"))!!.getBoolean("allowed"))
            assertNull(permissionCapability(caps,obj("runtimeId" to "new","runtime" to "codex")))
        } finally { englishUI=old }
    }

    @Test fun supplementsAndActivityKeepTurnClock(){
        fun msg(id:String,role:String="assistant")=obj("type" to "message","role" to role,"id" to id,"createdAt" to 2500,"content" to obj("text" to id))
        val command=obj("id" to "cmd","type" to "tool","content" to obj("kind" to "command","command" to "pwd"))
        val reason=obj("id" to "why","type" to "system","content" to obj("kind" to "reasoning","text" to "公开摘要"))
        for(end in listOf(null,9000L)){
            val timer=obj("id" to "clock","type" to "system","content" to obj("kind" to "turn_timing","startedAt" to 1000,"completedAt" to end))
            val view=chatTimeline(listOf(msg("q","user"),timer,msg("a"),command,reason,msg("more","user"),msg("b"),msg("c")),end==null)
            assertEquals(listOf("q","a","cmd","more","b","c"),view.rows.map {it.id})
            assertEquals("已运行 1 条命令",activityLabel(view.activity.getValue("cmd")))
            assertEquals(if(end==null)"c" else null,view.liveReplyId)
            assertEquals("公开摘要",activityText(reason))
            assertTrue(activityText(command).startsWith("pwd"))
            assertEquals(mapOf("c" to ReplyClock(1000L,end)),view.times)
            assertEquals(if(end==null)1000L else null,view.liveStart)
        }
    }
    @Test fun activityRunsAreOrderedAndScoped(){
        fun item(id:String,kind:String)=obj("type" to "tool","id" to id,"status" to "running","content" to obj("kind" to kind))
        val view=chatTimeline(listOf(item("a","command"),item("b","command"),item("c","image"),item("d","image"),
            item("e","mcp"),item("f","command")),true)
        assertEquals(listOf("a","c","e","f"),view.rows.map {it.id})
        assertEquals("正在执行 2 条命令",activityLabel(view.activity.getValue("a"),true))
        assertEquals("已查看 2 张图像",activityLabel(view.activity.getValue("c")))
        assertEquals("正在执行 1 条命令",activityLabel(view.activity.getValue("f"),true))
        assertEquals("out.png",viewedImagePath("C:\\Repo","c:\\repo\\out.png"))
        assertNull(viewedImagePath("/repo","/repo2/out.png"))
        assertNull(viewedImagePath("/repo","../out.png"))
        assertNull(viewedImagePath("/repo","https://example.org/a.png"))
    }
    @Test fun providersUseTheSameActivityStages(){
        for((runtime,tool) in listOf("codex" to "exec_command","claude" to "Bash","dsh" to "pwsh")){
            val command=obj("type" to "tool","source" to obj("runtime" to runtime),"status" to "running",
                "content" to obj("toolName" to tool,"input" to obj("command" to "pwd")))
            assertEquals("正在执行 1 条命令",activityLabel(listOf(command),true))
            command.put("status","done")
            assertEquals("已运行 1 条命令",activityLabel(listOf(command),true))
            val read=obj("type" to "tool","content" to obj("toolName" to "Read","input" to obj("file_path" to "ui.png")))
            assertTrue(read.isImageView())
        }
    }
    @Test fun automaticContinuationDoesNotReuseAnOldReplyOrClock(){
        fun reply(id:String)=obj("type" to "message","id" to id,"role" to "assistant","content" to obj("text" to id))
        fun notice(state:String)=obj("type" to "system","id" to state,
            "content" to obj("kind" to "notice","code" to "auto_resume","state" to state))
        val prior=listOf(obj("type" to "system","id" to "oldTime","content" to
            obj("kind" to "turn_timing","startedAt" to 1000,"completedAt" to 5000)),reply("old"))
        val resumed=prior+notice("sending")
        val pending=chatTimeline(resumed,true)
        assertNull(pending.liveReplyId)
        assertEquals(ReplyClock(1000,5000),pending.times["old"])
        val active=chatTimeline(resumed+reply("new")+notice("sent"),true)
        assertEquals("new",active.liveReplyId)
        assertEquals(listOf("old"),active.actions["old"]?.ids)
        assertNull(active.times["new"])
    }
    @Test fun commandDetailsAndLiveParagraph(){
        val tool=obj("type" to "tool","content" to obj("kind" to "file_change"))
        val cmd=obj("type" to "tool","status" to "done","content" to obj("tool" to "Bash",
            "arguments" to obj("command" to "pwd","other" to "hidden"),"exitCode" to 0,"output" to "/demo"))
        assertEquals("调用了 1 次工具 · 已运行 1 条命令",activityLabel(listOf(tool,cmd)))
        assertEquals("pwd\n已完成 · 退出码 0\n/demo",activityText(cmd))
        fun msg(id:String,role:String)=obj("id" to id,"type" to "message","role" to role,"content" to obj("text" to id))
        val first=listOf(msg("q","user"),msg("a","assistant"),cmd)
        assertEquals("a",chatTimeline(first,true).liveReplyId)
        assertEquals("b",chatTimeline(first+msg("b","assistant"),true).liveReplyId)
        assertNull(chatTimeline(first+msg("q2","user"),true).liveReplyId)
        assertNull(chatTimeline(first,false).liveReplyId)
    }
    @Test fun timingBeforeSnapshotIsNotPartOfPaging(){
        val marker=obj("id" to "timing_1","orderSeq" to 3,"startedAt" to 1000,"completedAt" to 75000)
        val rows=(100..199).map {obj("type" to "message","role" to "assistant","id" to it.toString(),
            "orderSeq" to it,"content" to obj("text" to "reply"))}
        val view=chatTimeline(timingRows(rows,marker),false)
        assertEquals(mapOf("199" to ReplyClock(1000,75000)),view.times)
        assertEquals(100,view.rows.size)
        assertEquals(100,rows.first().optInt("orderSeq"))
    }
    @Test fun timingAndMultiPartReplies() {
        fun msg(id:String,role:String="assistant")=obj("type" to "message","role" to role,"id" to id,"content" to obj("text" to id))
        fun timer(end:Long?)=obj("id" to "clock","type" to "system","content" to obj("kind" to "turn_timing","startedAt" to 1000,"completedAt" to end))
        val stopped=timer(9000).apply { getJSONObject("content").put("interrupted",true) }
        val sending=obj("type" to "system","id" to "resume","content" to obj("code" to "auto_resume","state" to "sending"))
        val resumed=timer(null).put("id","new").apply {getJSONObject("content").put("startedAt",610000)}
        val split=chatTimeline(listOf(stopped,msg("q","user"),sending,resumed,msg("next")),true)
        assertEquals(ReplyClock(1000,9000),split.times["clock"])
        assertEquals(610000L,split.liveStart)
        assertEquals("next",split.liveReplyId)
        assertEquals(setOf("first"),chatTimeline(listOf(stopped,msg("q","user"),msg("first")),false).times.keys)
        val items=listOf(timer(3662000),msg("q","user"),msg("a"),msg("b"),msg("q2","user"),msg("c"))
        val view=chatTimeline(items,false)
        assertEquals(setOf("b"),view.times.keys)
        assertEquals("1:01:01",elapsed(3661000))
        assertEquals(listOf("a","b"),view.actions["b"]?.ids)
        assertEquals("a\n\nb",view.actions["b"]?.text)
        assertEquals(listOf("a","b"),shareItems(listOf("a","b")).strings("itemIds"))
        assertTrue(chatTimeline(listOf(timer(20),msg("a")),false).times.isEmpty())
        assertTrue(chatTimeline(listOf(timer(null),msg("a")),false).times.isEmpty())
        assertEquals(1,chatTimeline(listOf(timer(null),msg("a")),true).times.size)
        assertTrue(chatTimeline(listOf(msg("q","user"),timer(1500),msg("q2","user"),msg("a")),false).times.isEmpty())
        assertEquals(listOf("Claude"),chooseAgent(listOf("Codex"),"Claude",false))
        assertEquals(listOf("Codex","Claude"),chooseAgent(listOf("Codex"),"Claude",true))
    }
    @Test fun persistentOutsideSlider() {
        val model=J("""{"id":"m","reasoningItems":[{"id":"ultra","selectionId":"u"},{"id":"persistent","selectionId":"p"},{"id":"low","selectionId":"l"}]}""")
        assertEquals(listOf("low","ultra"),model.sliderEfforts().map {it.id})
        assertEquals("p",model.pick("persistent").id)
    }
    @Test fun nativeHistoryConfirmationIsBoundToOriginalGeneration() {
        val policy=obj("supported" to true,"allowed" to false,"available" to true,"unavailableReason" to "session_not_taken_over")
        assertTrue(policy.usable(true))
        assertFalse(policy.usable())
        val meta=obj("ownerGeneration" to "old","sourceRevision" to "r3")
        val request=recoveryBody(obj("ownerGeneration" to "current"),meta,"original")
        assertEquals("original",request.s("operationId"))
        assertEquals("current",request.s("expectedGeneration"))
        assertEquals("r3",request.s("sourceRevision"))
        assertTrue(request.getBoolean("cliExited"))
    }
    @Test fun preparedModelAndDialogUseServerRevisions() {
        val view=J("""{"kind":"preparation","id":"prep","state":{"phase":"ready","revision":5,"catalogRevision":4}}""")
        val request=preparationRequest(view,"server-selected",null)
        assertEquals(5,request.getInt("expectedRevision"))
        assertEquals(4,request.getInt("catalogRevision"))
        assertEquals("server-selected",request.getJSONObject("selections").s("model"))
        view.getJSONObject("state").put("phase","expired")
        assertTrue(runCatching {preparationRequest(view,"x",null)}.isFailure)
        val q=obj("requestRevision" to 3,"interactionId" to "i","ownerGeneration" to "g")
        val accepted=workflowAnswer(q,"accept",obj("value" to true),"retry-id")
        assertEquals("retry-id",accepted.s("responseOperationId"))
        assertEquals(3,accepted.getInt("requestRevision"))
        assertFalse(workflowAnswer(q,"reject",obj("value" to true),"reject-id").has("input"))
    }
    @Test fun configurationKeepsAgentOptionsSeparateFromSelections() {
        val config=J("""{"options":[{"id":"ignored","category":"effort"},{"configId":"style","type":"select","options":[{"options":[{"value":"s","name":"Short"}]}]},{"id":"allowed","type":"boolean","currentValue":false}]}""")
        val props=preparationSchema(config).getJSONObject("properties")
        assertFalse(props.has("ignored"))
        assertEquals(listOf("s"),props.getJSONObject("style").strings("enum"))
        assertFalse(props.getJSONObject("allowed").getBoolean("default"))
    }
    @Test fun mobileLinkRejectsAnotherAccount() {
        val ticket=obj("userId" to "a","loginToken" to "test-only","expiresAt" to "2027-01-01T00:00:00Z")
        assertTrue(runCatching { linkPayload("https://example.org","b",ticket) }.isFailure)
        val data=J(linkPayload("https://example.org","a",ticket))
        assertEquals("agents-anywhere.mobile-login",data.s("type"))
        assertEquals("https://example.org",data.s("webUrl"))
        assertEquals(1,data.getInt("version"))
    }
    @Test fun configSecretsAreWriteOnly() {
        val keep=providerUpdate(mapOf("clientId" to "test","clientSecret" to "excluded"),true,"")
        assertFalse(keep.has("clientSecret"))
        assertTrue(keep.getBoolean("enabled"))
        assertFalse(channelChange("native",false).has("confirmNativeGlobal"))
        assertTrue(channelChange(null,true).isNull("channel"))
        assertTrue(runCatching {channelChange(null,false)}.isFailure)
        assertTrue(runCatching {keyValues(listOf("dup" to "a","dup" to "b"))}.isFailure)
    }
    @Test fun enrollmentAndRetry() {
        assertNull(enrollmentCommand("abc",true,"user","host; echo"))
        assertNull(enrollmentCommand("abc",true,"-option","host"))
        assertEquals("abc",enrollmentCommand("abc",false,"",""))
        assertTrue(retryableOccurrence("outcome_unknown"))
        assertFalse(retryableOccurrence("succeeded"))
        assertEquals("执行结果待核查",occurrenceLabel("outcome_unknown"))
    }
    @Test fun creationAndForms() {
        val data=creationExtras("testop",2,listOf(obj("fileId" to "demo")))
        assertFalse(data.has("planningIntent"))
        assertEquals("testop",data.getJSONObject("goalIntent").s("operationId"))
        assertEquals("demo",data.rows("attachments").single().s("fileId"))
        val field=obj("type" to "integer","minimum" to 2)
        assertNull(typedValue(field,"1.3"))
        assertFalse(fits(field,1))
        assertEquals(3L,typedValue(field,"3"))
        assertEquals("+ab\n-cd",coloredDiff("+ab\n-cd").text)
    }
    @Test fun commentDeliveryReusesBatch() {
        val row=obj("id" to "c","anchor" to obj("line" to 1),"body" to "example")
        assertTrue(runCatching {commentBatch(listOf(row,row))}.isFailure)
        val batch=commentBatch(listOf(row))
        val op=batch.s("operationId")
        val paths=mutableListOf<String>()
        val server=Service { address,method,data->
            assertEquals("POST",method)
            assertEquals(op,data.s("operationId"))
            paths+=address
            if(address.endsWith("/prepare"))obj("feedback" to obj("operationId" to op,"source" to "inline"))
            else obj("status" to "sent")
        }
        kotlinx.coroutines.runBlocking {server.deliverComments("/sessions/test",batch)}
        assertEquals(listOf("/sessions/test/inline-comments/prepare","/sessions/test/review-feedback"),paths)
    }
    @Test fun decisionRowsFollowBoardAndOpenTheTargetDirectly() {
        val rows=pendingCards(listOf(
            obj("id" to "auto","state" to "pending_review","automaticColumn" to "doing"),
            obj("id" to "stale","state" to "decision_required","automaticColumn" to "done"),
            obj("id" to "quota","state" to "limited"),
            obj("id" to "a","kind" to "sessions","sessionId" to "s","state" to "waiting_approval"),
            obj("id" to "b","kind" to "groups","sessionId" to "s","automaticColumn" to "review")))
        assertEquals(listOf("a","b"),rows.map {it.id})
        val nav=Navigation()
        nav.decisions=true
        nav.openDecision(rows.first())
        assertEquals("s",nav.session)
        assertFalse(nav.decisions)
        nav.openDecision(rows.last())
        assertEquals("t:b",nav.group)
        assertEquals("",nav.session)
    }
    @Test fun nativeTablesAndFormula() {
        val chunks=parts("| 项目 | 数量 |\n|---|---|\n| A | 5 |\n\n\$\$x^2\$\$")
        val table=chunks.filterIsInstance<ReplyPart.Grid>().single()
        assertEquals(2,table.rows.size)
        assertEquals("A",table.rows[1][0].text)
        assertEquals("x^2",chunks.filterIsInstance<ReplyPart.Formula>().single().value)
    }
    @Test fun timelineReplacesStreamingRowsAndRetainsEarlierMessages() {
        val old=listOf(obj("id" to "1","orderSeq" to 1),obj("id" to "2","orderSeq" to 2))
        val next=listOf(obj("id" to "2","orderSeq" to 2,"text" to "complete"),obj("id" to "3","orderSeq" to 3))
        val merged=mergeTimeline(old,next)
        assertEquals(listOf("1","2","3"),merged.map {it.id})
        assertEquals("complete",merged[1].s("text"))
    }
    @Test fun weeklyBoundary() {
        val monday=Instant.parse("2026-12-28T02:00:00Z")
        val plan=schedule(2,ZoneId.of("Asia/Shanghai"),monday)
        assertEquals("2027-01-04T02:00:00Z",plan.s("startsAt"))
        assertEquals(0,plan.optInt("weekday"))
        assertEquals(7200,schedule(3,ZoneOffset.UTC,monday).getInt("intervalSeconds"))
    }
    @Test fun conditionalSaveRejectsPartialFiles() {
        val original=obj("path" to "example","content" to "old","sha256" to "v1")
        assertEquals("v1",original.updateText("draft").s("ifMatch"))
        assertEquals("old",original.s("content"))
        for(flag in listOf("binary","truncated")){
            assertTrue(runCatching {J(original.toString()).put(flag,true).updateText("draft")}.isFailure)
        }
    }
    @Test fun selectiveShareAndApproval() {
        assertEquals("message",shareBody("a").s("scope"))
        assertEquals(listOf("a"),shareBody("a").strings("itemIds"))
        assertTrue(shareBody(null).strings("itemIds").isEmpty())
        assertTrue(runCatching {shareBody("")}.isFailure)
        val n=obj("metadata" to obj("ownerGeneration" to "owner","requestRevision" to 2))
        val input=noticeBody(n,"submit",obj("kind" to "select"),"op").getJSONObject("input")
        assertEquals(2,input.getInt("requestRevision"))
        assertEquals("select",input.getJSONObject("response").s("kind"))
        assertEquals("op",input.s("responseOperationId"))
    }
    @Test fun markdownAndCode() {
        val data=replyText("**标题** 和 `code`")
        assertEquals("标题 和 code",data.text)
        assertTrue(data.spanStyles.size>=2)
    }
    @Test fun groupedCosts() {
        fun wallet(unit:String)=obj("accountKey" to unit,"balances" to JSONArray(listOf(obj("currency" to unit,"total" to "13.57"))))
        assertEquals("13.57",balance(listOf(wallet("CNY"),wallet("CNY"),wallet("USD"))).toString())
        assertNull(balance(listOf(wallet("USD"))))
        val csv=costCsv(obj("byProject" to JSONArray(listOf(obj("label" to "=1,2","tokens" to 4000000000L)))))
        assertTrue(csv.contains("'=1,2"))
        assertTrue(csv.contains("4000000000"))
    }
    @Test fun revisionsAndRemovedGroups() {
        fun snap(n:Int)=J("""{"columns":[{"state":"idle","cards":[{"id":"1","kind":"groups","workRevision":$n,"automaticColumn":"done"}]}]}""")
        val previous=boardCards(emptyList(),snap(4))
        assertEquals(3,previous.single().boardColumn())
        assertEquals(4,boardCards(previous,snap(2)).single().getInt("workRevision"))
        assertTrue(boardCards(previous,J("""{"columns":[]}""")).isEmpty())
    }
    @Test fun customScheduleValidation() {
        val p=customPlan("weekly","2027-01-03","09:00","Asia/Shanghai","")
        assertEquals(6,p.getInt("weekday"))
        assertEquals("2027-01-03T01:00:00Z",p.s("startsAt"))
        assertTrue(runCatching {customPlan("interval","2027-01-03","09:00","Asia/Shanghai","0")}.isFailure)
        assertTrue(runCatching {customPlan("once","2027-03-14","02:30","America/New_York","")}.isFailure)
    }
    @Test fun reviewColumn() {
        assertEquals(2,column("decision_required"))
        assertEquals(2,column("waiting_approval"))
        assertEquals(1,column("reviewing"))
        assertEquals(0,column("error"))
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
    private var size by mutableStateOf(400 to 885)
    private val fixtures=NativeFixtures()
    private val service=fixtures.service
    private val calls=fixtures.calls
    private val posted get()=fixtures.posted
    private lateinit var root:android.view.View
    private fun show() {
        c.setContent {
            root=LocalView.current
            AgentsAnywhereTheme {
                CompositionLocalProvider(Server provides service) {
                    Surface(Modifier.requiredSize(size.first.dp,size.second.dp),color=ground) { Desk(nav) {
                        SettingsDirectory(settingGroups(false),androidx.compose.foundation.rememberScrollState()){}
                    } }
                }
            }
        }
    }
    private fun capture(name:String) {
        c.waitForIdle()
        val image=c.runOnIdle {
            Bitmap.createBitmap(root.width,root.height,Bitmap.Config.ARGB_8888).also {
                root.draw(android.graphics.Canvas(it))
            }
        }
        assertTrue(image.width>0 && image.height>0)
        val dir=File("build/reports/native").apply { mkdirs() }
        File(dir,name+".png").outputStream().use {assertTrue(image.compress(Bitmap.CompressFormat.PNG,95,it))}
    }
    private fun preview(content:@Composable ()->Unit) {
        c.setContent {
            root=LocalView.current
            AgentsAnywhereTheme { CompositionLocalProvider(Server provides service) {
                Surface(Modifier.requiredSize(400.dp,885.dp),color=ground){Page { content() }}
            }}
        }
    }
    @Test fun recoveryRequiresExplicitExitAndKeepsOperationOnRetry() {
        val requests=mutableListOf<String>()
        val api=Service { path,_,body ->
            when(path) {
                "/sessions/s/runtime/capabilities" -> J("""{"capabilitySet":{"capabilities":[{"capabilityId":"session.recover","supported":true,"available":true,"allowed":true,"metadata":{"nativeHistory":true}}]}}""")
                "/runtime-workflows/sessions/s/recover" -> {
                    requests.add(body.s("operationId"))
                    obj("phase" to "outcome_unknown")
                }
                else -> error("unexpected operation")
            }
        }
        val session=obj("id" to "s","connectorStatus" to "online","takeover" to true)
        preview {
            CompositionLocalProvider(Server provides api) { HistoryHandoff(session,null){} }
        }
        c.onNodeWithText("继续任务").performClick()
        c.onAllNodesWithText("继续任务").filter(hasClickAction()).onLast().assertIsNotEnabled()
        assertTrue(requests.isEmpty())
        c.onNode(isToggleable()).performClick()
        c.onAllNodesWithText("继续任务").filter(hasClickAction()).onLast().performClick()
        c.onNodeWithText("检查结果").performClick()
        c.waitForIdle()
        assertEquals(2,requests.size)
        assertTrue(requests.first().isNotEmpty())
        assertEquals(requests.first(),requests.last())
    }
    @Test fun preparationAsksBeforeContinuing() {
        val device=Instance(obj("id" to "d"),obj("runtimeId" to "i"))
        val requests=mutableListOf<J>()
        val api=Service { path,_,body ->
            when(path) {
                "/runtime-workflows/preparations" -> J("""{"kind":"preparation","id":"prep","projectId":"p","runtimeId":"i","connectorId":"d","state":{"phase":"waiting","interactions":[{"status":"open","title":"确认继续","requestRevision":2,"ownerGeneration":"g","interactionId":"i","kind":"select","metadata":{"options":[{"id":"ok","label":"选择 A"}]},"actions":[{"label":"提交答案","actionId":"submit"}]}]}}""")
                "/runtime-workflows/preparation/prep/responses" -> {requests.add(body);J()}
                "/runtime-workflows/preparation/prep" -> J("""{"kind":"preparation","id":"prep","projectId":"p","runtimeId":"i","connectorId":"d","state":{"phase":"ready","revision":3,"catalogRevision":2}}""")
                else -> error("unexpected operation")
            }
        }
        preview {
            CompositionLocalProvider(Server provides api) {
                PreparedWorkspace(device,"p",null,"",{}, {})
            }
        }
        c.onNodeWithText("提交答案").assertIsNotEnabled()
        c.onNodeWithText("选择 A").performClick()
        c.onNodeWithText("提交答案").performClick()
        c.onNodeWithText("工作区已就绪").assertExists()
        assertEquals("ok",requests.single().getJSONObject("input").s("optionId"))
    }
    @Test fun restorePriorEffort() {
        val model=J("""{"id":"m","reasoningItems":[{"id":"low","selectionId":"l"},{"id":"high","selectionId":"h"},{"id":"persistent","selectionId":"p"}]}""")
        var state by mutableStateOf(model.pick("high"))
        preview { ModelChoice(listOf(model),state){state=it} }
        c.onNode(isToggleable()).performClick()
        c.runOnIdle {assertEquals("p",state.id)}
        capture("persistent")
        c.onNode(isToggleable()).performClick()
        c.runOnIdle {assertEquals("h",state.id)}
    }
    @Test fun configurationFormsKeepSecretsAndRequireConfirmation() {
        preview {AdminConfig("邮件")}
        c.onNodeWithText("demo@example.org").assertExists()
        c.onNodeWithText("保存").performClick()
        c.onNodeWithText("取消").performClick()
        capture("email")
        assertTrue(calls.all {it.startsWith("GET ")})
    }
    @Test fun runtimeSchemaChecksRequiredValues() {
        preview {RuntimeManager("/connectors/d",load("/connectors/d/runtimes"),true)}
        c.onNodeWithText("管理运行实例").performClick()
        c.onNodeWithText("新 Codex").performClick()
        c.onNodeWithText("保存配置").assertIsNotEnabled()
        c.onNodeWithText("工作目录 *").performTextInput("/example")
        c.onNodeWithText("保存配置").assertIsEnabled()
        c.onNodeWithText("关闭").performClick()
        capture("instances")
        assertTrue(calls.all {it.startsWith("GET ")})
    }
    @Test fun channelConfirmationKeepsRuntime() {
        preview {Channels(listOf(obj("id" to "manual","state" to "active","name" to "开发通道")))}
        c.onAllNodesWithText("开发通道")[0].performClick()
        c.onNodeWithText("取消").performClick()
        capture("channels")
        assertTrue(calls.all {it.startsWith("GET ")})
    }
    @Test fun inlineDraftDoesNotSend() {
        preview {InlineComments("/sessions/s"){}}
        c.onNodeWithText("new:3 · 评论").performClick()
        c.onNodeWithText("评论正文").performTextInput("请确认边界条件")
        c.onNodeWithText("加入待发送").performClick()
        c.onNodeWithText("全部发送").assertIsEnabled()
        capture("inline")
        assertTrue(calls.all {it.startsWith("GET ")})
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
    @Test fun englishNavigationKeepsUserText() {
        try {
            englishUI=true
            show()
            c.onAllNodesWithText("Sessions").assertCountEquals(2)
            c.onNodeWithText("Search sessions").assertIsDisplayed()
            capture("english")
            c.onNodeWithText("示例会话").performClick()
            c.onNodeWithText("Message AI").assertExists()
            c.onNodeWithContentDescription("Back").performClick()
            c.onNodeWithText("示例会话").assertExists()
        } finally { c.runOnIdle {englishUI=false} }
    }
    @Test fun nativeChatAndReturn() {
        show()
        c.onNodeWithText("示例会话").performClick()
        c.onNodeWithText("Codex · 用时 00:08").assertExists()
        c.onNodeWithText("Codex · 用时 01:14").assertExists()
        c.onNodeWithText("本轮用时").assertDoesNotExist()
        c.onNodeWithText("marker").assertDoesNotExist()
        c.onNodeWithText("给 AI 发消息").assertExists()
        capture("chat")
        c.onAllNodesWithContentDescription("分享回复").onFirst().performClick()
        c.onNodeWithText("创建分享链接").assertExists()
        c.onNodeWithText("关闭").performClick()
        assertFalse(calls.any {it.contains("/shares")})
        c.onNodeWithContentDescription("返回").performClick()
        c.onNodeWithText("搜索会话").assertExists()
    }
    @Test fun smallWindowAndKeyboard() {
        nav.create();show()
        c.onNodeWithText("Codex").performClick()
        c.runOnIdle {size=320 to 320}
        c.onNodeWithText("下一步").performScrollTo().assertIsDisplayed().performClick()
        c.onNodeWithText("Mate 80 Demo").performScrollTo().assertIsDisplayed()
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
    @Test fun approvalRequiresAnswerAndSendsOnce() {
        val n=J("""{"noticeId":"n","actions":[{"actionId":"submit","label":"提交","input":{"required":true,"uiSchema":{"component":"inputRequest","version":1,"questions":[{"id":"q","prompt":"选择范围","options":[{"id":"test","label":"仅测试"}]}]}}}]}""")
        c.setContent {
            AgentsAnywhereTheme { CompositionLocalProvider(Server provides service) {
                Column {Respond(n,"/sessions/s",actions()){}}
            } }
        }
        c.onNodeWithText("提交").assertIsNotEnabled()
        c.onNodeWithText("仅测试").performClick()
        c.onNodeWithText("提交").assertIsEnabled().performClick()
        c.onNodeWithText("提交").assertIsNotEnabled()
        assertEquals(listOf("POST /sessions/s/runtime/notices/n/respond"),calls)
    }
    @Test fun dynamicApprovalForm() {
        val n=J("""{"noticeId":"n","metadata":{"kind":"form","formSchema":{"type":"object","required":["task"],"properties":{"task":{"title":"任务","type":"string"},"count":{"title":"次数","type":"integer","default":3}}}},"actions":[{"actionId":"submit","label":"提交","input":{"required":true}}]}""")
        c.setContent {
            AgentsAnywhereTheme {CompositionLocalProvider(Server provides service) {
                Column {Respond(n,"/sessions/s",actions()){}}
            }}
        }
        c.onNodeWithText("提交").assertIsNotEnabled()
        c.onNodeWithText("任务 *").performTextInput("验证")
        c.onNodeWithText("提交").assertIsEnabled().performClick()
        assertEquals(listOf("POST /sessions/s/runtime/notices/n/respond"),calls)
    }
    @Test fun discussionSendsOnlyBetweenRounds() {
        nav.team("c:2");show()
        c.onNodeWithText("今天先做什么？").assertExists()
        c.onNodeWithText("目标模式").performScrollTo().performClick()
        c.onNodeWithText("发送").assertIsNotEnabled()
        c.onNode(hasSetTextAction()).performTextInput("确认验收清单")
        capture("discussion")
        c.onNodeWithText("发送").performScrollTo().assertIsEnabled().performClick()
        c.onNodeWithText("讨论中").assertExists()
        c.onNode(hasSetTextAction()).performTextInput("下一条")
        c.onNodeWithText("发送").assertIsNotEnabled()
        assertEquals("确认验收清单",posted?.s("goal"))
        assertEquals(1,calls.count {it=="POST /committees/2/messages"})
    }
    @Test fun switchingGroupSidesDoesNotCreateOrDelete() {
        nav.team("t:1");show()
        c.onNodeWithText("查看会话").assertExists()
        capture("work")
        c.onNodeWithText("讨论").performClick()
        c.onNodeWithText("建立关联").assertExists()
        c.onNodeWithText("删除组").performClick()
        c.onNodeWithText("取消").performClick()
        assertTrue(calls.all {it.startsWith("GET ")})
    }
    @Test fun boardAndChatHome() {
        nav.home(1);show()
        c.onNodeWithText("Codex").performClick()
        c.onNodeWithText("示例会话").assertExists()
        c.onNodeWithText("会话").performClick()
        c.onNodeWithText("搜索会话").assertExists()
        assertTrue(calls.none { it.contains("snapshot") })
    }
    @Test fun jobEditorAndDeviceResources() {
        nav.home(2);show()
        c.onNodeWithText("编辑").performClick()
        c.onNodeWithText("每天 09:00").assertExists()
        c.onNodeWithText("自定义").performScrollTo().performClick()
        c.onNodeWithText("时区").assertExists()
        c.onNodeWithText("已有会话").performScrollTo().performClick()
        c.onNodeWithText("搜索会话").assertExists()
        c.onNodeWithText("关闭").performClick()
        c.runOnIdle {nav.home(5)}
        c.onNodeWithText("Mate 80 Demo").performClick()
        c.onNodeWithText("刷新资源").assertExists()
        c.onNodeWithText("19%").assertExists()
        c.onNodeWithText("1.0 GB / 4.0 GB").assertExists()
        c.onNodeWithText("重命名").performClick()
        c.onNodeWithText("设备名称").assertExists()
        assertTrue(calls.all {it.startsWith("GET ")})
    }
    @Test fun ordinarySessionReplacesAgent() {
        nav.create();show()
        c.onNodeWithText("Codex").performClick()
        c.onNodeWithText("Claude").performClick()
        c.onNodeWithText("普通会话 · Claude Code").assertExists()
        c.onNodeWithText("新建组").assertDoesNotExist()
        c.onNodeWithText("下一步").performScrollTo().performClick()
        c.onNodeWithText("Mate 80 Demo").assertExists()
        assertFalse(calls.any {it.contains("/committees")})
    }
    @Test fun newSession() {
        nav.create();show()
        c.onNodeWithText("Codex").performClick()
        c.onNodeWithText("低").assertExists()
        capture("models")
        c.onNodeWithText("下一步").performScrollTo().performClick()
        capture("choose-device")
        c.onNodeWithText("Mate 80 Demo").performClick()
        c.onNodeWithText("下一步").performScrollTo().performClick()
        capture("choose-folder")
        c.onNodeWithText("测试项目").performClick()
        c.onNodeWithText("下一步").performScrollTo().performClick()
        c.onNodeWithText("添加附件").assertExists()
        c.onNodeWithText("计划模式").performScrollTo().performClick()
        c.onNodeWithText("开始会话").assertIsNotEnabled()
        c.onNode(hasSetTextAction()).performTextInput("检查接口")
        c.onNodeWithText("开始会话").assertIsEnabled()
        capture("first-message")
        assertFalse(calls.any {it.contains("create-and-start")})
    }
}
