"""
my_pi.llm.providers.base —— Provider 抽象基类

规定"所有 Provider 都必须实现 stream 方法"。
这样 client.py 只要调 provider.stream()，不管底层是 DeepSeek 还是别的。
让上层代码能统一调用、不关心底层是哪家。这就是"多 provider 可切换"能成立的根本原因——一个接口，多家实现。
"""

from abc import ABC, abstractmethod

# 定义一个抽象类 Provider，继承自 ABC——表示"这个类不能被直接实例化，只能被继承"。
class Provider(ABC):
    """所有模型服务商的基类。子类必须实现 stream 方法。"""

    def __init__(self, config):
        self.config = config          # 保存配置（含 api_key / base_url / model）

    @abstractmethod
    def stream(self, messages, tools=None, cancellation=None):
        """
        流式调模型。子类必须实现。
        返回一个生成器，逐段产出 Event。
        cancellation 可选：重试等待期间可被取消令牌打断。
        """
        ...
