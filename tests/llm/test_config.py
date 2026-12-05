"""llm/config —— 模型配置（窗口查询、默认值）。"""
import pytest

from my_pi.llm.config import (
    Config, AVAILABLE_MODELS, DEFAULT_BASE_URLS, DEFAULT_MODELS,
    CONTEXT_WINDOWS, context_window_for,
)


class TestConfig:
    def test_api_key_required(self):
        with pytest.raises(TypeError):
            Config()  # api_key 必填

    def test_defaults(self):
        c = Config(api_key="sk-x")
        assert c.provider == "deepseek"
        assert c.model == "deepseek-flash"
        assert c.thinking is False

    def test_custom_values(self):
        c = Config(api_key="k", thinking=True, reasoning_effort="max")
        assert c.thinking is True and c.reasoning_effort == "max"


class TestContextWindow:
    def test_known_models(self):
        for model, window in CONTEXT_WINDOWS.items():
            assert context_window_for(model) == window

    def test_unknown_model_fallback(self):
        assert context_window_for("不存在的模型xyz") == 128000  # 保守兜底

    def test_deepseek_flash_is_1m(self):
        assert CONTEXT_WINDOWS["deepseek-flash"] == 1000000


class TestTablesConsistency:
    """三张表的 key 要一致（provider 层面）。"""

    def test_tables_same_providers(self):
        assert set(AVAILABLE_MODELS.keys()) == set(DEFAULT_BASE_URLS.keys())
        assert set(AVAILABLE_MODELS.keys()) == set(DEFAULT_MODELS.keys())
