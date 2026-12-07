# Claude 58cbee09 桥接夹具缺陷修复

作者 Codex；原审核人 Claude Code。仅隔离实验，未正式产品接线。

源码 `14828075` 修复 B-CR-01（P3）：重置后由私有 worker 管道返回实际 epoch/nonce，控制器不再生成与 worker 不一致的身份。该管道不向 Server 或日志输出身份秘密。B-WS-02（P3）：正常连接结束使用 1000，异常保留 1011。

专项原实现 2 失败，修复后 4 通过、12 deselected（选择性运行，不是 skip）；包含真实未修改 CLI 的既有 WebSocket/新宿主专项，模型上游为隔离替身，并非真实 OAuth 或 Windows 桌面。命令、时间、退出码、源码差异及文件 SHA 在下列原始配对文件：

- `test-logs/codex-final-closeout-review-bridge-negative-v1.{json,log}`
- `test-logs/codex-final-closeout-review-bridge-fixed-v1.{json,log}`

B-WS-01 真实桌面帧类型仍待 Windows；未关闭原生传输、未扩大协议。修复交 Claude 原审核方复审，作者不宣称独立通过或关单。
