"""Derive 4-List + 5-Dongyao for book33 (坤之师). Uses local gua.sql views."""
from __future__ import annotations

import json
import sqlite3
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from config.settings.env import load_env
from database.connect import get_connection

load_env()
RECORD_ID = 55
HEX_ID = 2
MASK = 2
MONTH = "寅"
DAY = "己未"
DAY_BR = "未"
POS_NAME = {1: "初", 2: "二", 3: "三", 4: "四", 5: "五", 6: "上"}

YAOS = [
    (6, "酉", "金", "子孙", "世"),
    (5, "亥", "水", "妻财", ""),
    (4, "丑", "土", "兄弟", ""),
    (3, "卯", "木", "官鬼", "应"),
    (2, "巳", "火", "父母", ""),
    (1, "未", "土", "兄弟", ""),
]


def fetchall(cur, sql, args=()):
    cur.execute(sql, args)
    cols = [d[0] for d in cur.description]
    return [dict(zip(cols, row)) for row in cur.fetchall()]


def fetchone(cur, sql, args=()):
    rows = fetchall(cur, sql, args)
    return rows[0] if rows else None


def load_ref():
    cache = ROOT / "output" / "_ref_gua.sqlite3"
    if cache.exists() and cache.stat().st_size > 1_000_000:
        return sqlite3.connect(str(cache))
    sql = (ROOT / "database" / "gua.sql").read_text(encoding="utf-8")
    conn = sqlite3.connect(str(cache))
    conn.executescript(sql)
    return conn


def month_day_labels(row, *, kind: str) -> list[str]:
    """kind: month|day. Uses branch_interaction columns: same_branch, wuxing, chong, he, target_stage, xing."""
    if not row:
        return ["—"]
    labels = []
    prefix = "月" if kind == "month" else "日"
    if row.get("same_branch"):
        labels.append("临月" if kind == "month" else "临日")
    else:
        wx = row.get("wuxing") or ""
        if wx == "比和":
            labels.append(f"{prefix}比")
        elif wx == "生":
            labels.append(f"{prefix}生")
        elif wx == "克":
            labels.append(f"{prefix}克")
        # 被生/被克：仅作方向校核，不写入对本爻栏（4-List）
    if row.get("chong"):
        labels.append("月破" if kind == "month" else "日冲")
    if row.get("he"):
        labels.append(f"{prefix}合")
    stage = row.get("target_stage")
    if kind == "month" and stage in ("墓", "绝"):
        labels.append(f"月{stage}")
    if kind == "day" and stage in ("长生", "帝旺", "墓", "绝"):
        labels.append(f"日{stage}")
    if kind == "day" and row.get("xing"):
        labels.append("日刑")
    if kind == "month" and row.get("xing"):
        labels.append("月刑")
    return labels or ["—"]


def changed_labels(row, *, kind: str) -> list[str]:
    if not row:
        return ["—"]
    labels = []
    prefix = "化月" if kind == "month" else "化日"
    if row.get("same_branch"):
        labels.append("化临月" if kind == "month" else "化临日")
    else:
        wx = row.get("wuxing") or ""
        if wx == "比和":
            labels.append(f"{prefix}比")
        elif wx == "生":
            labels.append(f"{prefix}生")
        elif wx == "克":
            labels.append(f"{prefix}克")
    if row.get("chong"):
        labels.append("化月破" if kind == "month" else "化日冲")
    if row.get("he"):
        labels.append(f"{prefix}合")
    return labels or ["—"]


