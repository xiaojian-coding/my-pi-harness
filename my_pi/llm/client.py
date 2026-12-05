"""
my_pi.llm.client —— 模型层对外门面

用户只需要跟这个 LLM 类打交道：
  llm = LLM(Config(api_key="sk-xxx"))
  for event in llm.stream(messages, tools):
      ...
它内部根据 provider 名，找到具体实现去干活。
"""

from my_pi.llm.config import Config, AVAILABLE_MODELS
from my_pi.llm.providers.registry import get_provider_class


class LLM:
    """对外门面。"""

    def __init__(self, config: Config):
        self.config = config
        # 根据 provider 名，从注册表找到具体 Provider 类，创建实例
        provider_class = get_provider_class(config.provider)
        self.provider = provider_class(config)

    def stream(self, messages, tools=None, cancellation=None):
        """流式调模型。直接交给具体 Provider 去干。"""
        return self.provider.stream(messages, tools, cancellation=cancellation)

    def list_models(self):
        """列出当前 provider 的可用模型。返回 [{id, name, desc, current}]。"""
        models = AVAILABLE_MODELS.get(self.config.provider, [])
        return [
            {**m, "current": m["id"] == self.config.model}
            for m in models
        ]

    def list_all_models(self):
        """列出所有 provider 的可用模型（/model 跨家选择用）。

        返回 [{id, name, desc, provider, current}]——current 表示
        "该模型的 provider 和 id 都等于当前配置"（只会有一项为 True）。
        """
        out = []
        for provider, models in AVAILABLE_MODELS.items():
            for m in models:
                out.append({
                    **m,
                    "provider": provider,
                    "current": (provider == self.config.provider
                                and m["id"] == self.config.model),
                })
        return out

    def set_model(self, model_id):
        """切换模型。

        两种写法：
          - "deepseek-v4-pro"        → 当前 provider 家内切模型
          - "glm:glm-5.3-flash"      → 跨家切换（运行中换供应商，就地换 provider 实例）

        返回 {"provider": 最终provider, "model": 最终model}。
        """
        provider, _, model = str(model_id).partition(":")
        if not model:
            # 无前缀 → 当前家内切
            provider = self.config.provider
            model = str(model_id)

        if provider != self.config.provider:
            # 跨家：先读 key（失败会抛错，配置保持原状不被改坏），成功才换实例
            from my_pi.llm.config import load_api_key_for, DEFAULT_BASE_URLS, DEFAULT_MODELS
            api_key = load_api_key_for(provider)
            self.config.provider = provider
            self.config.api_key = api_key
            self.config.base_url = DEFAULT_BASE_URLS.get(provider, self.config.base_url)
            self.config.model = model or DEFAULT_MODELS.get(provider, model)
            # 就地换 provider 实例（GLM/Qwen/DeepSeek 都是 OpenAI 兼容子类，接口一致）
            provider_class = get_provider_class(provider)
            self.provider = provider_class(self.config)
        else:
            self.config.model = model

        # provider 持有的是同一个 config 对象，会自动读新值；保险起见同步一次
        if hasattr(self.provider, "config"):
            self.provider.config = self.config
        return {"provider": self.config.provider, "model": self.config.model}
