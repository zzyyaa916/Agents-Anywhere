# 临时委员会 1.0

用户鉴权 POST/GET /committees，GET /committees/{id}，POST /committees/{id}/messages。创建提供 connectorId、topic、members[2..3]（runtimeId、activity=silent|mentioned|active，默认mentioned）、maxRounds（未传时读取用户全局熔断阈值，1..20）。成员运行时实例不同。用户消息提供 operationId、content；发送一条用户消息即授权一个新的有界轮次组。创建议题没有显式 @ 时只提交给非静默成员，静默成员不会因建立议题而发言。

消息含 sender（user 或成员 runtimeId）、mentions（实际接收者 ID）、group、round、content；成员描述只含 runtimeId/runtime/name/activity，不含 connectorId 等路由字段；只有委员会记录进入 prompt，不调用其他会话查询接口。显式@单个成员覆盖积极参与；@all每人一次。静默只响应显式@。同轮每名成员最多一次；成员发言中的@只进入下一轮，下一轮被@者与积极参与成员取并集、每人最多一次，不得挤掉积极参与成员。达到组上限停止接力。新用户发言可以授权新组。未知投递结果不重发，用户可开始新组。

Connector RPC committee.members / committee.turn 只使用实例配置的模型连接进行无工具文本推理，tools=[]，不创建编码会话、不运行命令、不提供项目路径或历史；工具调用响应拒绝。原生账户模式缺少可用于该接口的模型连接时标不可用。模型连接使用既有 model_probe.probe_target 选址；密钥不回传服务端。

每次调用费用关联 committeeId、group、round、runtimeId、sender，与 loopId 同级关联，不伪造 usage/cost。成本分支未集成时返回原始 usage 与该形状的 usageLinks。汇总保留成员署名、各方观点、全体共同声明的共识与其余分歧，不自动转发或创建任务。

成员输出 JSON {content,mentions:[],agreements:[],disagreements:[]}。输出中的署名由平台覆盖。共识仅展示所有发言成员明确共同声明的内容；没有共同声明时明确显示尚未形成共识。

成员可附 connectorId 跨设备参与，未指定时继承创建请求的 connectorId。每个成员设备都独立验证用户所有权。成员显示别名或 runtimeId 使用@，所选runtimeId须互异以避免提及歧义。

每个轮次组在派发下一轮前重新读取全局阈值（5/10/20）；触达阈值且仍有点名目标时进入 `decision_required`，停止派发。用户发送新消息授权新的轮次组，轮数从零计数；显式 maxRounds 更小时先按它结束。
