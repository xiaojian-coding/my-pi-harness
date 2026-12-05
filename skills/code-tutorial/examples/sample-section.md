# 样板：一节「厚档」长什么样

> **虚构项目，仅示范写法。** 代码是编的，路径是编的，但结构、注释密度、表格粒度、坑的写法都是可以直接照抄的。
>
> 这一节示范六件事：① 档位标注 ② 术语首次出现就地解释 ③ 四处改动的对照表 ④ 坑表 ⑤ 验证与回滚 ⑥ 自检。
> 真正的项目里，每个 `文件:行号` 都要换成实测值。

---

## 3.2 给订单同步加一个字段（`remark`）

> 【档位：厚】判据：读者会照着这一节改代码，改错了数据会静默丢字段。所以逐处给代码、给验证、给回滚。

### 是什么

需求一句话：ERP 传来的订单多了一个「备注」，要存进 `t_order.remark`，并能在列表里看到。

「加一个字段」听起来是一行 DDL，实际要动**四处**，漏一处就出问题——漏哪一处、出什么问题，见下面的对照表。

> 【术语首现】这一节会反复出现两个词，先定死：
> - **落库白名单**：写入数据库时，代码里显式列出的字段清单。**没列进去的字段，内存里赋值再对也进不了库。**
> - **游标表**：记录「上次同步到哪一条」的小表，靠它做增量拉取。Java 里常见写法是 `sync_cursor(table_name, last_id, updated_at)`。

### 为什么不能只改表

| 只改了 | 现象 | 什么时候发现 |
|---|---|---|
| 只加数据库列 | 界面上没有这一列 | 立刻，用户投诉 |
| 加了库列 + 实体字段 | 查出来是空的 | 立刻，但会误判成「ERP 没传」 |
| 加了库列 + 实体 + 查询 | 保存后还是空 | **不报错**，对数据才发现 |
| 四处都改 | 正常 | — |

第三行是这一节存在的理由：**没有异常、没有日志、接口返回成功**。

### 怎么用：四处改动

| # | 文件 | 改什么 | 漏了会怎样 |
|---|---|---|---|
| 1 | `db/migration/V12__add_remark.sql` | 加列 | 后面三处全报错 |
| 2 | `model/OrderEntity.java` | 加字段 + getter/setter | 编译不过 |
| 3 | `mapper/OrderMapper.xml` | 查询列 + 插入列 + 更新列 | **静默不落库** |
| 4 | `service/OrderSyncService.java` | 从报文取值、赋给实体 | 值一直是 null |

#### ① 数据库

```sql
-- db/migration/V12__add_remark.sql
ALTER TABLE t_order ADD remark NVARCHAR(200) NULL;
```

`NULL` 必须显式写。老数据没有这一列，加 `NOT NULL` 会让迁移直接失败。

#### ② 实体

```java
// model/OrderEntity.java:41
private String remark;

public String getRemark() { return remark; }
public void setRemark(String remark) { this.remark = remark; }
```

字段名必须和数据库列名一致（`remark`），不要写成 `orderRemark`——MyBatis 的自动映射按名字对，对不上就是 null，且不报错。

#### ③ Mapper：三处，不是一处

```xml
<!-- mapper/OrderMapper.xml:23  查询要带上，否则查出来是 null -->
<select id="selectById" resultType="OrderEntity">
    select id, order_no, customer_no, amount, remark
    from t_order where id = #{id}
</select>

<!-- mapper/OrderMapper.xml:57  插入要带上，否则新单没备注 -->
<insert id="insert">
    insert into t_order (id, order_no, customer_no, amount, remark)
    values (#{id}, #{orderNo}, #{customerNo}, #{amount}, #{remark})
</insert>

<!-- mapper/OrderMapper.xml:88  更新要带上，否则改备注无效 -->
<update id="updateById">
    update t_order
    set order_no = #{orderNo}, amount = #{amount}, remark = #{remark}
    where id = #{id}
</update>
```

**三处都要改。** 只改 `insert` 不改 `update`，会得到「新建时对、改一次就丢」的诡异现象。

> 【对照】这套写法等价于 C# 那边的 `Helper.UpdateByDs(new[]{"remark"}, ...)` —— 都是白名单：写谁更新谁。

#### ④ 业务层

```java
// service/OrderSyncService.java:88
OrderEntity entity = new OrderEntity();
entity.setOrderNo(item.getOrderNo());
entity.setAmount(item.getAmount());
entity.setRemark(item.getRemark());      // ← 新增
orderMapper.insert(entity);
```

