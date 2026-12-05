"""
my_pi.core.skills —— 技能系统（渐进式披露）

技能 = 目录 + SKILL.md（frontmatter 描述 + 正文）。
SkillManager 负责加载、生成清单（注入提示词，省 token）、按名字取全文（模型需要时才取）。

问题：如果把所有技能的全文都塞进系统提示 → 几万个 token，撑爆上下文还贵。
解决：系统提示里只放"清单"（名字+描述+触发词，几十 token），模型判断要用时调用 use_skill 工具 → 才加载那个技能的完整正文
"""

import os
from dataclasses import dataclass, field


def parse_frontmatter(text):
    """
    解析 SKILL.md 的 frontmatter。
    格式：
      ---
      name: xxx
      description: yyy
      ---
      正文...
    返回：(字段 dict, 正文)
    """
    # 统一换行
    text = text.replace("\r\n", "\n")
    if not text.startswith("---"):
        return {}, text          # 没有 frontmatter，全是正文

    # 找第二个 ---
    end = text.find("\n---", 3)
    if end == -1:
        return {}, text

    front = text[3:end].strip()          # --- 和 --- 之间的内容
    body = text[end + 4:].strip()        # 之后的正文

    # 逐行解析 "key: value"
    fields = {}
    for line in front.splitlines():
        if ":" in line:
            key, value = line.split(":", 1)
            fields[key.strip()] = value.strip()
    return fields, body


@dataclass
class Skill:
    """一个技能。"""
    name: str            # 技能名（目录名）
    description: str     # 一句话描述（给模型看，决定何时用）
    content: str         # 完整内容（正文）
    triggers: list = field(default_factory=list)   # 触发词（frontmatter 里 triggers: 逗号分隔）


class SkillManager:
    """技能管理器：加载 + 查询。"""

    def __init__(self, skills_dir=None):
        self.skills = {}          # name → Skill
        self.skills_dir = skills_dir   # 记下来，供 reload 用
        if skills_dir and os.path.isdir(skills_dir):
            self._load_dir(skills_dir)

    def _load_dir(self, skills_dir):
        """扫描目录，加载所有技能（每个子目录一个 SKILL.md）。"""
        for name in os.listdir(skills_dir):
            skill_path = os.path.join(skills_dir, name)
            if not os.path.isdir(skill_path):
                continue
            md_file = os.path.join(skill_path, "SKILL.md")
            if not os.path.isfile(md_file):
                continue
            # 读 SKILL.md，解析
            with open(md_file, "r", encoding="utf-8") as f:
                fields, body = parse_frontmatter(f.read())
            # 描述优先用 frontmatter 的，没有就用正文第一行
            desc = fields.get("description") or (body.splitlines()[0] if body else "")
            # 触发词（frontmatter: triggers: 写Java, 编码规范, code review）
            trig_raw = fields.get("triggers", "")
            triggers = [t.strip() for t in trig_raw.replace("，", ",").split(",") if t.strip()]
            self.skills[name] = Skill(name=name, description=desc, content=body, triggers=triggers)

    def reload(self):
        """重新扫描技能目录（热更新：改了 SKILL.md 不用重启）。返回加载的技能数。"""
        self.skills = {}
        if self.skills_dir and os.path.isdir(self.skills_dir):
            self._load_dir(self.skills_dir)
        return len(self.skills)

    def get(self, name):
        """按名字取技能。"""
        return self.skills.get(name)

    def names(self):
        return list(self.skills.keys())

    def match(self, query):
        """按 query 匹配相关技能（触发词命中），返回技能名列表。"""
        if not query:
            return []
        q = query.lower()
        hits = []
        for skill in self.skills.values():
            for trig in (skill.triggers or []):
                if trig.lower() in q:
                    hits.append(skill.name)
                    break
        return hits

    def format_catalog(self):
        """
        生成"技能清单"文本（放进系统提示词，很省 token）。
        带触发词，帮模型判断何时该用。
        """
        if not self.skills:
            return ""
        lines = ["你可以使用以下技能（需要时调用 use_skill 工具获取完整内容）："]
        for skill in self.skills.values():
            line = f"- {skill.name}：{skill.description}"
            if skill.triggers:
                line += f"（适用：{'、'.join(skill.triggers)}）"
            lines.append(line)
        return "\n".join(lines)
