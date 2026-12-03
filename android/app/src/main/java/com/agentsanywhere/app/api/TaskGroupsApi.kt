package com.agentsanywhere.app.api

import org.json.JSONArray
import org.json.JSONObject

data class TaskGroupCandidate(val slot: Int, val phase: String, val sessionId: String?, val runtimeId: String, val error: String?, val runtimeType: String = runtimeId, val status: String? = null)
data class TaskGroup(val id: String, val projectId: String, val content: String, val phase: String, val sourceId: String?, val candidates: List<TaskGroupCandidate>, val base: String? = null, val baseBranch: String? = null, val selected: Int? = null, val mergeOperationId: String? = null, val merge: TaskGroupMergeResult? = null) {
    companion object {
        fun parse(value: JSONObject): TaskGroup {
            val request = value.getJSONObject("request")
            val configs = request.getJSONArray("candidates")
            val candidates = value.getJSONArray("candidates")
            return TaskGroup(value.getString("id"), value.getString("projectId"), request.optString("content"), value.getString("phase"),
                request.optJSONObject("source")?.optString("groupId"),
                (0 until candidates.length()).map { slot ->
                    val item = candidates.getJSONObject(slot)
                    TaskGroupCandidate(slot, item.getString("phase"), item.optString("sessionId").takeUnless { it.isBlank() || it == "null" },
                        configs.getJSONObject(slot).getString("runtimeId"), item.optString("error").takeUnless { it.isBlank() || it == "null" }, configs.getJSONObject(slot).getString("runtime"), item.optString("status").takeUnless { it.isBlank() || it == "null" })
                }, value.optString("base").takeUnless { it.isBlank() || it == "null" },
                value.optString("baseBranch").takeUnless { it.isBlank() || it == "null" },
                if (value.isNull("selected")) null else value.optInt("selected"),
                value.optString("mergeOperationId").takeUnless { it.isBlank() || it == "null" },
                value.optJSONObject("merge")?.let { result -> TaskGroupMergeResult(result.getString("status"), result.optString("message"), result.optString("targetBranch"), result.optString("commit"), result.optString("mergedAt"), result.optBoolean("cleanupPending"), result.optJSONArray("conflicts")?.let { files -> (0 until files.length()).map(files::getString) }.orEmpty()) })
        }
    }
}

data class TaskGroupMergeResult(val status: String, val message: String, val targetBranch: String, val commit: String, val mergedAt: String, val cleanupPending: Boolean, val conflicts: List<String>)

class TaskGroupsApi(private val client: ApiClient) {
    val projectGit = ProjectGitApi(client)
    fun list(server: String, token: String, projectId: String): List<TaskGroup> {
        val result = client.getJson(server, "/task-groups?projectId=${projectId.urlEncode()}", token).getJSONArray("groups")
        return (0 until result.length()).map { TaskGroup.parse(result.getJSONObject(it)) }
    }
    fun get(server: String, token: String, id: String): TaskGroup = TaskGroup.parse(client.getJson(server, "/task-groups/${id.urlEncode()}", token))
    fun create(server: String, token: String, body: JSONObject): TaskGroup = TaskGroup.parse(client.postJson(server, "/task-groups", body, token, readTimeoutSeconds = 120))
    fun start(server: String, token: String, id: String, slot: Int): TaskGroup = TaskGroup.parse(client.postJson(server, "/task-groups/${id.urlEncode()}/candidates/$slot/start", JSONObject(), token, readTimeoutSeconds = 120))
    fun select(server: String, token: String, id: String, slot: Int): TaskGroup = TaskGroup.parse(client.postJson(server, "/task-groups/${id.urlEncode()}/select", JSONObject().put("slot", slot), token))
    fun merge(server: String, token: String, id: String, operation: String): TaskGroup = TaskGroup.parse(client.postJson(server, "/task-groups/${id.urlEncode()}/merge", JSONObject().put("operationId", operation), token, readTimeoutSeconds = 190))
    fun handoffSession(server: String, token: String, id: String, body: JSONObject): TaskGroup = TaskGroup.parse(client.postJson(server, "/task-groups/from-session/${id.urlEncode()}/handoffs", body, token, readTimeoutSeconds = 120))
    fun handoff(server: String, token: String, id: String, body: JSONObject): TaskGroup = TaskGroup.parse(client.postJson(server, "/task-groups/${id.urlEncode()}/handoffs", body, token, readTimeoutSeconds = 120))
}
