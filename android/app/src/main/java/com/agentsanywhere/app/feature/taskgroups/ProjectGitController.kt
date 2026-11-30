package com.agentsanywhere.app.feature.taskgroups

import com.agentsanywhere.app.api.ProjectGitApi
import com.agentsanywhere.app.api.ProjectGitPreview
import com.agentsanywhere.app.api.ProjectGitStatus
import com.agentsanywhere.app.feature.auth.AuthSessionReader
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject

class ProjectGitController(private val api: ProjectGitApi, private val auth: AuthSessionReader) {
    val scopeKey: String get() = "${auth.readServerUrl()}:${auth.readUserId()}"
    private suspend fun <T> request(action: (String, String) -> T): Result<T> = withContext(Dispatchers.IO) {
        try {
            val server = auth.readServerUrl(); val token = auth.readAccessToken()
            check(server.isNotBlank() && token.isNotBlank()) { "请先登录" }
            val result = action(server, token)
            check(server == auth.readServerUrl() && token == auth.readAccessToken()) { "账号或服务已切换，请重试" }
            Result.success(result)
        } catch (cancel: CancellationException) { throw cancel }
        catch (failure: Exception) { Result.failure(failure) }
    }
    suspend fun status(project: String) = request { s, t -> api.status(s, t, project) }
    suspend fun initialize(project: String) = request { s, t -> ProjectGitStatus.parse(api.action(s, t, project, "initialize", JSONObject())) }
    suspend fun settings(project: String, enabled: Boolean) = request { s, t -> ProjectGitStatus.parse(api.action(s, t, project, "settings", JSONObject().put("enabled", enabled))) }
    suspend fun preview(project: String, purpose: String) = request { s, t -> ProjectGitPreview.parse(api.action(s, t, project, "preview", JSONObject().put("purpose", purpose))) }
    suspend fun archive(project: String, preview: ProjectGitPreview) = request { s, t -> api.action(s, t, project, "archive", JSONObject().put("purpose", preview.purpose).put("token", preview.token)) }
}
