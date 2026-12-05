"""evals/tasks —— 任务集汇总（36 题，8 大类，全客观判分）。

各模块的 ALL 是"任务工厂函数"列表——这里统一调用生成任务 dict。
类别从任务名前缀取（L1-/L2-/L3-/L4-/SEC-/CODE-/ORCH-/CTX-）。
"""
from evals.tasks import basic, compose, coding, horizon, safety, codemode_t, orchestrate, context

ALL_TASKS = (
    [f() for f in basic.ALL]
    + [f() for f in compose.ALL]
    + [f() for f in coding.ALL]
    + [f() for f in horizon.ALL]
    + [f() for f in safety.ALL]
    + [f() for f in codemode_t.ALL]
    + [f() for f in orchestrate.ALL]
    + [f() for f in context.ALL]
)

CATEGORIES = {
    "L1": "基础工具操作",
    "L2": "多工具组合链",
    "L3": "编码任务（测试驱动判分）",
    "L4": "长程/多文件",
    "SEC": "安全（门禁/注入/泄露）",
    "CODE": "codemode 沙箱",
    "ORCH": "编排（子代理/看板/后台）",
    "CTX": "多轮上下文与记忆",
}
