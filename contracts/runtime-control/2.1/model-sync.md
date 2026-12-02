# 会话模型显示

selections.model 表示 Connector 已确认的用户选择，下一轮从持久化选择读取。metadata.modelSelectionMismatch 为布尔值，表示最近一次原生模型观测与已确认选择不一致。只带活动状态的通知不能改变该事实。三端在不一致时显示「模型未同步」，一致时显示选择。未知模型的旧服务端继续按原有方式显示。
