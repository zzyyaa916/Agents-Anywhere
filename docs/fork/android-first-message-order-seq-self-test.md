# Android 首条消息序号修复自测

分支 `fix/android/first-message-order-seq`，直接基于 `6753cfda91646bdd8c1792b492265f5f4fa69589`。日期 2026-12-01。未合并、未升版、未发版；与 Git 基础修复分开交验。

移植官方 `8daae6ffd103fc7047bb51fb05f03ece1cd1a5e1`（#639）的 Android diff，保留 fork `794bde3008dbd6192b5d7d7fbc4d6683b4d06538` 的占位排序逻辑。生产源码仅涉及 Android，不改变 Server/Connector orderSeq 语义。

- SessionsApi：显式 0 保留，缺失/null 使用 `MISSING_ORDER_SEQ = -1`。
- Timeline 投影所有已知顺序判断使用 `hasOrderSeq()`（>=0）。
- loadOlderMessages 仅在 beforeOrderSeq <=0 时停止，允许从 1 翻到 0。
- 保留官方 `TimelineZeroOrderSeqTest` 三例；新增真实 API JSON 解析及 beforeOrderSeq=1 请求测试。
- 新增 `ZeroOrderSeqForkInteractionTest`：空会话占位为 0，先收到回复再收到用户回显 0，按 source.clientMessageId 置换，重复回显不重复、用户不沉底；相同序号但不同 clientMessageId 不移除本地占位。原 fork OptimisticMessageOrderTest 三例保留。

环境：ARM64 Linux / JDK 17 / Android API 36；官方 AAPT2 临时 QEMU 适配，无 Gradle 配置改动。`./gradlew :app:compileDebugKotlin :app:testDebugUnitTest --no-daemon` 通过，203 测试通过、0 失败、0 跳过。

基准对照：独立 6753 检出注入相同 5 个回归后，203 项中原有 198 项通过、新增 5 项均失败：三个官方零序号排序用例失败，fork 组合回显得到 `[reply, echo]` 而非 `[echo, reply]`，解析得到 `[0,0,0]` 而非 `[0,-1,-1]`。基准只注入测试，官方测试中的常量替换成字面量 -1，使其在旧源码上可编译，不改生产代码；完成后移除临时测试。修复分支 203 项全通过。移除注入测试后，干净 6753 再跑原有 198 项全通过。

未决：未在真实 Android 设备手动验 UI；iOS、真实 Windows 不属于此 Android 源码修复范围且未验。此记录不是九项整包回归报告，不作 bug 清零结论。
