---
name: code-tutorial
description: Turn an unfamiliar codebase into a task-oriented tutorial you can actually work from — survey the repo, ask three questions, produce an outline, then write section by section. Use when the user says 给这个项目写份教程 / 写个代码库教程 / 新项目看不懂代码 / 新人接手 / 把公司代码写成文档, or points at a code root and asks how to understand it.
description_zh: "公司代码教程生成：普查代码库 → 三问确认 → 大纲 → 分段写 → 定点修订，产出一份能照着改代码的本地教程"
description_en: "Generate a task-oriented tutorial from an unfamiliar codebase: survey, ask, outline, write in segments, iterate per section"
version: 1.0.0
allowed-tools: Read,Grep,Glob,Bash,Write,Edit,Agent,AskUserQuestion,present_files
display_name: "公司代码教程"
display_name_en: "Code Tutorial"
visibility: "public"
---

# 公司代码教程

把一套看不懂的代码库，写成一份**能照着改代码**的教程。不是语言教材，不是架构综述，是"接到活之后翻到那一节就能动手"的手册。

## 何时用

- 用户给一个代码根目录，说"我看不懂这套代码，下周要改"
- 新人接手项目，需要一份可查阅的本地文档
- 已有一份薄提纲，需要扩写成能用的教程

**不适用**：写 API 文档、写设计文档、写交接邮件、只回答单个代码问题。

## 输入契约

| 必需 | 说明 |
|---|---|
| 代码根目录 | 绝对路径。**不能猜**，缺这条必须问 |
| 一句话目标 | 例："下周要改接口""要能看懂窗体""独立支撑一个项目" |

**不再追问**下面这些，走默认值：

- 交付目录 → `<根目录>/warbook/`
- 读者画像 → 零基础、有 Java 背景、要动手改代码
- 语言 / 篇幅 / 注释密度 → 见 `references/writing-rules.md`
- 产物清单 → 主教程 + 大纲，不额外产出第三份

用户若主动指定交付目录，以用户为准。

## 七个阶段（P0–P6）

每个阶段只做一件事。**P3 和 P4 的第一段要停下来等用户**，其余阶段连续执行，不要中途汇报进度。

### P0 定位（5 分钟）

1. `ls` 根目录，确认不是空目录、不是单一工程
2. 找 `profiles/` 里有没有匹配的技术栈：
   - 看到 `*.csproj` + `Presentation.F*` / `Server.S*` → `profiles/wbf-csharp.md`
   - 看到 `pom.xml` / `build.gradle` + `@RestController` → 需要 `java-spring`（尚无，走 P1 生成）
3. 没有 profile 就在 P1 里顺带生成一份，写完提示用户校验

### P1 普查（并行 3 路）

**先全量统计，再挑代表精读。顺序反了必然翻车**——用 3 个样本归纳"通用结构"，会被项目里的第 4 种形态推翻。

主线程先做全量统计（不读文件内容）：

```bash
# 工程清单（按构建文件）
find <root> \( -name "*.csproj" -o -name "pom.xml" -o -name "package.json" \) | wc -l

# 每个一级目录有多少文件（用文件数代表规模）
for d in <root>/*/; do echo "$(find "$d" -type f 2>/dev/null | wc -l)  $d"; done | sort -rn | head -10
```

⚠️ **不要用 `du` 统计体积**。Windows + Git Bash 下 `du` 对每个文件单独 stat，几十万文件要跑几分钟。文件数足够判断哪个目录是大头。

然后按**运行时形态**切三路，每路一个 `Explore` 子 agent（`subagent_type: Explore`）：

| 路 | 找什么 | 要求 |
|---|---|---|
| 1 入口层 | 有界面的、收请求的（窗体 / Controller / asmx / ApiEndpoint） | 清点数量、列代表路径、给入口类与方法名 + 行号 |
| 2 被调层 | 业务逻辑、数据访问、模型（Service / Dao / Model / dsxml） | 清点数量、挑 2 个代表走完一条数据流 |
| 3 基础设施 | 定时任务、消息、网关、插件、部署产物 | 宿主形态、轮询周期、配置文件位置 |

每个子 agent 的 prompt 必须包含：**输出 ≤ N 行、每条结论带 `文件:行号`、代码片段 ≤ 8 行、不要罗列文件清单**。

三路回来后，主线程做两件事：
- 核对数字（工程数、目录数）是否对得上
- **每一条要写进文档的 `文件:行号`，落笔前自己 `sed -n 'Np'` 打一遍**

⚠️ 子 agent 给的行号**不能直接抄**。实测跑一次，8 个行号里有 2 个是错的：一个差 5 行（方法起始 vs 方法体第二行），一个行号落在范围内但指向另一条语句。`refs` 只能查"行号是否越界"，查不出"这行是不是你说的那句"。

### P2 三问（调研后、写大纲前）

用**一次** `AskUserQuestion` 问三个，选项里带**具体工程名**（不是通用分类）：

