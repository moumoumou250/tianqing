"""从 Django 默认库组装卦盘 reading / chart（gua_record → 模板）。"""
from __future__ import annotations

import re
from typing import Any

from django.db import connection
from django.http import Http404

POS_LABELS = {1: "初爻", 2: "二爻", 3: "三爻", 4: "四爻", 5: "五爻", 6: "上爻"}
RELATIVES_ALL = {"父母", "兄弟", "子孙", "妻财", "官鬼"}


def _rows(sql: str, params: tuple | list = ()) -> list[dict[str, Any]]:
    with connection.cursor() as cur:
        cur.execute(sql, params)
        cols = [c[0] for c in cur.description] if cur.description else []
        return [dict(zip(cols, row)) for row in cur.fetchall()]


def _one(sql: str, params: tuple | list = ()) -> dict[str, Any] | None:
    rows = _rows(sql, params)
    return rows[0] if rows else None


def _fetch_hexagram(hexagram_id: int) -> dict[str, Any]:
    row = _one(
        "SELECT hexagram_id, name, upper_trigram, lower_trigram, palace, "
        "palace_element, palace_stage, shi_line, ying_line, hexagram_relation "
        "FROM hexagrams WHERE hexagram_id = %s",
        (hexagram_id,),
    )
    if not row:
        raise Http404(f"hexagrams 无 id={hexagram_id}")
    return row


def _fetch_lines(hexagram_id: int) -> list[dict[str, Any]]:
    return _rows(
        "SELECT position, polarity, line_title, stem, branch, element, relative "
        "FROM hexagram_lines WHERE hexagram_id = %s ORDER BY position",
        (hexagram_id,),
    )


