package com.agentsanywhere.app.ui.screens.home

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.agentsanywhere.app.feature.fork.ForkController
import kotlinx.coroutines.delay
import org.json.JSONObject

@Composable
private fun BoardFilter(label: String, value: String?, options: Map<String, String>, select: (String?) -> Unit) {
    var opened by remember { mutableStateOf(false) }
    Box {
        TextButton(onClick = { opened = true }) { Text("$label · " + (options[value] ?: "全部")) }
        DropdownMenu(expanded = opened, onDismissRequest = { opened = false }) {
            DropdownMenuItem(text = { Text("全部") }, onClick = { select(null); opened = false })
            options.forEach { (id, name) ->
                DropdownMenuItem(text = { Text(name) }, onClick = { select(id); opened = false })
            }
        }
    }
}

@Composable
internal fun TaskBoard(controller: ForkController, close: () -> Unit, openSession: (String) -> Unit) {
    BackHandler(onBack = close)
    var project by remember { mutableStateOf<String?>(null) }
    var runtime by remember { mutableStateOf<String?>(null) }
    var board by remember(controller.scopeKey, project, runtime) { mutableStateOf<JSONObject?>(null) }
    var error by remember { mutableStateOf("") }
    LaunchedEffect(controller.scopeKey, project, runtime) {
        while (true) {
            controller.board(project, runtime).onSuccess { board = it; error = "" }
                .onFailure { error = it.message.orEmpty() }
            delay(5000)
        }
    }
    Column(Modifier.fillMaxSize().statusBarsPadding().padding(12.dp)) {
        TextButton(onClick = close) { Text("返回") }
        Text("任务看板")
        if (error.isNotEmpty()) Text(error)
        board?.let { data ->
            val projects = data.getJSONObject("projects")
            val runtimes = data.getJSONArray("runtimes")
            Row {
                BoardFilter("项目", project, projects.keys().asSequence().associateWith { projects.getString(it) }) { project = it }
                BoardFilter("运行时", runtime, (0 until runtimes.length()).map { runtimes.getString(it) }.associateWith { it }) { runtime = it }
            }
            Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                val columns = data.getJSONArray("columns")
                repeat(columns.length()) { i ->
                    val col = columns.getJSONObject(i)
                    val cards = col.getJSONArray("cards")
                    Column(Modifier.width(228.dp).verticalScroll(rememberScrollState())) {
                        Text(col.getString("label") + "（" + col.getInt("sessions") + " 会话 · " + col.getInt("groups") + " 组）")
                        repeat(cards.length()) { j ->
                            val card = cards.getJSONObject(j)
                            val title = card.getString("title")
                            if (!card.isNull("sessionId")) {
                                TextButton(onClick = { openSession(card.getString("sessionId")) }) { Text(title) }
                            } else Text(title)
                            val ids = card.getJSONArray("runtimes")
                            Text(listOf(card.getString("project"), (0 until ids.length()).joinToString { ids.getString(it) },
                                card.optString("lastActivityAt").takeUnless { it == "null" } ?: "—").joinToString(" · "))
                        }
                    }
                }
            }
        }
    }
}
