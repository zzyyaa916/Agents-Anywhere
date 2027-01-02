@file:OptIn(androidx.compose.foundation.layout.ExperimentalLayoutApi::class, androidx.compose.material3.ExperimentalMaterial3Api::class)
package com.agentsanywhere.app.nativeui

import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.*
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.agentsanywhere.app.R
import com.agentsanywhere.app.api.*
import kotlinx.coroutines.*
import org.json.JSONArray
import org.json.JSONObject

import com.agentsanywhere.app.feature.fork.*
import java.util.Locale
import java.math.BigDecimal
import java.time.Instant
import java.util.UUID

internal fun claudeUpdate(windows:List<UsageWindow>):String {
    val last=windows.maxByOrNull { runCatching { Instant.parse(it.receivedAt) }.getOrDefault(Instant.MIN) }
    return (last?.receivedAt?.let { it.localTime()+uiText(" 更新") } ?: uiText("更新时间未知")) +
        if(last?.source=="probe") uiText(" · 探针") else uiText(" · 缓存")
}
internal fun balance(rows:List<J>): BigDecimal? {
    val seen=mutableSetOf<String>()
    return rows.filter { it.s("status")!="unknown" && (it.s("accountKey").isEmpty() || seen.add(it.s("accountKey"))) }
        .flatMap { it.rows("balances") }.filter { it.s("currency")=="CNY" }
        .mapNotNull { it.s("total").toBigDecimalOrNull() }.reduceOrNull(BigDecimal::add)
}
private fun J.amount()=s("cost").replace(",","").removePrefix("¥").removePrefix("$").toBigDecimalOrNull()
private fun BigDecimal.money(currency:String)=(if(currency=="USD") "$" else "¥")+String.format(Locale.US,"%,.2f",this)
private fun Long.counted()=String.format(Locale.US,"%,d",this)
internal fun costCsv(report:J):String = buildString {
    append(bilingual("\uFEFF分组,名称,Token,成本,货币,未计价Token\r\n","\uFEFFGroup,Name,Tokens,Cost,Currency,Unpriced tokens\r\n"))
    for ((key,group) in listOf("byAI" to "AI","byProject" to uiText("项目"),"categories" to uiText("分类"),"totals" to uiText("总计"))) {
        val list=if(key=="totals") listOfNotNull(report.optJSONObject(key)) else report.rows(key)
        list.forEach {
            val cells=listOf(group,it.s("label","key"),it.s("tokens"),it.s("cost"),report.s("currency"),it.s("unpricedTokens"))
            append(cells.joinToString(",") { v ->
                val prefix=if(v.trimStart().firstOrNull() in listOf('=','+','-','@')) "'" else ""
                "\""+prefix+v.replace("\"","\"\"")+"\""
            }+"\r\n")
        }
    }
}
@Composable internal fun Usage() {
    var tab by rememberSaveable { mutableIntStateOf(0) }
    var range by rememberSaveable { mutableIntStateOf(1) }
    Page {
        Row(verticalAlignment=Alignment.CenterVertically) {
            Box(Modifier.weight(1f)){Note(if(tab==0)uiText("各 AI 当前剩余额度") else uiText("按价目表估算，非官方账单"))}
            Segments(listOf(uiText("额度"),uiText("成本")),tab){tab=it}
        }
        if(tab==0) {
            Quota()
        } else {
            val stats=load("/cost-stats?range="+if(range==0)"7d" else "30d")
            val ctx=LocalContext.current
            var snapshot by remember { mutableStateOf<String?>(null) }
            val save=actions()
            val export=rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument("text/csv")) { uri ->
                val text=snapshot
                if(uri!=null && text!=null) save.run { withContext(Dispatchers.IO) {
                    checkNotNull(ctx.contentResolver.openOutputStream(uri)).bufferedWriter().use { it.write(text) }
                } }
                snapshot=null
            }
            Row(Modifier.fillMaxWidth(),horizontalArrangement=Arrangement.SpaceBetween,verticalAlignment=Alignment.CenterVertically) {
                Segments(listOf(uiText("近 7 天"),uiText("近 30 天")),range){range=it}
                Act(uiText("导出 CSV"),enabled=stats.data!=null) {
                    snapshot=costCsv(stats.data!!)
                    export.launch("AA-cost-"+(if(range==0)"7" else "30")+".csv")
                }
            }
            Feedback(save)
            Status(stats)
            stats.data?.let { CostCards(it) }
        }
    }
}
@Composable internal fun CostCards(report:J) {
    val unit=report.s("currency").ifEmpty{"CNY"}
    val total=report.optJSONObject("totals") ?: J()
    val review=report.rows("categories").find { it.s("key")=="review" }
    Row(horizontalArrangement=Arrangement.spacedBy(8.dp)) {
        Panel(Modifier.weight(1f)) {
            Note(uiText("估算总成本（")+(if(unit=="CNY")uiText("人民币") else unit)+"）")
            Heading(total.amount()?.money(unit) ?: uiText("不可估算"),size=20)
        }
        Panel(Modifier.weight(1f)) {
            Note(uiText("审核闭环成本"))
            Heading(review?.amount()?.money(unit) ?: "—",size=20)
        }
    }
    Panel {
        Note(uiText("Token 总量"))
        Heading(total.optLong("tokens").counted(),size=20)
        if(total.optLong("unpricedTokens")>0) Note(uiText("部分 Token 价格未配置"),red)
    }
    if(report.s("exchangeRate").isNotBlank() && report.s("priceCurrency")!=unit)
        Note(uiText("汇率：1 ")+report.s("priceCurrency")+" = ¥"+report.s("exchangeRate")+" · "+report.s("exchangeRateSource").ifBlank{uiText("服务端配置的汇率")})
    for ((index,title) in listOf(uiText("按 AI"),uiText("按项目"),uiText("按 AI 的 token 用量")).withIndex()) {
        val rows=report.rows(if(index==1)"byProject" else "byAI")
        fun value(r:J)=if(index==2) r.optLong("tokens").toDouble() else r.amount()?.toDouble() ?: 0.0
        val max=rows.maxOfOrNull(::value)?.takeIf { it>0 } ?: 1.0
        Panel {
            Heading(title)
            if(rows.isEmpty()) Note(uiText("暂无数据"))
            rows.forEach { r ->
                val key=r.s("key")
                Row(verticalAlignment=Alignment.CenterVertically,horizontalArrangement=Arrangement.spacedBy(6.dp)) {
                    if(index!=1) Mark(key,19)
                    Text(if(index==1)r.s("label","key") else aiName(key),Modifier.weight(1f),maxLines=2,overflow=TextOverflow.Ellipsis)
                    Note(if(index==2)r.optLong("tokens").counted() else r.amount()?.money(unit) ?: uiText("价格未配置"))
                }
                Meter((value(r)/max).toFloat())
                if(index==1) Note(r.optLong("tokens").counted()+" tokens")
            }
            if(index==2) for(ai in listOf("Codex","Claude Code","DeepSeek Harness"))
                if(rows.none { aiName(it.s("key"))==ai }) Note(ai+uiText(" 在此期间没有上报用量"))
        }
    }
}
internal fun quotaWindowName(kind:String,scope:String?):String {
    val name=when(kind.lowercase()){
        "five_hour","5h" -> uiText("5 小时")
        "weekly","weekly_scoped","seven_day","seven_days","week","7d" -> bilingual("7天","7 days")
        "daily","day","1d" -> bilingual("1天","1 day")
        "monthly","month" -> bilingual("每月","Monthly")
        else -> bilingual("额度周期","Quota window")
    }
    return if(scope.isNullOrBlank()) name else "$name · $scope"
}

