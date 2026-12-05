"""
my_pi.__main__ —— python -m my_pi 的入口

  python -m my_pi                      → 交互式 CLI（终端里对话）
  python -m my_pi --rpc                → 无头 RPC 服务（stdout 只输出协议 JSON）
  python -m my_pi --provider glm      → 指定服务商（deepseek / glm / qwen，
                                        也可用环境变量 MY_PI_PROVIDER）
"""

import sys

from my_pi.cli import main, main_rpc, resolve_provider


def _parse_provider(argv):
    """从 argv 里取 --provider 的值（没有则 None，交给 resolve_provider 兜底）。"""
    for i, a in enumerate(argv):
        if a == "--provider" and i + 1 < len(argv):
            return argv[i + 1]
        if a.startswith("--provider="):
            return a.split("=", 1)[1]
    return None


# 作为"分发器"——根据命令行有没有 --rpc，决定进哪个模式：
if __name__ == "__main__":
    provider = _parse_provider(sys.argv[1:])
    if "--rpc" in sys.argv:
        main_rpc(provider)  # 带 --rpc 参数 → 启动无头 RPC 服务（给 TUI 用）
    else:
        main(provider)
