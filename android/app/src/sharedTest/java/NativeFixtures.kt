package com.agentsanywhere.app.nativeui

internal class NativeFixtures {
    val calls=java.util.concurrent.CopyOnWriteArrayList<String>()
    var posted:J?=null
    @Volatile var pendingCount=2
    @Volatile var autoResume=false
    @Volatile var resumeAvailable=true
    private var resumeStartedAt=0L
    private var resumeFinishedAt=0L
    @Volatile var resumeStage=""
        set(value){
            if(value=="running" && field!="running")resumeStartedAt=System.currentTimeMillis()
            if(value=="finished" && field!="finished")resumeFinishedAt=System.currentTimeMillis()
            field=value
        }
    var liveChat=false
    var activityStage=0
    val activityImages=mutableMapOf<String,String>()
    private val turnStart=System.currentTimeMillis()-12000
    var permission="ask-id"
    val permissionCatalog=J("""{"runtime":"codex","permissions":[
        {"id":"request_approval","displayName":"Request approval","selectionId":"ask-id","default":true},
        {"id":"auto_review","displayName":"Auto review","selectionId":"review-id"},
        {"id":"full_access","displayName":"Full access","selectionId":"full-id","enabled":false}]}""")
    private val servers=mutableMapOf("example" to obj("id" to "docs-demo","key" to "example",
        "connectorId" to "d","runtimeId" to "instance","enabled" to true,"urlConfigured" to true))
    val service=Service { path,method,body ->
        calls.add(method+" "+path)
        if(path.startsWith("/sessions?")) require(path.contains("limit=100"))
        when {
            path.startsWith("/sessions/s/attachments/file_test") -> obj("mediaType" to "image/png",
                "contentBase64" to activityImages.getValue(path.substringAfterLast('/')))
            path.startsWith("/connectors/d/logs") -> J("""{"level":"INFO","items":[{"level":"INFO","message":"示例设备已连接"}]}""")
            path=="/auth/me" -> obj("userId" to "demo","displayName" to "离线体验","email" to "demo@example.invalid","role" to "admin")
            path=="/extensions/mcp" && method=="GET" -> obj("servers" to org.json.JSONArray(servers.values.toList()))
            path=="/extensions/mcp" && method=="POST" -> {
                val key=body.id+"-"+body.cid+"-"+body.s("runtimeId")
                obj("key" to key,"id" to body.id,"connectorId" to body.cid,"runtimeId" to body.s("runtimeId"),
                    "enabled" to true,"commandConfigured" to body.has("commandText")).also {servers[key]=it}
            }
            path.startsWith("/extensions/mcp/") -> {
                val key=java.net.URLDecoder.decode(path.substringAfterLast('/'),"UTF-8")
                if(method=="DELETE") servers.remove(key)
                if(method=="PATCH") servers[key]?.put("enabled",body.getBoolean("enabled"))
                J()
            }
            path=="/admin/usage/report" -> J("""{"summary":{"activeUsers":1,"newUsers":1,"messages":20,"sessions":3,"turns":10},"daily":[{"date":"示例","messages":20}],"devices":{"byOs":[{"os":"Linux","discoveredConnectors":1}]},"quality":{"runtimeErrors":0,"turnOutcomes":[{"outcome":"success","count":10}],"approvalOutcomes":[]}}""")
            path=="/admin/usage/live" -> obj("activeUsers15m" to 1)
            path=="/admin/announcement" -> obj("markdown" to "离线体验环境","enabled" to false)
            path=="/service" -> obj("version" to "2.9.9","endpoint" to "offline.invalid")
            path.startsWith("/admin/users?") -> J("""{"total":1,"users":[{"id":"demo","userId":"demo","role":"admin","displayName":"离线体验","email":"demo@example.invalid"}]}""")
            path.startsWith("/skills/search?") -> J("""{"skills":[{"name":"docs-example","description":"示例搜索结果，仅供预览"}],"pagination":{"hasNext":false}}""")
            path.startsWith("/skills?") -> J("""{"skills":[{"name":"review","description":"检查代码改动","useCount":6},{"name":"docs","description":"编写文档","useCount":2}]}""")
            path=="/sessions/s/auto-resume" -> {
                if(method=="PATCH") autoResume=body.getBoolean("enabled")
                obj("enabled" to autoResume,"available" to resumeAvailable,
                    "reason" to if(resumeAvailable)null else "会话尚不可续跑",
                    "pending" to if(autoResume)obj(
                        "state" to when(resumeStage){
                            "running","command","reply","finished" -> "sent"
                            "sending" -> "sending"
                            else -> "waiting"
                        },
                        "type" to if(resumeStage=="waiting_balance")"balance" else "quota") else null)
            }
            path=="/sessions/s/skill-settings" -> J("""{"disabledSkills":[]}""")
            path=="/sessions/s/goal" -> J("""{"freshness":"fresh","revision":1,"capabilities":{"actions":["set"]}}""")
            path=="/sessions/s/planning" -> J("""{"freshness":"fresh","revision":1,"capabilities":{"actions":["enter_plan"]}}""")
            path=="/sessions/s/runtime/messages" || path=="/sessions/s/runtime/steer" -> {posted=body;obj("ok" to true)}
            path.startsWith("/cost-stats") -> J("""{"currency":"CNY","priceCurrency":"USD","exchangeRate":"6.67","totals":{"tokens":1040847160,"cost":"2246.03"},"byAI":[{"key":"claude_code","cost":"2245.64","tokens":1038085744},{"key":"dsh","cost":"0.39","tokens":2761416}],"byProject":[{"label":"测试项目","cost":"2246.03","tokens":1040847160}]}""")
            path=="/admin/settings" -> J("""{"registrationOpen":false,"passwordResetEnabled":true,"email":{"enabled":false,"fromAddress":"demo@example.org","apiKeyConfigured":true}}""")
            path=="/model-config/channel" -> J("""{"channel":"native","runtimes":[{"connectorId":"d","runtimeId":"Codex","state":"applied","actual":"native"}]}""")
            path=="/connectors/d/runtime-types" -> J("""{"runtimeTypes":[{"runtimeType":"codex","displayName":"新 Codex","available":true,"schema":{"type":"object","properties":{"directory":{"title":"工作目录","type":"string"}},"required":["directory"]}}]}""")
            path=="/sessions/s/inline-comments" -> J("""{"available":true,"deliveryAvailable":true,"diff":{"files":[{"path":"main.kt","rows":[{"text":"-val a = 1"},{"text":"+val a = 2","anchor":{"path":"main.kt","line":3,"side":"new","originalLine":"val a = 2"}}]}]}}""")
            path=="/connectors/d/system" -> J("""{"cpuCount":4,"cpuPercent":19,"connectorVersion":"2.9.9","memory":{"used":1073741824,"total":4294967296,"percent":25}}""")
            path=="/connectors" -> J("""{"connectors":[{"id":"d","name":"Mate 80 Demo","status":"online","deviceOs":"Linux"}]}""")
            path.endsWith("/runtimes") -> J("""{"runtimes":[{"runtimeId":"instance","runtimeType":"codex","status":"running","displayName":"Codex","capabilities":{"mcpManagement":true}},{"runtimeId":"c","runtimeType":"claude_code","status":"running","displayName":"Claude","capabilities":{"mcpManagement":true}},{"runtimeId":"dsh","runtimeType":"dsh","status":"running","displayName":"DeepSeek Harness"}]}""")
            path.endsWith("/catalogs/model") -> J("""{"catalog":{"models":[{"id":"m","displayName":"示例模型","reasoningItems":[{"id":"low","displayName":"Low","selectionId":"L"},{"id":"high","displayName":"High","selectionId":"H"}]}]}}""")
            path=="/groups/c%3A2" || path=="/groups/c:2" -> obj("name" to "讨论示例","committeeId" to "2")
            path=="/committees/2/messages" -> { posted=body; obj("status" to "running") }
            path=="/committees/2" -> J("""{"members":[{"name":"Codex"},{"name":"Claude"}],"messages":[{"sender":"user","content":"今天先做什么？"},{"sender":"ai","senderName":"Codex","senderRuntime":"codex","content":"先确认验收清单。"}]}""").put("status",if(posted==null)"finished" else "running")
            path=="/groups" -> J("""{"groups":[{"key":"t:1","name":"双人协作","taskGroupId":"1"}]}""")
            path=="/groups/t%3A1" || path=="/groups/t:1" -> J("""{"name":"双人协作","taskGroupId":"1"}""")
            path=="/task-groups/1" -> J("""{"candidates":[{"phase":"sent","sessionId":"s"}]}""")
            path=="/preferences/ai" -> obj("autoResume" to true,"enterMode" to "queue")
            path=="/sessions/s/runtime/selections" && method=="PATCH" -> {
                body.optJSONObject("selections")?.s("permission")?.takeIf {it.isNotEmpty()}?.let {permission=it}
                J()
            }
            path=="/account-usage" -> J("""{"snapshots":[
                {"runtime":"codex","windows":[{"kind":"five_hour","remainingPercent":75},{"kind":"weekly","remainingPercent":62}]},
                {"runtime":"claude_code","windows":[{"kind":"five_hour","remainingPercent":84},{"kind":"seven_day","remainingPercent":54}]}]}""")
            path=="/dsh-balances" -> J("""{"balances":[{"status":"normal","balances":[{"currency":"CNY","total":"20.85"}]}]}""")
            path=="/projects" -> J("""{"projects":[{"connectorId":"d","id":"p","name":"测试项目","workspacePath":"/demo"}]}""")
            path.endsWith("/fs/list") -> J("""{"result":{"path":"/demo","entries":[]}}""")
            path.startsWith("/sessions?") && path.contains("archived=true") -> J("""{"sessions":[]}""")
            path.startsWith("/sessions?") -> J("""{"sessions":[{"id":"s","title":"示例会话","runtime":"codex","projectId":"p","status":"idle"}]}""")
            path=="/task-groups/board" -> J("""{"columns":[{"state":"idle","cards":[{"title":"示例会话","project":"测试项目","kind":"sessions","id":"s","runtimes":["instance"]}]},{"state":"waiting_approval","cards":[{"title":"部署前确认备份范围","project":"服务器探查","kind":"sessions","id":"approval","sessionId":"s","runtimes":["codex"],"automaticColumn":"review"}]},{"state":"decision_required","cards":[{"title":"确认客户端升级方案","project":"桌面客户端","kind":"sessions","id":"decision","runtimes":["claude"],"automaticColumn":"review"}]}]}""").also {snapshot->
                if(resumeStage.isNotBlank()){
                    val column=snapshot.rows("columns").first()
                    column.put("state",if(resumeStage=="running")"running" else "error")
                    column.rows("cards").first().put("sessionId","s")
                        .put("automaticColumn",if(resumeStage=="running")"doing" else "todo")
                }
                val count=pendingCount
                check(count>=0){"offline"}
                snapshot.rows("columns").drop(count+1).forEach {it.put("cards",org.json.JSONArray())}
            }
            path=="/service/status" -> J("""{"version":"2.9.9","online":1,"total":1,"health":"ok"}""")
            path.startsWith("/sessions/s/snapshot") -> J("""{"session":{"id":"s","title":"项目进度确认","connectorId":"d","projectId":"p","runtime":"codex","status":"idle"},"timeline":{"items":[
                {"type":"marker","role":"system","status":"done","content":{"kind":"marker"},"id":"row0"},
                {"type":"message","role":"user","content":{"text":"你好"},"id":"row1"},
                {"type":"system","role":"system","content":{"kind":"turn_timing","text":"本轮用时","startedAt":1000,"completedAt":9000},"id":"row2"},
                {"type":"message","role":"assistant","content":{"text":"你好，总指挥。我在，之前的项目进度和缺陷记录都已保留。"},"id":"row3"},
                {"type":"message","role":"user","content":{"text":"你好"},"id":"row4"},
                {"type":"message","role":"assistant","content":{"text":"你好，总指挥。我在，随时可以继续项目工作。"},"id":"row5"},
                {"type":"system","role":"system","content":{"kind":"turn_timing","text":"本轮用时","startedAt":1000,"completedAt":75000},"id":"row6"}
            ]}}""").apply {
                if(resumeStage.isNotBlank()){
                    val finished=resumeStage=="finished"
                    val waiting=resumeStage.startsWith("waiting")
                    getJSONObject("session").put("status",when {
                        waiting -> "error"
                        finished -> "idle"
                        else -> "running"
                    })
                    if(resumeStage=="waiting_balance")getJSONObject("session").put("runtime","dsh")
                    if(!waiting)getJSONObject("timeline").getJSONArray("items").apply {
                        put(obj("id" to "dispatch","type" to "system","role" to "system","content" to
                            obj("kind" to "notice","code" to "auto_resume","state" to "sending","text" to "限额恢复后自动续跑")))
                        put(obj("id" to "resume-clock","type" to "system","content" to obj(
                            "kind" to "turn_timing","startedAt" to resumeStartedAt,
                            "completedAt" to if(finished)resumeFinishedAt else null)))
                        if(resumeStage!="running")put(obj("id" to "continued-100","type" to "tool",
                            "status" to if(resumeStage=="command")"running" else "done",
                            "content" to obj("kind" to "command","command" to "pwd")))
                        if(resumeStage=="reply" || finished)put(obj("id" to "continued-101",
                            "type" to "message","role" to "assistant","content" to obj("text" to "已继续处理原任务")))
                    }
                }
                if(liveChat){
                    getJSONObject("session").put("status","running")
                    put("timeline", J("""{"items":[
                        {"type":"message","role":"user","content":{"text":"检查项目"},"id":"u"},
                        {"type":"message","role":"assistant","content":{"text":"正在检查"},"id":"a"},
                        {"type":"system","content":{"kind":"reasoning","summaries":[{"text":"先查看目录"}]},"id":"r"},
                        {"type":"tool","status":"done","content":{"kind":"command","command":"pwd","exitCode":0,"output":"/workspace/demo"},"id":"c"},
                        {"type":"tool","status":"done","content":{"kind":"command","command":"git status --short","exitCode":0,"output":" M README.md"},"id":"c2"}
                    ]}"""))
                    if(activityStage==0)getJSONObject("timeline").getJSONArray("items").apply {
                        remove(4);remove(3)
                    }
                    val rows=getJSONObject("timeline").getJSONArray("items")
                    if(activityStage==1){
                        val active=rows.getJSONObject(4).put("status","running").getJSONObject("content")
                        active.remove("exitCode");active.remove("output")
                    }
                    if(activityStage>=2)for(n in 1..2)rows.put(obj("id" to "pic$n","type" to "artifact",
                        "status" to "done","content" to obj("kind" to "image","path" to "preview$n.png","fileId" to "file_test$n")))
                    if(activityStage>=3)rows.put(
                        obj("type" to "message","role" to "assistant","id" to "b","content" to obj("text" to "已找到一处修改，我会继续检查。")))
                    if(activityStage>=4)rows.put(obj("id" to "c3","type" to "tool","status" to "running",
                        "content" to obj("kind" to "command","command" to "git diff")))
                }
                put("catalogs",obj("permission" to permissionCatalog))
                put("state",obj("selections" to obj("permission" to permission)))
                put("effectiveCapabilities",J("""{"capabilities":[{"capabilityId":"catalog.permission","supported":true,"available":true,"allowed":true}]}"""))
                if(resumeStage.isNotBlank()){
                    val finished=resumeStage=="finished"
                    val waiting=resumeStage.startsWith("waiting")
                    getJSONObject("session").put("status",when {
                        waiting -> "error"
                        finished -> "idle"
                        else -> "running"
                    })
                    if(resumeStage=="waiting_balance")getJSONObject("session").put("runtime","dsh")
                    if(!waiting)getJSONObject("timeline").getJSONArray("items").apply {
                        put(obj("id" to "dispatch","type" to "system","role" to "system","content" to
                            obj("kind" to "notice","code" to "auto_resume","state" to "sending","text" to "限额恢复后自动续跑")))
                        put(obj("id" to "resume-clock","type" to "system","content" to obj(
                            "kind" to "turn_timing","startedAt" to resumeStartedAt,
                            "completedAt" to if(finished)resumeFinishedAt else null)))
                        if(resumeStage!="running")put(obj("id" to "continued-100","type" to "tool",
                            "status" to if(resumeStage=="command")"running" else "done",
                            "content" to obj("kind" to "command","command" to "pwd")))
                        if(resumeStage=="reply" || finished)put(obj("id" to "continued-101",
                            "type" to "message","role" to "assistant","content" to obj("text" to "已继续处理原任务")))
                    }
                }
                if(liveChat){
                    put("serverTime",System.currentTimeMillis())
                    getJSONObject("state").put("metadata",obj("activeRunStartedAt" to turnStart))
                }
                if(liveChat)getJSONObject("effectiveCapabilities").getJSONArray("capabilities").put(
                    obj("capabilityId" to "session.steer","supported" to true,"available" to true,"allowed" to true))
            }
            path=="/scheduled-jobs" -> J("""{"jobs":[{"id":"j","name":"例行检查","content":"检查项目进度","runtime":"codex","enabled":true,"schedule":{"kind":"daily","timezone":"Asia/Shanghai"}}]}""")
            else -> J()
        }
    }
}
