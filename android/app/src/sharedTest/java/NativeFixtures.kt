package com.agentsanywhere.app.nativeui

internal class NativeFixtures {
    val calls=java.util.concurrent.CopyOnWriteArrayList<String>()
    var posted:J?=null
    val service=Service { path,method,body ->
        calls.add(method+" "+path)
        if(path.startsWith("/sessions?")) require(path.contains("limit=100"))
        when {
            path.startsWith("/cost-stats") -> J("""{"currency":"CNY","priceCurrency":"USD","exchangeRate":"6.67","totals":{"tokens":1040847160,"cost":"2246.03"},"byAI":[{"key":"claude_code","cost":"2245.64","tokens":1038085744},{"key":"dsh","cost":"0.39","tokens":2761416}],"byProject":[{"label":"测试项目","cost":"2246.03","tokens":1040847160}]}""")
            path=="/admin/settings" -> J("""{"email":{"enabled":false,"fromAddress":"demo@example.org","apiKeyConfigured":true}}""")
            path=="/model-config/channel" -> J("""{"channel":"native","runtimes":[{"connectorId":"d","runtimeId":"Codex","state":"applied","actual":"native"}]}""")
            path=="/connectors/d/runtime-types" -> J("""{"runtimeTypes":[{"runtimeType":"codex","displayName":"新 Codex","available":true,"schema":{"type":"object","properties":{"directory":{"title":"工作目录","type":"string"}},"required":["directory"]}}]}""")
            path=="/sessions/s/inline-comments" -> J("""{"available":true,"deliveryAvailable":true,"diff":{"files":[{"path":"main.kt","rows":[{"text":"-val a = 1"},{"text":"+val a = 2","anchor":{"path":"main.kt","line":3,"side":"new","originalLine":"val a = 2"}}]}]}}""")
            path=="/connectors/d/system" -> J("""{"cpuCount":4,"cpuPercent":19,"connectorVersion":"2.9.7","memory":{"used":1073741824,"total":4294967296,"percent":25}}""")
            path=="/connectors" -> J("""{"connectors":[{"id":"d","name":"Mate 80 Demo","status":"online","deviceOs":"Linux"}]}""")
            path.endsWith("/runtimes") -> J("""{"runtimes":[{"runtimeId":"instance","runtimeType":"codex","status":"running","displayName":"Codex"},{"runtimeId":"c","runtimeType":"claude_code","status":"running","displayName":"Claude"},{"runtimeId":"dsh","runtimeType":"dsh","status":"running","displayName":"DeepSeek Harness"}]}""")
            path.endsWith("/catalogs/model") -> J("""{"catalog":{"models":[{"id":"m","displayName":"Example Model","reasoningItems":[{"id":"low","displayName":"Low","selectionId":"L"},{"id":"high","displayName":"High","selectionId":"H"}]}]}}""")
            path=="/groups/c%3A2" || path=="/groups/c:2" -> obj("name" to "讨论示例","committeeId" to "2")
            path=="/committees/2/messages" -> { posted=body; obj("status" to "running") }
            path=="/committees/2" -> J("""{"members":[{"name":"Codex"},{"name":"Claude"}],"messages":[{"sender":"user","content":"今天先做什么？"},{"sender":"ai","senderName":"Codex","senderRuntime":"codex","content":"先确认验收清单。"}]}""").put("status",if(posted==null)"finished" else "running")
            path=="/groups" -> J("""{"groups":[{"key":"t:1","name":"双人协作","taskGroupId":"1"}]}""")
            path=="/groups/t%3A1" || path=="/groups/t:1" -> J("""{"name":"双人协作","taskGroupId":"1"}""")
            path=="/task-groups/1" -> J("""{"candidates":[{"phase":"sent","sessionId":"s"}]}""")
            path=="/preferences/ai" -> obj("autoResume" to true,"enterMode" to "queue")
            path=="/account-usage" -> J("""{"snapshots":[{"runtime":"codex","windows":[{"kind":"five_hour","remainingPercent":75}]}]}""")
            path=="/dsh-balances" -> J("""{"balances":[{"status":"normal","balances":[{"currency":"CNY","total":"20.85"}]}]}""")
            path=="/projects" -> J("""{"projects":[{"connectorId":"d","id":"p","name":"测试项目","workspacePath":"/demo"}]}""")
            path.endsWith("/fs/list") -> J("""{"result":{"path":"/demo","entries":[]}}""")
            path.startsWith("/sessions?") -> J("""{"sessions":[{"id":"s","title":"示例会话","runtime":"codex","projectId":"p","status":"idle"}]}""")
            path=="/task-groups/board" -> J("""{"columns":[{"state":"idle","cards":[{"title":"示例会话","project":"测试项目","kind":"sessions","id":"s","runtimes":["instance"]}]}]}""")
            path=="/service/status" -> J("""{"version":"2.9.7","online":1,"total":1,"health":"ok"}""")
            path.startsWith("/sessions/s/snapshot") -> J("""{"session":{"id":"s","title":"项目进度确认","connectorId":"d","projectId":"p","runtime":"codex","status":"idle"},"timeline":{"items":[
                {"type":"marker","role":"system","status":"done","content":{"kind":"marker"},"id":"row0"},
                {"type":"message","role":"user","content":{"text":"你好"},"id":"row1"},
                {"type":"system","role":"system","content":{"kind":"turn_timing","text":"本轮用时","startedAt":1000,"completedAt":9000},"id":"row2"},
                {"type":"message","role":"assistant","content":{"text":"你好，总指挥。我在，之前的项目进度和缺陷记录都已保留。"},"id":"row3"},
                {"type":"message","role":"user","content":{"text":"你好"},"id":"row4"},
                {"type":"message","role":"assistant","content":{"text":"你好，总指挥。我在，随时可以继续项目工作。"},"id":"row5"},
                {"type":"system","role":"system","content":{"kind":"turn_timing","text":"本轮用时","startedAt":1000,"completedAt":75000},"id":"row6"}
            ]}}""")
            path=="/scheduled-jobs" -> J("""{"jobs":[{"id":"j","name":"例行检查","content":"检查项目进度","runtime":"codex","enabled":true,"schedule":{"kind":"daily","timezone":"Asia/Shanghai"}}]}""")
            else -> J()
        }
    }
}
