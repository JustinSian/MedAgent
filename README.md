# MedAgent · 药店处方预审与协作平台

[![Checks](https://github.com/JustinSian/MedAgent/actions/workflows/ci.yml/badge.svg)](https://github.com/JustinSian/MedAgent/actions/workflows/ci.yml)
![Python 3.11](https://img.shields.io/badge/Python-3.11-3776ab)
![FastAPI](https://img.shields.io/badge/FastAPI-009688)
![LangGraph](https://img.shields.io/badge/LangGraph-1c3c3c)
![Docker Compose](https://img.shields.io/badge/Docker-Compose-2496ed)

一张资料不全的处方从门店送到药师手里，谁来补充、哪条规则触发了提示、上一次处理到了哪里？MedAgent 把这些信息放在同一张处方里。店员录入和补充资料，Agent 查找依据、整理缺项并起草反馈，药师核对后决定下一步。

[快速启动](#快速启动) · [体验一次复核](#体验一次复核) · [切换模型](#切换模型) · [实现思路](#实现思路) · [部署与配置](DEPLOY.md) · [自动化测试](#自动化测试)

![MedAgent 首页与协作流程入口](docs/screens/site.png)

> **仅供工程演示。** 仓库内的 6 张处方为合成案例，8 份文档共 42 个章节均为自编教学材料。规则和文本未经临床验证。请勿上传真实患者资料，也不要将结果用于诊断、用药或调配。

## 快速启动

### Docker Compose

安装 Git、Docker 和 Compose v2.24 或更新版本。首次构建需要联网下载基础镜像和依赖。默认运行模式无需 API Key、GPU 或本地模型。

```bash
git clone https://github.com/JustinSian/MedAgent.git
cd MedAgent
docker compose up --build -d
```

访问 [http://127.0.0.1:8096](http://127.0.0.1:8096/)，也可用 [健康检查](http://127.0.0.1:8096/health) 确认服务和资料库已就绪。用 `docker compose logs -f desk` 查看启动日志，`docker compose down` 停止服务并保留数据卷。

### 本地 Python 3.11

从上面的仓库克隆并进入 `MedAgent` 后执行以下命令。前端静态文件随 FastAPI 提供，无需单独构建。

```bash
python -m venv .venv
# Windows PowerShell
.venv\Scripts\Activate.ps1
# macOS / Linux 改用 source .venv/bin/activate

python -m pip install -r requirements-desk.txt
python scripts/demo.py
```

Windows 安装依赖后也可双击 [start-demo.cmd](start-demo.cmd)。端口已被占用时，使用 `python scripts/demo.py --port 8097`。

## 体验一次复核

在首页点「开始体验」，以药师身份模拟登录。第一次使用可在工作台选择「跟随向导」。

| 想了解什么 | 在页面上这样操作 | 可以观察到什么 |
| --- | --- | --- |
| Agent 如何拆任务 | 打开 **RX-1026**，点击「综合查证」，展开回答的执行详情 | 核对规则、比对引文、检查缺项、起草反馈。草稿保留在本页，未向任何人发送 |
| 引用能否复查 | 提问「第一种药的瘀斑和出血相关说明在哪一段」，点击引文 | 定位到教学摘录 `#21826`。再用「按描述查找」查看召回与排序 |
| 谁能改变处方状态 | 在 **RX-1024** 填写原因并退回，切换店员补全模拟过敏史，再切回药师 | 系统重新预审，旧版资料和本次处理意见留在「流转记录」 |
| 如何排查失败 | 打开「质量看板 → Agent 运行」，选择一条记录 | 查看工具耗时、引用、规划模型、Token 用量、降级状态与追踪编号 |

![RX-1026 的工具计划、规则提示与引文定位](docs/screens/planner.png)

<details>
<summary>查看岗位工作台、说明书查证、运行看板与手机界面</summary>

![药师工作台](docs/screens/home.png)
![按描述检索并定位引用](docs/screens/retrieval.png)
![当前空间的 Agent 执行统计](docs/screens/monitor.png)

<img src="docs/screens/site-390.png" alt="移动端导航" width="300">
<img src="docs/screens/reader-chat-mobile.png" alt="移动端章节问答" width="300">

</details>

## 切换模型

沿用 [ResearchScout](https://github.com/JustinSian/ResearchScout) 的服务端模型清单设计。部署者配置可用模型，药师点击「审方助手」右上角的模型名即可切换。输入框草稿和当前对话会保留。刷新页面或切换身份后恢复部署默认值。

| 模式 | 配置方法 |
| --- | --- |
| 本地规则 | 默认开启。可以直接演示查证、工具编排和人工复核 |
| Ollama | 在本机启动 Ollama 并准备模型，设置 `MED_OLLAMA_MODEL`，可选 `MED_OLLAMA_EMBED` |
| OpenAI | `MED_ENABLE_MODEL=1` 并设置 `MED_OPENAI_MODEL` 和 `MED_OPENAI_KEY` |
| DeepSeek | `MED_ENABLE_MODEL=1` 并设置 `MED_DEEPSEEK_MODEL` 和 `MED_DEEPSEEK_KEY` |
| 兼容接口 | `MED_ENABLE_MODEL=1` 并设置 `MED_COMPATIBLE_BASE_URL`、`MED_COMPATIBLE_MODEL`、`MED_COMPATIBLE_KEY` |

复制 [.env.example](.env.example) 为 `.env`，按需启用一个或多个模型。Docker 执行 `docker compose up -d --build --force-recreate`，本地执行 `python scripts/demo.py --env-file .env`。详细示例见 [模型配置与部署说明](DEPLOY.md)。

![演示配置下的模型选择窗口](docs/screens/model-options.png)

模型负责规划只读工具，简单问题可直接走本地路由。选择远程服务后，网页会提示本轮问题可能外发并产生费用。服务端不会自动附加整张处方、备注或历史对话。请只使用合成问题。**默认安装只显示本地规则**，上图展示配置多种服务后的菜单。

## 实现思路

```mermaid
flowchart LR
    A[店员提交或补充] --> B[LangGraph 规则预审]
    B --> C[待复核]
    C --> D[药师提问]
    D --> E[本地路由或模型规划]
    E --> F[参数校验与步骤编排]
    F --> G[只读工具和单品检索]
    G --> H[引文、缺项与草稿]
    H --> I{药师处理}
    C --> I
    I -->|退回| A
    I -->|需进一步处理| J[记录转交]
    I -->|常规且资料齐备| K[复核归档]
```

- **两条独立的图。** [预审图](app/desk/review.py) 解析处方、执行规则并核对证据，异常时交由人工处理。[问答图](app/desk/assistant.py) 根据问题挑选工具。模型一次最多提议四个动作，服务端校验范围、去重并补齐依赖。比如起草反馈前要先检查规则与缺项。
- **引文可定位。** [检索模块](app/desk/retrieval.py) 先限定药品，再以 BM25 召回，可选本机向量排序与 RRF 融合。缺少原文匹配时不会仅凭向量相似度引用。空章节、残缺内容和只提到同方药名的情况会单独标注。
- **写操作可追踪。** [状态存储](app/desk/store.py) 校验角色、当前状态和版本。重复请求复用回执，过期写入返回 `409`。模型调用期间不持有 SQLite 写事务。存在风险或缺项时禁止常规归档。
- **可解释的降级。** 模型超时、返回非法计划或遗漏明确任务时，回退到本地规则或要求澄清。[运行统计](app/desk/telemetry.py) 记录路由、步骤结果、耗时与已知用量。步骤成功率衡量程序执行情况，不能据此推断医学准确率。

## 自动化测试

```bash
python -m pip install -r requirements-test.txt
python -m pytest -q
python -m playwright install chromium
python tests/browser_flow.py
python tests/browser_flow.py --providers
python tests/browser_flow.py --showcase
python tests/browser_flow.py --private
```

[CI](.github/workflows/ci.yml) 分别检查 Python 与浏览器流程、容器构建和样例处方读取。远程供应商测试使用模拟响应，不需要付费密钥。本机已备好 Ollama 模型时还可运行 `python tests/browser_flow.py --local`。

[教学库生成脚本](scripts/build_demo.py) 可以把同一批自编材料重建到新文件，例如 `python scripts/build_demo.py --output runtime/teaching.db`。测试会逐表对比重建结果与仓库里的 `data/med.db`。

## 适用范围

当前交付为单实例演示，默认只监听本机。面向访客演示可选择 `showcase` 限定预设输入。`private` 可用于两个岗位共享的内部演练。接入真实业务前仍需独立身份与权限管理、经授权且可追溯的资料、专业验证和数据治理。详见 [部署边界与排错](DEPLOY.md)。
