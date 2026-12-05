"""
my_pi.llm.providers.registry —— Provider 注册表

provider 的"花名册/字典"——用名字查对应的实现类。
client 根据 provider 名来这里查，该用哪个实现。

新增 provider 三步：写子类（继承 OpenAICompatProvider）→ 在这里登记 → config.py 表里登记。
"""

from my_pi.llm.providers.deepseek import DeepSeekProvider
from my_pi.llm.providers.glm import GLMProvider
from my_pi.llm.providers.qwen import QwenProvider


# 注册表：名字 → 类
PROVIDER_REGISTRY = {
    "deepseek": DeepSeekProvider,
    "glm": GLMProvider,
    "qwen": QwenProvider,
}


def get_provider_class(name: str):
    """根据名字取 Provider 类。找不到就报错。"""
    if name not in PROVIDER_REGISTRY:
        raise ValueError(f"不支持的 provider: {name}，可选：{list(PROVIDER_REGISTRY)}")
    return PROVIDER_REGISTRY[name]
