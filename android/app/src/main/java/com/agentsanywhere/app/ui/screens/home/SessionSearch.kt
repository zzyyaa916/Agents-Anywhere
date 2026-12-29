package com.agentsanywhere.app.ui.screens.home

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import com.agentsanywhere.app.model.AgentSession

@Composable
internal fun SessionSearch(
    sessions: List<AgentSession>,
    projects: Map<String, String>,
    close: () -> Unit,
    open: (AgentSession) -> Unit,
) {
    var query by rememberSaveable { mutableStateOf("") }
    val focus = remember { FocusRequester() }
    val results = remember(query, sessions, projects) {
        val needle = query.trim()
        sessions.filter {
            needle.isEmpty() || it.title.contains(needle, ignoreCase = true) ||
                it.runtimeLabel.contains(needle, ignoreCase = true) ||
                projects[it.projectId].orEmpty().contains(needle, ignoreCase = true)
        }
    }
    Dialog(onDismissRequest = close, properties = DialogProperties(usePlatformDefaultWidth = false, decorFitsSystemWindows = false)) {
        Surface(Modifier.fillMaxSize()) {
            Column(Modifier.fillMaxSize().safeDrawingPadding().imePadding().padding(horizontal = 12.dp)) {
                Row(Modifier.padding(vertical = 8.dp), verticalAlignment = Alignment.CenterVertically) {
                    OutlinedTextField(value = query, onValueChange = { query = it },
                        modifier = Modifier.weight(1f).focusRequester(focus),
                        singleLine = true, placeholder = { Text("会话标题、项目或 AI", maxLines = 1) })
                    TextButton(onClick = close) { Text("取消") }
                }
                Text("已加载的会话中找到 ${results.size} 条", style = MaterialTheme.typography.labelMedium)
                LazyColumn(Modifier.weight(1f)) {
                    items(results, key = { it.id }) { session ->
                        Column(Modifier.fillMaxWidth().clickable { close(); open(session) }.padding(vertical = 12.dp)) {
                            Text(session.title, style = MaterialTheme.typography.titleMedium, maxLines = 2, overflow = TextOverflow.Ellipsis)
                            Text(listOfNotNull(session.runtimeLabel, projects[session.projectId], if (session.archived) "已归档" else null)
                                .joinToString(" · "), style = MaterialTheme.typography.bodySmall, maxLines = 1, overflow = TextOverflow.Ellipsis)
                        }
                        HorizontalDivider()
                    }
                }
            }
            LaunchedEffect(Unit) { focus.requestFocus() }
        }
    }
}
