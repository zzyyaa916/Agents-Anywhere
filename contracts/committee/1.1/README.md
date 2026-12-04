# 讨论成员配置 1.1（产品 2.9）

以 [API 契约](../../../docs/api/committee.md) 和
[UI 后端增量](../../../docs/api/ui-backend.md) 为准。

相对于 1.0，新增成员 model/effort/speakMode、成员 PATCH、projectId 与显式 skills。
静默成员从不发言；无点名时仅 active 发言；有点名时仅点名的非静默成员发言，
下一轮接力也不得越过用户点名集合。`activity` 保留兼容映射，但发言规则按 1.1 执行。
讨论加载设备上显式技能的说明文本，仍不授予工具权限，不读取其他会话，不带默认技能。
原生 OAuth 讨论参与与讨论附件尚未接通，不以假成功代替。
