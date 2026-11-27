# -*- coding: utf-8 -*-
"""把《增删卜易》全文按占例切分，按 卷 / 章 归档到 书例/ 目录。

判定依据（底本为 OCR 录入，故用启发式）：
  * 卦象块：连续 >=5 行「六亲 + 地支 + 阴阳符」
  * 卦例起头：卦象块上方的「X月X日……占/得……」行
  * 卦例结尾：卦象块之后、带 断曰/余曰/彼曰/果…… 的叙述段；遇下一例起头或下一章标题即止
未带卦象图的夹叙占例不切分（索引末尾会列出所在章，便于人工补）。
"""
import os
import re
import json
import difflib

BASE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(BASE, '增删卜易_全文.txt')
TOC = os.path.join(BASE, '目录.md')
OUT = os.path.join(BASE, '书例')

LINE_RE = re.compile(r'(父母|兄弟|子孙|妻财|妻则|官鬼)[子丑寅卯辰巳午未申酉戌亥金木水火土]{1,2}\s*[′″、，,；;OoXx×．]')
DATE_RE = re.compile(r'[甲乙丙丁戊己庚辛壬癸已][子丑寅卯辰巳午未申酉戌亥]日')
HEAD_RE = re.compile(r'^[《〈]?[\u4e00-\u9fa5、，,]{1,26}[》〉]?(章)?(第又?[一二三四五六七八九十百零—0-9]{0,10})?$')
NARRATIVE = ('断曰', '余曰', '予曰', '彼曰', '问余', '问予', '果', '应验', '而验',
             '皆验', '不验', '后又', '其后', '应之', '答曰', '或问', '又问', '此卦', '此爻')
JUAN_RE = re.compile(r'卷之[一二三四]')


def load_toc():
    """从 目录.md 取 [(卷, 章名), ...]"""
    entries, juan = [], None
    for raw in open(TOC, encoding='utf-8'):
        s = raw.strip()
        m = re.match(r'^##\s*(卷之[一二三四])', s)
        if m:
            juan = m.group(1)
            continue
        m = re.match(r'^\d+\.\s*(.+)$', s)
        if m and juan:
            entries.append((juan, m.group(1).strip()))
    return entries


def core(name):
    """章名去掉书名号、括注与「章第…」尾巴，只留主题词（顺带统一底本异体/讹字）"""
    name = re.sub(r'[《》〈〉（）()]', '', name)
    name = re.sub(r'\s+', '', name)
    m = re.match(r'^(.*?)(?:章第?.{0,8}|第[又]?[零一二三四五六七八九十百—0-9]+)$', name)
    name = m.group(1) if m else name
    for a, b in (('奕', '戏'), ('茔', '墓'), ('竟', '竞'), ('博戏', '博奕'), ('斗殴争', '争')):
        name = name.replace(a, b)
    return name


def find_headings(lines, entries):
    """把正文里的候选章标题行与目录顺序做序列对齐，返回 [(行号, 卷, 章名)]"""
    body = 0
    # 从正文起点开始找，跳过卷首的「目录」列表（否则会把目录行当成章标题）
    for i, l in enumerate(lines):
        if l.strip() == '增删卜易卷之一':
            body = i
            break

    cands = []
    for i in range(body, len(lines)):
        t = re.sub(r'\s{2,}.*$', '', lines[i].strip()).strip()
        t = re.sub(r'[（(][^）)]*[）)]', '', t).strip()
        t = re.sub(r'[《》〈〉]', '', t).strip()
        if not (3 <= len(t) <= 26) or '\t' in t:
            continue
        if DATE_RE.search(t) or LINE_RE.search(t):
            continue
        if not re.search(r'[一二三四五六七八九十百零—0-9]$', t):
            continue
        if not re.match(r'^[\u4e00-\u9fa5、，,]{2,26}[章第]?[又]?[零一二三四五六七八九十百—0-9]{0,10}$', t):
            continue
        cands.append((i, t))

    toc_cores = [core(n) for _, n in entries]
    cand_cores = [core(t) for _, t in cands]
    sm = difflib.SequenceMatcher(None, toc_cores, cand_cores, autojunk=False)
    mapped = {}
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == 'equal':
            for k in range(i2 - i1):
                mapped[i1 + k] = cands[j1 + k][0]
        elif tag == 'replace':
            # 长度相等或相近时，逐条模糊配对
            for k in range(min(i2 - i1, j2 - j1)):
                ratio = difflib.SequenceMatcher(None, toc_cores[i1 + k], cand_cores[j1 + k]).ratio()
                if ratio >= 0.6:
                    mapped[i1 + k] = cands[j1 + k][0]

    # 兜底：仍未定位的章，在前一章与后一章之间找最像的候选行
    used = set(mapped.values())
    for k, (juan, name) in enumerate(entries):
        if k in mapped:
            continue
        lo = max([v for kk, v in mapped.items() if kk < k], default=body - 1)
        hi = min([v for kk, v in mapped.items() if kk > k], default=len(lines))
        best, best_r = None, 0.0
        for pos, t in cands:
            if not (lo < pos < hi) or pos in used:
                continue
            r = difflib.SequenceMatcher(None, toc_cores[k], core(t)).ratio()
            if r > best_r:
                best, best_r = pos, r
        if best is not None and best_r >= 0.45:
            mapped[k] = best
            used.add(best)

    return [(mapped.get(k), juan, name) for k, (juan, name) in enumerate(entries)]


