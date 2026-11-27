# -*- coding: utf-8 -*-
"""Corpus coverage test for 4-List / 5-Dongyao rules over all 占例."""
import json, os, sqlite3
from collections import Counter, defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = os.path.join(ROOT, 'output', '_ref_gua.sqlite3')
data = json.load(open(os.path.join(ROOT, 'output', '_corpus_parsed.json'), encoding='utf-8'))

c = sqlite3.connect(DB); c.row_factory = sqlite3.Row; cur = c.cursor()
BI = {}
for r in cur.execute("select * from branch_interaction"):
    BI[(r['actor'], r['target'])] = dict(r)
JZ = {r['ganzhi']: dict(r) for r in cur.execute("select * from jiazi")}
SANHE = [dict(r) for r in cur.execute("select * from sanhe")]
SANXING = [(r['from_branch'], r['to_branch'], r['kind']) for r in cur.execute("select * from sanxing")]

def lines_of(hid):
    return [dict(r) for r in cur.execute(
        "select position,branch,element,relative,shi_ying,hidden_branch,hidden_relative from hexagram_board where hexagram_id=? order by position", (hid,))]

def kong_set(day):
    if not day: return None
    r = JZ.get(day)
    if not r: return None
    return {r['kong_1'], r['kong_2']}

stats = Counter()
per_case = []
missing = []
for d in data:
    if not d['hex']:
        stats['unparsed'] += 1; continue
    if not d['month'] or not d['day']:
        stats['no_month'] += 1; missing.append(d['no']); continue
    ls = lines_of(d['hex'])
    kong = kong_set(d['day']) if len(d['day']) == 2 else None
    month, day = d['month'], d['day'][-1]
    moved = [1 << (p - 1) for p in range(1, 7) if d['mask'] & (1 << (p - 1))]
    stats['cases'] += 1
    stats['n_moved_%d' % len(moved)] += 1
    row = {'no': d['no'], 'hex': d['hex'], 'mask': d['mask'], 'month': month, 'day': d['day'],
           'no_stem': len(d['day']) < 2}
    row['day_chong_static'] = []
    row['day_chong_kong'] = []
    row['month_po'] = []
    row['he_pairs'] = []
    row['kong_lines'] = []
    for l in ls:
        p = l['position']
        mm = BI.get((month, l['branch'])); dd = BI.get((day, l['branch']))
        if mm and mm['chong']: row['month_po'].append(p); stats['month_po'] += 1
        if mm and mm['he']: row['he_pairs'].append(('月', p))
        if dd and dd['he']: row['he_pairs'].append(('日', p))
        is_moved = bool(d['mask'] & (1 << (p - 1)))
        if dd and dd['chong'] and not is_moved:
            row['day_chong_static'].append(p); stats['day_chong_static'] += 1
            if kong and l['branch'] in kong:
                row['day_chong_kong'].append(p); stats['day_chong_kong'] += 1
        if kong and l['branch'] in kong:
            row['kong_lines'].append(p); stats['kong_lines'] += 1
    stats['with_day_chong_static'] += 1 if row['day_chong_static'] else 0
    stats['with_month_po'] += 1 if row['month_po'] else 0
    # 伏神
    hid = [l for l in ls if l['hidden_branch']]
    row['hidden'] = [l['position'] for l in hid]
    stats['with_hidden'] += 1 if hid else 0
    # 变爻
    ch = [dict(r) for r in cur.execute("select * from change_board where base_id=? and move_mask=? order by position", (d['hex'], d['mask']))] if d['mask'] else []
    row['changed'] = []
    for r in ch:
        cb, mb, db = r['changed_branch'], BI.get((month, r['changed_branch'])), BI.get((day, r['changed_branch']))
        item = {'pos': r['position'], 'branch': cb, 'huitou': r['huitou'], 'hua_chong': r['hua_chong'],
                'hua_he': r['hua_he'], 'jin_tui': r['jin_tui'], 'hua_stage': r['hua_stage'],
                'kong': bool(kong and cb in kong),
                'month_kind': mb['wuxing'] if mb else None, 'month_chong': bool(mb and mb['chong']),
                'day_kind': db['wuxing'] if db else None, 'day_chong': bool(db and db['chong']),
                'xing_day': db['xing'] if db else None}
        row['changed'].append(item)
        if item['kong']: stats['hua_kong'] += 1
        if item['month_chong']: stats['hua_month_po'] += 1
        if item['day_chong']: stats['hua_day_chong'] += 1
        if item['jin_tui']: stats['jin_tui'] += 1
        if item['huitou']: stats['huitou'] += 1
        if item['hua_stage']: stats['hua_stage'] += 1
        if item['xing_day']: stats['hua_xing'] += 1
    # 三刑 / 三合
    srcs = set([month, day] + [l['branch'] for l in ls] + [x['branch'] for x in row['changed']])
    xn = [(a, b, k) for (a, b, k) in SANXING if a in srcs and b in srcs and a != b]
    row['xing_pairs'] = xn
    if xn: stats['with_xing_pair'] += 1
    triple = [s for s in [('寅', '巳', '申'), ('丑', '戌', '未'), ('子', '卯')] if all(x in srcs for x in s)]
    if triple: stats['with_xing_triple'] += 1
    sh = [s for s in SANHE if s['sheng_branch'] in srcs and s['wang_branch'] in srcs and s['mu_branch'] in srcs]
    if sh: stats['with_sanhe'] += 1
    # 卦级
    hc = cur.execute("select base_relation,changed_relation,relation_change,inner_fanfu,outer_fanfu,gua_change,gua_fanyin from hexagram_change where base_id=? and move_mask=?", (d['hex'], d['mask'])).fetchone()
    if hc:
        if hc['relation_change']: stats['rel_change'] += 1
        if hc['inner_fanfu'] or hc['outer_fanfu']: stats['fanfu'] += 1
        if hc['gua_change']: stats['gua_change'] += 1
        if hc['gua_fanyin']: stats['gua_fanyin'] += 1
    # 六神
    if len(d['day']) == 2:
        stem = d['day'][0]
        n = cur.execute("select count(*) from liushen where day_stem=?", (stem,)).fetchone()[0]
        if n != 6: stats['liushen_missing'] += 1
    per_case.append(row)

print(json.dumps(stats, ensure_ascii=False, indent=1))
json.dump(per_case, open(os.path.join(ROOT, 'output', '_corpus_coverage.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
