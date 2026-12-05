# 配色（浅色单套）

只维护浅色一套。对话内 widget 与导出 PNG 用同一份十六进制，**全文禁止出现 `var(...)`** —— 脱离宿主就全变黑。

## 语义分配

| 角色 | 值 | 用在哪 |
|---|---|---|
| 蓝 | 主对象 | `slow` / `i` 指针、已处理区、原有元素、来源格、已访问节点 |
| 橙 | 变化点 | `fast` / `k` 指针、刚写入的格、当前计算格、本轮移动 |
| teal | 结果 | 答案节点、命中行、最终指针、最优路径、返回值 |
| 中性灰 | 未参与运算 | 未处理元素、空位、箭头、辅助线、剪枝节点 |

**一张图最多 2 个色系 + 中性灰**。出现第三个色系时优先合并（例：环长标注就用中性灰，而不是引入紫色）。

## 色值

| 元素 | 值 |
|---|---|
| 画布底 | `#ffffff`（必须是根节点第一个 `<rect>`，铺满 W×H） |
| 卡片底 / 分组底 | `#fafafa`，描边 `#ececec` |
| 中性格 底 / 描边 | `#ffffff` / `#d4d4d4` |
| 虚线空位 | 描边 `#c8c8c8`，`stroke-dasharray="3 3"` |
| 主文字 | `#1a1a1a` |
| 次要文字 / 阶段标签 / 脚注 | `#5a5a5a` |
| 三级文字 / 下标 / 行列表头 | `#9a9a9a` |
| 蓝 填充 / 描边 / 文字 | `#E6F1FB` / `#85B7EB` / `#185FA5` |
| 橙 填充 / 描边 / 文字 | `#FAEEDA` / `#EF9F27` / `#854F0B` |
| teal 填充 / 描边 / 文字 | `#E1F5EE` / `#5DCAA5` / `#0F6E56` |
| 编号圆圈底 | `#f5f5f5`（描边 `#d4d4d4`，数字 10px） |
| 强调描边（当前格加粗） | 用对应色系描边 + `stroke-width="2"` |

## 排版

| 内容 | font-family | 字号 / 字重 |
|---|---|---|
| 图标题（左上角） | `'Microsoft YaHei', sans-serif` | 13px / 500，色 `#5a5a5a` |
| 阶段标签 | `'Microsoft YaHei', sans-serif` | 11px / 400，色 `#5a5a5a` |
| 中文说明 / 卡片正文 | `'Microsoft YaHei', sans-serif` | 11px / 400 |
| 格内数值 | `Consolas, monospace` | 13–15px（DP 表密排用 13） |
| 指针字母 / 下标 / 编号 | `Consolas, monospace` | 9–10px |
| 脚注 / 图例 | `'Microsoft YaHei', sans-serif` | 11px / 400，色 `#5a5a5a` |

## 写法禁忌

```xml
<!-- 错：内层双引号截断 style，后面的 fill 全失效，文字变黑 -->
<text style="font-family:monospace;font-size:11px;fill="var(--color-text-secondary)">x</text>

<!-- 错：var() 脱离宿主失效 -->
<text style="fill:var(--color-text-secondary)">x</text>

<!-- 对：颜色和字体都用独立属性 -->
<text x="68" y="40" font-family="Consolas, monospace" font-size="11" fill="#5a5a5a">slow</text>
```

`style` 属性只允许写 `paint-order`、`stroke-dasharray` 这类无颜色项；能写成独立属性的，一律写独立属性。
