#!/usr/bin/env python3
"""推演图 SVG 校验器。

用法:
    python check_svg.py out.svg                                  # 只查格式/几何/样式
    python check_svg.py out.svg --trace .trace/out.json          # 额外校验格子数与指针落点
    python check_svg.py out.svg --mode file                      # 导出用的文件版（width 必须是数字）

退出码 0 = 全过；1 = 有错。错误按 [E01] 编号输出，改完重跑即可。
"""

import argparse
import json
import os
import re
import sys
import xml.etree.ElementTree as ET

TAG = re.compile(r"\{[^}]+\}")
ALLOWED_FONTS = {
    "microsoftyahei,sans-serif",
    "consolas,monospace",
}
SAFE = 40          # 左右上安全边距
SAFE_BOTTOM = 24   # 底部留白（脚注基线一般落在 H-26）

# 预置不变式：模型只能按名字引用，不能改判据。
# 这是 L3 的意义所在 —— 规则若由模型自写，它会写出与自己错误一致的公式。
RULES = {
    "merge-from-back": "k == i + j + 1（从后往前合并，写一格 i+j 必减 1）",
    "sliding-window": "0 <= left <= right 且 right-left+1 == len（窗口长度）",
    "slow-fast": "0 <= slow <= fast 且 fast-slow <= 2（快指针每轮最多多走两步）",
    "monotonic": "trace.monotonic 里声明的每个变量，跨阶段只许单向（up / down）",
}


def loc(tag):
    return TAG.sub("", tag)


def num(el, name, default=None):
    v = el.get(name)
    if v is None:
        return default
    v = v.strip().rstrip("px")
    try:
        return float(v)
    except ValueError:
        return default


def norm_font(v):
    return re.sub(r"[\s'\"]", "", v).lower()


def parse_viewbox(root):
    raw = root.get("viewBox")
    if not raw:
        return None
    parts = re.split(r"[\s,]+", raw.strip())
    if len(parts) != 4:
        return None
    try:
        return [float(p) for p in parts]
    except ValueError:
        return None


