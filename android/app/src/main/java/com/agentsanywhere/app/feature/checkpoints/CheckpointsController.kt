package com.agentsanywhere.app.feature.checkpoints

import com.agentsanywhere.app.api.CheckpointsApi
import com.agentsanywhere.app.feature.auth.AuthSessionReader
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject

class CheckpointsController(private val api: CheckpointsApi, private val auth: AuthSessionReader) {
    val scopeKey: String get() = "${auth.readServerUrl()}:${auth.readUserId()}"
    private suspend fun <T> request(action: (String, String) -> T): Result<T> = withContext(Dispatchers.IO) {
        try {
            val server = auth.readServerUrl(); val token = auth.readAccessToken()
            check(server.isNotBlank() && token.isNotBlank()) { "请先登录" }
            val result = action(server, token)
            check(server == auth.readServerUrl() && token == auth.readAccessToken()) { "账号或服务已切换，请刷新" }
            Result.success(result)
        } catch (cancel: CancellationException) { throw cancel }
        catch (error: Exception) { Result.failure(error) }
    }
    suspend fun list(session: String) = request { s, t -> api.list(s, t, session) }
    suspend fun create(session: String, operation: String, name: String) = request { s, t -> api.create(s, t, session, operation, name) }
    suspend fun rename(session: String, id: String, name: String) = request { s, t -> api.rename(s, t, session, id, name) }
    suspend fun delete(session: String, id: String) = request { s, t -> api.delete(s, t, session, id) }
    suspend fun action(session: String, id: String, action: String, operation: String, target: JSONObject? = null) = request { s, t -> api.action(s, t, session, id, action, operation, target) }
}
