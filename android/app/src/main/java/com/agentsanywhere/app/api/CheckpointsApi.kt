package com.agentsanywhere.app.api

import org.json.JSONObject

data class SessionCheckpoint(val id: String, val name: String, val createdAt: String, val bytes: Long, val orderSeq: Int?) {
    companion object {
        fun parse(value: JSONObject) = SessionCheckpoint(value.getString("id"), value.getString("name"), value.getString("createdAt"), value.getLong("bytes"), value.optJSONObject("position")?.getInt("orderSeq"))
    }
}
class CheckpointsApi(private val client: ApiClient) {
    private fun path(session: String) = "/sessions/${session.urlEncode()}/checkpoints"
    fun list(server: String, token: String, session: String): List<SessionCheckpoint> {
        val values = client.getJson(server, path(session), token).getJSONArray("checkpoints")
        return (0 until values.length()).map { SessionCheckpoint.parse(values.getJSONObject(it)) }
    }
    fun create(server: String, token: String, session: String, operation: String, name: String): JSONObject = client.postJson(server, path(session), JSONObject().put("operationId", operation).apply { if (name.isNotBlank()) put("name", name.trim()) }, token, readTimeoutSeconds = 190)
    fun rename(server: String, token: String, session: String, id: String, name: String): JSONObject = client.patchJson(server, "${path(session)}/${id.urlEncode()}", JSONObject().put("name", name), token)
    fun delete(server: String, token: String, session: String, id: String) { client.deleteJson(server, "${path(session)}/${id.urlEncode()}", token) }
    fun action(server: String, token: String, session: String, id: String, action: String, operation: String, target: JSONObject? = null): JSONObject {
        require(action in setOf("restore", "fork"))
        return client.postJson(server, "${path(session)}/${id.urlEncode()}/$action", JSONObject().put("operationId", operation).apply { if (target != null) put("target", target) }, token, readTimeoutSeconds = 190)
    }
}
