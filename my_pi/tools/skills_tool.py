"""
my_pi.tools.skills_tool —— use_skill 工具

模型用这个工具"获取某个技能的完整内容"。
"""

from my_pi.tools.base import Tool


class UseSkillTool(Tool):
    safe = True          # 只读（只获取技能内容，无副作用），可并发
    name = "use_skill"
    description = (
        "获取某个技能的完整内容（详细步骤/规则）。"
        "系统提示里已列出可用技能清单（名字+简述），当你判断某个技能适用于当前任务时，"
        "调用本工具并传入技能名，即可拿到该技能的完整说明。"
    )
    parameters = {
        "type": "object",
        "properties": {
            "name": {
                "type": "string",
                "description": "技能名（见系统提示词里的技能清单）",
            }
        },
        "required": ["name"],
    }

    def __init__(self, skill_manager):
        self.skill_manager = skill_manager      # 持有技能管理器

    def execute(self, name):
        skill = self.skill_manager.get(name)
        if skill is None:
            raise ValueError(f"没有名为 '{name}' 的技能。可用：{self.skill_manager.names()}")
        # 返回技能完整内容
        return f"# 技能：{skill.name}\n\n{skill.content}"