class Checker:
    def __init__(self, path, trace=None, mode="inline", max_width=900):
        self.path = path
        self.trace = trace
        self.mode = mode
        self.max_width = max_width
        self.errors = []
        self.w = self.h = None
        self.root = None
        self.text = ""

    def err(self, code, msg):
        self.errors.append((code, msg))

    # ---------- 基础结构 ----------
    def load(self):
        with open(self.path, "r", encoding="utf-8") as f:
            self.text = f.read()
        try:
            self.root = ET.fromstring(self.text)
        except ET.ParseError as e:
            self.err("E11", f"XML 无法解析: {e}")
            return False
        return True

    def check_canvas(self):
        vb = parse_viewbox(self.root)
        if not vb:
            self.err("E01", 'viewBox 缺失或格式不对，应为 viewBox="0 0 W H"')
            return
        if vb[0] != 0 or vb[1] != 0:
            self.err("E01", f"viewBox 原点应为 0 0，实际 {vb[0]} {vb[1]}")
        self.w, self.h = vb[2], vb[3]
        if self.w > self.max_width:
            self.err("E03", f"画布宽 {self.w:.0f} 超过上限 {self.max_width}，改排布或缩格子")
        if self.w < 420 or self.h < 200:
            self.err("E03", f"画布 {self.w:.0f}x{self.h:.0f} 过小，检查是否漏算高度")

        width = (self.root.get("width") or "").strip()
        if self.mode == "inline":
            if width != "100%":
                self.err("E02", f'对话内图必须 width="100%"，实际 "{width}"')
        else:
            wv = num(self.root, "width")
            if wv is None:
                self.err("E02", '文件版必须有数字 width，如 width="680"')
            elif abs(wv - self.w) > 0.5:
                self.err("E02", f"文件版 width({wv}) 应与 viewBox 宽({self.w:.0f}) 一致")

    def check_title(self):
        t = self.root.find("{*}title") if self.root.find("{*}title") is not None else self.root.find("title")
        if t is None or not (t.text or "").strip():
            self.err("E12", "缺少 <title>，一张图应该能被一句话命名")

    def check_background(self):
        skip = {"title", "desc", "defs", "metadata", "style", "g"}
        first = None
        for el in list(self.root):
            n = loc(el.tag)
            if n in skip and n != "g":
                continue
            first = el
            break
        while first is not None and loc(first.tag) == "g":
            first = list(first)[0] if len(first) else None
        if first is None or loc(first.tag) != "rect":
            self.err("E09", "根节点第一个绘制元素必须是铺满画布的白色 <rect>（否则 PNG 透明底）")
            return
        x, y = num(first, "x", 0), num(first, "y", 0)
        w, h = num(first, "width", 0), num(first, "height", 0)
        fill = (first.get("fill") or "").strip().lower()
        if abs(x) > 0.5 or abs(y) > 0.5 or abs(w - self.w) > 0.5 or abs(h - self.h) > 0.5:
            self.err("E09", f"白色底 rect 应铺满 0,0,{self.w:.0f},{self.h:.0f}，实际 {x},{y},{w},{h}")
        if fill not in ("#ffffff", "#fff", "white"):
            self.err("E09", f'白色底 rect 的 fill 应为 #ffffff，实际 "{fill}"')

    # ---------- 几何与引用 ----------
    def _is_bg(self, el):
        return (abs(num(el, "x", -1)) < 0.5 and abs(num(el, "y", -1)) < 0.5
                and abs(num(el, "width", 0) - (self.w or 0)) < 0.5)

    def check_bounds(self):
        if not self.w:
            return
        bottom = self.h - SAFE_BOTTOM
        for el in self.root.iter():
            n = loc(el.tag)
            if n == "rect":
                if self._is_bg(el):
                    continue
                x, y = num(el, "x", 0), num(el, "y", 0)
                w, h = num(el, "width", 0), num(el, "height", 0)
                pts = [(x, y), (x + w, y + h)]
            elif n == "circle":
                cx, cy, r = num(el, "cx", 0), num(el, "cy", 0), num(el, "r", 0)
                pts = [(cx - r, cy - r), (cx + r, cy + r)]
            elif n == "line":
                pts = [(num(el, "x1", 0), num(el, "y1", 0)), (num(el, "x2", 0), num(el, "y2", 0))]
            elif n == "text":
                pts = [(num(el, "x", 0), num(el, "y", 0))]
            elif n in ("polyline", "polygon"):
                raw = [float(v) for v in re.findall(r"-?\d+\.?\d*", el.get("points") or "")]
                pts = list(zip(raw[0::2], raw[1::2])) or []
            elif n == "path":
                raw = [float(v) for v in re.findall(r"-?\d+\.?\d*", el.get("d") or "")]
                if raw and (min(raw) < -60 or max(raw) > max(self.w, self.h) + 60):
                    self.err("E05", f"path 坐标明显越界: {el.get('d')[:60]}...")
                continue
            else:
                continue
            for px, py in pts:
                if px < SAFE - 1.5 or px > self.w - SAFE + 1.5 or py < SAFE - 1.5 or py > bottom + 1.5:
                    snippet = (el.text or "").strip()[:12] if n == "text" else ""
                    self.err("E05", f"<{n}> 越界 ({px:.0f},{py:.0f}) {snippet}"
                                    f" —— 安全区 x[{SAFE},{self.w - SAFE:.0f}] y[{SAFE},{bottom:.0f}]")
                    break

    def check_refs(self):
        refs = set(re.findall(r"url\(#([^)\s]+)\)", self.text))
        ids = {el.get("id") for el in self.root.iter() if el.get("id")}
        for r in sorted(refs - ids):
            self.err("E06", f"引用了不存在的 id: url(#{r})")
        # marker 必须带 marker-end 才生效，孤立的 marker 是噪音
        for el in self.root.iter():
            if loc(el.tag) == "marker" and el.get("id"):
                mid = el.get("id")
                if not re.search(r"marker-(?:start|mid|end)=\"url\(#%s\)\"" % re.escape(mid), self.text):
                    self.err("E06", f'marker id="{mid}" 定义了但没有任何元素用它')

    def check_style(self):
        if re.search(r'style="[^"]*var\(', self.text):
            self.err("E07", 'style 属性内出现 var(...)，内层引号会截断 style，颜色全失效')
        if "var(--" in self.text:
            self.err("E08", "浅色图不允许出现 var(--...)，脱宿主后全部变黑；用 palette.md 的十六进制")

    def check_fonts(self):
        for el in self.root.iter():
            v = el.get("font-family")
            if v is None:
                continue
            if norm_font(v) not in ALLOWED_FONTS:
                self.err("E10", f'font-family 不在白名单: "{v}"（只允许 Microsoft YaHei / Consolas）')

    # ---------- trace 校验 ----------
    def check_trace(self):
        if not self.trace:
            return
        tr = self.trace
        cw, ch = tr.get("canvas", {}).get("w"), tr.get("canvas", {}).get("h")
        if cw and abs(cw - self.w) > 0.5:
            self.err("E04", f"trace 声明画布宽 {cw}，SVG 实际 {self.w:.0f}")
        if ch and abs(ch - self.h) > 0.5:
            self.err("E04", f"trace 声明画布高 {ch}，SVG 实际 {self.h:.0f}")
        g = tr.get("grid") or {}
        if not g:
            return  # 只声明画布（树 / 环类图型没有格子，只校验画布尺寸）
        x0, y0 = g.get("x0", 0), g.get("y0", 0)
        w, h = g.get("w"), g.get("h")
        gapx, pitchy = g.get("gapx", 0), g.get("pitchy", 0)
        if None in (w, h) or not pitchy:
            self.err("E04", "trace 的 grid 缺少 w / h / pitchy")
            return
        matrix = g.get("kind") == "matrix"
        band = g.get("kind") == "band"

        rects = []
        for el in self.root.iter():
            if loc(el.tag) != "rect" or self._is_bg(el):
                continue
            rects.append((num(el, "x", 0), num(el, "y", 0),
                          num(el, "width", 0), num(el, "height", 0),
                          num(el, "stroke-width", 0)))

        texts = [(el.get("x"), el.get("y"), (el.text or "").strip(), el.get("text-anchor"))
                 for el in self.root.iter() if loc(el.tag) == "text"]

        for st in tr.get("stages", []):
            row = st.get("row", 0)
            label = st.get("label", f"row{row}")
            top = y0 + row * pitchy
            need = st.get("len")
            if band:
                # 条带型：该行只能有一条带，宽度与左端都必须由 left/len 换算得出
                strip = [r for r in rects if abs(r[3] - h) <= 1 and abs(r[1] - top) <= 2]
                if len(strip) != 1:
                    self.err("E13", f"[{label}] 应有 1 条条带，实际数到 {len(strip)} 条")
                else:
                    left = st.get("left")
                    if left is not None:
                        exp_x = x0 + left * (w + gapx)
                        if abs(strip[0][0] - exp_x) > 1:
                            self.err("E13", f"[{label}] 条带左端应对齐第 {left} 格（x={exp_x:.0f}），"
                                            f"实际 {strip[0][0]:.0f}")
                    if need is not None:
                        exp_w = need * (w + gapx) - gapx
                        if abs(strip[0][2] - exp_w) > 1:
                            self.err("E13", f"[{label}] 条带应为 {need} 格宽（{exp_w:.0f}px），"
                                            f"实际 {strip[0][2]:.0f}px —— 检查 left/right 换算")
            elif need is not None:
                cells = [r for r in rects
                         if abs(r[2] - w) <= 1 and abs(r[3] - h) <= 1 and abs(r[1] - top) <= 2]
                if len(cells) != need:
                    self.err("E13", f"[{label}] 应有 {need} 个格子，实际数到 {len(cells)} 个")

            for name, spec in (st.get("pointers") or {}).items():
                hits = [t for t in texts if t[2] == name or t[2].startswith(name + " ")]
                if not hits:
                    self.err("E15", f"[{label}] 找不到指针文字 {name}")
                    continue
                if isinstance(spec, dict) and spec.get("side") == "right":
                    continue
                if isinstance(spec, dict) and "highlight" in spec:
                    spec = spec["highlight"]
                    hl = st.get("cur", {}).get("highlight", spec) if st.get("cur") else spec
                    if matrix:
                        r_, c_ = hl
                        exp_x = x0 + c_ * (w + gapx)
                        exp_y = y0 + r_ * pitchy
                    else:
                        exp_x = x0 + hl * (w + gapx)
                        exp_y = top
                    ok = any(abs(r[0] - exp_x) <= 2 and abs(r[1] - exp_y) <= 2 and r[4] >= 2
                             for r in rects)
                    if not ok:
                        self.err("E16", f"[{label}] 高亮格 {hl} 应描边加粗（stroke-width>=2）且落在 ({exp_x:.0f},{exp_y:.0f})")
                    continue

                if matrix and isinstance(spec, (list, tuple)):
                    r_, c_ = spec
                    exp_x = x0 + c_ * (w + gapx) + w / 2
                    exp_y = y0 + r_ * pitchy + h / 2
                    tol_y = 20
                else:
                    below = isinstance(spec, dict) and spec.get("below")
                    above2 = isinstance(spec, dict) and spec.get("above2")
                    idx = spec["at"] if isinstance(spec, dict) else int(spec)
                    exp_x = x0 + idx * (w + gapx) + w / 2
                    exp_y = top + h + 15 if below else (top - 20 if above2 else top - 8)
                    tol_y = 6

                pts = [(float(h[0]), float(h[1])) for h in hits
                       if h[0] is not None and h[1] is not None]
                if not pts:
                    self.err("E14", f"[{label}] 指针 {name} 没有可用坐标")
                    continue
                # 同名指针每行都有；锚点 y 是确定的，先按纵向最近挑出属于这一行的那个
                px, py = min(pts, key=lambda p: abs(p[1] - exp_y))
                if abs(px - exp_x) > 6 or abs(py - exp_y) > tol_y:
                    self.err("E14", f"[{label}] 指针 {name} 应落在 ({exp_x:.0f}, {exp_y:.0f})"
                                    f"（下标 {spec}），实际 ({px:.0f}, {py:.0f})")

    # ---------- 规范合规：字号 / 色值 / 线宽 / 版式 ----------
    def texts(self):
        out = []
        for el in self.root.iter():
            if loc(el.tag) != "text":
                continue
            x, y = num(el, "x"), num(el, "y")
            if x is None or y is None:
                continue
            out.append({"x": x, "y": y, "size": num(el, "font-size"),
                        "mono": norm_font(el.get("font-family") or "") == "consolas,monospace",
                        "text": (el.text or "").strip()})
        return out

    def check_typography(self):
        ts = self.texts()
        for t in ts:
            if t["size"] is None:
                self.err("E17", f'<text> 缺 font-size: "{t["text"][:12]}"')
                continue
            s = t["size"]
            if s < 9 or s > 15:
                self.err("E17", f"字号 {s:g} 不在 9–15 区间: \"{t['text'][:12]}\"")
            if abs(t["y"] - 44) <= 2 and s != 13:
                self.err("E17", f'标题应 13px，实际 {s:g}px: "{t["text"][:14]}"')
            if abs(t["y"] - 76) <= 2 and s != 11:
                self.err("E17", f'图例应 11px，实际 {s:g}px: "{t["text"][:14]}"')
            if abs(t["y"] - (self.h - 26)) <= 3 and s != 11:
                self.err("E17", f'脚注应 11px，实际 {s:g}px: "{t["text"][:14]}"')

        # 每个格子里至少要有一个 ≥13px 的数值（两行节点允许第二行更小）
        for el in self.root.iter():
            if loc(el.tag) != "rect" or self._is_bg(el):
                continue
            rx, ry = num(el, "x", 0), num(el, "y", 0)
            rw, rh = num(el, "width", 0), num(el, "height", 0)
            if not (40 <= rw <= 130 and 20 <= rh <= 60):
                continue
            inner = [t["size"] for t in ts
                     if t["mono"] and t["size"] is not None
                     and rx <= t["x"] <= rx + rw and ry <= t["y"] <= ry + rh]
            if inner and max(inner) < 13:
                self.err("E17", f"格子 ({rx:.0f},{ry:.0f}) 内最大字号只有 {max(inner):g}px，"
                                f"格内数值应 ≥13px")

    def check_colors(self):
        pal = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                           "..", "references", "palette.md")
        allowed = set()
        if os.path.isfile(pal):
            with open(pal, "r", encoding="utf-8") as f:
                allowed = {c.upper() for c in re.findall(r"#[0-9a-fA-F]{6}", f.read())}
        if not allowed:
            return
        for el in self.root.iter():
            for attr in ("fill", "stroke"):
                v = (el.get(attr) or "").strip()
                if not v or v.startswith("url(") or v in ("none", "transparent", "context-stroke"):
                    continue
                if not v.startswith("#"):
                    self.err("E18", f'{attr}="{v}" 必须用 palette.md 的十六进制色值')
                elif v.upper() not in allowed:
                    self.err("E18", f'{attr}="{v}" 不在 palette.md 里')

    def check_stroke(self):
        for el in self.root.iter():
            v = num(el, "stroke-width")
            if v is None:
                continue
            if v not in (0.5, 1, 1.5, 2):
                self.err("E19", f"stroke-width={v:g} 不在允许集合 {{0.5, 1, 1.5, 2}}")

    def check_layout(self):
        ts = self.texts()
        if not any(abs(t["y"] - 44) <= 2 for t in ts):
            self.err("E20", "缺少标题：内容区第一行应在 y=44（13px）")
        if not any(abs(t["y"] - (self.h - 26)) <= 3 for t in ts):
            self.err("E20", f"缺少脚注：应在 y={self.h - 26:.0f}（H-26，11px）")

    # ---------- 不变式（语义层） ----------
    def vars_of(self, st):
        """把指针 / state / left / right 里的数值汇总成一份变量表。"""
        v = {}
        for src in (st.get("pointers") or {}).items():
            k, spec = src
            if isinstance(spec, bool):
                continue
            if isinstance(spec, (int, float)):
                v[k] = spec
            elif isinstance(spec, dict) and isinstance(spec.get("at"), (int, float)):
                v[k] = spec["at"]
        for k in ("left", "right"):
            if isinstance(st.get(k), (int, float)) and not isinstance(st.get(k), bool):
                v[k] = st[k]
        for k, val in (st.get("state") or {}).items():
            if isinstance(val, (int, float)) and not isinstance(val, bool):
                v[k] = val
        return v

    def check_rules(self):
        if not self.trace:
            return
        rules = self.trace.get("rules") or []
        if not rules:
            return
        stages = self.trace.get("stages") or []
        for rule in rules:
            if rule not in RULES:
                self.err("E21", f"未知规则「{rule}」，只能引用：{'、'.join(RULES)}")
                continue
            if rule == "merge-from-back":
                for st in stages:
                    v, lab = self.vars_of(st), st.get("label")
                    missing = sorted({"i", "j", "k"} - set(v))
                    if missing:
                        self.err("E21", f"[{lab}] merge-from-back 缺变量 {missing}")
                        continue
                    if v["k"] != v["i"] + v["j"] + 1:
                        self.err("E21", f"[{lab}] k == i+j+1 不成立：k={v['k']}，"
                                        f"i+j+1={v['i']}+{v['j']}+1={v['i'] + v['j'] + 1}")
            elif rule == "sliding-window":
                for st in stages:
                    v, lab = self.vars_of(st), st.get("label")
                    if "left" not in v or "right" not in v:
                        self.err("E21", f"[{lab}] sliding-window 需要 left / right")
                        continue
                    if not (0 <= v["left"] <= v["right"]):
                        self.err("E21", f"[{lab}] 应满足 0 <= left <= right，"
                                        f"实际 left={v['left']}, right={v['right']}")
                    ln = st.get("len")
                    if ln is not None and v["right"] - v["left"] + 1 != ln:
                        self.err("E21", f"[{lab}] 窗口长度不符：right-left+1="
                                        f"{v['right'] - v['left'] + 1}，len={ln}")
            elif rule == "slow-fast":
                for st in stages:
                    v, lab = self.vars_of(st), st.get("label")
                    if "slow" not in v or "fast" not in v:
                        self.err("E21", f"[{lab}] slow-fast 需要 slow / fast")
                        continue
                    if not (0 <= v["slow"] <= v["fast"]):
                        self.err("E21", f"[{lab}] 应满足 0 <= slow <= fast，"
                                        f"实际 slow={v['slow']}, fast={v['fast']}")
                    if v["fast"] - v["slow"] > 2:
                        self.err("E21", f"[{lab}] fast 比 slow 多走了 "
                                        f"{v['fast'] - v['slow']} 步，最多 2 步")
            elif rule == "monotonic":
                dirs = self.trace.get("monotonic") or {}
                if not dirs:
                    self.err("E21", "引用了 monotonic 但没写 trace.monotonic 方向表")
                for var, d in dirs.items():
                    seq = [(st.get("label"), self.vars_of(st)[var])
                           for st in stages if var in self.vars_of(st)]
                    for (l1, a), (l2, b) in zip(seq, seq[1:]):
                        if d == "down" and b > a:
                            self.err("E21", f"[{l2}] monotonic 要求 {var} 只减，"
                                            f"但 {l1} 的 {a} → {l2} 的 {b} 变大了")
                        elif d == "up" and b < a:
                            self.err("E21", f"[{l2}] monotonic 要求 {var} 只增，"
                                            f"但 {l1} 的 {a} → {l2} 的 {b} 变小了")

    # ---------- 主流程 ----------
    def run(self):
        if not self.load():
            return self.report()
        self.check_canvas()
        self.check_title()
        self.check_background()
        self.check_bounds()
        self.check_refs()
        self.check_style()
        self.check_fonts()
        self.check_typography()
        self.check_colors()
        self.check_stroke()
        self.check_layout()
        self.check_trace()
        self.check_rules()
        return self.report()

    def report(self):
        name = os.path.basename(self.path)
        if not self.errors:
            extra = " + trace" if self.trace else ""
            print(f"OK    {name}  {self.w:.0f}x{self.h:.0f}{extra}")
            return 0
        print(f"FAIL  {name}  {len(self.errors)} 处问题")
        for code, msg in self.errors:
            print(f"  [{code}] {msg}")
        return 1


def main():
    ap = argparse.ArgumentParser(description="校验推演图 SVG")
    ap.add_argument("svg")
    ap.add_argument("--trace", default=None, help="trace.json 路径，提供后额外校验格子数与指针落点")
    ap.add_argument("--mode", choices=["inline", "file"], default="inline",
                    help="inline = 对话内图（width=100%%）；file = 导出文件（width 为数字）")
    ap.add_argument("--max-width", type=float, default=900)
    args = ap.parse_args()

    if not os.path.isfile(args.svg):
        raise SystemExit(f"找不到文件: {args.svg}")
    trace = None
    if args.trace:
        if not os.path.isfile(args.trace):
            raise SystemExit(f"找不到 trace: {args.trace}")
        with open(args.trace, "r", encoding="utf-8") as f:
            trace = json.load(f)

    return Checker(args.svg, trace, args.mode, args.max_width).run()


if __name__ == "__main__":
    sys.exit(main())
