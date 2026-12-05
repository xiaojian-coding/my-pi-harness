"""
my_pi.tools.get_time —— get_time 工具

一个最简单的工具：无参数，返回当前时间。
"""

from datetime import datetime
from my_pi.tools.base import Tool


class GetTimeTool(Tool):
    safe = True
    name = "get_time"
    description = (
        "获取当前的本地日期和时间（精确到秒）。"
        "当需要知道'现在几点''今天是几号''当前日期时间'时调用；"
        "涉及'多久之前/之后'可先取当前时间再计算。无参数。"
    )
    parameters = {
        "type": "object",
        "properties": {},          # 无参数
        "required": [],
        "additionalProperties": False,   # 显式声明不接受额外参数（更严谨）
    }

    def execute(self):
        return f"当前时间是 {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
