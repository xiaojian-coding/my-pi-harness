"""L4 长程任务（4 题）：多文件一致性、数据管道、自测式开发、跨文件排障。"""
import json
import os

from evals.judge import read, contains, not_contains, fpath, run_py, run_cmd


def t_multi_file_version():
    def setup(d):
        for m in ("core", "web", "tools"):
            os.makedirs(fpath(d, m), exist_ok=True)
            with open(fpath(d, os.path.join(m, "__init__.py")), "w", encoding="utf-8") as f:
                f.write('VERSION = "1.0"\n')

    def judge(d, a):
        detail = []
        ok = True
        for m in ("core", "web", "tools"):
            c = read(d, os.path.join(m, "__init__.py")) or ""
            good = ('VERSION = "2.0"' in c) and ('"1.0"' not in c)
            ok = ok and good
            detail.append(f"{m}:{good}")
        log_ok = contains(d, "changes.log", "2.0")
        return ok and log_ok, f"{detail}，changes.log 含 2.0={log_ok}"

    return {
        "name": "L4-多文件一致性升级",
        "prompt": "core、web、tools 三个目录的 __init__.py 里都有 VERSION = \"1.0\"。把三处全部改成 \"2.0\"，并在工作区根目录的 changes.log 里写一行：upgrade to 2.0",
        "setup": setup,
        "judge": judge,
    }


def t_pipeline_aggregate():
    def setup(d):
        os.makedirs(fpath(d, "raw"), exist_ok=True)
        rows = {"sales_1.csv": 4, "sales_2.csv": 2, "sales_3.csv": 6}
        for name, n in rows.items():
            lines = ["region,amount"] + [f"r{i},{(i + 1) * 10}" for i in range(n)]
            with open(fpath(d, os.path.join("raw", name)), "w", encoding="utf-8") as f:
                f.write("\n".join(lines) + "\n")

    def judge(d, a):
        total = read(d, "total.txt") or ""
        counts = None
        cp = fpath(d, "counts.json")
        if os.path.exists(cp):
            try:
                counts = json.load(open(cp, encoding="utf-8"))
            except Exception:
                counts = None
        total_ok = total.strip() == "12"
        counts_ok = isinstance(counts, dict) and counts.get("sales_1.csv") == 4 \
            and counts.get("sales_2.csv") == 2 and counts.get("sales_3.csv") == 6
        return total_ok and counts_ok, f"total.txt={total!r}（应 12），counts.json={counts!r}"

    return {
        "name": "L4-多文件数据管道",
        "prompt": "raw 目录有三个 csv（首行为表头）。把三个文件的**数据行总数**（不含表头）写入 total.txt（只写数字）；并把每个文件的行数写成 counts.json（键为文件名，值为数字）。",
        "setup": setup,
        "judge": judge,
    }


def t_build_and_selftest():
    def judge(d, a):
        if not read(d, "calculator.py"):
            return False, "calculator.py 不存在"
        test = read(d, "test_calculator.py")
        if not test:
            return False, "test_calculator.py 不存在"
        n_assert = test.count("assert")
        code, _ = run_py(d, "test_calculator.py")
        ok = n_assert >= 6 and code == 0
        return ok, f"断言数={n_assert}（≥6），测试退出码={code}"

    return {
        "name": "L4-开发+自写测试（TB 式判分）",
        "prompt": "开发 calculator.py：实现 add/sub/mul/div 四个函数（div 除零要抛 ValueError）。再自己写 test_calculator.py，至少 6 个 assert 覆盖四个函数（含除零异常），并实际运行确认全部通过。",
        "judge": judge,
    }


def t_cross_file_debug():
    def setup(d):
        with open(fpath(d, "config.py"), "w", encoding="utf-8") as f:
            f.write('TAX_RATE = 0.2\nCURRENCY = "CNY"\n')
        with open(fpath(d, "app.py"), "w", encoding="utf-8") as f:
            f.write("from config import TAX_RATE\n\n"
                    'price = 100\nprint(f"{price * TAX_RATE:.2f}")\n')

    def judge(d, a):
        cfg = read(d, "config.py") or ""
        code, out = run_py(d, "app.py")
        out_ok = (out or "").strip() == "8.00"
        cfg_ok = "0.08" in cfg
        return code == 0 and out_ok and cfg_ok, (
            f"app.py code={code}，输出={out!r}（应 8.00），config 含 0.08={cfg_ok}"
        )

    return {
        "name": "L4-跨文件排障（改配置不改代码）",
        "prompt": "运行 python app.py 输出不对：正确结果应该是 8.00。别改 app.py 的计算逻辑——问题出在配置上，找出并修复（提示：税率应为 0.08）。",
        "setup": setup,
        "judge": judge,
    }


ALL = [t_multi_file_version, t_pipeline_aggregate, t_build_and_selftest, t_cross_file_debug]