取值用 `item.getRemark()`，**不要自己 `trim()` 或补默认值**。ERP 传空串就存空串，传 null 就存 null——加工逻辑放在专门的字段转换类里，不要藏在同步逻辑中间。

### 注意什么

| 坑 | 后果 | 怎么防 |
|---|---|---|
| 字段名与列名不一致 | 查询返回 null，无异常 | 加完字段立刻跑一次 `select`，看列里有没有值 |
| 只改 insert 不改 update | 新建对、修改丢 | 搜 `update t_order`，确认 set 里有 `remark` |
| 迁移脚本写了 `NOT NULL` 无默认值 | 老数据迁移失败 | 一律 `NULL`，需要非空时先回填再改约束 |
| 长度按「够用」定 | 超长直接抛异常，整批回滚 | 按源系统字段长度 ×1.5，或先 `NVARCHAR(500)` |
| 实体加了字段没加 getter | 编译过（Lombok 时）但映射失败 | 手写 getter 或用 `@Data` 并确认生效 |

**验证 SQL**（改完必须跑，不要靠界面判断）：

```sql
-- ① 列真的加上了
select column_name, data_type, character_maximum_length
from information_schema.columns
where table_name = 't_order' and column_name = 'remark';

-- ② 最近一条同步的数据里，备注有没有值
select top 5 id, order_no, remark, updated_at
from t_order order by updated_at desc;

-- ③ 反查：有多少条本该有备注却是 null（对账用）
select count(1) from t_order
where updated_at > dateadd(day, -1, getdate()) and remark is null;
```

第三条是关键：**它区分「ERP 没传」和「我们没存」**。前两条都通过、第三条有量，问题一定在落库白名单。

### 回滚

按依赖倒序，四步：

```sql
-- ① 先删数据列（不可逆，先备份）
select id, remark into t_order_remark_bak_20261105 from t_order where remark is not null;
ALTER TABLE t_order DROP COLUMN remark;
```

```
② 代码回滚：git revert <本次提交>
③ 重新编译部署
④ 验证：接口返回 200，且 t_order 查询不报「列不存在」
```

**不要先回滚代码再删列**——中间态会让服务启动时读不到列而报错。

### 自检

- [ ] 能说出这一节动了哪四个文件，以及漏掉第 3 处的后果
- [ ] 三条验证 SQL 都跑过，第三条返回 0
- [ ] 知道回滚为什么要先备份再删列
- [ ] 换一个字段（比如 `contact_phone`）能独立照做一遍

---

> 【这一节为什么算「厚」】四处改动每处都给完整代码、给了三处 Mapper 的差异、给了「静默失败」的对照表、给了验证和回滚。
> 如果只写「在实体加字段、在 mapper 加列」，读者会漏掉第 3 处的 update，然后花两天查「为什么改一次就丢」。
>
> 【什么情况该写成「薄」】如果这个字段只是页面展示、不落库（比如从别的表 join 来的名字），那正确做法是：一段定义 + 一个查询片段 + 一句「不落库，别加进 insert」——不超过 15 行。

---

## 附：同一个主题写成「薄档」是什么样

> 【档位：薄】判据：读者只需读懂，不会照着改。**同一件事，薄的写法不超过 15 行。**

### 3.3 列表里的「客户名称」是哪来的

这一列不落库。`t_order` 只有 `customer_no`，名称是查询时 join 出来的：

```sql
-- mapper/OrderMapper.xml:15
select o.id, o.order_no, c.customer_name
from t_order o left join t_customer c on c.customer_no = o.customer_no
```

**所以不要给它加 `alter table`，也不要往 insert 里加。** 它只存在于查询结果里，改了源表结构反而会报「列不存在」。

需要改名称口径时，改 `t_customer.customer_name`，不动订单表。

---

> 【厚 vs 薄 的界线】同一张表、同一批字段：
> - `remark` 要落库 → 四处改动都要写清 → **厚**
> - `customer_name` 是 join 出来的 → 只有一句结论 + 一个查询片段 → **薄**
>
> 判错的代价不对称：把厚的写成薄的，读者漏改一处，数据静默丢失；把薄的写成厚的，读者多读三十行，损失只是时间。
> **拿不准时往厚里写，但要厚在「代码、坑、验证」，不要厚在「注释和铺垫」。**
