#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""doc_tool.py 的回归测试。改脚本前后都跑一遍。

    python selftest.py
退出码 0 = 全过。
"""
import io
import os
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.join(HERE, 'doc_tool.py')
PY = sys.executable

sys.path.insert(0, HERE)
import doc_tool  # noqa: E402  纯函数直接测，不必走 CLI

CASES = []


def case(fn):
    CASES.append(fn)
    return fn


def run(*args):
    p = subprocess.run([PY, TOOL] + list(args), capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    return p.returncode, (p.stdout or '') + (p.stderr or '')


def write(path, content):
    io.open(path, 'w', encoding='utf-8', newline='\n').write(content)


def read(path):
    return io.open(path, encoding='utf-8').read()


@case
def t01_setext_not_broken(tmp):
    """替换后正文与 --- 之间必须有空行，否则 --- 变成 setext 标题。"""
    doc = os.path.join(tmp, 'a.md')
    new = os.path.join(tmp, 'n.md')
    write(doc, '## 2. B\n\n旧内容\n\n---\n\n## 3. C\n\nC\n')
    write(new, '## 2. B\n\n新内容\n')
    rc, out = run('replace-section', doc, '2. B', new)
    assert rc == 0, out
    lines = read(doc).splitlines()
    i = lines.index('新内容')
    assert lines[i + 1] == '', '正文后缺空行：%r' % lines[i + 1:i + 3]
    assert lines[i + 2] == '---', '分隔线位置不对：%r' % lines[i:i + 4]


@case
def t02_no_fuzzy_anchor(tmp):
    """锚点不存在时只报错，绝不替换相近标题。"""
    doc = os.path.join(tmp, 'b.md')
    new = os.path.join(tmp, 'n.md')
    original = '## 2. BB\n\nBB 内容\n\n## 3. C\n\nC 内容\n'
    write(doc, original)
    write(new, '## 2. B\n\n新内容\n')
    rc, out = run('replace-section', doc, '2. B', new)
    assert rc != 0, '本该拒绝，却返回 0：%s' % out
    assert '未找到' in out or 'not found' in out, out
    assert read(doc) == original, '文件被改动了'


@case
def t03_heading_must_match(tmp):
    """新内容首个标题必须等于锚点。"""
    doc = os.path.join(tmp, 'c.md')
    new = os.path.join(tmp, 'n.md')
    original = '## 2. B\n\n旧\n\n## 3. C\n\nC\n'
    write(doc, original)
    write(new, '## 完全不同的标题\n\n新内容\n')
    rc, out = run('replace-section', doc, '2. B', new)
    assert rc != 0, '本该拒绝：%s' % out
    assert '不一致' in out, out
    assert read(doc) == original, '文件被改动了'


@case
def t04_fence_pseudo_heading(tmp):
    """代码块里的 ## 不算标题，节不能被提前截断。"""
    doc = os.path.join(tmp, 'd.md')
    write(doc, '## 1. A\n\n前文\n\n```markdown\n## 伪标题\n```\n\n正文结尾\n\n---\n\n## 2. B\n\nB\n')
    rc, out = run('extract', doc, '1. A')
    assert rc == 0, out
    assert '正文结尾' in out, '节被截断，伪标题被当成真标题：\n%s' % out


@case
def t05_jump_number_warned(tmp):
    """2.1 之后直接 2.3 → 提醒缺 2.2。"""
    doc = os.path.join(tmp, 'e.md')
    write(doc, '## 2.1 A\n\nx\n\n## 2.3 C\n\ny\n')
    rc, out = run('check', doc)
    assert '缺 2' in out, out


@case
def t06_bare_xxx_not_flagged(tmp):
    """示例里的 xxx 不误报；TODO 要报。"""
    doc = os.path.join(tmp, 'f.md')
    write(doc, '## 1. A\n\n`XxxChange` 与 `"xxx"`、`xxx.jar` 都是合法写法。\n')
    rc, out = run('check', doc)
    assert rc == 0, '误报了示例里的 xxx：\n%s' % out

    bad = os.path.join(tmp, 'f2.md')
    write(bad, '## 1. A\n\n这里 TODO 还没写。\n')
    rc2, out2 = run('check', bad)
    assert rc2 != 0 and 'TODO' in out2, out2


@case
def t07_clean_doc_passes(tmp):
    """干净文档必须零问题通过。"""
    doc = os.path.join(tmp, 'g.md')
    write(doc, '## 1. A\n\n`XxxChange` 示例。\n\n## 2. B\n\n详见 1.\n')
    rc, out = run('check', doc)
    # "详见 1." 末尾没有数字，正则不会匹配，因此不应报错
    assert rc == 0, out


@case
def t08_duplicate_anchor(tmp):
    """同名标题两次 → 拒绝，要求加节号。"""
    doc = os.path.join(tmp, 'h.md')
    new = os.path.join(tmp, 'n.md')
    write(doc, '## 1. A\n\nx\n\n## 1. A\n\ny\n')
    write(new, '## 1. A\n\nz\n')
    rc, out = run('replace-section', doc, '1. A', new)
    assert rc != 0, out
    assert '重复' in out, out


