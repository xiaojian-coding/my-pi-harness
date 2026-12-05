"""
my_pi.tools.memory_tool —— 记忆管理工具

模型用这些工具管理长期记忆：add_memory（记）、remove_memory（删）、
list_memory（查看全部）、clear_memory（清空）。
"""

from my_pi.tools.base import Tool


class AddMemoryTool(Tool):
    name = "add_memory"
    description = (
        "记住一条关于用户的长期信息（偏好/身份/习惯/项目约定等），跨会话保留。"
        "当用户说了值得长期记住的信息，或明确要求'记住'时调用。内容用一句话概括。"
        "相同内容会自动去重；记忆有总字数/条数上限，满了需先清理。"
    )
    parameters = {
        "type": "object",
        "properties": {
            "content": {
                "type": "string",
                "description": "要记住的内容，一句话，比如'用户是 Java 程序员，偏好严格类型'",
            }
        },
        "required": ["content"],
    }

    def __init__(self, memory_store):
        self.memory_store = memory_store

    def execute(self, content):
        return self.memory_store.add(content)


class RemoveMemoryTool(Tool):
    name = "remove_memory"
    description = (
        "删除包含某关键词的长期记忆。当某条记忆过时或错误时调用。"
        "⚠️ 会删除所有包含该关键词的记忆条目，关键词请尽量具体（如用'TypeScript'而非'用户'），避免误删。"
    )
    parameters = {
        "type": "object",
        "properties": {
            "keyword": {
                "type": "string",
                "description": "要删除的记忆里包含的关键词（越具体越安全）",
            }
        },
        "required": ["keyword"],
    }

    def __init__(self, memory_store):
        self.memory_store = memory_store

    def execute(self, keyword):
        return self.memory_store.remove(keyword)


class ListMemoryTool(Tool):
    name = "list_memory"
    safe = True
    description = (
        "列出当前保存的全部长期记忆（返回带编号的清单）。"
        "当用户问'你记得我什么/有哪些记忆'、或想核对记忆内容时调用。"
        "注意：平时对话中系统只会自动注入与当前话题相关的记忆，这个工具能看到全部。"
    )
    parameters = {"type": "object", "properties": {}, "required": []}

    def __init__(self, memory_store):
        self.memory_store = memory_store

    def execute(self):
        return self.memory_store.list_all()


class ClearMemoryTool(Tool):
    name = "clear_memory"
    description = (
        "清空全部长期记忆（⚠️ 不可恢复）。"
        "仅当用户明确要求'忘掉/清空所有关于我的信息'时调用，调用前最好向用户确认。"
        "如果只想删除某一类记忆，请用 remove_memory（按关键词删），不要用本工具清空全部。"
    )
    parameters = {"type": "object", "properties": {}, "required": []}

    def __init__(self, memory_store):
        self.memory_store = memory_store

    def execute(self):
        return self.memory_store.clear()
