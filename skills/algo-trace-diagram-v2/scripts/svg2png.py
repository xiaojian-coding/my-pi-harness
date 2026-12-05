#!/usr/bin/env python3
"""SVG -> PNG（默认 2 倍分辨率），调用本机 Edge / Chrome 的 headless 模式。

用法:
    python svg2png.py input.svg output.png [--scale 2] [--browser PATH]

说明:
- 自动从 SVG 的 width/height 或 viewBox 读取画布尺寸
- 内部先复制到英文临时路径再渲染，避免中文文件名导致渲染失败
- 输出尺寸 = 画布尺寸 x scale
"""

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

BROWSERS = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/usr/bin/microsoft-edge",
    "/usr/bin/google-chrome",
    "/usr/bin/chromium",
]


def find_browser(explicit=None):
    if explicit:
        if not os.path.isfile(explicit):
            raise SystemExit(f"指定的浏览器不存在: {explicit}")
        return explicit
    env = os.environ.get("BROWSER_PATH")
    if env and os.path.isfile(env):
        return env
    for p in BROWSERS:
        if os.path.isfile(p):
            return p
    for name in ("msedge", "google-chrome", "chrome", "chromium"):
        p = shutil.which(name)
        if p:
            return p
    raise SystemExit("找不到 Edge / Chrome，请用 --browser 指定可执行文件路径")


def read_size(svg_text):
    def grab(attr):
        # 只接受纯数字或带 px 的值；width="100%" 这类百分比不算，
        # 前面加 (?<![-\w]) 避免误匹配 stroke-width="1"
        m = re.search(r'(?<![-\w])' + attr + r'\s*=\s*"([0-9.]+)(?:px)?"', svg_text)
        return float(m.group(1)) if m else None

    w, h = grab("width"), grab("height")
    if w and h:
        return int(w), int(h)

    m = re.search(
        r'viewBox\s*=\s*"[-0-9.]+[\s,]+[-0-9.]+[\s,]+([0-9.]+)[\s,]+([0-9.]+)"',
        svg_text,
    )
    if m:
        return int(float(m.group(1))), int(float(m.group(2)))

    raise SystemExit("无法读取 SVG 尺寸：请给 <svg> 补上 width/height 或 viewBox")


def png_size(path):
    with open(path, "rb") as f:
        head = f.read(24)
    if head[:8] != b"\x89PNG\r\n\x1a\n":
        raise SystemExit("输出不是合法 PNG")
    return int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big")


def render(svg_path, png_path, scale=2, browser=None):
    browser = find_browser(browser)
    svg_path = os.path.abspath(svg_path)
    png_path = os.path.abspath(png_path)

    with open(svg_path, "r", encoding="utf-8") as f:
        text = f.read()
    w, h = read_size(text)

    tmpdir = tempfile.mkdtemp(prefix="svg2png_")
    tmp_svg = os.path.join(tmpdir, "in.svg")
    tmp_png = os.path.join(tmpdir, "out.png")
    shutil.copy(svg_path, tmp_svg)

    cmd = [
        browser,
        "--headless",
        "--disable-gpu",
        "--hide-scrollbars",
        "--no-first-run",
        f"--force-device-scale-factor={scale}",
        f"--window-size={w},{h}",
        f"--screenshot={tmp_png}",
        "--default-background-color=FFFFFFFF",
        Path(tmp_svg).as_uri(),
    ]

    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120)

    if not os.path.isfile(tmp_png):
        shutil.rmtree(tmpdir, ignore_errors=True)
        raise SystemExit(
            "渲染失败，浏览器没有产出文件。\n"
            f"命令: {' '.join(cmd)}\n"
            f"stderr: {(proc.stderr or '')[-800:]}"
        )

    os.makedirs(os.path.dirname(png_path) or ".", exist_ok=True)
    shutil.move(tmp_png, png_path)
    shutil.rmtree(tmpdir, ignore_errors=True)

    pw, ph = png_size(png_path)
    expect = (w * scale, h * scale)
    note = "" if (pw, ph) == expect else f"（预期 {expect[0]}x{expect[1]}）"
    print(f"OK  {png_path}  {pw}x{ph}{note}")
    return png_path


def main():
    ap = argparse.ArgumentParser(description="把 SVG 渲染成 PNG")
    ap.add_argument("svg")
    ap.add_argument("png")
    ap.add_argument("--scale", type=int, default=2, help="缩放倍数，默认 2")
    ap.add_argument("--browser", default=None, help="浏览器可执行文件路径")
    args = ap.parse_args()

    if not os.path.isfile(args.svg):
        raise SystemExit(f"找不到输入文件: {args.svg}")

    render(args.svg, args.png, args.scale, args.browser)


if __name__ == "__main__":
    sys.exit(main())
