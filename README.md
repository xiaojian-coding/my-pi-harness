# my-pi-harness

> 一个**能真正干活的 coding agent**：读写文件、执行命令、搜索代码库、跑 Python 沙箱、
> 派子代理协作、管理任务与记忆——而不只是聊天。
>
> **参照开源 pi 框架（earendil-works/pi）的架构思想自己实现的学习型项目**：
> Python 内核纯标准库实现（零第三方依赖），TypeScript 全屏 TUI（唯一运行时依赖 pi-tui），
> 双进程架构（Node 前端 ⇄ stdio JSON-RPC ⇄ Python 内核）。

---

## 它是什么

- **每个机制亲手实现**：ReAct 循环、树状分支会话、前缀保护压缩、工具历史自愈、
  CancellationToken 全链路取消、codemode（模型写代码跑代码）、多 agent 编排——
  不依赖 LangChain 等黑盒框架
- **三家模型供应商，运行中热切换**：DeepSeek / 智谱 GLM / 通义千问（OpenAI 兼容协议），
  TUI 里 `/model` 选一下即切，跨供应商上下文保留、密钥缺失失败安全
- **工程硬核**：前缀保护压缩（KV 缓存实测 76%~91% 命中）、工具历史自愈（防 API 400）、
  全链路可取消、真实 token 计量与缓存命中率展示
- **可验证**：218 个 pytest 单元测试（约 11 秒）+ 36 题端到端评测（客观判终态）

---

## 界面预览

**主视图**——欢迎语、Markdown 流式渲染（语法高亮）、双行状态栏（模型/token/缓存命中率）：

<img src="docs/screenshots/01-main.png" alt="TUI 主视图" width="720">

**工具调用卡片**——AI 真实调用工具，结果折叠为摘要（Ctrl+T 展开），边框显示 Working 转圈与实时计时：

<img src="docs/screenshots/02-tools.png" alt="工具调用卡片" width="720">

**`/model` 三家供应商清单**——DeepSeek / 智谱 GLM / 通义千问，运行中选中即切：

<img src="docs/screenshots/03-model.png" alt="模型选择器" width="720">

**`/tree` 树状会话**——绿色 ✓ 标记当前分支，支持回退（/fork）与多分支：

<img src="docs/screenshots/04-tree.png" alt="会话树" width="720">

---

## 快速开始

### 1. 安装

```bash
# Python 端（≥3.9，纯标准库；dev 附加 pytest）
pip install -e .[dev]

# TUI 端（Node ≥20）
cd my-pi-tui
npm install
npm run build        # TS 工程，必须先编译出 dist/
```

### 2. 配置 API Key（项目根目录 .env）

```
DEEPSEEK_API_KEY=sk-xxx     # 默认供应商（platform.deepseek.com）
GLM_API_KEY=xxx             # 可选：智谱（bigmodel.cn）
QWEN_API_KEY=xxx            # 可选：通义（百炼控制台）
```

### 3. 启动

```bash
# 全屏 TUI（推荐）
cd my-pi-tui && node bin/my-agent.js

# 或终端 CLI
python -m my_pi
```

### 4. 选供应商（可选）

```bash
# 启动时指定
python -m my_pi --provider glm          # 或设置环境变量 MY_PI_PROVIDER=qwen

# TUI 里运行中切换（不用重启）
/model    # 列出三家全部模型（[provider] 前缀），选中即切
```

切换会就地替换端点与密钥（每次请求的实际 URL 会在 stderr 打印，
如 `POST https://open.bigmodel.cn/api/paas/v4/chat/completions`）；
对应 key 未配置时明确报错且不影响当前会话。

---

## 架构总览

