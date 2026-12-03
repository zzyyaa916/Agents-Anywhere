package com.agentsanywhere.app.api

import org.json.JSONObject

data class ProjectGitStatus(val kind: String, val managed: Boolean, val enabled: Boolean, val eligible: Boolean, val needsBaseline: Boolean) {
    val label: String get() = (if (kind == "repository") "Git 仓库" else "普通文件夹") + (if (needsBaseline) " · 待确认基线" else "")
    companion object {
        fun parse(value: JSONObject): ProjectGitStatus {
            val kind = value.getString("kind")
            require(kind in setOf("repository", "folder"))
            return ProjectGitStatus(kind, value.getBoolean("managed"), value.getBoolean("enabled"), value.getBoolean("eligible"), value.getBoolean("needsBaseline"))
        }
    }
}

data class ProjectGitPreview(val purpose: String, val token: String, val files: List<String>, val excluded: List<String>) {
    companion object {
        fun parse(value: JSONObject): ProjectGitPreview {
            val purpose = value.getString("purpose")
            require(purpose in setOf("baseline", "accepted"))
            val token = value.getString("token")
            require(token.matches(Regex("[a-f0-9]{64}")))
            val files = value.getJSONArray("files")
            val excluded = value.getJSONArray("excluded")
            return ProjectGitPreview(purpose, token, (0 until files.length()).map { index ->
                val file = files.getJSONObject(index)
                "${file.getString("status")} ${file.getString("path")} · ${file.getLong("bytes")} B"
            }, (0 until excluded.length()).map(excluded::getString))
        }
    }
}

class ProjectGitApi(private val client: ApiClient) {
    fun status(server: String, token: String, project: String): ProjectGitStatus = ProjectGitStatus.parse(client.getJson(server, path(project), token))
    fun action(server: String, token: String, project: String, action: String, body: JSONObject): JSONObject {
        require(action in setOf("initialize", "settings", "preview", "archive"))
        return client.postJson(server, "${path(project)}/$action", body, token, readTimeoutSeconds = 190)
    }
    private fun path(project: String) = "/projects/${project.urlEncode()}/git"
}
