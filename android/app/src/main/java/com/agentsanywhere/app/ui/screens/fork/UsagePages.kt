package com.agentsanywhere.app.ui.screens.fork

import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.pager.HorizontalPager
import androidx.compose.foundation.pager.rememberPagerState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.horizontalScroll
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import com.agentsanywhere.app.feature.fork.ForkController
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import org.json.JSONObject

internal fun costLines(data: JSONObject?, loading: Boolean = false): List<String> {
    if (loading) return listOf("加载中…")
    if (data == null) return listOf("统计暂不可用")
    val total = data.optJSONObject("totals")
    if (total?.optInt("units") == 0) return listOf("暂无消耗记录")
    val rows = mutableListOf("Token 消耗：${total?.optLong("tokens")}", "按价目表估算：${if(total?.isNull("cost") != false) "价格未配置" else total.optString("cost") + " " + data.optString("currency")}")
    if ((total?.optLong("unpricedTokens") ?: 0) > 0) rows.add("未定价 Token：${total?.optLong("unpricedTokens")}")
    for ((key, title) in listOf("byAI" to "按 AI", "byProject" to "按项目", "categories" to "审核开销")) {
        rows.add(title)
        val values = data.optJSONArray(key)
        for (i in 0 until (values?.length() ?: 0)) {
            val row = values!!.getJSONObject(i)
            val label = when(row.optString("key")) { "review" -> "审核闭环"; "ordinary" -> "普通消耗"; else -> row.optString("label", row.optString("key")) }
            rows.add("$label：${row.optLong("tokens")} · ${if(row.isNull("cost")) "价格未配置" else row.optString("cost")}")
        }
    }
    return rows
}

internal fun costCsv(data: JSONObject): String {
    fun quote(raw: String): String = "\"" + raw.replace("\"", "\"\"") + "\""
    val lines = mutableListOf("dimension,key,tokens,estimated_cost,currency")
    for (key in listOf("byDay", "byAI", "byProject", "categories")) {
        val rows = data.optJSONArray(key)
        for(i in 0 until (rows?.length() ?: 0)) {
            val row = rows!!.getJSONObject(i)
            val raw = row.optString("key")
            val safe = if(raw.firstOrNull() in listOf('=', '+', '-', '@')) "'$raw" else raw
            lines.add(listOf(key, safe, row.optLong("tokens").toString(), if(row.isNull("cost")) "" else row.optString("cost"), data.optString("currency")).joinToString(",") { quote(it) })
        }
    }
    return lines.joinToString("\r\n")
}

@Composable
internal fun UsagePages(controller: ForkController, quotaRefresh: @Composable () -> Unit, first: @Composable () -> Unit) {
    val pager = rememberPagerState(pageCount = { 2 })
    val scope = rememberCoroutineScope()
    var range by rememberSaveable { mutableStateOf("7d") }
    var data by remember(controller.scopeKey, range) { mutableStateOf<JSONObject?>(null) }
    var loading by remember(controller.scopeKey, range) { mutableStateOf(true) }
    var balances by remember(controller.scopeKey) { mutableStateOf<JSONObject?>(null) }
    var exporting by remember { mutableStateOf("") }
    var error by remember { mutableStateOf("") }
    val context = LocalContext.current
    val export = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument("text/csv")) { uri ->
        if(uri != null) runCatching { context.contentResolver.openOutputStream(uri)?.use { it.write(exporting.toByteArray(Charsets.UTF_8)) } }.onFailure { error = "CSV 保存失败" }
    }
    LaunchedEffect(controller.scopeKey, range) {
        while(true) {
            controller.costStats(range).onSuccess { data = it; loading = false }.onFailure { data = null; loading = false }
            controller.dshBalances().onSuccess { balances = it }.onFailure { balances = null }
            delay(60000)
        }
    }
    Column(Modifier.fillMaxSize()) {
        TabRow(selectedTabIndex = pager.currentPage) {
            listOf("额度与余额", "成本").forEachIndexed { index, label ->
                Tab(selected = pager.currentPage == index,
                    onClick = { scope.launch { pager.animateScrollToPage(index) } }, text = { Text(label) })
            }
        }
        HorizontalPager(state = pager, modifier = Modifier.fillMaxWidth().weight(1f)) { page ->
            Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(vertical = 16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                if(page == 0) {
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.End) { quotaRefresh() }
                    first()
                    Text("DeepSeek Harness 余额")
                    val rows = balances?.optJSONArray("balances")
                    if(rows == null || rows.length() == 0) Text("未知 · 暂无可读取账户")
                    for(i in 0 until (rows?.length() ?: 0)) {
                        val row = rows!!.getJSONObject(i)
                        val values = row.optJSONArray("balances")
                        Text(row.optString("runtimeId") + " · " + when(row.optString("status")) {
                            "insufficient" -> "余额不足 · " + (0 until (values?.length() ?: 0)).joinToString(" / ") { n -> val b = values!!.getJSONObject(n); b.optString("total") + " " + b.optString("currency") }
                            "available" -> (0 until (values?.length() ?: 0)).joinToString(" / ") { n -> val b = values!!.getJSONObject(n); b.optString("total") + " " + b.optString("currency") }
                            else -> "未知"
                        })
                    }
                } else {
                    Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        for ((key, label) in listOf("today" to "今天", "7d" to "近 7 天", "30d" to "近 30 天", "month" to "本月")) {
                            FilterChip(selected = range == key, onClick = { range = key }, label = { Text(label) })
                        }
                    }
                    Text("按价目表估算，非官方账单")
                    costLines(data, loading).forEach { Text(it) }
                    TextButton(enabled = data != null, onClick = { exporting = "\uFEFF" + costCsv(data!!); export.launch("aa-estimated-costs.csv") }) { Text("导出 CSV") }
                    if(error.isNotEmpty()) Text(error)
                }
            }
        }
    }
}
