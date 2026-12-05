"""
my_pi.llm.providers.deepseek —— DeepSeek provider

DeepSeek 用 OpenAI 兼容格式，所以直接继承 OpenAICompatProvider。
只覆盖：支持 thinking 参数（思维链）。
"""

from my_pi.llm.providers.openai_compat import OpenAICompatProvider


class DeepSeekProvider(OpenAICompatProvider):
    def supports_thinking(self):
        """DeepSeek 全系模型支持 thinking/reasoning_effort。"""
        return True
