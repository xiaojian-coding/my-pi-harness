# trace.json 结构

画图前必须先写这张表。**SVG 的每一处坐标都从表里算，不许目测**。

落盘位置：`./.trace/<图名>.json`。这是一份内部中间产物，**不输出给用户**（铁律 1）。

## 必填字段

| 字段 | 说明 |
|---|---|
| `canvas.w` / `canvas.h` | 预期画布。校验器会拿它和 `viewBox` 对比，不一致直接报错 |
| `grid.kind` | `linear`（一维数组 / 链表）、`band`（滑动窗口条带）、`matrix`（DP 表） |
| `grid.x0` / `grid.y0` | 第 0 行、第 0 格的**左上角**坐标 |
| `grid.w` / `grid.h` | 格子（或条带）宽高 |
| `grid.gapx` / `grid.pitchy` | 横向间距 + 行距（`pitchy` = 上一行顶到下一行顶的距离） |
| `stages[].label` | 阶段标签文字，如 `① 初始` |
| `stages[].row` | 这个阶段画在第几行（从 0 数） |
| `stages[].len` | 该行应有的**格子数**；`band` 型表示条带占几个字符格 |
| `stages[].left` | 仅 `band` 型：条带左端在第几格 |
| `stages[].pointers` | 指针名 → 落点，见下 |

## 指针落点的写法

| 写法 | 含义 | 校验方式 |
|---|---|---|
| `"i": 2` | 一维第 2 格，标在格子上方 | 必须有 `i` 文字，`text-anchor="middle"`，落点 (`x0+2*step+w/2`, `top-8`)，**±6px** |
| `"k": {"at": 1, "below": true}` | 标在格子下方（与别的指针同格时用） | 锚点 (`…`, `top+h+14`)，±6px |
| `"k": {"at": 1, "above2": true}` | 再上一档，`top-20`；两个上方指针挤在一起时用 | 锚点 (`…`, `top-20`)，±6px |
| `"i": [1, 3]` | matrix 第 1 行第 3 列 | x = 列中心 ±6px，y = 行中心 ±20px |
| `"j": {"side": "right"}` | 画在画布右侧的数值标签，如 `j = 2` | 只校验这个文字存在，不校验位置 |
| `"cur": {"highlight": 5}` | 本阶段高亮格 | 该格 rect 必须 `stroke-width >= 2`，且落在声明坐标上 |

**一个格子只能标一个"下方"指针**。下方指针会压到下一行的上方指针，所以只有最后一行允许用 `below`；行距 `pitchy` 必须 ≥ 76。

## 条带型（sliding window）怎么写

```json
"grid": { "kind": "band", "x0": 100, "y0": 160, "w": 50, "h": 20, "gapx": 4, "pitchy": 40 },
"stages": [ { "label": "right=3", "row": 3, "left": 1, "len": 3 } ]
```

校验器会确认这一行**只有一条**条带，且 `左端 = x0 + left*54`、`宽 = len*54 - 4`。条带错一格会被直接拦下。

## 树 / 环类怎么留 trace

这类图没有格子，不填 `grid`，只声明画布：

```json
{ "canvas": { "w": 680, "h": 358 } }
```

校验器此时只查画布尺寸，其余靠自检清单兜底。

## 不变式 rules / state（语义层）

`rules` 里的名字**只能从 `check_svg.py` 的 `RULES` 表里选，模型不能自己写公式**。

理由很直白：自写的公式会迁就自己的错误——把 `k == i+j+1` 改成 `k == i+j+3` 去凑数据，图和表依然自洽，校验就成了自证。规则名固定下来，模型只能"选"，不能"改"。

| 规则名 | 判据 | 需要的变量 |
|---|---|---|
| `merge-from-back` | `k == i + j + 1` | `i` `j` `k` |
| `sliding-window` | `0 <= left <= right` 且 `right-left+1 == len` | `left` `right` |
| `slow-fast` | `0 <= slow <= fast` 且 `fast-slow <= 2` | `slow` `fast` |
| `monotonic` | 声明的变量跨阶段只许单向 | `trace.monotonic` |

变量的三个来源（后者覆盖前者）：`pointers` 里的数值 → stage 顶层的 `left` / `right` → `state` 里的任意数值。

**`state` 是纯数据，不参与坐标校验**。画成圆点而不是字母的指针（`prev` / `cur` / `nxt`）放这里：

```json
{ "label": "② 第 1 轮", "row": 1, "len": 5, "state": { "slow": 1, "fast": 2 } }
```

`monotonic` 只写方向，不写公式：

```json
"rules": ["merge-from-back", "monotonic"],
"monotonic": { "i": "down", "j": "down", "k": "down" }
```

## 填好的样例（88. 合并两个有序数组）

```json
{
  "name": "merge-sorted-array",
  "canvas": { "w": 680, "h": 548 },
  "grid": { "kind": "linear", "x0": 150, "y0": 168, "w": 56, "h": 36, "gapx": 6, "pitchy": 76 },
  "rules": ["merge-from-back", "monotonic"],
  "monotonic": { "i": "down", "j": "down", "k": "down" },
  "stages": [
    { "label": "① 初始",    "row": 0, "len": 6, "pointers": { "i": 2, "k": 5, "j": { "side": "right" } }, "state": { "j": 2 } },
    { "label": "② 3<6 写 6", "row": 1, "len": 6, "pointers": { "i": 2, "k": 4, "j": { "side": "right" } } },
    { "label": "③ 3<5 写 5", "row": 2, "len": 6, "pointers": { "i": 2, "k": 3, "j": { "side": "right" } } },
    { "label": "④ 3>2 写 3", "row": 3, "len": 6, "pointers": { "i": 1, "k": 2, "j": { "side": "right" } } },
    { "label": "⑤ 2=2 写 2", "row": 4, "len": 6, "pointers": { "i": 1, "k": { "at": 1, "below": true }, "j": { "side": "right" } } },
    { "label": "⑥ 结束",    "row": 5, "len": 6, "pointers": { "i": 1, "k": { "at": 1, "below": true } } }
  ]
}
```

注意 `grid.y0` 是**第 0 行**的顶边，`row: 3` 的顶边 = `y0 + 3 * pitchy`。行距必须 ≥ `h + 40`（这里 36+40=76），否则"下方指针"会压到下一行。

## matrix 样例（1143. 最长公共子序列）

```json
{
  "canvas": { "w": 716, "h": 430 },
  "grid": { "kind": "matrix", "x0": 132, "y0": 150, "w": 56, "h": 34, "gapx": 2, "pitchy": 36 },
  "stages": [
    { "label": "① 填 dp[2][2]", "row": 2, "len": 4, "cur": { "highlight": [2, 2] } }
  ]
}
```

matrix 里 `len` 指**该行的列数**，`pitchy` 是行高 + 行间距。DP 表**不用指针字母**，只用 `cur.highlight` 标当前格，靠面板标题和脚注说明。

## 为什么要这张表

坐标错位不是画得丑，是"手推状态"和"落坐标"之间没有中间产物。表就是那个中间产物：

- 表里 `i: 2` 写错 → 图一定错，但至少**表可以被逐行复核**（`i` 从 `m-1=2` 开始，改一眼就看得出来）
- 图里 `i` 画在第 0 格 → 校验器按表反推，直接报 `pointer i expected x=302 got 178`