@case
def t09_inline_code_not_flagged(tmp):
    """规则表里的 `TODO`、举例用的 `见 2.1.3` 不算违规；真 TODO 仍要报。"""
    doc = os.path.join(tmp, 'i.md')
    write(doc,
          '# T\n\n## 1. A\n\n'
          '| 检查项 | 实现 |\n|---|---|\n| `TODO` / `FIXME` | ✅ |\n\n'
          '已经在别处解释过，用指针：`（定义见 2.1.3）`\n')
    rc, out = run('check', doc)
    assert rc == 0, '行内代码里的规则示例被误报：\n%s' % out

    bad = os.path.join(tmp, 'i2.md')
    write(bad, '# T\n\n## 1. A\n\n这里 TODO 还没写完。\n')
    rc2, out2 = run('check', bad)
    assert rc2 != 0 and 'TODO' in out2, '真占位符没报：\n%s' % out2


@case
def t10_refs_uses_index(tmp):
    """裸文件名的解析必须是查表，不能每个名字重走一遍树。"""
    root = os.path.join(tmp, 'repo')
    names = []
    for d in range(120):
        p = os.path.join(root, 'M%03d' % d, 'src')
        os.makedirs(p)
        for f in range(15):
            fn = 'File%03d_%02d.cs' % (d, f)
            write(os.path.join(p, fn), '\n'.join('l%d' % i for i in range(1, 21)) + '\n')
            names.append(fn)

    for p in (os.path.join(root, 'M001', 'src'), os.path.join(root, 'M002', 'src')):
        write(os.path.join(p, 'MainController.cs'), 'x\n' * 40)

    one = os.path.join(tmp, 'one.md')
    write(one, '# T\n\n见 `File000_00.cs:10`。\n')
    many = os.path.join(tmp, 'many.md')
    write(many, '# T\n\n' + '\n'.join('见 `%s:10`。' % n for n in names[:60]) + '\n')
    amb = os.path.join(tmp, 'amb.md')
    write(amb, '# T\n\n见 `MainController.cs:30`。\n')

    t0 = time.time()
    rc1, out1 = run('refs', one, root)
    t1 = time.time()
    rc2, out2 = run('refs', many, root)
    t2 = time.time()
    rc3, out3 = run('refs', amb, root)

    assert rc1 == 0 and '命中 1' in out1, out1
    assert rc2 == 0 and '命中 60' in out2, out2
    assert rc3 == 0 and '命中 1' in out3, '同名两份应按"存在且行号不越界"命中：\n%s' % out3

    ratio = (t2 - t1) / max(t1 - t0, 1e-6)
    assert ratio < 6, ('60 条引用耗时是 1 条的 %.1f 倍（%.2fs vs %.2fs），'
                       '说明仍在按名字重走树' % (ratio, t2 - t1, t1 - t0))


@case
def t11_backup_no_overwrite(tmp):
    """同一秒内连备两次，不能覆盖前一份。"""
    doc = os.path.join(tmp, 'j.md')
    write(doc, '## 2. B\n\n内容\n')
    rc1, out1 = run('backup', doc, '2. B')
    rc2, out2 = run('backup', doc, '2. B')
    assert rc1 == 0 and rc2 == 0, out1 + out2
    files = os.listdir(os.path.join(tmp, 'archive'))
    assert len(files) == 2, '两次备份只留下 %d 个文件：%s' % (len(files), files)


@case
def t12_table_at_eof(tmp):
    """表格贴着文件末尾时也要检查列数（等不到下一行就漏了）。"""
    doc = os.path.join(tmp, 'k.md')
    write(doc, '# T\n\n## 1. A\n\n| 列1 | 列2 |\n|---|---|\n| a | b | c |\n')
    rc, out = run('check', doc)
    assert rc != 0 and '列数不一致' in out, '末尾表格没被检查：\n%s' % out


@case
def t13_section_map_precise(tmp):
    """改 X/Foo.cs 不能把引用 Y/Foo.cs 的章节也标红。"""
    lines = [
        '## 1.1 甲的说明',
        '见 `X/Foo.cs:10`',
        '## 1.2 乙的说明',
        '见 `Y/Foo.cs:10`',
    ]
    hits = doc_tool.sections_affected(lines, ['pkg/X/Foo.cs'])
    heads = {h[0] for h in hits}
    assert heads == {'1.1 甲的说明'}, heads


@case
def t14_section_map_dedup(tmp):
    """同一行两个引用只算一次；裸文件名按同名全匹配。"""
    lines = [
        '## 2.1 A',
        '`MainController.cs:10` 和 `MainController.cs:20`',
        '## 2.2 B',
        '`Bar.cs:5`',
    ]
    hits = doc_tool.sections_affected(lines, ['src/MainController.cs'])
    assert len(hits) == 1, hits
    assert hits[0][0] == '2.1 A', hits


def main():
    tmp = tempfile.mkdtemp(prefix='doctool-')
    passed = failed = 0
    try:
        for fn in CASES:
            name = fn.__name__
            d = os.path.join(tmp, name)
            os.makedirs(d)
            try:
                fn(d)
                print('  PASS  %s  %s' % (name, (fn.__doc__ or '').strip()))
                passed += 1
            except AssertionError as e:
                print('  FAIL  %s\n        %s' % (name, e))
                failed += 1
            except Exception as e:
                print('  ERR   %s\n        %r' % (name, e))
                failed += 1
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    print('\n%d 通过，%d 失败' % (passed, failed))
    sys.exit(0 if failed == 0 else 1)


if __name__ == '__main__':
    main()
