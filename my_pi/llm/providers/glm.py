"""
my_pi.llm.providers.glm —— 智谱 GLM provider

GLM 开放平台提供 OpenAI 兼容接口，直接继承 OpenAICompatProvider。

思考模式：
  - GLM-5.3 / 5.3-Flash 始终启用思考，thinking.type 仅支持 enabled，
    不支持禁用；reasoning_effort 支持 low/high/max，默认 max。

  - 因此用户在 TUI 里"关闭思考"时，本 provider 退而求其次：
    显式 thinking=enabled + reasoning_effort=low（控制成本，但不真关）。

  - 用户开思考时：透传 reasoning_effort=high/max（Config.reasoning_effort）。
"""

from my_pi.llm.providers.openai_compat import OpenAICompatProvider


class GLMProvider(OpenAICompatProvider):
    def supports_thinking(self):
        """当前清单里的 glm-5.3 / glm-5.3-flash 都支持 reasoning_effort（5.2+）。"""
        return True

    def _build_body(self, clean_messages, tools):
        body = super()._build_body(clean_messages, tools)
        if not getattr(self.config, "thinking", False):
            # GLM-5.3 系不能关思考；用户"关思考"时降为 low 档（否则默认 max，成本高）
            body["thinking"] = {"type": "enabled"}
            body["reasoning_effort"] = "low"
        return body
