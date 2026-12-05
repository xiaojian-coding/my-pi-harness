# Profile：WBF 平台 + C#（Wesun）

适用判据：目录里有 `*.csproj`，工程名形如 `Wesun.<客户>.M<模块>.Presentation.F<号>` 或 `Server.S<号>`。

本文件只记**这套栈特有的**知识。通用流程见 `SKILL.md`，通用写法见 `references/writing-rules.md`。

## 一、运行时形态 → 工程类型

| 形态 | 工程/产物 | 宿主 | 入口 |
|---|---|---|---|
| 有界面的 | `Wesun.*.Presentation.F*` | `WBF.Shell.exe` | `[ControllerExport]` + `IndexForView` |
| 收请求的 | `Wesun.*.Server.S*` | `WBF.MobileHosting.exe` | `[RemoteCall]` 方法，URL = `/api/{类全名}/{方法名}` |
| 定时跑的 | `WBF.IntfServiceV2`（调度器） | 自宿主（GUI/服务双形态） | `Program.cs` + `Timer` |
| 被加载的 | `SenderPlugins*`（发送器插件） | 被调度器反射加载 | 实现 `ISender.Send` |
| 收报文的 | `Inf-WebApp`（老）/ `*.IntfRecvService`（新） | IIS / Kestrel | `.asmx` / `MapPost` |

**PC 服务端和手持端共用同一个宿主**（`MobileHosting.exe`），差别在调用协议：PC 版方法无参、自己读 Body、返回 `ServiceResult`；手持版带参数、返回 `FailInfo`。

## 二、目录与文件角色

### 客户端 F 组件（13 个文件）

| 文件 | 作用 | Java 里对应 |
|---|---|---|
| `MainController.cs` | 入口 + 取数 + 保存，平台按功能号反射调用 | Controller |
| `FormMain.cs` | 界面事件 | Controller 里的方法 |
| `FormMain.Designer.cs` | 控件布局，**自动生成** | — |
| `DataSet/*.dsxml` | 字段清单 | DTO 定义 |
| `DataSet/*.Designer.cs` | dsxml 生成物 | Lombok 生成代码 |
| `SaveRule.xrule` | 声明式保存规则 | MyBatis 的 insert/update XML |
| `Const.cs` | SQL 字符串常量 | SQL 常量类 |
| `Configuration/Project.xml` | 声明组件类型 | — |

窗体类不止 `FormMain`：`FormEdit` 20 个、`FormModify` 14 个，另有 `FormExcel` / `FormLabel` / `FormQPR` / `FormClose` / `FormApprovalCdtn` / `FormSelectBatchNo` 等专用窗体。

### 服务端 S 组件

| 文件/目录 | 作用 |
|---|---|
| `BizCom.cs` | HTTP 入口，每个接口一个 `[RemoteCall]` 方法 |
| `LogicModule.cs` | 业务逻辑，方法名与接口同名 |
| `LogicSave.cs` | 保存逻辑，**多数是 27 行空壳** |
| `Dao/DaoT<表名>.cs` | 一张物理表一个，`Add/Edit/Delete/Select/IsExists` |
| `Model/*.cs` | 报文模型，纯属性堆砌，无任何 JSON 特性 |
| `DateSet/*.dsxml` | 服务端数据集（拼写不统一，有的写 `DataSet`） |
| `Helper/*.cs` | 一个接口一个静态校验类 |
| `Utils.cs` | `Util<T>` 泛型工具 |
| `Server.config` | 宿主目录下，按端口分块配 `SysNo` 和连接串 |

## 三、术语表

| 词 | 含义 |
|---|---|
| `cds_*Entity` | dsxml 生成的强类型实体，背后一张 `DataTable`，靠 `GetValue/SetValue` 读写 |
| `FetchData` | 客户端取数器：`InitSQL(sql,false)` → `Fetch()` → `SetData` → `Post()` |
| `ServerProxy` | 客户端调服务端的壳，按 `SaveRule.xrule` 生成 SQL |
| `xrule` | 声明式保存规则：`table idx` / `data_idx` / `pk_fields` / `other_fields` / `method` |
| `inf_list` | 接口路由表：`inf_no` / `processor` / `call_protocal` / `valid_tag` |
| `SysNo` | 客户系统号，**大小写敏感**，写错会变成 `where sys_no=''` 查不到数据 |
| `DS` 后缀 | `InsertByDs` / `UpdateByDs` 里的 DS = DataTable，即"按整表批量操作" |
| 档位 | 本 skill 的详略标记：厚 / 薄 / 删 |

## 四、命名解码

