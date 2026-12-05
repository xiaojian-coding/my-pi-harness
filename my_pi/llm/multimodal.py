"""
my_pi.llm.multimodal —— 多模态内容构造（图片）

把用户在输入里写的 @图片路径 解析成"多模态内容块"（图片转 base64），让模型能"看图"。
普通文本输入是字符串，但图片不能是字符串，要用 OpenAI 兼容的"内容块数组"
格式用 OpenAI 兼容（DeepSeek/OpenAI 都支持）：
  {"type": "image_url", "image_url": {"url": "data:image/png;base64,..."}}

用法：
  blocks, clean_text = build_multimodal_content(user_input, workspace_root)
  # 若含图片 → content 变块数组；否则返回 (None, 原文)
"""

import base64
import os
import re

# 支持的图片格式
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".webp"}

# 匹配 @路径（相对/绝对，不含空格；允许带引号）
_AT_RE = re.compile(r'@("?)([^\s"]+\.(?:png|jpg|jpeg|gif|webp))\1', re.IGNORECASE)


def _resolve(path, root):
    if os.path.isabs(path):
        return path
    return os.path.join(root, path)


def _media_type(path):
    ext = os.path.splitext(path)[1].lower()
    return {
        ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
        ".gif": "image/gif", ".webp": "image/webp",
    }.get(ext, "image/png")


def build_multimodal_content(user_input, workspace_root):
    """
    解析 user_input 里的 @图片路径，返回 (content, clean_text)：
      - 有图片：content = [{"type":"text","text":剩余文本}, {"type":"image_url",...}, ...]
      - 没图片：返回 (None, 原文)（调用方用纯文本）
    """
    matches = list(_AT_RE.finditer(user_input))
    if not matches:
        return None, user_input  # 没 @图片 → 返回 (None, 原文)，调用方用纯文本

    image_blocks = []
    for m in matches:
        path = _resolve(m.group(2), workspace_root)
        if not os.path.isfile(path):  # 文件不存在 → 跳过
            continue
        try:
            with open(path, "rb") as f:
                b64 = base64.b64encode(f.read()).decode("utf-8")  # 图片转 base64
        except OSError:
            continue
        image_blocks.append({
            "type": "image_url",
            "image_url": {"url": f"data:{_media_type(path)};base64,{b64}"},
        })

    if not image_blocks:
        return None, user_input

    # 去掉 @图片路径，剩下的作为文本
    clean_text = _AT_RE.sub("", user_input).strip()
    if not clean_text:
        clean_text = "请描述/分析这张图片。"  # 只发图不说话 → 加个默认提示

    content = [{"type": "text", "text": clean_text}] + image_blocks
    return content, clean_text
