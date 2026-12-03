package com.agentsanywhere.app.feature.fork

import com.agentsanywhere.app.api.ForkApi
import com.agentsanywhere.app.feature.auth.AuthSessionReader
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.time.Instant

class ForkController(private val api: ForkApi, private val auth: AuthSessionReader) {
    val scopeKey: String get() = JSONObject().put("server", auth.readServerUrl()).put("user", auth.readUserId()).toString()
    private suspend fun <T> request(action: (String, String) -> T): Result<T> = withContext(Dispatchers.IO) {
        runCatching {
            val server = auth.readServerUrl()
            val token = auth.readAccessToken()
            check(server.isNotBlank() && token.isNotBlank())
            action(server, token)
        }
    }
    val checkpoints = com.agentsanywhere.app.feature.checkpoints.CheckpointsController(api.checkpoints, auth)
    val reviews = com.agentsanywhere.app.feature.review.ReviewLoopController(api.reviews, auth)
    suspend fun inlineView(id: String) = request { s, t -> api.inlineComments.view(s, t, id) }
    suspend fun sendInline(id: String, batch: JSONObject) = request { s, t ->
        val feedback = api.inlineComments.prepare(s, t, id, batch)
        api.inlineComments.send(s, t, id, feedback)
    }
    suspend fun retryInline(id: String, feedback: JSONObject) = request { s, t -> api.inlineComments.send(s, t, id, feedback) }
    suspend fun board(project: String?, runtime: String?) = request { s, t -> api.board(s, t, project, runtime) }
    suspend fun scheduledModels(connector: String, runtime: String) = request { s,t -> api.scheduledModels(s,t,connector,runtime) }
    suspend fun retryScheduledJob(job: String, occurrence: String) = request { s,t -> api.retryScheduledJob(s,t,job,occurrence) }
    suspend fun scheduledJobs() = request { s,t -> api.scheduledJobs(s,t) }
    suspend fun runtimeHealth() = request { s,t -> api.runtimeHealth(s,t) }
    suspend fun createScheduledJob(body: JSONObject) = request { s,t -> api.createScheduledJob(s,t,body) }
    suspend fun updateScheduledJob(id: String, enabled: Boolean) = request { s,t -> api.updateScheduledJob(s,t,id,enabled) }
    suspend fun deleteScheduledJob(id: String) = request { s,t -> api.deleteScheduledJob(s,t,id) }
    suspend fun committees()=request{s,t->api.committees(s,t)}
    suspend fun committeeMembers(connector:String)=request{s,t->api.committeeMembers(s,t,connector)}
    suspend fun createCommittee(body:JSONObject)=request{s,t->api.createCommittee(s,t,body)}
    suspend fun committeeMessage(id:String,body:JSONObject)=request{s,t->api.committeeMessage(s,t,id,body)}
    suspend fun extensionGet(path:String)=request{s,t->api.extensionGet(s,t,path)}
    suspend fun extensionPost(path:String,body:JSONObject)=request{s,t->api.extensionPost(s,t,path,body)}
    suspend fun extensionDelete(path:String)=request{s,t->api.extensionDelete(s,t,path)}
    val taskGroups = com.agentsanywhere.app.feature.taskgroups.TaskGroupsController(api.taskGroups, auth)
    suspend fun autoResume(id:String,enabled:Boolean?=null)=request { s,t -> api.autoResume(s,t,id,enabled) }
    suspend fun syncResumeQueue(id:String,body:JSONObject)=request { s,t -> api.syncResumeQueue(s,t,id,body) }
    suspend fun costStats(range: String) = request { s, t -> api.costStats(s, t, range) }
    suspend fun dshBalances() = request { s, t -> api.dshBalances(s, t) }
    suspend fun usage(refresh: Boolean = false) = request { s, t -> UsageCache.parse(api.usage(s, t, refresh)) }
    suspend fun deletionCount(id: String) = request { s, t -> api.deletionCount(s, t, id) }
    suspend fun abandonCleanup(id: String, project: Boolean) = request { s, t -> api.abandonCleanup(s, t, id, project) }
    suspend fun deleteSession(id: String) = request { s, t -> api.deleteSession(s, t, id) }
    suspend fun deleteProject(id: String, count: Int) = request { s, t -> api.deleteProject(s, t, id, count) }
    suspend fun quota(id: String, recheck: Boolean = false) = request { s, t -> api.quota(s, t, id, recheck)?.let(QuotaWait::parse) }
}

