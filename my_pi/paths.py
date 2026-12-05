"""
my_pi.paths —— 统一的项目路径工具

项目里到处需要"项目根目录"（sessions/memory/skills 等都在根下）。
之前每个文件各自用 os.path.dirname(...) 数层数算根——层数要和文件所在深度匹配，
文件一移动或新文件数错层数，就会算错根（文件读写到错误位置）。

统一从这里取：不管调用者在哪个子模块，都基于 my_pi 包位置算，永远正确。
"""

import os

import my_pi


def project_root():
    """项目根目录 = my_pi 包的上一级目录（与调用者所在子模块无关，永远算对）。"""
    return os.path.dirname(os.path.dirname(os.path.abspath(my_pi.__file__)))
