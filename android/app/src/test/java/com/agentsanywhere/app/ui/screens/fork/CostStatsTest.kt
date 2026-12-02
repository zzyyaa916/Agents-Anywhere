package com.agentsanywhere.app.ui.screens.fork
import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
@RunWith(RobolectricTestRunner::class)
@org.robolectric.annotation.Config(sdk = [34])
class CostStatsTest {
 @Test fun emptyStatsAndMissingPriceAreSafe() {
  assertEquals(listOf("暂无消耗记录"),costLines(JSONObject("""{"totals":{"units":0}}""")))
  assertTrue(costLines(JSONObject("""{"totals":{"units":1,"tokens":12,"cost":null}}""")).any{it.contains("价格未配置")})
 }
 @Test fun csvEscapesProjectFormula() {
  val data=JSONObject("""{"currency":"USD","byProject":[{"key":"=1+1","tokens":5,"cost":null}]}""")
  assertTrue(costCsv(data).contains("'=1+1"))
 }
}