```
Wesun.<客户代号>.M<模块号>.Presentation.F<功能号>
Wesun.<客户代号>.M<模块号>.Server.S<服务号>
```

- `F` 后是**功能号**，挂菜单用；`S` 后是**服务序号**，不是接口编号
- `S3000xx` 多为接口接收组件；`S2000xx` 多为手持端服务端
- 客户代号不等于项目名（`HGYQ` = 湖北弧光，`QCMES` = 质量模块，`CSH` = 长盛）

**不要靠目录名判断工程类型**，看命名空间里的 `Presentation` / `Server`。

## 五、实测事实（可直接引用，附出处）

| 事实 | 出处 |
|---|---|
| 服务端全工程无事务，每条 Dao 调用独立提交 | `S300024` 搜 `Transaction/BeginTran/Commit` 零结果 |
| `BizCom` 无幂等判断，`msg_uid` 只做事后追溯 | `ProductionOrderInfo` 只校验 `data` 非空 |
| GUID 一律存 `varchar(40)`，全库 0 处 `uniqueidentifier` | dsxml 全量统计 |
| `dsxml` 字段数 ≠ 落库列数（58 vs 55） | `cds_DayPlanDetail` vs `DaoTA05_day_plan_detail.Add` |
| `xrule` 的 `method` 有 200+ 种，增删改只占 139 处 | 全库 xrule 统计 |
| `LogicUnit` 40 个里只有 1 个有真实逻辑 | 全库统计 |
| 调度器每 2 分钟扫 `TM02_intf_bill_master`，每次 2000 条 | `MqService.cs` |
| 发送器插件必须引用与宿主同一份 `Common.dll` | 否则静默标 `runtime_error` |

## 六、八类高频坑（写"注意什么"时优先选这些）

1. **行尾 / BOM 被破坏** —— diff 显示整个文件重写。批量改码用字节级读写（`newline=''` + 保留 BOM）
2. **视图没带新列** —— 界面列空白；`sp_refreshview` 对新增列无效，必须 `ALTER VIEW` 整份替换
3. **`sys_no` 不匹配** —— "数据明明有却查不到"
4. **改错数据库** —— DDL 加到 A 库，服务连的是 B 库；动手前先 `select db_name()`
5. **DLL 没覆盖 / 没重启** —— "文件在磁盘 ≠ 已编译"；验证：DLL 时间戳或搜 DLL 里的新字符串
6. **取不存在的列** —— 报"列不属于表 BaseEntity"
7. **两套同款代码只改一半** —— `F805102` / `F805201` 这类双份工程
8. **因为"数据全空"就断定"设计不存在"** —— 实际是条件过滤或没数据

## 七、写这套代码时的额外要求

- **查询必须带 `sys_no`**；字符串值一律 `QuotedStr()`，不能手写引号
- 日期区间用 `< 次日`，不要 `<= 当天`
- 客户端取"今天"用 `SysParams.Instance.loginInfo.LoginTime`，禁 `DateTime.Now`
- 保存前顺序固定：`Post()` → `CheckData()` → `MakeSaveData()` → `ServerProxy`
- **加一个要落库的字段要动四处**：物理表 / dsxml（+重生成 Designer.cs）/ Dao 列数组 / LogicModule 赋值
- 数据库两套：业务库 + 中间库 `WsIntfPlat`，日志表 `TF20_*` 在业务库

## 八、日志与排查入口

| 层 | 在哪看 |
|---|---|
| 接口入口 | `api_recv_history`（老链路）、`mq_recv_inbox` |
| 业务结果 | `TF20_sap_recv_log` / `TF20_sap_send_log`（含 `recv_body`、`handle_tag`、`handle_msg`） |
| 服务端异常 | 宿主 exe 目录 `Log\`（`WBF.LogService`） |
| 网关异常 | `.NET 8` 网关目录 `logs\yyyy-MM-dd.log`（NLog） |
| 现成监控 | `F20111R`（接收日志）、`F201117`（发送日志 + 重发） |

## 九、写作注意（这套栈的专有风险）

- **平台源码不在仓库里**（`FetchData` / `ServerProxy` / `ControllerBase` 都在 DLL 中）。凡涉及内部实现，写"按用法推断"，不要虚构参数含义
- **同一份 `Utils.cs` 被复制到 16 个组件**，报错文案可能已经不一致，不能假设"都一样"
- **`DateSet` / `DataSet` 两种拼写并存**，搜文件两种都要试
- **行号引用用源文件行号**（不是文档行号），源文件改版后失效——文档里凡引用行号的小节，重读时要抽查 2–3 处
