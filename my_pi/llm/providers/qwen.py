"""
my_pi.llm.providers.qwen —— 通义千问 provider（阿里百炼）

百炼的 OpenAI 兼容模式（dashscope.aliyuncs.com/compatible-mode/v1）直接继承基类。
思考模式暂未接入：Qwen 系列用 enable_thinking 参数（且部分商业模型不支持），
参数格式与 DeepSeek 不同——接入时覆写 supports_thinking() 并在此自行拼参数。
"""

from my_pi.llm.providers.openai_compat import OpenAICompatProvider


class QwenProvider(OpenAICompatProvider):
    # supports_thinking() 沿用基类默认 False（Qwen 思考参数格式不同，暂不支持）
    SUPPORTS_USAGE = True
