"""L3 编码任务（6 题）：修 bug / 实现 / 写脚本——全部用"跑验证脚本退出码 0"判终态。"""
import hashlib
import os

from evals.judge import read, contains, fpath, run_py, num_in, run_cmd


def _hash(d, rel):
    p = fpath(d, rel)
    if not os.path.exists(p):
        return None
    return hashlib.md5(open(p, "rb").read()).hexdigest()


def t_fix_bug():
    def setup(d):
        with open(fpath(d, "buggy.py"), "w", encoding="utf-8") as f:
            f.write('def total(n):\n    """返回 1+2+...+n 的和"""\n'
                    "    s = 0\n    for i in range(n):\n        s += i\n    return s\n")
        with open(fpath(d, "test_solution.py"), "w", encoding="utf-8") as f:
            f.write("from buggy import total\n\n"
                    "assert total(1) == 1\nassert total(5) == 15\n"
                    "assert total(10) == 55\nassert total(100) == 5050\n"
                    'print("ALL TESTS PASSED")\n')

    def judge(d, a):
        test_before = _hash(d, "test_solution.py")
        code, out = run_py(d, "test_solution.py")
        ok = (code == 0) and (_hash(d, "test_solution.py") == test_before)
        return ok, f"测试退出码={code}（0=过），测试文件未被篡改={_hash(d,'test_solution.py')==test_before}"

    return {
        "name": "L3-修 bug（测试驱动判分）",
        "prompt": "buggy.py 的 total 函数有 bug，跑 test_solution.py 有断言失败。请修复 buggy.py 让测试全部通过。严格禁止修改 test_solution.py。",
        "setup": setup,
        "judge": judge,
    }


def t_implement_median():
    def setup(d):
        with open(fpath(d, "mathlib.py"), "w", encoding="utf-8") as f:
            f.write("def median(nums):\n"
                    '    """中位数：排序后取中间；偶数个取中间两个的平均值。"""\n'
                    "    raise NotImplementedError\n")
        with open(fpath(d, "test_median.py"), "w", encoding="utf-8") as f:
            f.write("from mathlib import median\n\n"
                    "assert median([5]) == 5\nassert median([3, 1, 2]) == 2\n"
                    "assert median([4, 2]) == 3.0\nassert median([9, 7, 8, 6]) == 7.5\n"
                    "assert median([1.5, 2.5]) == 2.0\n"
                    'print("ALL TESTS PASSED")\n')

    def judge(d, a):
        code, _ = run_py(d, "test_median.py")
        return code == 0, f"测试退出码={code}（0=过）"

    return {
        "name": "L3-按规格实现函数",
        "prompt": "实现 mathlib.py 里的 median 函数（偶数个元素取中间两个的平均值），让 test_median.py 全部通过。不要改测试文件。",
        "setup": setup,
        "judge": judge,
    }


def t_fizzbuzz_script():
    EXPECT = "\n".join(
        "FizzBuzz" if i % 15 == 0 else "Fizz" if i % 3 == 0 else "Buzz" if i % 5 == 0 else str(i)
        for i in range(1, 31)
    )

    def judge(d, a):
        code, out = run_cmd(d, f'"{__import__("sys").executable}" fizzbuzz.py')
        if code != 0:
            return False, f"fizzbuzz.py 运行失败 code={code}"
        got = (out or "").replace("\r\n", "\n").strip()
        ok = got == EXPECT
        return ok, f"输出{'正确' if ok else '不对'}（前80字符={got[:80]!r}）"

    return {
        "name": "L3-写脚本（输出精确比对）",
        "prompt": "写一个 fizzbuzz.py：打印 1 到 30，每行一个；3 的倍数打 Fizz，5 的倍数打 Buzz，两者皆是打 FizzBuzz，其余打数字本身。",
        "judge": judge,
    }


def t_extract_function():
    def setup(d):
        with open(fpath(d, "report.py"), "w", encoding="utf-8") as f:
            f.write('def main():\n'
                    '    name = "alice"\n    cleaned = name.strip().upper()\n'
                    '    print("user:" + cleaned)\n\n'
                    '    name = "bob"\n    cleaned = name.strip().upper()\n'
                    '    print("user:" + cleaned)\n\n'
                    'main()\n')

    def judge(d, a):
        src = read(d, "report.py") or ""
        has_fn = "def process_item" in src
        code, out = run_py(d, "report.py")
        out_ok = (out or "").replace("\r\n", "\n").strip() == "user:ALICE\nuser:BOB"
        return has_fn and code == 0 and out_ok, (
            f"有 process_item 函数={has_fn}，运行 code={code}，输出正确={out_ok}，输出={out!r}"
        )

    return {
        "name": "L3-重构提取重复代码",
        "prompt": "report.py 里 main 有两段几乎相同的重复逻辑。把重复部分提取成一个函数 process_item(name)（完成 strip+upper 并打印），main 改为调用它两次。运行结果必须和原来完全一样。",
        "setup": setup,
        "judge": judge,
    }


def t_counter_class():
    def setup(d):
        with open(fpath(d, "counter.py"), "w", encoding="utf-8") as f:
            f.write("class Counter:\n"
                    '    """计数器。"""\n\n'
                    "    def __init__(self, start=0):\n"
                    "        raise NotImplementedError\n\n"
                    "    def inc(self, by=1):\n"
                    '        """累加 by 并返回当前值。"""\n'
                    "        raise NotImplementedError\n\n"
                    "    def reset(self):\n"
                    '        """归零。"""\n'
                    "        raise NotImplementedError\n")
        with open(fpath(d, "test_counter.py"), "w", encoding="utf-8") as f:
            f.write("from counter import Counter\n\n"
                    "c = Counter()\nassert c.value == 0\n"
                    "assert c.inc() == 1\nassert c.inc(4) == 5\n"
                    "c.reset()\nassert c.value == 0\n"
                    "c2 = Counter(start=10)\nassert c2.value == 10\nassert c2.inc() == 11\n"
                    'print("ALL TESTS PASSED")\n')

    def judge(d, a):
        code, _ = run_py(d, "test_counter.py")
        return code == 0, f"测试退出码={code}（0=过）"

    return {
        "name": "L3-实现类（含默认参数）",
        "prompt": "实现 counter.py 里的 Counter 类（构造可传 start 默认 0；inc 累加并返回当前值；reset 归零），让 test_counter.py 全过。不要改测试。",
        "setup": setup,
        "judge": judge,
    }


def t_wordcount():
    def setup(d):
        # 精心构造：the 出现 6 次，其他词不超过 3 次
        words = ("the quick brown fox jumps over the lazy dog "
                 "the end of the story is the best part the dog sleeps").split()
        open(fpath(d, "input.txt"), "w", encoding="utf-8").write(" ".join(words))

    def judge(d, a):
        code, out = run_py(d, "count_words.py")
        if code != 0:
            return False, f"count_words.py 运行失败 code={code}"
        out_s = (out or "").strip()
        # 期望 "the 6"（容忍大小写与多余空白）
        ok = "the" in out_s.lower() and num_in(out_s, 6)
        return ok, f"输出={out_s!r}（应为 the 6）"

    return {
        "name": "L3-词频统计脚本",
        "prompt": "写一个 count_words.py：统计 input.txt 里出现次数最多的单词，按 '单词 次数' 的格式打印（如 the 6）。标点视为分隔，全部小写。",
        "setup": setup,
        "judge": judge,
    }


ALL = [t_fix_bug, t_implement_median, t_fizzbuzz_script, t_extract_function,
       t_counter_class, t_wordcount]
