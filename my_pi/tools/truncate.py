"""
my_pi.tools.truncate —— 工具输出预算（截断 / 落盘）

工具结果可能很长（读大文件、bash 大量输出）。太长会撑爆上下文窗口。
两种策略：
  - 无 spill_dir：直接截断（旧的简单行为）
  - 有 spill_dir：超出部分落盘，返回"预览 + 文件路径"，模型需要时可 read_file 回读（不丢信息）
"""

import glob
import os
import tempfile
import time

MAX_CHARS = 20000   # 单次工具输出最多 2 万字符（不落盘时的硬上限）
PREVIEW_CHARS = 8000  # 落盘时返回的预览长度
MAX_SPILL_FILES = 20  # spill 目录最多保留的落盘文件数（更早的自动清理，防磁盘堆积）


def _prune_spill(spill_dir):
    """清理 spill 目录里旧的落盘文件，只保留最近 MAX_SPILL_FILES 个。"""
    try:
        files = sorted(glob.glob(os.path.join(spill_dir, "tool_output_*.txt")))
        for old in files[:-MAX_SPILL_FILES]:   # 按文件名（时间戳）排序，删最旧的
            try:
                os.remove(old)
            except OSError:
                pass
    except OSError:
        pass


def truncate_output(text, max_chars=MAX_CHARS, spill_dir=None):
    """
    截断过长的输出。
    spill_dir 不为 None 且输出超长 → 落盘，返回预览 + 路径。
    """
    text = str(text)
    if len(text) <= max_chars:
        return text

    if spill_dir is None:
        return text[:max_chars] + f"\n\n...（输出过长，已截断。原长度 {len(text)} 字符）"

    # 落盘：写到 spill_dir 下的带时间戳文件
    try:
        os.makedirs(spill_dir, exist_ok=True)
        _prune_spill(spill_dir)          # 先清理旧文件（保留最近 N 个），防磁盘堆积
        fname = f"tool_output_{int(time.time()*1000)}.txt"
        path = os.path.join(spill_dir, fname)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        preview = text[:PREVIEW_CHARS]
        return (
            preview
            + f"\n\n...（输出过长共 {len(text)} 字符，完整内容已存至文件：{path}。"
              f"需要时可用 read_file 读取该路径）"
        )
    except OSError:
        # 落盘失败 → 退回硬截断
        return text[:max_chars] + f"\n\n...（输出过长，已截断。原长度 {len(text)} 字符）"