def load_hexagram_payload(record_id: int) -> tuple[dict[str, Any], dict[str, Any]]:
    """返回 (reading, chart)，供 hexagram_view.html 注入。"""
    rec = _one(
        "SELECT id, base_hexagram_id, changed_hexagram_id, move_mask, "
        "month_branch, day_ganzhi, question, yongshen_relative, note, created_at "
        "FROM gua_record WHERE id = %s",
        (record_id,),
    )
    if not rec:
        raise Http404(f"gua_record 无 id={record_id}")

    yao_rows = _rows(
        "SELECT position, shi_ying, line_title, motion, change_note, relative, "
        "spirit, branch, element, role, month_effect, day_effect, is_kong, chong_he_mu_jue "
        "FROM gua_record_yao WHERE record_id = %s ORDER BY position",
        (record_id,),
    )
    if len(yao_rows) != 6:
        raise Http404(f"gua_record_yao 应有 6 行，实际 {len(yao_rows)}（record_id={record_id}）")
    yao_by_pos = {int(r["position"]): r for r in yao_rows}

    base_id = int(rec["base_hexagram_id"])
    changed_id = int(rec["changed_hexagram_id"])
    move_mask = int(rec["move_mask"])
    yong = rec.get("yongshen_relative") or ""

    roles = {"yuanshen": "", "jishen": "", "choushen": "", "xianshen": ""}
    if yong:
        rr = _one(
            "SELECT yuanshen, jishen, choushen FROM yongshen_roles WHERE yongshen = %s",
            (yong,),
        )
        if rr:
            roles["yuanshen"] = rr["yuanshen"]
            roles["jishen"] = rr["jishen"]
            roles["choushen"] = rr["choushen"]
            used = {yong, roles["yuanshen"], roles["jishen"], roles["choushen"]}
            idle = RELATIVES_ALL - used
            roles["xianshen"] = next(iter(idle)) if idle else ""

    base_meta = _fetch_hexagram(base_id)
    base_fixed = {int(l["position"]): l for l in _fetch_lines(base_id)}

    base_lines: list[dict[str, Any]] = []
    yong_position = None
    for pos in range(1, 7):
        fixed = base_fixed[pos]
        yao = yao_by_pos[pos]
        role = yao.get("role") or ""
        if not role and roles["xianshen"] and yao["relative"] == roles["xianshen"]:
            role = "闲"
        if role == "用":
            yong_position = pos
        base_lines.append(
            {
                "position": pos,
                "polarity": fixed["polarity"],
                "line_title": yao["line_title"] or fixed["line_title"],
                "stem": fixed["stem"],
                "branch": yao["branch"],
                "element": yao["element"],
                "relative": yao["relative"],
                "shi_ying": yao.get("shi_ying") or "",
                "role": role,
                "motion": yao.get("motion") or "静",
                "change_note": yao.get("change_note"),
                "month_effect": yao.get("month_effect"),
                "day_effect": yao.get("day_effect"),
                "is_kong": int(yao.get("is_kong") or 0),
                "chong_he_mu_jue": yao.get("chong_he_mu_jue"),
            }
        )

    chart: dict[str, Any] = {
        "base": {
            "hexagram_id": base_id,
            "name": base_meta["name"],
            "upper_trigram": base_meta["upper_trigram"],
            "lower_trigram": base_meta["lower_trigram"],
            "palace": base_meta["palace"],
            "palace_element": base_meta["palace_element"],
            "palace_stage": base_meta["palace_stage"],
            "shi_line": int(base_meta["shi_line"]),
            "ying_line": int(base_meta["ying_line"]),
            "hexagram_relation": base_meta["hexagram_relation"],
            "lines": base_lines,
        },
        "moving": {},
        "changes": [],
    }

    if move_mask and changed_id != base_id:
        ch_meta = _fetch_hexagram(changed_id)
        ch_fixed = _fetch_lines(changed_id)
        ch_shi = int(ch_meta["shi_line"])
        ch_ying = int(ch_meta["ying_line"])
        chart["changed"] = {
            "hexagram_id": changed_id,
            "name": ch_meta["name"],
            "upper_trigram": ch_meta["upper_trigram"],
            "lower_trigram": ch_meta["lower_trigram"],
            "palace": ch_meta["palace"],
            "palace_element": ch_meta["palace_element"],
            "palace_stage": ch_meta["palace_stage"],
            "shi_line": ch_shi,
            "ying_line": ch_ying,
            "hexagram_relation": ch_meta["hexagram_relation"],
            "lines": [
                {
                    "position": int(l["position"]),
                    "polarity": l["polarity"],
                    "line_title": l["line_title"],
                    "stem": l["stem"],
                    "branch": l["branch"],
                    "element": l["element"],
                    "relative": l["relative"],
                    "shi_ying": (
                        "世" if int(l["position"]) == ch_shi
                        else "应" if int(l["position"]) == ch_ying
                        else ""
                    ),
                }
                for l in ch_fixed
            ],
        }
        for row in _rows(
            "SELECT position, changed_stem, changed_branch, changed_element, "
            "changed_relative, huitou "
            "FROM moving_line_change WHERE hexagram_id = %s AND move_mask = %s",
            (base_id, move_mask),
        ):
            pos = int(row["position"])
            chart["moving"][str(pos)] = row["changed_relative"]
            chart["changes"].append(
                {
                    "position": pos,
                    "changed_stem": row["changed_stem"],
                    "changed_branch": row["changed_branch"],
                    "changed_element": row["changed_element"],
                    "changed_relative": row["changed_relative"],
                    "huitou": row.get("huitou") or "",
                }
            )

    table_rows: list[dict[str, Any]] = []
    for line in reversed(base_lines):
        role = line["role"]
        attrs_parts = [p for p in (role or None, line["shi_ying"] or None) if p]
        attrs = "·".join(attrs_parts) if attrs_parts else "—"
        table_rows.append(
            {
                "key": "用" if role == "用" else (line["shi_ying"] or ""),
                "pos_label": POS_LABELS[line["position"]],
                "line_title": line["line_title"],
                "move_kind": "明动" if line["motion"] == "动" else "静",
                "relative": line["relative"],
                "stem_branch_element": f"{line['stem']}{line['branch']}{line['element']}",
                "attrs": attrs,
                "month_effect": line["month_effect"] or "—",
                "day_effect": line["day_effect"] or "—",
                "void": "空" if line["is_kong"] else "—",
                "change": line["change_note"] or "—",
                "clash": line["chong_he_mu_jue"] or "—",
            }
        )

    note = rec.get("note") or ""
    case_tag = ""
    m = re.match(r"\[([^\]]+)\]", note)
    if m:
        case_tag = m.group(1)

    label_bits = [
        f"record_id={record_id}",
        case_tag or None,
        f"{base_meta['name']}"
        + (f"之{chart['changed']['name']}" if chart.get("changed") else ""),
        f"mask={move_mask}",
    ]
    reading = {
        "question": rec.get("question") or "",
        "month": rec.get("month_branch") or "",
        "day": rec.get("day_ganzhi") or "",
        "yongshen": yong,
        "yuanshen": roles["yuanshen"],
        "jishen": roles["jishen"],
        "choushen": roles["choushen"],
        "xianshen": roles["xianshen"],
        "yong_position": yong_position,
        "label": " · ".join(x for x in label_bits if x),
        "source": f"gua_record.id={record_id} · django.db",
        "table": {"rows": table_rows},
    }
    return reading, chart
