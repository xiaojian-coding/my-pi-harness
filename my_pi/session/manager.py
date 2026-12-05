"""
my_pi.session.manager —— 会话文件管理

会话文件管理器——列出所有会话、给会话起名字

供 /resume 选择器用：
  - list_sessions(dir)  扫描目录，列出每个会话文件的消息数、首条用户消息摘要
  - 加载某会话交给新的 Session

约定：每个会话文件 = sessions/<名字>.jsonl
"""

import os

from my_pi.session.store import JsonlStore


def _count_lines(path):
    """快速数文件行数（不解析 JSON，纯数行，用于统计消息条数）。"""
    n = 0
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        for _ in f:
            n += 1
    return n


def list_sessions(sessions_dir):
    """
    列出目录下所有会话。
    返回 [{name, path, message_count, preview}]，按文件修改时间倒序（最新在前）。
    性能：预览只读前 50 行（peek），消息条数只数行不解析——避免把大文件整体读入内存。
    """
    if not os.path.isdir(sessions_dir):
        return []

    result = []
    for fname in os.listdir(sessions_dir):
        if not fname.endswith(".jsonl"):    # 只看 .jsonl
            continue
        path = os.path.join(sessions_dir, fname)  
        if not os.path.isfile(path):
            continue
        try:
            # 只读前 50 行找预览（不读全文件）
            head = JsonlStore(path).peek(50)
            # 消息条数：快速数行（近似消息数，不解析 JSON 更快）
            count = _count_lines(path)
        except Exception:
            continue

        # 从头部条目里找第一条用户消息的前 40 字当预览——让用户能认出"这是哪个对话"。
        preview = ""
        for e in head:
            if e.get("type") == "message":
                m = e.get("message") or {}
                if m.get("role") == "user":
                    preview = str(m.get("content", ""))[:40].replace("\n", " ")   # 前40字做预览
                    break
        if count == 0:
            continue

        result.append({
            "name": fname[:-6],          # 去掉 .jsonl
            "display_name": get_session_name(path),   # 用户起的名字（可能 None）
            "path": path,
            "message_count": count,
            "preview": preview,
            "mtime": os.path.getmtime(path),
        })

    result.sort(key=lambda x: x["mtime"], reverse=True)
    # mtime 只用于排序，不返回给前端
    for r in result:
        r.pop("mtime", None)
    return result


def get_session_name(session_path):
    """
    读会话的名字（存于 <session>.name 旁文件）。没有则返回 None。
    """
    name_file = session_path + ".name"
    if os.path.isfile(name_file):
        try:
            with open(name_file, "r", encoding="utf-8") as f:
                return f.read().strip() or None
        except Exception:
            return None
    return None


def set_session_name(session_path, name):
    """把名字写进 <session>.name 旁文件。"""
    name_file = session_path + ".name"
    with open(name_file, "w", encoding="utf-8") as f:
        f.write(name)
    return name
