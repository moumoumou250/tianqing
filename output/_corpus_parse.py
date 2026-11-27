# -*- coding: utf-8 -*-
"""Parse 增删卜易 占例: identify hexagram by six-line pattern, derive move_mask."""
import json, re, os, sqlite3
from collections import Counter, defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REF = os.path.join(ROOT, 'reference')
DB = os.path.join(ROOT, 'output', '_ref_gua.sqlite3')

STEM = '甲乙丙丁戊己庚辛壬癸'
BR = '子丑寅卯辰巳午未申酉戌亥'
RE_MONTHDAY = re.compile(r'([%s])月\s*([%s已]?)([%s])日' % (BR, STEM, BR))
RE_LINE = re.compile(r'^([\u4e00-\u9fa5]{2})([%s])([木火土金水])([′″、])' % BR)


def build_patterns(cur):
    pat = defaultdict(list)
    for hid in range(1, 65):
        rows = cur.execute("select position,relative,branch from hexagram_lines where hexagram_id=? order by position desc", (hid,)).fetchall()
        pat[tuple((r[1], r[2]) for r in rows)].append(hid)
    return pat


def chunks(body):
    rows = []
    for i, l in enumerate(body.split('\n')):
        m = RE_LINE.match(l.strip())
        if m:
            rows.append((i, m.group(1), m.group(2), m.group(3), l))
    # group consecutive line numbers (allow gap of 1)
    groups, cur = [], [rows[0]] if rows else []
    for r in rows[1:]:
        if r[0] - cur[-1][0] <= 2:
            cur.append(r)
        else:
            groups.append(cur); cur = [r]
    if cur:
        groups.append(cur)
    out = []
    for g in groups:
        for k in range(0, len(g), 6):
            out.append(g[k:k + 6])
    return out


def main():
    c = sqlite3.connect(DB); c.row_factory = sqlite3.Row; cur = c.cursor()
    pats = build_patterns(cur)
    idx = json.load(open(os.path.join(REF, '书例索引.json'), encoding='utf-8'))
    cases = [x for x in idx if x['类型'] == '占例']
    out = []
    for x in cases:
        body = open(os.path.join(REF, x['文件']), encoding='utf-8').read().split('## 原文', 1)[-1]
        info = {'no': x['no'], 'file': x['文件'], 'head': x['起头'], '章': x['章'],
                'month': None, 'day': None, 'stem_missing': False, 'yi_fixed': False,
                'hex': None, 'mask': None, 'n_blocks': 0, 'block': None, 'flags': []}
        m = RE_MONTHDAY.search(body)
        if m:
            info['month'] = m.group(1)
            stem = m.group(2)
            if stem == '已':
                info['yi_fixed'] = True; stem = '己'
            if not stem:
                info['stem_missing'] = True
            info['day'] = (stem or '') + m.group(3)
        bl = chunks(body)
        info['n_blocks'] = len(bl)
        cands = []
        for b in bl:
            if len(b) != 6:
                continue
            key = tuple((r[1], r[2]) for r in b)
            hids = pats.get(key, [])
            mask = 0
            for i, r in enumerate(b):
                pos = 6 - i
                if '动' in r[4] or '○' in r[4] or '×' in r[4]:
                    mask |= 1 << (pos - 1)
            if hids:
                cands.append({'hex': hids[0], 'mask': mask, 'key': key})
        info['n_cands'] = len(cands)
        # choose block matching 起头 first line if multiple
        if cands:
            pick = cands[0]
            if len(cands) > 1:
                want = RE_LINE.match(x['起头'].strip())
                if want:
                    for cd in cands:
                        if cd['key'][0] == (want.group(1), want.group(2)):
                            pick = cd; break
            info.update(hex=pick['hex'], mask=pick['mask'], block=pick)
            r = cur.execute("select changed_name from hexagram_change where base_id=? and move_mask=?", (pick['hex'], pick['mask'])).fetchone()
            info['changed_calc'] = r[0] if r else None
        else:
            if bl:
                info['flags'].append('lines=%s' % [len(b) for b in bl])
        out.append(info)
    ok = [o for o in out if o['hex']]
    print('total', len(out), 'parsed', len(ok))
    print(Counter(k for o in out for k in o['flags']))
    print('no month', sum(1 for o in out if not o['month']), 'no stem', sum(1 for o in out if o['stem_missing']), 'yi', sum(1 for o in out if o['yi_fixed']))
    print('multi-block', sum(1 for o in out if o['n_blocks'] > 1))
    json.dump(out, open(os.path.join(ROOT, 'output', '_corpus_parsed.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)


if __name__ == '__main__':
    main()
