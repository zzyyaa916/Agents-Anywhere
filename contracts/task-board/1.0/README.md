# 任务看板

GET /api/v2/task-groups/board 读取当前用户的会话清单和任务组。会话与 /sessions/list 的未归档集合逐 ID 对账，每个会话只出现一次。任务组单独计数。点击任务组优先打开选中候选，否则打开首个可见候选。每列分别返回会话数、组数与卡片。优先使用审核闭环的 reviewState，其次是会话 status；独立任务组使用 reviewState 或 phase。项目和运行时筛选在计数之前执行，空列保留。无会话的组只展示已有信息。

任务组 merge.status=blocked 映射到专用视图列 merge_blocked（合并受阻），与会话 status=blocked（受阻）分别计数；该列只是既有状态投影，不增加或修改底层状态机。