@Composable private fun Quota() {
    val quota=load("/account-usage")
    val cache=quota.data?.let { UsageCache.parse(it) }
    val action=actions()
    var cooldown by rememberSaveable { mutableLongStateOf(0L) }
    LaunchedEffect(cooldown) {
        if(cooldown>0) { delay((cooldown-System.currentTimeMillis()).coerceAtLeast(1));cooldown=0 }
    }
    val status=cache?.refresh?.status
    val delayMs=remember(quota.data){
        runCatching { Instant.parse(cache?.refresh?.nextAllowedAt).toEpochMilli()-Instant.parse(cache?.serverTime).toEpochMilli() }.getOrDefault(0L)
    }
    var blocked by remember(quota.data){mutableStateOf(status in setOf("offline","retry","circuit") && delayMs>0)}
    LaunchedEffect(quota.data) {
        if(blocked){delay(delayMs);blocked=false}
        if(status=="running"){delay(4000);quota.refresh()}
    }
    val label=when {
        action.busy || status=="running" -> uiText("请求中…")
        blocked && status=="circuit" -> uiText("今日探针已熔断，明日恢复")
        blocked || cooldown>0 -> uiText("稍后重试")
        else -> uiText("刷新")
    }
    Panel {
        Row(verticalAlignment=Alignment.CenterVertically) {
            Heading(uiText("剩余额度"),Modifier.weight(1f))
            Act(label,enabled=label==uiText("刷新")) {
                action.run {
                    try { call("/account-usage/refresh","POST",J()); quota.refresh() }
                    catch(e:ApiException) { if(e.statusCode==429) cooldown=System.currentTimeMillis()+30000;throw e }
                }
            }
        }
        Feedback(action)
        Status(quota)
        cache?.accounts?.forEach { account ->
            Row(verticalAlignment=Alignment.CenterVertically,horizontalArrangement=Arrangement.spacedBy(6.dp)) {
                Mark(account.runtime)
                Heading(aiName(account.runtime))
                Note(account.label)
            }
            if(account.errorCode!=null) Note(when {
                account.errorCode.contains("expired",true) -> uiText("额度采集的登录令牌已过期")
                account.errorCode.contains("auth",true) -> uiText("未登录")
                else -> uiText("额度读取失败，请检查连接器")
            },red)
            account.windows.forEach { w ->
                val percent=w.remaining.toInt()
                Row {
                    Text(quotaWindowName(w.kind,w.model),Modifier.weight(1f))
                    Note(bilingual("剩余 $percent%","$percent% left"))
                }
                Meter((w.remaining/100).toFloat(),when { percent<10->red;percent<30->Color(0xffda930d);else->green })
                w.resetsAt?.let { Note(uiText("重置时间：")+it.localTime()) }
                if(w.receivedAt!=null) Note(claudeUpdate(listOf(w)))
            }
            if(account.windows.isEmpty()) Note(uiText("暂无额度数据"))
        }
        if(cache?.accounts?.any { it.runtime=="claude_code" || it.runtime=="claude" } == true) {
            val context=LocalContext.current
            val browser=androidx.compose.ui.platform.LocalUriHandler.current
            Note(uiText("Claude 免费重置需在官方用量页核对账号并确认，重置后 Claude Code 同步生效。"))
            Act(uiText("打开 Claude 用量页")) {
                runCatching { browser.openUri("https://claude.ai/settings/usage") }
                    .onFailure { android.widget.Toast.makeText(context,"claude.ai/settings/usage",android.widget.Toast.LENGTH_LONG).show() }
            }
        }
        cache?.unavailable?.forEach { Note(aiName(it)+uiText(" · 读不到（未登录或设备离线）")) }
    }
    val amounts=load("/dsh-balances")
    val force=actions()
    Panel {
        Row(horizontalArrangement=Arrangement.spacedBy(6.dp)) {
            Mark("dsh"); Heading(uiText("DeepSeek Harness 余额"))
        }
        Status(amounts)
        val rows=amounts.data?.rows("balances").orEmpty()
        val sum=balance(rows)
        Heading(sum?.money("CNY") ?: "—",size=26)
        if(sum!=null) {
            if(sum<BigDecimal.TEN) Note(uiText("余额不足"),red) else Note(uiText("正常"),green)
        } else Note(uiText("暂无人民币余额数据"))
        rows.map { it.s("checkedAt") }.filter(String::isNotEmpty).maxOrNull()?.let { Note(uiText("余额检查时间：")+it.localTime()) }
        Act(uiText("重新读取"),enabled=!force.busy){ force.run { amounts.data=call("/dsh-balances?force=true","GET",J()) } }
        Feedback(force)
    }
    ResetCards(quota)
    AutoReset()
}
@Composable private fun ResetCards(quota:Resource) {
    val path="/quota/codex/reset-credits"
    val cards=load(path)
    val a=actions()
    var chosen by remember { mutableStateOf<J?>(null) }
    var result by remember { mutableStateOf("") }
    Panel {
        Heading(uiText("Codex 重置卡"))
        Status(cards)
        val groups=cards.data?.rows("accounts").orEmpty().filter { it.s("status")=="available" }.flatMap { account ->
            account.rows("credits").filter { c -> c.s("id").isNotBlank() && c.s("status")=="available" &&
                runCatching { Instant.parse(c.s("expiresAt")).isAfter(Instant.now()) }.getOrDefault(false) }
                .map { account.s("accountKey") to it }
        }.groupBy { it.first to it.second.s("expiresAt").localTime().take(5) }
        if(groups.isEmpty() && cards.data!=null) Note(uiText("暂无可用重置卡"))
        groups.forEach { (group,list) ->
            val source=cards.data?.rows("accounts")?.find {it.s("accountKey")==group.first}
            Note("Codex · "+group.first.take(8)+when {
                source?.optBoolean("executionConfirmed")==true -> uiText(" · 已核实当前任务的执行账号")
                source?.optBoolean("resetThresholdReached")==true -> uiText(" · 已达到重置条件，请核对账号")
                source?.optBoolean("usageIdentityConfirmed")==true -> uiText(" · 已核对用量账号")
                else -> uiText(" · 请核对用量账号")
            })
            Act(group.second+uiText(" 到期 · ")+list.size+uiText(" 张 · 使用"),enabled=!a.busy){
                chosen=obj("accountKey" to group.first,"creditId" to list.first().second.s("id"),"idempotencyKey" to UUID.randomUUID().toString())
            }
        }
        if(result.isNotBlank()) Note(result)
        Feedback(a)
    }
    chosen?.let { body -> Confirm(uiText("使用重置卡"),"Codex · "+body.s("accountKey").take(8)+"\n"+uiText("将消耗一张 Codex 重置卡，是否继续？"),{chosen=null}){
        a.run {
            val response=call("$path/consume","POST",body)
            result=when(response.s("outcome")){
                "reset"->uiText("额度已重置")
                "nothing_to_reset"->uiText("当前无需重置")
                "already_used"->uiText("该重置卡已使用")
                "no_credit"->uiText("暂无可用重置卡")
                "unavailable"->uiText("重置卡暂不可用")
                else->uiText("结果待核查，请核对最新额度和重置卡状态")
            }
            cards.refresh();quota.refresh()
        }
    } }
}