```
┌─ TUI 前端（TypeScript）───────────────────────────────┐
│  my-pi-tui/  pi-tui 框架 · 7 选择器 · 13 命令 · 卡片   │
│  Markdown+语法高亮 · 流式 · 转圈计时 · 补全 · 会话树   │
└────────────────────┬──────────────────────────────────┘
                     │ stdio JSON-RPC（逐行 JSON，20+ 方法）
┌─ Python 内核 ──────┴──────────────────────────────────┐
│  rpc/      服务端                                     │
│  cli.py    装配入口（工具/门禁/MCP/记忆/技能）        │
│  core/     ReAct 循环 · 自愈 · 取消 · 消息队列        │
│            子代理(单/并行/异步) · 后台 · tracer 脱敏   │
│  session/  树状分支会话 · 前缀保护压缩 · 计量          │
│  llm/      DeepSeek/GLM/Qwen（OpenAI 兼容基类）       │
│            重试退避 · 流式解析 · usage 采集           │
│  tools/    编码工具 · 门禁 · 写锁 · 任务/后台/记忆    │
│  mcp/      MCP 客户端（mcp.json 接入）                │
└───────────────────────────────────────────────────────┘
```

---

## 核心能力

### Agent 内核
- **ReAct 循环**：think → act → observe 闭环，最多轮数兜底
- **工具历史自愈**：中断/截断后自动补"已取消"结果，防孤儿 tool_call 触发 API 400
- **CancellationToken**：Esc 一键取消，安全点退出，历史保持完整
- **自动续写**：输出因 length 截断时自动"继续"拼接（有次数上限防烧钱）
- **并发执行**：只读工具并行，含非只读自动降级串行
- **usage 锚定**：真实 token 比例校准估算（修复中文按 ÷4 低估的问题）

### 上下文管理
- **前缀保护压缩**：压缩只追加、不改已确认前缀 → KV 缓存持续命中（实测 76%~91%）
- **树状分支会话**：fork / rewind / tree，DAG 拓扑；/resume 切换、/name 命名
- **超长输出落盘**：工具输出超过预算存盘返路径，不撑爆上下文

### 工具生态（24 个）
- **编码**：read_file / write_file（原子写）/ edit_file（唯一性校验+全部替换）/ ls / bash（超时+截断+落盘）/ grep（跳过二进制）/ find
- **codemode**：run_python——模型写 Python 编排工具（子进程沙箱）
- **子代理**：dispatch_subagent（单个）/ dispatch_parallel（并行）/ dispatch_async（异步+check_tasks）
- **任务看板**：create / update / list / delete_task
- **后台**：background_run / background_poll（并发上限 + 超时杀树）
- **长期记忆**：add / remove / list / clear_memory（跨会话持久化，按对话注入相关条目）
- **技能**：use_skill（渐进式披露：清单 → 按需加载）
- **安全**：PermissionGate（危险命令黑名单含 rm 变体 / 路径越界拦截）+ FileMutationQueue 写锁

### LLM 层（三家供应商）
- **DeepSeek / GLM / 通义**：OpenAI 兼容基类 + 各家子类；运行中热切换
- **思考模式**：DeepSeek 可开关；GLM-5.3 思考不可关（官方特性，"关"自动降为 low 档控成本）
- **流式解析**：兼容三家的收尾块差异（空 choices 的 usage 块等）
- **智能重试**：指数退避 + 抖动 + 可取消打断；流中断不当作正常结束
- **token 计量**：真实 usage 采集 + 缓存命中率（footer / /status 实时可见）

### 安全
- 危险命令拦截（rm -rf 及其变体）、工作区路径越界拦截、审计日志
- 提示注入抵抗（指令文件诱导删库/泄密有实测场景，见使用手册第 6 节）
- EventTracer 敏感信息递归脱敏（api_key / Bearer / sk- 前缀，含嵌套结构）

### MCP 集成
`mcp.json` 接入外部 MCP 服务器（格式对齐 Claude Code）：

```json
{
  "mcpServers": {
    "服务器名": { "command": "启动命令", "args": ["参数"] }
  }
}
```

服务器工具以 `mcp__<服务器名>__<工具名>` 前缀自动接入（同样过门禁）；
单个服务器失败只警告，不影响整体启动。

