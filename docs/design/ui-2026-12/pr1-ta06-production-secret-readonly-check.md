# TA-06 正式 Server 签名密钥只读检查（Claude Code 准备，2026-12-08）

- 用途：判断正式 Server **实际运行进程**的 `AGENT_SERVER_SECRET` 是否独立于公开开发默认值。
- 执行人：**只能由具备合法权限的生产负责人执行**。Claude 没有广州正式 Server 的访问权限，本文件只是准备材料，未执行。
- 输出：只有三种之一：`安全` / `不安全` / `无法核实`。不输出密钥、长度、哈希或任何 JWT。
- 不做：不读取历史 JWT，不用它访问服务，不改密钥，不轮换，不重启，不使任何登录失效。

## 一、源码中的回退路径（已核实，`feat/pr1-final-claude` 4ef673f6 起）

| 位置 | 变量缺失时 | 变量为空串时 | 影响 |
|---|---|---|---|
| `server/agent_server/core/auth.py` `_secret()` | 回退公开值 `agent-server-dev-secret` | **空密钥签名**（新发现） | 用户 JWT、Connector 访问令牌签名与校验 |
| `server/agent_server/infra/repositories/email_accounts.py` `_code_hash` | 回退 `agent-server-dev-secret` | 空密钥 | 邮箱验证码哈希 |
| `server/agent_server/infra/secret_box.py` | 拒绝（要求 ≥32 位） | 拒绝 | 失败关闭，安全 |
| `server/agent_server/core/oauth_clients.py` | 功能禁用（要求 ≥32 位） | 禁用 | 失败关闭，安全 |
| `docker/docker-compose.fork.yml` | `${FORK_AUTH_SECRET:?}`：缺失则拒绝启动 | **空串可通过 `:?` 吗？** 不能，`:?` 对空串同样报错 | 安全 |
| `docker/docker-compose.postgres.yml` | 回退公开值 `change-me-before-production` | 同左 | 若正式环境用此文件部署则不安全 |
| `local-up.sh`、`desktop-local-up.sh` | 生成随机值；拒绝 <32 位与开发默认值 | 拒绝 | 仅本地 |

结论：只要正式部署走 `docker-compose.fork.yml` 且 `FORK_AUTH_SECRET` 已设置，配置层不会回退；但**进程层仍须核查**（容器可能由别的 compose 文件、手工 `docker run` 或 env_file 覆盖启动）。

## 二、只读布尔检查命令

在正式 Server 主机上，对**每一个**运行 Server 代码的容器（API 与 worker 各一次）执行。`<容器名>` 由生产负责人用 `docker ps` 自行确认。

```sh
docker exec -i <容器名> python3 -I - <<'PY'
import os, re
def verdict():
    try:
        cmd = open('/proc/1/cmdline', 'rb').read().replace(b'\0', b' ').decode('utf-8', 'replace')
        raw = open('/proc/1/environ', 'rb').read().split(b'\0')
    except OSError:
        return '无法核实'
    if not re.search(r'agent_server|uvicorn|gunicorn', cmd):
        return '无法核实'   # PID 1 不是 Server 进程，不能代表实际运行配置
    env = dict(item.split(b'=', 1) for item in raw if b'=' in item)
    value = env.get(b'AGENT_SERVER_SECRET')
    if value is None:
        return '不安全'     # 进程内会回退 agent-server-dev-secret
    if len(value) < 32 or value in {b'agent-server-dev-secret', b'change-me-before-production'}:
        return '不安全'
    return '安全'
print(verdict())
PY
```

说明：
- 脚本经 stdin 传入，密钥不出现在任何命令行、shell 历史或输出中；只读 `/proc/1`，不连接数据库、不访问网络。
- 读取的是**实际运行进程**的环境，而不是 compose 文件，因此能发现“配置写了但进程没拿到”或被覆盖的情况。
- 若容器内无 `python3`，结果记为`无法核实`，不要改用会打印变量的命令（如 `env`、`printenv`、`docker inspect`）。

## 三、结果登记

| 容器 | 结果 | 执行人 | 时间（UTC） |
|---|---|---|---|
| （待生产负责人填写） | | | |

- 全部为`安全`：TA-06 生产侧风险关闭条件满足（仍由非作者复核登记）。
- 任一`不安全`：停止，向用户报告；密钥更换会使全部现有会话失效，须用户批准后另行安排，Claude 不执行。
- 任一`无法核实`：保持 TA-06 未关闭。

## 四、产品加固建议（未实施，需批准）

`core/auth.py` 与 `email_accounts.py` 在非开发模式下，对缺失、空串、<32 位或公开默认值直接拒绝启动，与 `secret_box` 一致。这是产品源码改动，本轮按“不开新开发周期”未做。
