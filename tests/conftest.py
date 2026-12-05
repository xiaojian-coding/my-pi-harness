"""pytest 共享配置与 fixture。位于 tests/ 根，所有子目录测试自动继承。"""
import os
import sys
import tempfile

import pytest

# 让测试能 import my_pi（项目根 = tests 的上一级）
_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)


@pytest.fixture
def tmp_workspace():
    """一个临时工作目录（用完自动删）。"""
    with tempfile.TemporaryDirectory() as d:
        yield d
