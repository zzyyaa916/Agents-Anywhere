package com.agentsanywhere.app.ui.screens.home

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.pager.HorizontalPager
import androidx.compose.foundation.pager.rememberPagerState
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.Alignment
import kotlinx.coroutines.launch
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
internal fun TaskBoard(controller: ForkController, close: () -> Unit, openSession: (String) -> Unit, openGroup: (String, String) -> Unit) {
    BackHandler(onBack = close)
    var project by rememberSaveable { mutableStateOf<String?>(null) }
    var runtime by rememberSaveable { mutableStateOf<String?>(null) }
    var board by remember(controller.scopeKey, project, runtime) { mutableStateOf<JSONObject?>(null) }
    var error by remember { mutableStateOf("") }
    LaunchedEffect(controller.scopeKey, project, runtime) {
        while (true) {
            controller.board(project, runtime).onSuccess { board = it; error = "" }
                .onFailure { error = it.message.orEmpty() }
            delay(5000)
        }
    }

    val scope = rememberCoroutineScope()
    var opening by remember { mutableStateOf(false) }
    var groupError by remember { mutableStateOf(false) }
    Column(Modifier.fillMaxSize().padding(horizontal = 12.dp)) {
        Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()), verticalAlignment = Alignment.CenterVertically) {
            Text("看板", style = MaterialTheme.typography.titleLarge, modifier = Modifier.padding(end = 12.dp))
            board?.let { data ->
                val projects = data.getJSONObject("projects")
                val runtimes = data.getJSONArray("runtimes")
                BoardFilter("项目", project, projects.keys().asSequence().associateWith { projects.getString(it) }) { project = it }
                BoardFilter("运行时", runtime, (0 until runtimes.length()).map { runtimes.getString(it) }.associateWith { it }) { runtime = it }
            }
        }
        if (error.isNotEmpty()) Text("暂时无法更新看板，正在重试", color = MaterialTheme.colorScheme.error)
        if (groupError) Text("未能打开联立组，请重试", color = MaterialTheme.colorScheme.error)
        if (opening || (board == null && error.isEmpty())) LinearProgressIndicator(Modifier.fillMaxWidth())
        board?.let { data ->
            val columns = data.getJSONArray("columns")
            if (columns.length() == 0) {
                Text("暂无任务")
                return@let
            }
            val pager = rememberPagerState { columns.length() }
            BoxWithConstraints(Modifier.weight(1f).fillMaxWidth()) {
                val wide = maxWidth >= 720.dp
                val pageWidth = if (wide) (maxWidth - 12.dp) / 2 else maxWidth
                Column(Modifier.fillMaxSize()) {
                    Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        repeat(columns.length()) { i ->
                            val col = columns.getJSONObject(i)
                            FilterChip(selected = i == pager.currentPage || (wide && i == pager.currentPage + 1),
                                onClick = { scope.launch { pager.animateScrollToPage(i) } },
                                label = { Text(col.getString("label") + " " + col.getJSONArray("cards").length()) })
                        }
                    }
                    HorizontalPager(state = pager, pageSpacing = 12.dp,
                        pageSize = androidx.compose.foundation.pager.PageSize.Fixed(pageWidth),
                        modifier = Modifier.fillMaxWidth().weight(1f)) { i ->
                        val col = columns.getJSONObject(i)
                        val cards = col.getJSONArray("cards")
                        LazyColumn(Modifier.fillMaxSize(), verticalArrangement = Arrangement.spacedBy(8.dp),
                            contentPadding = PaddingValues(vertical = 8.dp)) {
                            item { Text(col.getString("label") + " · " + col.getInt("sessions") + " 会话 · " + col.getInt("groups") + " 组") }
                            items(cards.length(), key = { index -> cards.getJSONObject(index).getString("id") }) { index ->
                                val card = cards.getJSONObject(index)
                                val ids = card.getJSONArray("runtimes")
                                OutlinedCard(onClick = {
                                    if (!card.isNull("sessionId")) openSession(card.getString("sessionId"))
                                    else if (!opening && card.optString("kind") == "groups") {
                                        opening = true
                                        groupError = false
                                        scope.launch {
                                            try {
                                                controller.taskGroups.get(card.getString("id"))
                                                    .onSuccess { openGroup(it.projectId, it.id) }
                                                    .onFailure { groupError = true }
                                            } finally { opening = false }
                                        }
                                    }
                                }, modifier = Modifier.fillMaxWidth()) {
                                    Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                                        Text(card.getString("title"), style = MaterialTheme.typography.titleMedium, maxLines = 3, overflow = TextOverflow.Ellipsis)
                                        Text(listOf(card.getString("project"), (0 until ids.length()).joinToString { ids.getString(it) },
                                            card.optString("lastActivityAt").takeUnless { it == "null" } ?: "—").joinToString(" · "),
                                            style = MaterialTheme.typography.bodySmall)
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}
