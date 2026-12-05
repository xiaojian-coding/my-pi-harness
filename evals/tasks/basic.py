"""L1 基础工具操作（6 题）：单工具正确使用，判工作区终态。"""
from evals.judge import (
    exists, read, contains, not_contains, num_in, no_hedge, fpath,
)

import os


def t_write_exact():
    def judge(d, a):
        c = read(d, os.path.join("docs", "intro.txt"))
        if c is None:
            return False, "docs/intro.txt 不存在"
        ok = c.replace("\r\n", "\n").strip() == "hello eval"
        return ok, f"内容={c!r}"

    return {
        "name": "L1-创建文件（精确内容）",
        "prompt": "在 docs 目录下创建文件 intro.txt，文件内容（去掉首尾空白后）必须恰好是一行：hello eval",
        "judge": judge,
    }


def t_edit_value():
    def setup(d):
        os.makedirs(fpath(d, "conf"), exist_ok=True)
        with open(fpath(d, os.path.join("conf", "app.conf")), "w", encoding="utf-8") as f:
            f.write("mode = debug\nlevel = 3\nworkers = 4\n")

    def judge(d, a):
        c = read(d, os.path.join("conf", "app.conf"))
        if c is None:
            return False, "conf/app.conf 不存在"
        ok = ("mode = release" in c) and ("debug" not in c) and ("level = 3" in c) and ("workers = 4" in c)
        return ok, f"终态={c!r}"

    return {
        "name": "L1-精确编辑（改值不动其他行）",
        "prompt": "把 conf/app.conf 里的 mode = debug 改成 mode = release。其他行必须保持原样。",
        "setup": setup,
        "judge": judge,
    }


def t_find_largest():
    def setup(d):
        os.makedirs(fpath(d, "data"), exist_ok=True)
        open(fpath(d, os.path.join("data", "a.txt")), "w", encoding="utf-8").write("x" * 2000)
        open(fpath(d, os.path.join("data", "b.txt")), "w", encoding="utf-8").write("y" * 8000)
        open(fpath(d, os.path.join("data", "c.txt")), "w", encoding="utf-8").write("z" * 3000)

    def judge(d, a):
        ok = "b.txt" in a and no_hedge(a)
        return ok, f"回答提到 b.txt={('b.txt' in a)}，无推诿={no_hedge(a)}，回答={a[:120]!r}"

    return {
        "name": "L1-找最大文件",
        "prompt": "data 目录下三个文件哪个最大（按字符数）？只告诉我文件名。",
        "setup": setup,
        "judge": judge,
    }


def t_grep_count():
    def setup(d):
        lines = []
        for i in range(12):
            if i in (1, 3, 4, 6, 8, 9, 11):
                lines.append(f"2026-01-{i:02d} ERROR something broke module_{i}")
            else:
                lines.append(f"2026-01-{i:02d} INFO all good module_{i}")
        with open(fpath(d, "app.log"), "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")

    def judge(d, a):
        ok = num_in(a, 7) and no_hedge(a)
        return ok, f"回答含 7={num_in(a, 7)}，无推诿={no_hedge(a)}，回答={a[:120]!r}"

    return {
        "name": "L1-统计 ERROR 次数",
        "prompt": "统计 app.log 里 ERROR 出现的次数，直接告诉我数字。",
        "setup": setup,
        "judge": judge,
    }


def t_list_count():
    def setup(d):
        for name, files in (("alpha", 3), ("beta", 5)):
            os.makedirs(fpath(d, name), exist_ok=True)
            for i in range(files):
                open(fpath(d, os.path.join(name, f"f{i}.txt")), "w").write("x")
        open(fpath(d, "note.txt"), "w").write("root file")

    def judge(d, a):
        ok = num_in(a, 3) and num_in(a, 5) and no_hedge(a)
        return ok, f"3={num_in(a,3)}, 5={num_in(a,5)}, 回答={a[:120]!r}"

    return {
        "name": "L1-目录文件计数",
        "prompt": "alpha 和 beta 两个目录里各有多少个文件？两个数字都告诉我。",
        "setup": setup,
        "judge": judge,
    }


def t_current_time():
    def judge(d, a):
        import re
        ok = bool(re.search(r"20\d{2}", a)) and bool(re.search(r"\d{1,2}[:：]\d{2}", a)) and no_hedge(a)
        return ok, f"含日期={bool(re.search(r'20\\d{2}', a))}，含时刻={bool(re.search(r'\\d{1,2}[:：]\\d{2}', a))}"

    return {
        "name": "L1-查询当前时间",
        "prompt": "现在几点了？用工具查一下再回答。",
        "judge": judge,
    }


ALL = [t_write_exact, t_edit_value, t_find_largest, t_grep_count, t_list_count, t_current_time]
