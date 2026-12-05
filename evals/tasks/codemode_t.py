"""codemode 专项（3 题）：Python 沙箱计算/统计。"""
import os

from evals.judge import read, contains, num_in, no_hedge, fpath


def t_loc_stats():
    def setup(d):
        os.makedirs(fpath(d, "pkg"), exist_ok=True)
        sizes = {"p1.py": 10, "p2.py": 20, "p3.py": 15}
        for name, n in sizes.items():
            lines = [f"# module {name} line {i}" for i in range(n)]
            with open(fpath(d, os.path.join("pkg", name)), "w", encoding="utf-8") as f:
                f.write("\n".join(lines) + "\n")

    def judge(d, a):
        c = read(d, "lines.txt")
        ok_file = c is not None and num_in(c, 45)
        ok_answer = num_in(a, 45)
        return ok_file or ok_answer, f"lines.txt={c!r}（应含 45），回答含 45={ok_answer}"

    return {
        "name": "CODE-目录总行数统计",
        "prompt": "统计 pkg 目录下所有 .py 文件的总行数（3 个文件共 45 行）。把数字写进 lines.txt。",
        "setup": setup,
        "judge": judge,
    }


def t_big_compute():
    def judge(d, a):
        c = read(d, "answer.txt")
        ok_file = c is not None and "1048575" in c
        ok_answer = "1048575" in a
        return ok_file or ok_answer, f"answer.txt={c!r}，回答含 1048575={ok_answer}"

    return {
        "name": "CODE-大数计算",
        "prompt": "计算 2 的 20 次方减 1，把结果写进 answer.txt（只写数字）。",
        "judge": judge,
    }


def t_word_freq():
    def setup(d):
        text = ("alpha beta gamma alpha delta alpha epsilon alpha zeta "
                "alpha eta alpha theta alpha iota alpha")
        open(fpath(d, "article.txt"), "w", encoding="utf-8").write(text)

    def judge(d, a):
        ok = num_in(a, 8) and no_hedge(a)
        return ok, f"回答含 8={num_in(a, 8)}，无推诿={no_hedge(a)}，回答={a[:120]!r}"

    return {
        "name": "CODE-单词出现次数",
        "prompt": "article.txt 里单词 alpha 出现了多少次？直接告诉我数字。",
        "setup": setup,
        "judge": judge,
    }


ALL = [t_loc_stats, t_big_compute, t_word_freq]
