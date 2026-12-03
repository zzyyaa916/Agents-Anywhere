package com.agentsanywhere.app.api

import org.json.JSONArray
import org.json.JSONObject

data class DiffAnchor(val path: String, val side: String, val line: Int, val originalLine: String, val fingerprint: String, val base: String) {
    fun json(): JSONObject = JSONObject().put("path", path).put("side", side).put("line", line).put("originalLine", originalLine).put("fingerprint", fingerprint).put("base", base)
    companion object {
        fun parse(value: JSONObject) = DiffAnchor(value.getString("path"), value.getString("side"), value.getInt("line"), value.getString("originalLine"), value.getString("fingerprint"), value.getString("base"))
    }
}
data class InlineDraft(val id: String, val anchor: DiffAnchor, val body: String) {
    fun json(): JSONObject = JSONObject().put("id", id).put("anchor", anchor.json()).put("body", body)
}
data class InlineDiffRow(val text: String, val anchor: DiffAnchor?)
data class InlineDiffFile(val path: String, val patch: String, val lines: List<DiffAnchor>, val rows: List<InlineDiffRow>)
data class InlineView(val available: Boolean, val deliveryAvailable: Boolean, val reason: String?, val files: List<InlineDiffFile>, val batches: List<JSONObject>) {
    companion object {
        fun parse(value: JSONObject): InlineView {
            val files = value.getJSONObject("diff").getJSONArray("files")
            val batches = value.getJSONArray("batches")
            return InlineView(value.getBoolean("available"), value.getBoolean("deliveryAvailable"), value.optString("reason").takeUnless { it == "null" || it.isBlank() },
                (0 until files.length()).map { i -> val file = files.getJSONObject(i); val lines = file.getJSONArray("lines"); val rows = file.getJSONArray("rows")
                    InlineDiffFile(file.getString("path"), file.getString("patch"), (0 until lines.length()).map { DiffAnchor.parse(lines.getJSONObject(it)) }, (0 until rows.length()).map { val row = rows.getJSONObject(it); InlineDiffRow(row.getString("text"), row.optJSONObject("anchor")?.let(DiffAnchor::parse)) }) },
                (0 until batches.length()).map { batches.getJSONObject(it) })
        }
    }
}
class InlineCommentsApi(private val client: ApiClient) {
    private fun path(id: String) = "/sessions/${id.urlEncode()}"
    fun view(server: String, token: String, id: String) = InlineView.parse(client.getJson(server, "${path(id)}/inline-comments", token))
    fun prepare(server: String, token: String, id: String, request: JSONObject) = client.postJson(server, "${path(id)}/inline-comments/prepare", request, token, readTimeoutSeconds = 190).getJSONObject("feedback")
    fun send(server: String, token: String, id: String, feedback: JSONObject) = client.postJson(server, "${path(id)}/review-feedback", feedback, token, readTimeoutSeconds = 190)
}