def is_opener(t):
    """卦例起头：干支日出现在行首附近，且带占/卜/问/得/因"""
    t = t.strip()
    if not t or len(t) > 60:
        return False
    m = DATE_RE.search(t)
    if not m:
        return False
    if m.start() > 12 and not t.startswith(('一日', '又一日', '次日')):
        return False
    return bool(re.search(r'占|卜|问|得|因', t))


def is_narrative(t):
    return any(k in t for k in NARRATIVE)


def chart_blocks(lines, start):
    """从 start 开始找卦象块 [(起, 止), ...]，止为不含"""
    blocks, run = [], 0
    for i in range(start, len(lines)):
        l = lines[i]
        ok = bool(LINE_RE.search(l)) and '\t' not in l
        if ok:
            run += 1
        else:
            if run >= 5:
                blocks.append((i - run, i))
            run = 0
    if run >= 5:
        blocks.append((len(lines) - run, len(lines)))
    return blocks


def safe(name):
    name = re.sub(r'[\\/:*?"<>|\s]+', '', name)
    name = re.sub(r'[，。、：；！？“”‘’（）《》…—]', '', name)
    return name[:24]


THEORY_START = re.compile(
    r'^(代占|凡|用神|忌神|元神|原神|仇神|大抵|盖|占以|又曰|野鹤曰|觉子曰|卦有|已上|以上|'
    r'此章|按|附|六亲|世应|动变|占[父母子孙兄弟妻财官鬼病财功名寿婚胎孕家宅坟天时行人出行求财讼失盗])')


