package com.agentsanywhere.app.api

import org.json.JSONObject

class ForkApi(private val client: ApiClient) {
    val reviews = ReviewLoopApi(client)
    val inlineComments = InlineCommentsApi(client)
    fun costStats(server: String, token: String, range: String) = client.getJson(server, "/cost-stats?range=${range.urlEncode()}", token)
    fun dshBalances(server: String, token: String) = client.getJson(server, "/dsh-balances", token)
    fun board(server: String, token: String, project: String?, runtime: String?): JSONObject {
        val query = listOfNotNull(project?.let { "projectId="+it.urlEncode() }, runtime?.let { "runtimeId="+it.urlEncode() }).joinToString("&")
        return client.getJson(server, "/task-groups/board?$query", token)
    }
    fun scheduledModels(server: String, token: String, connector: String, runtime: String) =
        client.getJson(server, "/connectors/"+connector.urlEncode()+"/runtimes/"+runtime.urlEncode()+"/catalogs/model", token)
    fun retryScheduledJob(server: String, token: String, job: String, occurrence: String) =
        client.postJson(server, "/scheduled-jobs/"+job.urlEncode()+"/occurrences/"+occurrence.urlEncode()+"/retry", JSONObject(), token)
    fun scheduledJobs(server: String, token: String) = client.getJson(server, "/scheduled-jobs", token)
    fun runtimeHealth(server: String, token: String) = client.getJson(server, "/runtime-health", token)
    fun createScheduledJob(server: String, token: String, body: JSONObject) = client.postJson(server, "/scheduled-jobs", body, token)
    fun updateScheduledJob(server: String, token: String, id: String, enabled: Boolean) =
        client.patchJson(server, "/scheduled-jobs/"+id.urlEncode(), JSONObject().put("enabled", enabled), token)
    fun deleteScheduledJob(server: String, token: String, id: String) =
        client.deleteJson(server, "/scheduled-jobs/"+id.urlEncode(), token)
    fun committees(server:String,token:String)=client.getJson(server,"/committees",token)
    fun committeeMembers(server:String,token:String,connector:String)=client.getJson(server,"/committees/members/"+connector.urlEncode(),token)
    fun createCommittee(server:String,token:String,body:JSONObject)=client.postJson(server,"/committees",body,token)
    fun committeeMessage(server:String,token:String,id:String,body:JSONObject)=client.postJson(server,"/committees/"+id.urlEncode()+"/messages",body,token)
    fun extensionGet(server:String,token:String,path:String)=client.getJson(server,path,token)
    fun extensionPost(server:String,token:String,path:String,body:JSONObject)=client.postJson(server,path,body,token)
    fun extensionDelete(server:String,token:String,path:String)=client.deleteJson(server,path,token)
    val taskGroups = TaskGroupsApi(client)
    val checkpoints = CheckpointsApi(client)
    fun autoResume(server:String,token:String,id:String,enabled:Boolean?=null):JSONObject =
        if(enabled==null) client.getJson(server,"/sessions/${id.urlEncode()}/auto-resume",token)
        else client.patchJson(server,"/sessions/${id.urlEncode()}/auto-resume",JSONObject().put("enabled",enabled),token)
    fun syncResumeQueue(server:String,token:String,id:String,body:JSONObject):JSONObject =
        client.putJson(server,"/sessions/${id.urlEncode()}/auto-resume/queue",body,token)
    fun usage(server: String, token: String, refresh: Boolean): JSONObject =
        if (refresh) client.postJson(server, "/account-usage/refresh", JSONObject(), token, readTimeoutSeconds = 90)
        else client.getJson(server, "/account-usage", token)

    fun deletionCount(server: String, token: String, project: String): Int =
        client.getJson(server, "/projects/${project.urlEncode()}/deletion-preview", token).getInt("sessionCount")

    fun abandonCleanup(server: String, token: String, id: String, project: Boolean) {
        client.postJson(server, "/${if (project) "projects" else "sessions"}/${id.urlEncode()}/contents/abandon", JSONObject(), token)
    }

    fun deleteSession(server: String, token: String, id: String) {
        client.deleteJson(server, "/sessions/${id.urlEncode()}/contents", token)
    }

    fun deleteProject(server: String, token: String, id: String, count: Int) {
        client.deleteJson(server, "/projects/${id.urlEncode()}/contents?expectedSessionCount=$count", token)
    }

    fun quota(server: String, token: String, id: String, recheck: Boolean): JSONObject? =
        (if (recheck) client.postJson(server, "/sessions/${id.urlEncode()}/quota/recheck", JSONObject(), token)
        else client.getJson(server, "/sessions/${id.urlEncode()}/quota", token)).optJSONObject("quotaLimit")
}
