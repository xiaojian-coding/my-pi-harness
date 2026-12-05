#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""文档拼接与自检工具。

用法：
    python doc_tool.py wc <file>
    python doc_tool.py check <file>
    python doc_tool.py extract <file> "<标题>"
    python doc_tool.py backup <file> "<标题>"
    python doc_tool.py replace-section <file> "<标题>" <新内容文件> [--dry-run]
    python doc_tool.py append <file> <片段文件>
    python doc_tool.py refs <file> <代码根目录> [--strict]
    python doc_tool.py update-plan <file> <代码根目录> [--base <commit>]
    python doc_tool.py update-baseline <file> <commit>

设计原则：
1. 只做精确匹配。找不到就报错并列出候选，绝不"顺手匹配个像的"。
2. 写盘前必须自证：新内容的首个标题 == 锚点，否则拒绝写入。
3. 代码块里的 `# 注释` / `## 一、xxx` 不是标题，一律排除。
"""
import io
import os
import re
import subprocess
import sys
from datetime import datetime

HEAD_RE = re.compile(r'^(#{1,6})\s+(.*\S)\s*$')
NUM_RE = re.compile(r'^(\d+(?:\.\d+)*)(?=$|[\s、.．:：])')
REF_RE = re.compile(
    r'([A-Za-z0-9_][A-Za-z0-9_./\\\-]*\.'
    r'(?:cs|java|xml|xrule|config|csproj|sql|py|js|ts|xaml|yml|yaml|json))'
    r':(\d+)(?:-(\d+))?'
)
INLINE_RE = re.compile(r'`[^`\n]*`')


def strip_code_span(s):
    """去掉行内代码再匹配规则。

    规则表里写 `TODO` / 举例 `见 2.1.3`，都不是真的占位符或悬空引用。
    不剥这一层，"讲规则的那一节"会被自己的检查打回来。
    """
    return INLINE_RE.sub('', s)


# ---------- 读写 ----------

def read_file(path):
    raw = io.open(path, 'rb').read()
    bom = raw.startswith(b'\xef\xbb\xbf')
    text = raw.decode('utf-8-sig')
    crlf = '\r\n' in text
    return text, bom, crlf


def write_file(path, text, bom=False, crlf=False):
    if crlf:
        text = text.replace('\r\n', '\n').replace('\n', '\r\n')
    data = text.encode('utf-8')
    if bom:
        data = b'\xef\xbb\xbf' + data
    io.open(path, 'wb').write(data)


# ---------- 结构识别 ----------

def fence_mask(lines):
    """True 表示该行在代码块内（含围栏行）。"""
    mask = [False] * len(lines)
    inside = False
    for i, l in enumerate(lines):
        if l.lstrip().startswith('```'):
            mask[i] = True
            inside = not inside
            continue
        mask[i] = inside
    return mask


def iter_headings(lines):
    mask = fence_mask(lines)
    out = []
    for i, l in enumerate(lines):
        if mask[i]:
            continue
        m = HEAD_RE.match(l)
        if m:
            out.append((i, len(m.group(1)), m.group(2)))
    return out


def find_section(lines, title):
    """精确匹配标题。找不到时报错并给出候选，不做子串兜底。"""
    heads = iter_headings(lines)
    hits = [(i, lv) for i, lv, t in heads if t == title]

    if len(hits) == 1:
        start, level = hits[0]
    elif len(hits) > 1:
        raise SystemExit('锚点重复（%d 次）：%r，请带上节号或改用更长的标题' % (len(hits), title))
    else:
        near = [t for _, _, t in heads if title and title in t][:5]
        msg = ['锚点未找到：%r' % title]
        if near:
            msg.append('包含该字符串的候选：')
            msg += ['  - %s' % t for t in near]
        msg.append('请从候选里复制完整标题，或先用 extract 看一眼。')
        raise SystemExit('\n'.join(msg))

    end = len(lines)
    for i, lv, _ in heads:
        if i > start and lv <= level:
            end = i
            break
    return start, end, level


def first_heading(text):
    for l in text.splitlines():
        m = HEAD_RE.match(l)
        if m:
            return m.group(2)
    return None


# ---------- 命令 ----------

def cmd_wc(path):
    text, _, _ = read_file(path)
    lines = text.splitlines()
    fences = sum(1 for l in lines if l.startswith('```'))
    print('文件   %s' % path)
    print('行数   %d' % len(lines))
    print('字符   %d' % len(text))
    print('围栏   %d %s' % (fences, '(配对)' if fences % 2 == 0 else '⚠️ 奇数，未配对'))


def cmd_extract(path, title):
    text, _, _ = read_file(path)
    lines = text.splitlines()
    s, e, _ = find_section(lines, title)
    for i in range(s, e):
        print('%6d\t%s' % (i + 1, lines[i]))


def cmd_backup(path, title):
    text, bom, crlf = read_file(path)
    lines = text.splitlines()
    s, e, _ = find_section(lines, title)
    body = '\n'.join(lines[s:e]).rstrip() + '\n'

    arch = os.path.join(os.path.dirname(os.path.abspath(path)), 'archive')
    if not os.path.isdir(arch):
        os.makedirs(arch)

    stem = re.sub(r'[^\w\u4e00-\u9fa5.-]+', '_', title)[:40]
    stamp = datetime.now().strftime('%Y%m%d-%H%M%S')
    out = os.path.join(arch, '%s-%s.md' % (stem, stamp))
    n = 2
    while os.path.exists(out):          # 同一秒内连备两次，不覆盖前一份
        out = os.path.join(arch, '%s-%s-%d.md' % (stem, stamp, n))
        n += 1
    write_file(out, body, bom, crlf)
    print('已备份 %d 行 → %s' % (len(body.splitlines()), out))


def cmd_replace(path, title, newfile, dry_run=False):
    text, bom, crlf = read_file(path)
    lines = text.splitlines(True)
    plain = [l.rstrip('\r\n') for l in lines]
    s, e, _ = find_section(plain, title)

    new_text, _, _ = read_file(newfile)
    got = first_heading(new_text)
    if got != title:
        raise SystemExit(
            '拒绝写入：新内容的首个标题是 %r，与锚点 %r 不一致。\n'
            '要么改新内容的标题，要么换锚点——不要依赖工具去猜。' % (got, title))

    body = new_text.rstrip('\n')

    had_sep = ''.join(lines[s:e]).rstrip().endswith('---')
    # 正文与分隔线之间必须留空行，否则 `---` 会被解析成 setext 二级标题
    sep = '\n\n---\n\n' if had_sep else '\n\n'

    merged = ''.join(lines[:s]) + body + sep + ''.join(lines[e:]).lstrip('\n')
    print('替换「%s」%d 行 → %d 行；全文 %d → %d 行'
          % (title, e - s, len(body.splitlines()), len(lines), len(merged.splitlines())))

    if dry_run:
        print('(dry-run，未写盘)')
        return
    write_file(path, merged, bom, crlf)


def cmd_append(path, piece):
    text, bom, crlf = read_file(path)
    add, _, _ = read_file(piece)
    merged = text.rstrip('\n') + '\n\n---\n\n' + add.lstrip('\n').rstrip('\n') + '\n'
    write_file(path, merged, bom, crlf)
    print('已追加 %d 行；全文 %d 行' % (len(add.splitlines()), len(merged.splitlines())))


def cmd_check(path):
    text, _, _ = read_file(path)
    lines = text.splitlines()
    mask = fence_mask(lines)
    problems = []
    warns = []

    fences = [i + 1 for i, l in enumerate(lines) if l.startswith('```')]
    if len(fences) % 2:
        problems.append('代码围栏 %d 个（奇数），第 %d 行未闭合' % (len(fences), fences[-1]))

    heads = iter_headings(lines)

    # 节号重复
    seen = {}
    for i, _, t in heads:
        m = NUM_RE.match(t)
        if m:
            seen.setdefault(m.group(1), []).append(i + 1)
    for k, v in seen.items():
        if len(v) > 1:
            problems.append('节号重复：%s 出现在行 %s' % (k, v))

    # 节号跳号（同层级同前缀内）
    groups = {}
    for _, lv, t in heads:
        m = NUM_RE.match(t)
        if not m:
            continue
        parts = m.group(1).split('.')
        groups.setdefault((lv, '.'.join(parts[:-1])), set()).add(int(parts[-1]))
    for (lv, prefix), got in groups.items():
        if len(got) < 2:
            continue
        missing = sorted(set(range(min(got), max(got) + 1)) - got)
        if missing:
            warns.append('%s 的子节号缺 %s（已有 %d 个）'
                         % (prefix or '顶层', ','.join(str(x) for x in missing), len(got)))

    # 章末自检 / 小结（提醒级：短章节可以只写三行）
    for idx, (hi, lv, title) in enumerate(heads):
        if lv not in (1, 2):
            continue
        if not re.match(r'^(第.+章|\d+(?:[、\s]|\.(?!\d)))', title):
            continue          # 跳过文档标题这类非章节 H1
        end = len(lines)
        for hj, lv2, _ in heads[idx + 1:]:
            if lv2 <= lv:
                end = hj
                break
        seg = '\n'.join(lines[hi:end])
        if not re.search(r'自检|小结|检查项', seg):
            warns.append('章节「%s」没有自检/小结' % title)

    # 内部引用
    all_keys = set()
    for _, _, t in heads:
        m = NUM_RE.match(t)
        if m:
            all_keys.add(m.group(1))
    for i, l in enumerate(lines):
        if mask[i]:
            continue
        for ref in re.findall(r'(?:见|详见|参见)\s*(\d+(?:\.\d+){1,2})', strip_code_span(l)):
            if ref not in all_keys and not any(k.startswith(ref + '.') for k in all_keys):
                problems.append('第 %d 行引用了不存在的节号 %s' % (i + 1, ref))

    # 占位符（跳过代码块）。只认 TODO/FIXME/待补/待完善；
    # 裸 xxx 不查：示例里的 "xxx"、xxx.jar 是合法写法，查了全是误报。
    for i, l in enumerate(lines):
        if mask[i]:
            continue
        if re.search(r'\bTODO\b|\bFIXME\b|待补|待完善', strip_code_span(l)):
            problems.append('第 %d 行有占位符：%s' % (i + 1, l.strip()[:40]))

    # 表格列数（先剥行内代码：单元格里的 `a|b` 不该把一列拆成两列）
    def flush_table(rows):
        if len(rows) < 2:
            return
        counts = {len(re.split(r'(?<!\\)\|', strip_code_span(r[1]).strip())) for r in rows}
        if len(counts) > 1:
            problems.append('第 %d–%d 行表格列数不一致：%s'
                            % (rows[0][0], rows[-1][0], sorted(counts)))

    block = []
    for i, l in enumerate(lines):
        if mask[i] or l.startswith('```'):
            continue
        if l.strip().startswith('|'):
            block.append((i + 1, l))
        else:
            flush_table(block)
            block = []
    flush_table(block)          # 表格贴着文件末尾时，循环里等不到下一行

    print('文件 %s' % path)
    print('行数 %d，标题 %d 个，代码围栏 %d 个' % (len(lines), len(heads), len(fences)))
    for w in warns:
        print('  ⚠ %s' % w)
    if problems:
        print('发现 %d 处问题：' % len(problems))
        for p in problems:
            print('  - %s' % p)
        sys.exit(1)
    print('自检通过%s' % ('（含 %d 条提醒）' % len(warns) if warns else ''))


WALK_SKIP = frozenset(('.git', 'bin', 'obj', 'node_modules', 'archive',
                       '.vs', 'packages', '.idea', 'dist', 'target'))
MAX_CAND = 60          # 同名文件最多记 60 个，够判歧义了


def build_index(root):
    """遍历一次，建 {basename: [path]}。

    旧写法是每个新文件名都从根重走一遍树（O(名字数 × 文件数)），
    10 万文件的仓库配 300 条简写引用要跑十几分钟。这里是 O(文件数)。
    """
    idx = {}
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in WALK_SKIP]
        for fn in filenames:
            bucket = idx.setdefault(fn, [])
            if len(bucket) < MAX_CAND:
                bucket.append(os.path.join(dirpath, fn).replace('\\', '/'))
    return idx


def new_state():
    """索引和行数都是懒建 + 复用，避免同一棵树/同一个文件被反复读。"""
    return {'index': None, 'lines': {}}


def count_lines(path, state):
    if path not in state['lines']:
        n = 0
        with io.open(path, 'rb') as f:
            for _ in f:
                n += 1
        state['lines'][path] = n
    return state['lines'][path]


def resolve(rel, root, state):
    """返回 (status, path_or_list, guessed)。

    status: ok / ambiguous / missing
    带目录的引用按"路径结尾"过滤，避免随便抓两个同名文件就判定歧义。
    """
    rel_n = rel.replace('\\', '/').lstrip('./')
    if os.path.isabs(rel_n):
        return ('ok', rel_n, False) if os.path.isfile(rel_n) else ('missing', None, False)

    direct = os.path.join(root, rel_n)
    if os.path.isfile(direct):
        return 'ok', direct, False

    if state['index'] is None:          # 全带路径且都存在时，一次 walk 都不用
        state['index'] = build_index(root)

    base = os.path.basename(rel_n)
    cands = state['index'].get(base, [])
    if not cands:
        return 'missing', None, False

    if '/' in rel_n:
        by_suffix = [c for c in cands if c.endswith('/' + rel_n) or c.endswith(rel_n)]
        if not by_suffix:
            by_suffix = [c for c in cands if rel_n in c]
        if len(by_suffix) == 1:
            return 'ok', by_suffix[0], True
        if by_suffix:
            return 'ambiguous', by_suffix, True
        return 'missing', None, False

    if len(cands) == 1:
        return 'ok', cands[0], True
    return 'ambiguous', cands, True


def cmd_refs(path, root, strict=False):
    """扫正文和代码块里的 文件:行号，校验文件存在与行号范围。"""
    text, _, _ = read_file(path)
    lines = text.splitlines()

    refs = []
    for i, l in enumerate(lines):
        for m in REF_RE.finditer(l):
            refs.append((i + 1, m.group(1), int(m.group(2)), m.group(3)))

    cache = new_state()
    ok, guessed = 0, 0
    missing, outrange, unresolved = [], [], []

    for doc_line, rel, start, end in refs:
        status, real, is_guess = resolve(rel, root, cache)
        limit = int(end) if end else start

        if status == 'missing':
            (missing if ('/' in rel or '\\' in rel) else unresolved).append((doc_line, rel))
            continue

        if status == 'ambiguous':
            # 同名多份：只要有一份的行号不越界就算命中，全越界才报
            ranges = [count_lines(cand, cache) for cand in real[:6]]
            if any(limit <= n for n in ranges):
                ok += 1
                guessed += 1
            else:
                outrange.append((doc_line, rel, limit, max(ranges), True))
            continue

        total = count_lines(real, cache)
        if limit > total:
            outrange.append((doc_line, rel, limit, total, is_guess))
        else:
            ok += 1
            guessed += 1 if is_guess else 0

    print('引用 %d 处：命中 %d（含按同名推断 %d），行号越界 %d，有目录但找不到 %d，简写无同名 %d'
          % (len(refs), ok, guessed, len(outrange), len(missing), len(unresolved)))
    for x in outrange[:12]:
        print('  越界  文档第 %d 行 → %s:%d（最长同名文件 %d 行）' % (x[0], x[1], x[2], x[3]))
    for x in missing[:12]:
        print('  缺失  文档第 %d 行 → %s' % x)
    print('注：只校验"文件存在 + 行号在范围内"，不校验该行内容是否为所声称的符号。')
    print('    "简写无同名" 属信息项：如 Designer.cs 实际是 FormMain.Designer.cs。')

    if strict and (missing or outrange):
        sys.exit(1)


def run_git(root, args):
    try:
        p = subprocess.run(['git', '-C', root] + args, capture_output=True,
                           text=True, encoding='utf-8', errors='replace')
        return p.returncode, p.stdout.strip()
    except FileNotFoundError:
        return 127, ''


def ref_matches(rel, paths):
    """文档里的引用是否指向本次改动的某个文件。

    文档常写简写（`F205202/MainController.cs`）或带省略号（`9.18/.../F205202/MainController.cs`），
    所以先用最后两段做子串匹配，避免"改了 F205202 却把引用 F205104 的章节也标红"。
    """
    base = rel.replace('\\', '/').split('/')[-1]
    cands = [p for p in paths if p.split('/')[-1] == base]
    if not cands:
        return False
    if '/' not in rel:
        return True                      # 只写了文件名，只能按同名判断
    segs = [s for s in rel.replace('\\', '/').split('/') if s and s != '...']
    key = '/'.join(segs[-2:]) if len(segs) >= 2 else ''
    for p in cands:
        if rel in p or (key and key in p):
            return True
    return False


def sections_affected(lines, changed_paths):
    """返回 [(章节标题, 标题行号, 正文行号, 引用路径)]，已去重。

    不跳过代码块：`// 文件:行号` 这种注释正是最需要跟踪的引用。
    """
    heads = iter_headings(lines)
    paths = [c.replace('\\', '/') for c in changed_paths]
    out, seen = [], set()
    for i, l in enumerate(lines):
        for m in REF_RE.finditer(l):
            rel = m.group(1).replace('\\', '/')
            if not ref_matches(rel, paths):
                continue
            head, hline = '(文首，无章节)', 0
            for hi, lv, t in heads:
                if hi >= i:
                    break
                head, hline = t, hi + 1
            key = (head, i, rel)
            if key in seen:
                continue
            seen.add(key)
            out.append((head, hline, i + 1, rel))
    return out


def read_baseline(text):
    m = re.search(r'基线：commit\s+`?([0-9a-fA-F]{7,40})', text)
    return m.group(1) if m else None


def cmd_update_plan(path, root, base=None):
    """基线 → HEAD 之间有代码改动，反查会失效的文档章节。"""
    text, _, _ = read_file(path)
    lines = text.splitlines()
    base = base or read_baseline(text)
    if not base:
        raise SystemExit('文档里没有「基线：commit <hash>」，用 --base 指定')

    rc, committed = run_git(root, ['diff', '--name-only', base + '..HEAD'])
    if rc != 0:
        raise SystemExit('git diff 失败（base=%s）。确认这是 git 仓库、且该 commit 存在。' % base)
    rc2, porcelain = run_git(root, ['status', '--porcelain'])
    dirty = [l[3:].strip() for l in porcelain.splitlines()
             if l.strip() and not l[3:].strip().endswith('/')]

    all_changed = [x for x in committed.splitlines() if x.strip()] + dirty
    if not all_changed:
        print('基线 %s 之后没有代码改动，文档无需更新。' % base)
        return

    paths = [x.replace('\\', '/') for x in all_changed]
    hits = sections_affected(lines, paths)
    referenced = {h[3].split('/')[-1] for h in hits}
    names = {p.split('/')[-1] for p in paths}

    print('基线 %s → 工作区：改动 %d 个文件（已提交 %d，未提交 %d）'
          % (base, len(all_changed), len(committed.splitlines()), len(dirty)))
    print()

    if hits:
        print('需要重写的章节（按章节聚合）：')
        seen = {}
        for head, hline, dline, rel in hits:
            seen.setdefault((head, hline), []).append((dline, rel))
        for (head, hline), items in sorted(seen.items(), key=lambda kv: kv[0][1]):
            print('  %s  （第 %d 行）' % (head, hline))
            for dline, rel in items[:4]:
                print('     ← 文档第 %d 行引用了 %s' % (dline, rel))
            if len(items) > 4:
                print('     …… 另有 %d 处' % (len(items) - 4))
    else:
        print('改动的文件在文档里都没有引用——可能是新功能，需要补章节。')

    uncovered = sorted(n for n in names if n not in referenced)
    if uncovered:
        print()
        print('文档没引用到的改动（不一定是问题，但要确认）：')
        for n in uncovered[:15]:
            print('  - %s' % n)
        if len(uncovered) > 15:
            print('  …… 另有 %d 个' % (len(uncovered) - 15))

    print()
    print('下一步：只重写上面列出的章节 → 跑 check + refs → 更新基线')


def cmd_update_baseline(path, commit):
    text, bom, crlf = read_file(path)
    m = re.search(r'(基线：commit\s+`?)([0-9a-fA-F]{7,40})(`?)', text)
    if not m:
        raise SystemExit('找不到「基线：commit <hash>」这一行')
    old = m.group(2)
    text = text[:m.start(2)] + commit + text[m.end(2):]
    write_file(path, text, bom, crlf)
    print('基线 %s → %s' % (old, commit))


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(2)
    cmd, path = sys.argv[1], sys.argv[2]

    if cmd == 'wc':
        cmd_wc(path)
    elif cmd == 'check':
        cmd_check(path)
    elif cmd == 'extract' and len(sys.argv) >= 4:
        cmd_extract(path, sys.argv[3])
    elif cmd == 'backup' and len(sys.argv) >= 4:
        cmd_backup(path, sys.argv[3])
    elif cmd == 'replace-section' and len(sys.argv) >= 5:
        cmd_replace(path, sys.argv[3], sys.argv[4], '--dry-run' in sys.argv)
    elif cmd == 'append' and len(sys.argv) >= 4:
        cmd_append(path, sys.argv[3])
    elif cmd == 'refs' and len(sys.argv) >= 4:
        cmd_refs(path, sys.argv[3], '--strict' in sys.argv)
    elif cmd == 'update-plan' and len(sys.argv) >= 4:
        base = None
        if '--base' in sys.argv:
            base = sys.argv[sys.argv.index('--base') + 1]
        cmd_update_plan(path, sys.argv[3], base)
    elif cmd == 'update-baseline' and len(sys.argv) >= 4:
        cmd_update_baseline(path, sys.argv[3])
    else:
        print(__doc__)
        sys.exit(2)


if __name__ == '__main__':
    main()
