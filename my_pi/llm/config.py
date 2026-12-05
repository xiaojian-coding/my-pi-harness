"""
my_pi.llm.config —— 模型配置中心

存放"用哪家、哪个模型、规格参数"
"""

from dataclasses import dataclass

# 各 provider 可用模型清单（供 /model 选择器列出）。
# 模型按用户指定收录；API 模型名依据官方文档（DeepSeek 价格页 / 智谱核心参数页 / 百炼控制台）。
# desc 写"定位 + 关键差异"，帮用户在 /model 里选型（显示一行，别写成长文）。
AVAILABLE_MODELS = {
    "deepseek": [
        {"id": "deepseek-flash", "name": "DeepSeek-V4.1-Flash",
         "desc": "日常默认：快且便宜，1M 上下文，支持图像理解与思考"},
        {"id": "deepseek-v4-pro", "name": "DeepSeek-V4-Pro",
         "desc": "推理更强但更贵，1M 上下文；无图像理解"},
    ],
    "glm": [
        {"id": "glm-5.3-flash", "name": "GLM-5.3-Flash",
         "desc": "轻快：低延迟低成本，1M 上下文；思考不可关（关=low 档）"},
        {"id": "glm-5.3", "name": "GLM-5.3",
         "desc": "旗舰：推理更深，1M 上下文；思考不可关（关=low 档）"},
    ],
    "qwen": [
        {"id": "qwen3.8-max", "name": "Qwen3.8-Max",
         "desc": "通义旗舰：能力强，1M 上下文（思考参数暂不支持）"},
        {"id": "qwen3.8-flash", "name": "Qwen3.8-Flash",
         "desc": "轻快：低延迟，1M 上下文，适合日常高频调用"},
    ],
}

# 各 provider 默认 base_url（用户没指定时用）
DEFAULT_BASE_URLS = {
    "deepseek": "https://api.deepseek.com",
    "glm": "https://open.bigmodel.cn/api/paas/v4",
    "qwen": "https://dashscope.aliyuncs.com/compatible-mode/v1",
}

# 各 provider 默认模型
DEFAULT_MODELS = {
    "deepseek": "deepseek-flash",
    "glm": "glm-5.3-flash",
    "qwen": "qwen3.8-flash",
}

# 各模型的上下文窗口（token）——压缩决策用真实窗口，不写死 1M
# 全部经官方文档核实（2026-12）：六款模型上下文窗口均为 1M。
#   DeepSeek 价格页（flash/pro 1M）；智谱 GLM-5.3 文档（1M，最大输出 128K）、
#   GLM-5.3-Flash 文档（1M）；百炼 qwen3.8-max / qwen3.8-flash 模型页（Context Window 1000000）。
CONTEXT_WINDOWS = {
    "deepseek-flash": 1000000,
    "deepseek-v4-pro": 1000000,
    "glm-5.3": 1000000,               # 智谱文档：1M 上下文，最大输出 128K
    "glm-5.3-flash": 1000000,         # 智谱文档：上下文窗口 1M
    "qwen3.8-max": 1000000,           # 百炼模型页：Context Window 1000000
    "qwen3.8-flash": 1000000,         # 百炼模型页：原生百万 token 上下文
}


def context_window_for(model: str) -> int:
    """查模型的上下文窗口；未知模型给保守值 128k。"""
    return CONTEXT_WINDOWS.get(model, 128000)


# 各 provider 在 .env 里的密钥变量名（含常见别名）
PROVIDER_KEY_NAMES = {
    "deepseek": ["DEEPSEEK_API_KEY"],
    "glm": ["GLM_API_KEY", "ZHIPU_API_KEY"],
    "qwen": ["QWEN_API_KEY", "DASHSCOPE_API_KEY"],
}


def load_api_key_for(provider: str, root=None):
    """从项目根目录 .env 读指定 provider 的 key（支持别名）。

    放在 config 层而不是 cli——client 运行中跨 provider 切换时也要读 key，
    而 cli 导入 llm（反向导入会循环）。
    """
    import os
    if root is None:
        from my_pi.paths import project_root
        root = project_root()
    env_path = os.path.join(root, ".env")
    key_names = PROVIDER_KEY_NAMES.get(provider, [f"{provider.upper()}_API_KEY"])
    if not os.path.exists(env_path):
        raise ValueError(
            "没找到 .env。请在项目根目录建 .env，例如：\n"
            "DEEPSEEK_API_KEY=sk-你的key\nGLM_API_KEY=...\nQWEN_API_KEY=..."
        )
    with open(env_path, "r", encoding="utf-8") as f:
        for line in f:
            for name in key_names:
                if line.strip().startswith(name + "="):
                    return line.strip().split("=", 1)[1].strip()
    raise ValueError(f".env 里没找到 {' 或 '.join(key_names)}（provider={provider}）")


@dataclass
class Config:
    """模型配置。dataclass 会自动生成构造函数。

    base_url / model 不传时按 provider 自动解析默认值（__post_init__）。
    """
    api_key: str   # 密钥（必填）
    provider: str = "deepseek"            # 服务商：deepseek / glm / qwen
    model: str = None                      # None → DEFAULT_MODELS[provider]
    base_url: str = None                   # None → DEFAULT_BASE_URLS[provider]
    thinking: bool = False                 # 是否开启思考模式
    reasoning_effort: str = "high"         # 思考档位：low / high / max

    def __post_init__(self):
        if self.model is None:
            self.model = DEFAULT_MODELS.get(self.provider, "deepseek-flash")
        if self.base_url is None:
            self.base_url = DEFAULT_BASE_URLS.get(
                self.provider, "https://api.deepseek.com")