def main():
    ref = load_ref()
    rcur = ref.cursor()
    mysql = get_connection()
    mcur = mysql.cursor()
    gaps = []

    jiazi = fetchone(rcur, "SELECT ganzhi, kong_1, kong_2 FROM jiazi WHERE ganzhi=?", (DAY,))
    strength = {
        r["element"]: r["state"]
        for r in fetchall(rcur, "SELECT element, state, note FROM month_strength WHERE month_branch=?", (MONTH,))
    }
    kong1, kong2 = jiazi["kong_1"], jiazi["kong_2"]

    six = []
    for pos, br, el, rel, sy in YAOS:
        m = fetchone(rcur, "SELECT * FROM branch_interaction WHERE actor=? AND target=?", (MONTH, br))
        d = fetchone(rcur, "SELECT * FROM branch_interaction WHERE actor=? AND target=?", (DAY_BR, br))
        mlab = month_day_labels(m, kind="month")
        dlab = month_day_labels(d, kind="day")
        kong = "空" if br in (kong1, kong2) else "不空"
        motion = "明动" if pos == 2 else "静"
        # 日冲填写顺序
        if "日冲" in dlab:
            if motion == "明动":
                dlab = [x if x != "日冲" else "日冲（明动爻）" for x in dlab]
            else:
                dlab = [x if x != "日冲" else "日冲（静爻、定性待核）" for x in dlab]
            if kong == "空":
                # 冲空附注在日辰栏
                idx = next(i for i, x in enumerate(dlab) if x.startswith("日冲"))
                if "冲空" not in dlab[idx]:
                    dlab[idx] = dlab[idx].rstrip("）") + "、冲空）" if dlab[idx].endswith("）") else dlab[idx] + "（冲空）"
                    # fix double
                    if "冲空））" in dlab[idx] or dlab[idx].count("冲空") > 1:
                        pass
        # 合绊：明动或日冲待核静爻与日月合
        heban = []
        if "月合" in mlab and (motion == "明动" or any("定性待核" in x for x in dlab)):
            mlab = ["月合（合绊）" if x == "月合" else x for x in mlab]
            heban.append("月合（合绊）")
        if "日合" in dlab and (motion == "明动" or any("定性待核" in x for x in dlab)):
            dlab = ["日合（合绊）" if x == "日合" else x for x in dlab]
            heban.append("日合（合绊）")

        role = {"子孙": "用", "兄弟": "原", "父母": "忌", "官鬼": "仇", "妻财": "闲"}[rel]
        identity = rel
        extras = []
        if role == "用":
            extras.append("用神候选")
        elif role == "原":
            extras.append("元神")
        elif role == "忌":
            extras.append("忌神")
        elif role == "仇":
            extras.append("仇神")
        if sy:
            extras.append(sy + "爻")
        if extras:
            identity = f"{rel} · " + "、".join(extras)

        six.append(
            {
                "爻": f"{POS_NAME[pos]}爻{br}{el}",
                "六亲与身份": identity,
                "月令": strength.get(el, "待核"),
                "月建": "、".join(mlab),
                "日辰": "、".join(dlab),
                "旬空": kong,
                "motion": motion,
                "heban": heban,
                "month_raw": {k: m[k] for k in m} if m else None,
                "day_raw": {k: d[k] for k in d} if d else None,
            }
        )

    # 5: 日冲补核 — 四爻丑：原文明确暗动
    day_review = {
        "四爻丑": {
            "原始": "日冲（静爻、定性待核）+ 冲空",
            "月令": strength.get("土"),
            "证据": "原文：未日冲动丑土，土动生金；寅月土休囚；丑值旬空",
            "定性": "暗动（冲空）",
            "出处": "索引33原文",
        }
    }

    change = fetchone(
        rcur, "SELECT * FROM change_board WHERE base_id=? AND move_mask=? AND position=?", (HEX_ID, MASK, 2)
    )
    if not change:
        change = fetchone(
            rcur,
            "SELECT * FROM moving_line_change WHERE hexagram_id=? AND move_mask=? AND position=?",
            (HEX_ID, MASK, 2),
        )
        gaps.append("change_board 按 base_id 查询空，回退 moving_line_change")

    hc = fetchone(rcur, "SELECT * FROM hexagram_change WHERE base_id=? AND move_mask=?", (HEX_ID, MASK))
    if not hc:
        tr = fetchone(
            rcur,
            "SELECT relation_change, inner_fanfu, outer_fanfu, gua_change, gua_fanyin, changed_hexagram_id FROM hexagram_transition WHERE hexagram_id=? AND move_mask=?",
            (HEX_ID, MASK),
        )
        base = fetchone(rcur, "SELECT hexagram_relation FROM hexagrams WHERE hexagram_id=?", (HEX_ID,))
        chg = (
            fetchone(
                rcur,
                "SELECT hexagram_relation FROM hexagrams WHERE hexagram_id=?",
                (tr["changed_hexagram_id"],),
            )
            if tr
            else None
        )
        hc = {
            "base_relation": base["hexagram_relation"] if base else None,
            "changed_relation": chg["hexagram_relation"] if chg else None,
            **(tr or {}),
        }
        gaps.append("hexagram_change 按 base_id 查询空，用 transition+hexagrams 拼卦级三行")

    # Skill 写「按本卦 + move_mask 查 hexagram_change」未写清主键列是 base_id 而非 hexagram_id
    gaps.append(
        "5-Dongyao / 表二：change_board、hexagram_change 主键列是 base_id（非 hexagram_id）；"
        "Skill 写「本卦 + move_mask」易按 hexagram_id 查而失败。"
    )

    board = fetchall(
        rcur,
        """SELECT position, stem, branch, element, relative, shi_ying,
                  hidden_stem, hidden_branch, hidden_element, hidden_relative
           FROM hexagram_board WHERE hexagram_id=? ORDER BY position DESC""",
        (HEX_ID,),
    )
    hidden_rows = [b for b in board if b.get("hidden_branch")]

    chou_you = fetchone(rcur, "SELECT * FROM branch_interaction WHERE actor=? AND target=?", ("丑", "酉"))
    si_you = fetchone(rcur, "SELECT * FROM branch_interaction WHERE actor=? AND target=?", ("巳", "酉"))
    si_chou = fetchone(rcur, "SELECT * FROM branch_interaction WHERE actor=? AND target=?", ("巳", "丑"))
    chou_si = fetchone(rcur, "SELECT * FROM branch_interaction WHERE actor=? AND target=?", ("丑", "巳"))

    changed_br = change["changed_branch"] if change else "辰"
    m_ch = fetchone(rcur, "SELECT * FROM branch_interaction WHERE actor=? AND target=?", (MONTH, changed_br))
    d_ch = fetchone(rcur, "SELECT * FROM branch_interaction WHERE actor=? AND target=?", (DAY_BR, changed_br))
    kong_ch = "化空" if changed_br in (kong1, kong2) else "不空"

    liushen = fetchall(rcur, "SELECT position, spirit FROM liushen WHERE day_stem=? ORDER BY position", ("己",))

    # 表一
    table1 = []
    for row in six:
        if row["motion"] == "明动" or "四爻" in row["爻"]:
            src = "明动" if row["motion"] == "明动" else "暗动"
            if src == "暗动" and "四爻" not in row["爻"]:
                continue
            if src == "暗动" or row["motion"] == "明动":
                table1.append(
                    {
                        "动爻": row["爻"] + "·" + row["六亲与身份"].split(" ·")[0],
                        "来源": src if (src == "明动" or "四爻" in row["爻"]) else None,
                        "月令": row["月令"],
                        "月建": row["月建"],
                        "日辰": (
                            row["日辰"].replace("日冲（静爻、定性待核）", "日冲（暗动、冲空）")
                            if "四爻" in row["爻"]
                            else row["日辰"]
                        ),
                        "旬空": row["旬空"],
                    }
                )
    # clean table1
    table1 = [t for t in table1 if t["来源"]]

    # 表二
    table2 = {
        "动爻": "六二·巳火父母",
        "变爻": f"{change.get('changed_branch')}·{change.get('changed_element')}·{change.get('changed_relative')}" if change else None,
        "作用": change.get("huitou") if change else None,
        "jin_tui": change.get("jin_tui") if change else None,
        "hua_stage": change.get("hua_stage") if change else None,
        "hua_chong": change.get("hua_chong") if change else None,
        "hua_he": change.get("hua_he") if change else None,
        "line_fanfu": change.get("line_fanfu") if change else None,
    }

    # 表三
    def effect(r):
        if not r:
            return "—"
        parts = []
        wx = r.get("wuxing")
        if wx in ("生", "克", "比和"):
            parts.append(wx)
        if r.get("chong"):
            parts.append("冲")
        if r.get("he"):
            parts.append("合")
        if r.get("target_stage"):
            parts.append(r["target_stage"])
        return "、".join(parts) or "—"

    table3 = [
        {"actor": "二爻巳", "target": "四爻丑", "作用": effect(si_chou)},
        {"actor": "四爻丑", "target": "二爻巳", "作用": effect(chou_si)},
    ]

    # 表四
    table4 = [
        {"动爻": "二爻巳", "焦点": "世/用酉", "作用": effect(si_you)},
        {"动爻": "四爻丑", "焦点": "世/用酉", "作用": effect(chou_you)},
    ]

    # 表五
    table5 = {
        "动爻": "二爻",
        "变支": changed_br,
        "月建": "、".join(changed_labels(m_ch, kind="month")),
        "日辰": "、".join(changed_labels(d_ch, kind="day")),
        "旬空": kong_ch,
    }

    # 卦级
    gua_level = {
        "冲合变化": hc.get("relation_change")
        or (
            f"本卦{hc.get('base_relation')}/变卦{hc.get('changed_relation')}"
            if hc.get("base_relation") or hc.get("changed_relation")
            else "—"
        ),
        "内外反伏": "、".join(
            x
            for x in [
                f"内卦{hc['inner_fanfu']}" if hc.get("inner_fanfu") else None,
                f"外卦{hc['outer_fanfu']}" if hc.get("outer_fanfu") else None,
            ]
            if x
        )
        or "—",
        "卦变/卦反吟": "、".join(
            x for x in [hc.get("gua_change"), ("卦反吟" if hc.get("gua_fanyin") else None)] if x
        )
        or "—",
        "raw": hc,
    }

    # 远程缺视图
    gaps.append(
        "远程 MySQL（默认技能库）无视图 branch_interaction / change_board / hexagram_board / hexagram_change；"
        "按 Skill 字面查表会失败。本次用本地 gua.sql 载入的 SQLite 完成推导。"
    )
    gaps.append("Skill 写 month_strength 的 strength；实际列名是 state。")
    gaps.append(
        "Skill 常写 branch_interaction.sheng_ke；实际列名是 wuxing（生/克/比和/被生/被克）。"
    )
    gaps.append(
        "开案后主用神仍「待定」：上爻酉金是唯一明爻子孙，书例即取世爻酉金为用；"
        "3-Yongshen / start_case 未自动落到主用神，4-List 只能标「用神候选」，"
        "5 表四「用」锚点依赖人工或原文。"
    )
    # 合绊：本例二爻巳与寅月？寅巳？ he is 六合 pairs: 寅亥 卯戌 辰酉 巳申 午未 子丑 — 巳不与寅合
    # 丑与未日冲不是合. 本例无合绊 — OK
    gaps.append(
        "4-List 合绊规则触发面：本例无日月合，未练到合绊写法；需另例（动爻逢合）验证。"
    )
    gaps.append(
        "补充证据表：本例无「后来应日」类异时点；原文申时有救属应期，按 Skill 应进补充证据而非日辰栏——Skill 未强制把「应时」写入补充证据。"
    )

    out = {
        "case": "索引33 寅月己未日 坤之师 record_id=55",
        "占头": {"月建": MONTH, "日辰": DAY, "校录": "原录已未→己未", "旬空": f"{kong1}{kong2}"},
        "four_list": six,
        "day_review": day_review,
        "table1": table1,
        "table2": table2,
        "table3": table3,
        "table4": table4,
        "table5": table5,
        "gua_level": gua_level,
        "hidden": hidden_rows,
        "liushen": liushen,
        "chou_you": chou_you,
        "si_you": si_you,
        "gaps": gaps,
    }
    path = ROOT / "output" / "verify_book33_lookups.json"
    path.write_text(json.dumps(out, ensure_ascii=False, indent=2, default=str), encoding="utf-8")

    print("=== 占头 ===", out["占头"])
    print("\n=== 4-List 六爻表 ===")
    for r in six:
        print(f"{r['爻']:8} | {r['六亲与身份']:22} | {r['月令']:4} | {r['月建']:16} | {r['日辰']:28} | {r['旬空']}")
    print("\n=== 5 日冲补核 ===", day_review)
    print("=== 表一 ===", table1)
    print("=== 表二 ===", table2)
    print("=== 表三 ===", table3)
    print("=== 表四 ===", table4)
    print("=== 表五 ===", table5)
    print("=== 卦级 ===", {k: gua_level[k] for k in ("冲合变化", "内外反伏", "卦变/卦反吟")})
    print("=== 六神 ===", liushen)
    print("=== 伏神行数 ===", len(hidden_rows))
    print("\n=== GAPS ===")
    for g in gaps:
        print("-", g)
    print("wrote", path)
    ref.close()
    mysql.close()


if __name__ == "__main__":
    main()