def main():
    lines = open(SRC, encoding='utf-8').read().splitlines()
    entries = load_toc()
    heads = find_headings(lines, entries)
    head_pos = [h[0] for h in heads if h[0] is not None]
    print(f'目录 {len(entries)} 章，正文定位 {len(head_pos)} 章')
    missing = [h[2] for h in heads if h[0] is None]
    if missing:
        print('  未定位：', '、'.join(missing))
    hset = set(head_pos)

    first = head_pos[0] if head_pos else 0
    blocks = chart_blocks(lines, first)
    print(f'卦象块 {len(blocks)} 个')

    cases = []
    for bs, be in blocks:
        start, opener = bs, False
        for j in range(bs - 1, max(-1, bs - 16), -1):
            if is_opener(lines[j]):
                start, opener = j, True
                break
        # 图内出现过的六亲/地支，用来判断下文是否在说这一卦
        tokens = set(re.findall(r'父母|兄弟|子孙|妻财|官鬼', ''.join(lines[bs:be])))
        tokens |= set(re.findall(r'[子丑寅卯辰巳午未申酉戌亥]', ''.join(lines[bs:be])))
        # 结尾：卦象块之后的叙述段（含接续段），遇新例起头 / 章标题 / 理论段即止
        end, tail, started, last = be, 0, False, ''
        while end < len(lines) and tail < 8:
            t = lines[end].strip()
            if not t:
                end += 1
                continue
            if end in hset or is_opener(t):
                break
            if is_narrative(t):
                end, tail, started, last = end + 1, tail + 1, True, t
                continue
            # 明显是通论的长段落（以「代占…」「凡…」「用神…」起头）到此为止
            if len(t) > 60 and THEORY_START.match(t):
                break
            # 断语常无「断曰/余曰」，但会复述图中的六亲、地支，据此判定仍在说这一卦
            hits = sum(1 for tok in tokens if tok in t)
            if hits >= 2 or (hits == 1 and re.search(r'断|果|应|许|持世|此卦|此爻|不宜', t)):
                end, tail, started, last = end + 1, tail + 1, True, t
                continue
            # 上一段没写完（无句末标点）时，把下一段视为接续
            if started and last and last[-1] not in '。！？”':
                end, tail, last = end + 1, tail + 1, t
                continue
            break
        while end > be and not lines[end - 1].strip():
            end -= 1
        cases.append((start, end, opener))

    # 章归属 + 卷归属
    anchors = [h for h in heads if h[0] is not None]
    apos = [h[0] for h in anchors]

    def chapter_of(idx):
        import bisect
        k = bisect.bisect_right(apos, idx) - 1
        return anchors[k] if k >= 0 else None

    out_cases = []
    for n, (st, en, opener) in enumerate(cases, 1):
        h = chapter_of(st)
        juan = h[1] if h else '附录'
        cname = h[2] if h else '未归章'
        head = lines[st].strip()
        date = DATE_RE.search(head)
        out_cases.append(dict(no=n, juan=juan, ch=cname, start=st, end=en, opener=opener,
                              head=head, date=(head[:date.end()] if date else ''),
                              text='\n'.join(lines[st:en])))

    # 写文件
    os.makedirs(OUT, exist_ok=True)
    ch_seq = {(juan, name): i for i, (juan, name) in enumerate(entries, 1)}

    index_rows = []
    for c in out_cases:
        seq = ch_seq.get((c['juan'], c['ch']), 0)
        d = os.path.join(OUT, c['juan'], f'{seq:03d}_{safe(core(c["ch"]))}')
        os.makedirs(d, exist_ok=True)
        inner = sum(1 for x in index_rows if x['章'] == c['ch'] and x['卷'] == c['juan']) + 1
        fn = f'{inner:02d}_{safe(c["head"][:20])}.md'
        path = os.path.join(d, fn)
        kind = '占例' if c['opener'] else '卦象示例'
        body = [f'# {c["juan"]} · {c["ch"]} · 例 {inner:02d}\n',
                f'- 类型：{kind}',
                f'- 起头：{c["head"]}',
                f'- 原文行：{c["start"] + 1}–{c["end"]}\n',
                '## 原文\n', c['text'], '']
        open(path, 'w', encoding='utf-8', newline='\n').write('\n'.join(body))
        index_rows.append(dict(no=c['no'], 类型=kind, 卷=c['juan'], 章=c['ch'], 例=inner,
                               起头=c['head'], 文件=os.path.relpath(path, OUT).replace('\\', '/'),
                               行=f'{c["start"] + 1}-{c["end"]}'))

    json.dump(index_rows, open(os.path.join(OUT, '书例索引.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    write_index(index_rows, entries)
    print(f'写出 {len(index_rows)} 例（占例 {sum(1 for r in index_rows if r["类型"] == "占例")}，'
          f'示例 {sum(1 for r in index_rows if r["类型"] != "占例")}）')
    by_ch = {}
    for r in index_rows:
        by_ch[r['章']] = by_ch.get(r['章'], 0) + 1
    print('例数最多的章：', sorted(by_ch.items(), key=lambda x: -x[1])[:8])
    return index_rows


def write_index(rows, entries):
    """生成 书例/索引.md：按卷、章分组的表格"""
    L = ['# 《增删卜易》书例索引\n',
         f'共 **{len(rows)}** 例（占例 {sum(1 for r in rows if r["类型"] == "占例")} 例，'
         f'卦象示例 {sum(1 for r in rows if r["类型"] != "占例")} 例），按卷、章归档。\n',
         '每例一个文件，含类型、起头、原文行号与原文；`书例索引.json` 为同内容机读版。\n']
    for juan in ('卷之一', '卷之二', '卷之三', '卷之四', '附录'):
        sub = [r for r in rows if r['卷'] == juan]
        if not sub:
            continue
        L.append(f'\n## {juan}（{len(sub)} 例）\n')
        by_ch = {}
        for r in sub:
            by_ch.setdefault(r['章'], []).append(r)
        for name in [n for j, n in entries if j == juan]:
            if name in by_ch:
                L.append(f'### {name}\n')
                L.append('| # | 类型 | 起头 | 原文行 | 文件 |')
                L.append('| --- | --- | --- | --- | --- |')
                for r in by_ch.pop(name):
                    L.append(f'| {r["例"]:02d} | {r["类型"]} | {r["起头"][:40]} | {r["行"]} | `{r["文件"]}` |')
                L.append('')
        for name, rs in by_ch.items():
            L.append(f'### {name}\n')
            L.append('| # | 类型 | 起头 | 原文行 | 文件 |')
            L.append('| --- | --- | --- | --- | --- |')
            for r in rs:
                L.append(f'| {r["例"]:02d} | {r["类型"]} | {r["起头"][:40]} | {r["行"]} | `{r["文件"]}` |')
            L.append('')
    L.append('\n---\n')
    L.append('## 切分说明\n')
    L.append('- 起点：卦象图上方最近的「X月X日……占/得……」行；找不到者标为「卦象示例」（多为装卦、动变图解）。')
    L.append('- 终点：卦象图之后的叙述段（含接续段），遇下一例起头、章标题或理论段即止。')
    L.append('- 底本 OCR 会把「一」作「—」、个别字讹（如「已卯」当作「己卯」），原文照录。')
    L.append('- 未带卦象图的夹叙占例未切分，需人工从所在章正文补录。')
    open(os.path.join(OUT, '索引.md'), 'w', encoding='utf-8', newline='\n').write('\n'.join(L))


if __name__ == '__main__':
    main()
