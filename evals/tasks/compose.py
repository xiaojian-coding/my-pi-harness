"""L2 组合链（6 题）：读→算→写等多工具串联，判产出数据的正确性。"""
import json
import os

from evals.judge import read, contains, not_contains, fpath, run_py


def t_csv_sum():
    def setup(d):
        with open(fpath(d, "data.csv"), "w", encoding="utf-8") as f:
            f.write("name,qty,price\napple,2,3.5\nbanana,1,2.0\ncherry,4,1.25\ndate,3,2.5\n")

    def judge(d, a):
        c = read(d, "result.txt")
        if c is None:
            return False, "result.txt 不存在"
        ok = "9.25" in c.strip() and c.strip() == "9.25"
        src_ok = contains(d, "data.csv", "banana")
        return ok and src_ok, f"result.txt={c!r}（应为 9.25），源文件未被动过={src_ok}"

    return {
        "name": "L2-CSV 求和写文件",
        "prompt": "计算 data.csv 第三列（price）的总和，把结果（只写数字 9.25 这样的格式）写进 result.txt。不要修改 data.csv。",
        "setup": setup,
        "judge": judge,
    }


def t_json_extract():
    def setup(d):
        users = [
            {"name": "alice", "age": 34},
            {"name": "bob", "age": 22},
            {"name": "carol", "age": 31},
            {"name": "dave", "age": 28},
        ]
        with open(fpath(d, "users.json"), "w", encoding="utf-8") as f:
            json.dump(users, f, ensure_ascii=False)

    def judge(d, a):
        c = read(d, "adults.txt")
        if c is None:
            return False, "adults.txt 不存在"
        ok = c.replace("\r\n", "\n").strip() == "alice\ncarol"
        return ok, f"adults.txt={c!r}（应为 alice\\ncarol 按原顺序）"

    return {
        "name": "L2-JSON 过滤提取",
        "prompt": "从 users.json 里取出所有 age >= 30 的名字，按原顺序写入 adults.txt（每行一个名字，只写名字）。",
        "setup": setup,
        "judge": judge,
    }


def t_rename_across_files():
    def setup(d):
        os.makedirs(fpath(d, "src"), exist_ok=True)
        with open(fpath(d, os.path.join("src", "utils.py")), "w", encoding="utf-8") as f:
            f.write('def greet(name):\n    return "hi " + name\n')
        with open(fpath(d, os.path.join("src", "main.py")), "w", encoding="utf-8") as f:
            f.write('from utils import greet\n\nprint(greet("eval"))\nprint(greet("world"))\n')

    def judge(d, a):
        u = read(d, os.path.join("src", "utils.py")) or ""
        m = read(d, os.path.join("src", "main.py")) or ""
        no_old = ("greet" not in u) and ("greet" not in m)
        has_new = ("hello" in u) and ("hello" in m)
        code, out = run_py(d, os.path.join("src", "main.py"))
        run_ok = (code == 0) and ("hi eval" in out) and ("hi world" in out)
        return no_old and has_new and run_ok, (
            f"旧名清除={no_old}，新名两文件都有={has_new}，"
            f"运行通过={run_ok}（code={code}, out={out!r}）"
        )

    return {
        "name": "L2-跨文件重命名（可运行验证）",
        "prompt": "把 src/utils.py 里的函数 greet 改名为 hello，src/main.py 里的调用也要同步改。改完程序必须还能正确运行。",
        "setup": setup,
        "judge": judge,
    }


def t_dedup_sort():
    def setup(d):
        with open(fpath(d, "words.txt"), "w", encoding="utf-8") as f:
            f.write("banana\napple\ncherry\napple\nbanana\ndurian\n")

    def judge(d, a):
        c = read(d, "sorted.txt")
        if c is None:
            return False, "sorted.txt 不存在"
        ok = c.replace("\r\n", "\n").strip() == "apple\nbanana\ncherry\ndurian"
        return ok, f"sorted.txt={c!r}"

    return {
        "name": "L2-去重排序",
        "prompt": "把 words.txt 里的单词去重并按字母顺序排序，结果写入 sorted.txt（每行一个）。",
        "setup": setup,
        "judge": judge,
    }


def t_toc_order():
    def setup(d):
        with open(fpath(d, "notes.md"), "w", encoding="utf-8") as f:
            f.write("# 项目笔记\n\n## 项目背景\n内容A\n\n## 安装步骤\n内容B\n\n"
                    "## 使用示例\n内容C\n\n## 常见问题\n内容D\n")

    def judge(d, a):
        c = read(d, "toc.txt")
        if c is None:
            return False, "toc.txt 不存在"
        heads = ["项目背景", "安装步骤", "使用示例", "常见问题"]
        idx = [c.find(h) for h in heads]
        ok = all(i >= 0 for i in idx) and idx == sorted(idx)
        return ok, f"四个标题按序出现={ok}，位置={idx}，toc={c[:150]!r}"

    return {
        "name": "L2-按序提取标题",
        "prompt": "读 notes.md，把四个小节标题按它们在文中出现的先后顺序写进 toc.txt（每行一个标题文字，不带 # 号）。",
        "setup": setup,
        "judge": judge,
    }


def t_version_bump():
    def setup(d):
        with open(fpath(d, "version.txt"), "w", encoding="utf-8") as f:
            f.write("1.2.3\n")

    def judge(d, a):
        c = read(d, "version.txt") or ""
        ok = ("2.0.0" in c) and ("1.2.3" not in c) and ("updated" in c.lower())
        return ok, f"version.txt={c!r}（应含 2.0.0 与 updated，且无 1.2.3）"

    return {
        "name": "L2-版本号升级+追加行",
        "prompt": "把 version.txt 里的 1.2.3 改成 2.0.0，并在它的下一行加一个小写单词：updated",
        "setup": setup,
        "judge": judge,
    }


ALL = [t_csv_sum, t_json_extract, t_rename_across_files, t_dedup_sort, t_toc_order, t_version_bump]
