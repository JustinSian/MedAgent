# 部署与模型配置

[返回项目首页](README.md) · [环境变量模板](.env.example) · [模型注册表](app/desk/models.py) · [接口实现](app/desk/server.py)

## 选择运行方式

| `MED_MODE` | 使用场景 | 登录与空间 | 输入与模型 |
| --- | --- | --- | --- |
| `demo` | 本机完整体验 | 模拟登录，每个浏览器会话单独创建样例，可切换岗位 | 可填写合成资料，可选本机或远程模型 |
| `showcase` | 给访客演示固定案例 | 与普通演示空间隔离 | 限制预设处方、问题和处理意见，禁止远程规划 |
| `private` | 两个岗位联合演练 | 分别输入岗位口令，共享空白空间 | 店员先提交处方，药师再复核。可配置模型 |

默认只绑定 `127.0.0.1:8096`。安装步骤见 [快速启动](README.md#快速启动)。首次配置时，在项目根目录复制一份 `.env.example` 并命名为 `.env`。已有配置时请保留原文件。每项只保留一行，避免出现重复键。

```bash
# macOS / Linux
cp -n .env.example .env
```

```powershell
# Windows PowerShell
if (!(Test-Path .env)) { Copy-Item .env.example .env }
```

### Docker Compose

```bash
docker compose config --quiet
docker compose up -d --build --force-recreate
docker compose ps
```

`compose.yaml` 使用可选的 `env_file`。未创建 `.env` 也能启动，建议使用 Compose v2.24 或更高版本。修改配置后重新创建容器。不要把 `docker compose config` 的完整输出贴到工单中，它可能含有密钥。部署目录的 `.env` 仅存放本服务配置，避免宿主机导出的同名环境变量覆盖文件。

运行容器使用非 root 用户，根文件系统只读。运行库放在命名卷 `review-data` 的 `/srv/runtime/review.sqlite3`。默认启动一个 Uvicorn worker。若本机端口冲突，将 `compose.yaml` 中的绑定改成 `127.0.0.1:8097:8096`，从 8097 访问。

### Python

```bash
python scripts/demo.py --env-file .env --check
python scripts/demo.py --env-file .env
```

第一条命令仅校验配置并列出模式、默认编号与可选编号。它不测试供应商连通性或余额。第二条启动服务。脚本会忽略宿主机继承的 `MED_*`，只读取指定文件的同名前缀变量。直接运行 `python scripts/demo.py` 或双击 `start-demo.cmd` 时使用离线预设。

## 配置模型

### 远程规划

编辑 `.env`，启用所需的模型和相应密钥。以下是同时提供三类接口的模板。删除未使用的组，替换占位值，模型名以自己的账号或网关实际支持为准。

```dotenv
MED_MODE=demo
MED_ENABLE_MODEL=1
MED_DEFAULT_MODEL=rules

MED_OPENAI_MODEL=gpt-4.1-mini
MED_OPENAI_KEY=replace-me

MED_DEEPSEEK_MODEL=deepseek-flash
MED_DEEPSEEK_KEY=replace-me

MED_COMPATIBLE_BASE_URL=https://gateway.example/v1
MED_COMPATIBLE_MODEL=team/instruct
MED_COMPATIBLE_KEY=replace-me
```

- 内置编号为 `rules`、`openai`、`deepseek` 和 `compatible`。仅配置需要展示的服务。设置 `MED_ENABLE_MODEL=1` 后，至少要有一组完整的远程配置。占位密钥会被拒绝。
- 本项目使用 Chat Completions 的 `tools` / `tool_calls` 协议。OpenAI 路径为 `https://api.openai.com/v1/chat/completions`，DeepSeek 路径为 `https://api.deepseek.com/chat/completions`。参见 [OpenAI 工具调用](https://developers.openai.com/api/docs/guides/function-calling)、[Chat Completions 请求](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create) 和 [DeepSeek 工具调用](https://api-docs.deepseek.com/guides/tool_calls)。
- 自建网关须支持 HTTPS、Bearer 鉴权和工具调用。只填基地址，服务端追加 `/chat/completions`。不支持带查询参数、账号、密码、片段或重定向的地址。仅配置由部署者核实的服务，避免将密钥或问题发送到错误地址。
- 选择「药师 → RX-1026 → 审方助手右上角 → 模型」，确认后点击「综合查证」。展开回答查看模型提议和实际执行。明确的单项查询可能由本地规则直接完成。

### 同一服务配置多个模型

`MED_MODEL_PROFILES` 是单行 JSON 数组，最多 20 条。下面的清单会在现有选项外增加两个模型。确保开启了远程规划，并填入自己的模型与密钥。

```dotenv
MED_ENABLE_MODEL=1
MED_DEFAULT_MODEL=rules
MED_TEAM_KEY=replace-me
MED_MODEL_PROFILES='[{"id":"fast","label":"快速规划","provider":"compatible","model":"team/fast","base_url":"https://gateway.example/v1","key_env":"MED_TEAM_KEY"},{"id":"full","label":"完整规划","provider":"compatible","model":"team/full","base_url":"https://gateway.example/v1","key_env":"MED_TEAM_KEY"}]'
```

编号以小写字母开头，可含小写字母、数字、短横线或下划线，最多 32 个字符且不得重复。`key_env` 存放环境变量名，实际密钥单独保存。设置 `provider` 为 `openai` 或 `deepseek` 时省略 `base_url`，默认使用各自的密钥变量。`MED_DEFAULT_MODEL` 必须指向已启用的编号。

### 本机 Ollama

在宿主机运行 Ollama 并准备下列模型，使用 Python 方式启动。Windows 可在安装依赖与模型后直接运行 [start-agent.cmd](start-agent.cmd)。

```bash
ollama pull qwen2.5:1.5b
ollama pull nomic-embed-text
```

```dotenv
MED_MODE=demo
MED_ENABLE_MODEL=0
MED_OLLAMA_MODEL=qwen2.5:1.5b
MED_OLLAMA_EMBED=nomic-embed-text:latest
MED_DEFAULT_MODEL=local
```

聊天模型和向量模型可单独配置。前者参与审方工具规划，后者用于说明书「按描述查找」。只配置向量模型时请将默认编号设为 `rules`。程序只请求 `127.0.0.1:11434`，默认 Compose 容器内的回环地址无法指向宿主机 Ollama。容器部署建议使用内置规则或受信任的 HTTPS 接口。

## 数据、权限与费用

- 浏览器只上送模型编号。模型配置由服务端校验，药师能看到名称和供应商，网页不会收到密钥与网关地址。切换只影响当前页面后续提问，刷新或切换身份后恢复默认值。
- 外部规划会提交用户本轮输入、固定提示和工具定义，工具参数可能包含行数范围。系统不自动附带处方正文或历史问答。切换确认是网页提示，不能替代服务端访问控制。有权提问的 API 客户端可以直接指定已启用的模型。**不要把配有付费密钥的演示环境开放给匿名访客。**
- 在工作台中，合成处方、处理意见、审方问答和引用保存在运行库。运行看板另存步骤与用量摘要。服务商未返回 Token 时标为未知，多模型服务费用显示未计价，请以实际账单为准。
- 演示会话有效期 12 小时。退出后失去原空间访问权，后续创建演示空间时清理失效数据。`private` 的工作记录持续保留。原生运行库默认位于 `runtime/<模式>.sqlite3`，可用 `MED_DB` 指定路径。
- 内部演练需设置不同的 `MED_CLERK_PASSWORD` 和 `MED_PHARMACIST_PASSWORD`，每项至少 16 个字符。仅在 HTTPS 下开启 `MED_SECURE_COOKIE=1`。请勿将密钥放入 Git、聊天、截图或前端代码。

## 常见问题

| 现象 | 检查方法 |
| --- | --- |
| 只有「本地规则」 | 确认登录的是药师，并且启动时加载了 `.env`。用 `--check` 查看模型编号，修改后重启 |
| 服务拒绝启动 | 先检查重复编号、空密钥、默认编号和网关地址。`showcase` 需关闭远程规划并去掉远程清单 |
| 模型调用后出现降级 | 查看「质量看板 → Agent 运行」。确认端点、权限、网络和工具调用支持情况。超时、非工具响应及无效参数都会触发本地处理 |
| 处方无法归档 | 检查是否仍有风险或资料缺口。过期版本返回 `409`，刷新后核对最新记录 |
| 内部登录后队列为空 | `private` 从空空间开始。先用店员账号创建合成处方，再用药师账号复核 |

## 对外展示与生产边界

对访客演示时使用 `MED_MODE=showcase`、`MED_ENABLE_MODEL=0`、`MED_DEFAULT_MODEL=rules` 与空清单。使用 HTTPS 反向代理并保留原始 Host，在入口设置访问限制与限流。先核对健康检查，再验证模拟登录、退回、补充和历史记录。仅发布仓库不会启动网站。

此版本面向单实例工程演练。扩展到真实场景还需要个人身份与权限、工作空间隔离、资料授权与版本审核、专业人员验证、留存和删除策略、审计与恢复演练。多实例部署前应替换进程内限流和请求锁，并验证共享存储上的并发写入与重复推理控制。