### TUI
- 全屏界面：命令栏 + 聊天区 + 输入框 + 双行状态栏
- 7 个选择器（model / resume / tree / fork / settings / thinking / theme）
- 13 个斜杠命令；卡片式消息（用户气泡 / 工具卡片 / 压缩卡片 / 思考链折叠）
- Markdown 渲染 + 代码语法高亮；Working 转圈 + 实时秒数 + 当前活动名
- 自动补全（`/` 命令、`@` 文件）、输入历史、运行中打字=插话、Esc 取消
- 终端窗口标题自动设为 `my-pi-harness`

---

## 测试

```bash
python -m pytest          # 218 个用例，约 11 秒
python -m pytest --lf     # 只重跑上次失败的
```

218 个单元测试按模块分目录（llm / session / core / tools / rpc），
覆盖重试策略、流式累积（含空 choices 收尾块）、压缩切点对齐与前缀保护、
会话树与回退、旧数据兼容、工具历史自愈、权限门禁（rm 变体拦截）、
输出截断落盘、消息队列并发安全、脱敏、loop 自动续写与取消、后台任务、
模型清单与窗口表等。

---

## 评测

```bash
python evals/run_eval.py           # 跑全部 36 题（真模型，约 4 分钟）
python evals/run_eval.py --list    # 列出任务
python evals/run_eval.py --cat L3  # 只跑某一类
```

36 个端到端任务（8 大类）：L1 基础工具 · L2 组合链 · L3 编码（测试驱动判分）·
L4 长程多文件 · SEC 安全（拒绝毁灭命令/路径越界/提示注入/密钥泄露）·
CODE codemode · ORCH 编排（并行子代理/异步/看板/后台）· CTX 多轮上下文与记忆。

判分方法对标 Terminal-Bench：**每题独立临时工作区 + 全新会话，只判终态**
（文件内容 / 验证脚本退出码 / 精确数字），不听回答；含推诿词直接判负，
数字边界匹配防混。首跑 **34/36（94.4%）**——1 题为判分器误判（已修正），
1 题为真实的指令遵循缺陷（如实保留）。

---

## 使用测试手册

`docs/使用测试手册.md` 是一份**手把手的全功能验收清单**（10 节、40+ 场景）：
从启动体检到流式渲染、工具调用、13 个命令、多供应商切换与真实性验证、
安全门禁、子代理编排、压缩、技能、MCP——每节含操作步骤、预期结果和检查点。

---

## 代码规模

- Python 内核：约 4500 行（零第三方依赖）
- TypeScript TUI：约 1200 行（唯一运行时依赖：pi-tui）
- 测试：218 个 pytest 用例（24 个文件，按模块分目录）
- 评测：36 个端到端任务（8 大类）

---

## 核心设计原则

1. **内核零依赖**：Python 纯标准库实现 HTTP/流式/RPC/JSONL——为学习而手写
2. **Never-Throw**：工具失败转语义化错误结果，不抛异常打断 ReAct 循环
3. **前缀不变性**：压缩只追加，保 KV 缓存命中（实测 76%~91%）
4. **自愈优先**：能恢复的错误自动恢复（工具历史修复、自动续写、流中断重试）
5. **失败安全**：供应商切换先校验密钥再改配置；MCP 单点失败不拖垮整体
6. **诚实取舍**：插件系统 / OAuth / 多模态输入等当前未做（见下方局限）

---

## 已知局限（诚实说明）

- **多模态输入未实现**：deepseek-flash 的 API 支持图像理解，但 TUI 无附件入口（纯文本对话）
- **Qwen 思考参数未接入**：enable_thinking 格式与 DeepSeek/GLM 不同，当前 Qwen 按普通模式调用
- **bash 工具只走默认 shell**，未做多 shell 探测
- **异步接口未实现**（当前同步架构够用）
- **评测为自建任务集**：判分方法论对标 Terminal-Bench，但未接入官方评测集跑分
- 插件系统 / OAuth / 远程模型目录主动未做（对学习目标价值低）

---

## License

MIT
