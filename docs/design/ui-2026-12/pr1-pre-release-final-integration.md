# 当前集成记录（R1存储待审，非整轮最终验收）

## 作者与分支

目标接管75daca22afbd47c958e8fc73a27041fb821395a7；共同祖先aa5d04b32db6741d3da94973e184c4e561ac3b3d。
Claude前端c69b6847d890af7143e28c4a9b32f04f52e27afb、设计/证据7df6c83c及72571b56，完整merge于852b6b04707dd2ee81ad345659141d65fca8bb39。无冲突，未使用ours/theirs，未删除前端分支。
逐项检查两个语言文件：差异仅移除旧自动重置五项固定阈值文案、增加autoRules；D1窗口更新时间/来源字段保留。合入时前端产品6个文件与Claude分支逐字一致；后续仅草稿处理组件有Codex补修。

Codex未参与原始前端产品文件编写，可审核c69b6847的6个文件：字段与批准契约一致、0值正确、滑块范围/步长正确、单通道保存队列防请求乱序、失败回滚、文案只描述配置条件、手动消费保留。真实联调是自测，不冒充第三方对Codex后端的独立审核。
Claude应复审Codex后端/Connector/测试及PR-1～PR-5；双方共同编写的任何后续文件须另找非作者。后续联调发现D2A-FE-1并由Codex最小补修，codex-auto-reset-settings.tsx已成为共同作者文件，须交其他非作者AI审查。原始审查发现项及边界以pr1-auto-reset-sliders-codex-review.md为准。Git Author保留原zzyyaa916及Co-Authored-By Claude标记。

## 审查批准状态

总指挥已认可R1完成定义；再次明确“继续由总指挥审阅，暂不批准”存储方案。因此没有创建R1表、schema或v2_73，没有启用新任务完成协议；不将R1关单或转后续版本。技术正文见pr1-pre-release-r1-storage-review.md。其他整改已继续。

## PR问题对照

- PR-1：候选复用普通会话error/recovery投影；活动候选优先，停止错误不能压过其他真实执行/有效恢复；真实合并/冲突优先级不变。映射在final-plan，PG/HTTP专项及五视口脚本另存独立前缀。
- PR-2：新严格脚本参考Claude严格版，入口缺失断言失败；左右键/鼠标/焦点/65%/折叠恢复/窄屏/关闭重开均真实断言，负测退出1为预期结果。历史v4不改。文件系统读目录/读文件由本地替代，非真实Connector E2E。
- PR-3：新增web-evidence-correction.json，原web-full为单文件，真正全量为web-suite；原始日志、环境和哈希不改。更正不改变原696全量通过结论。
- PR-4：供应商HTTP rate_limit.*_window.reset_at是绝对epoch秒，usage_protocol仅乘1000，没有按设备clock推导；标记provider来源，Server按自身毫秒时间比较，先额度后时间，0小时仍要求未来有效时间。无来源旧端安全拒绝自动消费。ageSeconds单调采集年龄/broker首次传输/Server RPC上界/120秒继续保留。
- PR-5：两处import排序修复；两处catch-pass保留原行为，用局部S110解释：可选卡读取失败不得吞正常用量；消费异常保留未知回执禁止重复扣款。不增加敏感日志，不全局禁用规则。四项历史ruff定位以Claude原日志为准。

## D2-A与限制

真实用户JSON偏好持久化，字段autoConsumeResetCredit、autoResetWeeklyRemainingPercent 0..10默认1、autoResetMinHoursUntilWeeklyReset 0..120默认48。严格整数，null/bool/字符串/NaN/Infinity/越界拒绝；旧配置缺字段默认，新字段不被旧端部分保存清除，关闭保留阈值；行锁合并并发保存。API局部校验响应不回显非法值，避免NaN导致错误响应序列化失败。

执行端捕获turn开始前后同一原生账号，读数及消费时核对当前账号、同一turn活动、状态running。Server另核对所有者、账号映射、runtime、会话与active_run及原生绑定；只在线或自动恢复开关不算运行。缺证明、外部IPC/无法绑定账号的后台turn安全不自动消费，不强制升级旧端。
额度耗尽先终止turn会使活动证明消失，可能错过自动消费；未获批准扩大至暂停等待恢复，故不扩大。需总指挥后续明确是否调整此范围。

同卡按账号加PG事务锁，自动/手动不同请求键也不会重复扣；结果未知回执保留，自动成功后旧快照不再触发。仅确认reset发成功通知，手动功能不改。可选读取失败、超时和不明结果不暴露凭据。

滑块真实配置链路GET/PATCH/刷新/重新登录使用真实HTTP和PG；无真实Codex账号，测试Server仅替代重置卡库存读取。失败保存一例注入503。无真实生产扣卡，不能宣称真实供应商核销端到端通过。

## 原始日志的受控审核

历史3份原始字节仍存在，SHA与原登记一致，脱敏副本准确仅替换各1个setup token；验证脚本与输出使用新前缀。token已于2026-12-05 13:30:17 UTC之前全部过期。
专用/var/tmp/aa-pre-release-final-log-audit，仅复制这3份已过期日志；ai-claude目录r-x、文件r--，其他用户无权限；原private-raw目录权限未放宽。可由独立审核者运行codex-pre-release-final-redaction-verify.py重新核验。不声称Claude已做此轮独立核验。受控副本需保留至复审后，由持有者移除ACL和副本；不得在Git提交原token。

## 当前交付边界

本文件随施工补充真实结果，不将进行中、失败、旧源码结果登记为最终通过。R1待审批，故统一最终源码尚未形成；所有checkpoint/interim日志明确不是包含R1的最终整包验收。真实2.8.0客户端尚无运行验收；协议兼容测试不能替代它。广州部署、桌面块7、Android均未启动。