1. **重点在哪几个工程/模块**（多选）——决定章节权重
2. **能否编译运行**——决定练习是上机还是纸面
3. **交付形态**——单份大文档 / 分段多份

不要问读者画像、篇幅、注释密度。这些有默认值，且问了也答不准。

**工程超过 4 个时**（选项上限是 4）：按「最近提交改动过 + 文件数最多」挑 4 个做选项，其余写进题干括号里（"另有 X/Y/Z 三个工程，不重点讲"）。不要合并成"其他"——那等于没问。

### P3 大纲（停下来等确认）

按 `references/outline-template.md` 写一份大纲，**单一文件**，放在 `<交付目录>/<项目名>-大纲.md`。

首页必须是**调研结论**，不是章节计划：工程清单、按运行时形态的分类表、每类代表路径、以及"我判断你最可能碰的是哪 3 类"。

章节表必须多一列 **档位**（`厚` / `薄` / `删`），判据见 `references/writing-rules.md`。

写完 `present_files` 呈现，明确问一句："档位和章节顺序对不对？"——**等回复再动笔。**

### P4 分段写

- 按**章**切段，不按知识点切
- 厚章 500–800 行；**薄章 200–300 行也正常**。行数是结果不是指标——薄章凑到 500 行必然注水
- 每段写完：落盘 → `python <skill>/scripts/doc_tool.py check <file>` → `present_files`
- **文档头写一行基线**：`> 基线：commit <hash>，另有 N 个文件未提交改动`。源码一改行号就漂，没有基线就无法判断该不该重跑 `refs`
- 全文写完后跑一次 `refs`，把所有越界行号修掉再交付
- **第一段写完停一次**，校准详略和风格；用户说继续后，后续段落**连着写完，不再逐段停**
- 追加内容用 `python <skill>/scripts/doc_tool.py append <file> <片段>`，不要手工拼接

### P5 修订

用户指某节"不行"，按 `references/review-loop.md` 执行：整节替换、先备份、给改动清单。

**不要问"哪里不行"**——按四类症状自己判断；判错了用改动清单暴露出来，一轮就能纠回。

### P6 代码改版后（增量维护）

文档交付后源码还会改。不要重写全书：

```
python <skill>/scripts/doc_tool.py update-plan <file> <代码根目录>   # 反查失效章节
python <skill>/scripts/doc_tool.py update-baseline <file> <新commit>  # 改完更新基线
```

`update-plan` 靠文档头的基线 commit 做 `git diff`，把改动的文件映射回引用它的章节。**没有基线就无法增量，只能整本重跑。**

## 十条硬规则

1. **普查优于抽样**：先数清有多少种形态，再挑代表。用 3 个样本推全局会被推翻。
2. **术语首次出现就地解释**：`签名`、`幂等`、`DLL`、`宿主`——不能假定 Java 背景能迁移。
3. **行号实测**：每个 `文件:行号` 都要打开确认。写"约第 xx 行"等于没写。
4. **量词必须数过**："这两句"就真的只有两句；写"三处改动"就要列出三处。数不清就不写数量。
5. **禁止省略号**：代码块里不许出现 `{ ... }`、`...`代表没写完的代码。要么写全，要么指向 `文件:行号`。
6. **精简只删废话**：删"解释语言本身"的句子，不删信息（表格、坑、验证方法）。用户说"太啰嗦"≠"内容太多"。
7. **表优先**：三样以上可对比的东西一律上表，不写成段落。
8. **每条结论有出处**：写不出 `文件:行号` 的结论，标 `未验证` 或者删掉。
   **推断类结论必须附验证方法**——"查询端不认识这个类型"是推断，"找一条 `bill_type='ykct'` 的记录点开看明细是否为空"才可执行。只标"按代码推断"不够，读者要知道怎么证实或推翻。
9. **不编平台行为**：框架内部实现看不到就写"源码不可见，按用法推断"，不要虚构。
10. **一次一件事**：P3 之前不写正文；大纲没确认不开分段；用户没喊停不要整章重写。

## 文件索引

| 需要什么 | 读哪个 |
|---|---|
| 章节怎么排、详略怎么定、代码怎么注 | `references/writing-rules.md` |
| 用户说"不行"之后怎么改 | `references/review-loop.md` |
| 大纲长什么样 | `references/outline-template.md` |
| 当前技术栈的专有知识 | `profiles/*.md` |
| 拼接、校验、备份、行号抽查、增量计划 | `scripts/doc_tool.py` |
| 改脚本后跑回归 | `scripts/selftest.py` |
| 一节"厚档"到底长什么样 | `examples/sample-section.md` |

## 反模式

看到这些苗头，立刻停手改做法：

- 读了 3 个工程就开始写"一个模块由 N 个文件组成" → 回去做全量统计
- 写正文时发现某节不知道该多厚 → 回大纲补档位，不要在正文里试长度
- 用户说"不满意"就整段删 → 先判断是哪类症状（太长 / 太短 / 看不懂 / 写错）
- 连续写了 2000 行还没让用户看过一个字 → 违反 P4 的第一段校准