data class UsageWindow(val kind: String, val remaining: Double, val resetsAt: String?, val model: String?, val source: String? = null, val ageSeconds: Double? = null, val receivedAt: String? = null) {
    fun expired(now: Instant = Instant.now()): Boolean = runCatching { !Instant.parse(resetsAt).isAfter(now) }.getOrDefault(true)
}
data class UsageAccount(val runtime: String, val label: String, val stale: Boolean, val fetchedAt: String?, val windows: List<UsageWindow>, val errorCode: String? = null)
data class ParseWarning(val field: String, val reason: String)
data class ProbeRefresh(val status: String = "idle", val nextAllowedAt: String? = null, val errorCode: String? = null, val completedAt: String? = null, val parseWarnings: List<ParseWarning> = emptyList())
data class UsageCache(val accounts: List<UsageAccount>, val unavailable: List<String>, val refresh: ProbeRefresh = ProbeRefresh(), val serverTime: String? = null) {
    fun lowFiveHour(runtime: String?, now: Instant = Instant.now()): List<Pair<UsageAccount, UsageWindow>> = accounts
        .filter { it.runtime == runtime && !it.stale }
        .flatMap { account -> account.windows.filter { it.kind == "five_hour" && it.remaining <= 20 && !it.expired(now) }.map { account to it } }
    companion object {
        fun parse(value: JSONObject): UsageCache {
            val snapshots = value.optJSONArray("snapshots")
            val accounts = (0 until (snapshots?.length() ?: 0)).mapNotNull { i ->
                val account = snapshots?.optJSONObject(i) ?: return@mapNotNull null
                val runtime = account.optString("runtime")
                if (runtime !in listOf("codex", "claude_code")) return@mapNotNull null
                val windows = account.optJSONArray("windows")
                UsageAccount(runtime, account.optString("accountKey").takeIf { it.matches(Regex("[a-f0-9]{64}")) }?.take(7) ?: "—", account.optBoolean("stale", true),
                    account.optString("fetchedAt").takeUnless { it.isBlank() || it == "null" },
                    (0 until (windows?.length() ?: 0)).mapNotNull { n ->
                        val w = windows?.optJSONObject(n) ?: return@mapNotNull null
                        val percent = w.optDouble("remainingPercent", Double.NaN)
                        val reset = w.optString("resetsAt").takeUnless { it.isBlank() || it == "null" }
                        if (!percent.isFinite() || percent !in 0.0..100.0 || (reset != null && runCatching { Instant.parse(reset) }.isFailure)) null
                        else UsageWindow(w.optString("kind"), percent, reset, w.optString("modelScope").takeUnless { it.isBlank() || it == "null" },
                            w.optString("source").takeIf { it == "event" || it == "probe" }, w.optDouble("ageSeconds", Double.NaN).takeIf { it.isFinite() && it >= 0 },
                            w.optString("receivedAt").takeUnless { it.isBlank() || it == "null" })
                    }, account.optString("errorCode").takeUnless { it.isBlank() || it == "null" })
            }
            val unavailable = listOf("codex", "claude_code").filter { runtime -> accounts.none { it.runtime == runtime } }
            val refresh = value.optJSONObject("refresh")
            return UsageCache(accounts, unavailable, ProbeRefresh(refresh?.optString("status") ?: "idle",
                refresh?.optString("nextAllowedAt")?.takeUnless { it.isBlank() || it == "null" }, refresh?.optString("errorCode")?.takeUnless { it.isBlank() || it == "null" },
                refresh?.optString("completedAt")?.takeUnless { it.isBlank() || it == "null" },
                (0 until (refresh?.optJSONArray("parseWarnings")?.length() ?: 0)).mapNotNull { i ->
                    val warning = refresh?.optJSONArray("parseWarnings")?.optJSONObject(i) ?: return@mapNotNull null
                    ParseWarning(warning.optString("field"), warning.optString("reason"))
                }),
                value.optString("serverTime").takeUnless { it.isBlank() || it == "null" })
        }
    }
}
data class QuotaWait(val state: String, val resetsAt: String?, val recoveryPending: Boolean = false) {
    // Only the Server applies the real usage deadline; a device clock cannot unlock it.
    fun waiting(): Boolean = state == "limited"
    companion object {
        fun parse(value: JSONObject) = QuotaWait(value.optString("state"), value.optString("resetsAt").takeUnless { it.isBlank() || it == "null" }, value.optBoolean("recoveryPending"))
    }
}
