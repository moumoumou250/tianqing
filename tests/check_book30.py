"""《增删卜易》应期 30 例：对照跑到当前步骤（认卦变卦 → 用神原忌 → 原盘日月查表）。

样例来源：Jingfang-v5
  - docs/verification/window-replay.json（30 个 id）
  - tests/fixtures/book_cases.py（卦例字段与 SQL 断言 a[]）
  - docs/verification/forces-baseline.json（力度口径，供对照）

查表库：本仓库 database/gua.sql（内存 SQLite，含视图）。

用法：
  python tests/check_book30.py
  python tests/check_book30.py --json output/book30_report.json
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
V5 = ROOT.parent / "Jingfang-v5"
GUA_SQL = ROOT / "database" / "gua.sql"
WINDOW_JSON = V5 / "docs" / "verification" / "window-replay.json"
FORCES_JSON = V5 / "docs" / "verification" / "forces-baseline.json"
BOOK_CASES_PY = V5 / "tests" / "fixtures" / "book_cases.py"

# 当前流水线能用查表覆盖的断言（对应 1-Identify / 3-Yongshen / 4-Strength）
STRENGTH_KEYS = {
    "yuepo", "kong", "same", "chong", "he", "wx", "stage", "ms", "xing",
}
IDENTIFY_KEYS = {
    "rel", "change", "fanfu", "gua_change", "huitou", "jintui", "hua_stage",
    "hua_chong", "hua_he", "chg_rel", "line", "shi", "hidden",
}
# 六神不在 4-Strength 范围，单独记
LATER_KEYS = {"liushen", "sanhe"}


def load_book_cases() -> list[dict]:
    spec = importlib.util.spec_from_file_location("book_cases", BOOK_CASES_PY)
    if spec is None or spec.loader is None:
        raise FileNotFoundError(BOOK_CASES_PY)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return list(mod.CASES)


def open_gua() -> sqlite3.Connection:
    con = sqlite3.connect(":memory:")
    con.row_factory = sqlite3.Row
    con.executescript(GUA_SQL.read_text(encoding="utf-8"))
    return con


def one(con: sqlite3.Connection, sql: str, *params):
    row = con.execute(sql, params).fetchone()
    if row is None:
        return None
    return row[0] if len(row) == 1 else tuple(row)


def q(con: sqlite3.Connection, sql: str, *params) -> list:
    return con.execute(sql, params).fetchall()


def pick_yongshen(case: dict) -> tuple[str | None, int | None, str]:
    """从 a[] 的 line / shi 或断语推用神六亲。返回 (relative, position, source)."""
    for item in case.get("a") or ():
        if item[0] == "line":
            return item[2], item[1], "a.line"
    for item in case.get("a") or ():
        if item[0] == "shi":
            # 用神持世时常见；仍从断语猜六亲
            break
    j = case.get("j") or ""
    for rel in ("父母", "官鬼", "妻财", "子孙", "兄弟"):
        if rel in j:
            return rel, None, "j.text"
    qtext = case.get("q") or ""
    # 粗规则：占父→父母，求财→妻财，病自占常父母/世…
    hints = (
        ("父", "父母"), ("母", "父母"), ("兄", "兄弟"), ("弟", "兄弟"),
        ("子", "子孙"), ("女", "子孙"), ("财", "妻财"), ("官", "官鬼"),
        ("贵", "官鬼"), ("升", "官鬼"), ("师", "父母"), ("仆", "妻财"),
        ("贼", "官鬼"), ("痘", "子孙"), ("产", "子孙"),
    )
    for key, rel in hints:
        if key in qtext:
            return rel, None, f"q:{key}"
    return None, None, "unknown"


def check_assert(con: sqlite3.Connection, case: dict, a: tuple) -> tuple[bool, str]:
    k = a[0]
    mask = sum(1 << (p - 1) for p in (case.get("mv") or []))
    base = case["base"]
    m = case.get("m")
    d = case.get("d")

    def hb(pos, col):
        return one(con, f"SELECT {col} FROM hexagram_board WHERE name=? AND position=?", base, pos)

    def cb(pos, col):
        return one(
            con,
            f"SELECT {col} FROM change_board WHERE base_name=? AND move_mask=? AND position=?",
            base, mask, pos,
        )

    def hx(col):
        return one(
            con,
            f"SELECT {col} FROM hexagram_change WHERE base_name=? AND move_mask=?",
            base, mask,
        )

    try:
        if k == "rel":
            ok = one(con, "SELECT hexagram_relation FROM hexagrams WHERE name=?", base) == a[1]
        elif k == "change":
            ok = hx("relation_change") == a[1]
        elif k == "fanfu":
            col = "inner_fanfu" if a[1] == "内" else "outer_fanfu"
            ok = hx(col) == a[2]
        elif k == "gua_change":
            ok = hx("gua_change") == a[1]
        elif k == "huitou":
            ok = cb(a[1], "huitou") == a[2]
        elif k == "jintui":
            ok = cb(a[1], "jin_tui") == a[2]
        elif k == "hua_stage":
            ok = cb(a[1], "hua_stage") == a[2]
        elif k == "hua_chong":
            ok = cb(a[1], "hua_chong") == 1
        elif k == "hua_he":
            ok = cb(a[1], "hua_he") == 1
        elif k == "chg_rel":
            ok = cb(a[1], "changed_relative") == a[2]
        elif k == "line":
            ok = (hb(a[1], "relative"), hb(a[1], "branch")) == (a[2], a[3])
        elif k == "shi":
            ok = hb(a[1], "shi_ying") == "世"
        elif k == "hidden":
            ok = (hb(a[1], "hidden_relative"), hb(a[1], "hidden_branch")) == (a[2], a[3])
        elif k == "yuepo":
            if not m:
                return False, "缺月建"
            ok = one(con, "SELECT chong FROM branch_interaction WHERE actor=? AND target=?", m, a[1]) == 1
        elif k == "kong":
            if not d or len(str(d)) < 2:
                return False, "缺日干支"
            row = q(con, "SELECT kong_1, kong_2 FROM jiazi WHERE ganzhi=?", str(d)[:2])
            ok = bool(row) and a[1] in (row[0][0], row[0][1])
        elif k == "same":
            ok = one(con, "SELECT same_branch FROM branch_interaction WHERE actor=? AND target=?", a[1], a[2]) == 1
        elif k == "chong":
            ok = one(con, "SELECT chong FROM branch_interaction WHERE actor=? AND target=?", a[1], a[2]) == 1
        elif k == "he":
            ok = one(con, "SELECT he FROM branch_interaction WHERE actor=? AND target=?", a[1], a[2]) == 1
        elif k == "wx":
            ok = one(con, "SELECT wuxing FROM branch_interaction WHERE actor=? AND target=?", a[1], a[2]) == a[3]
        elif k == "stage":
            ok = one(
                con, "SELECT target_stage FROM branch_interaction WHERE actor=? AND target=?", a[1], a[2]
            ) == a[3]
        elif k == "xing":
            ok = one(con, "SELECT xing FROM branch_interaction WHERE actor=? AND target=?", a[1], a[2]) is not None
        elif k == "sanhe":
            row = q(con, "SELECT sheng_branch, wang_branch, mu_branch FROM sanhe WHERE element=?", a[1])
            ok = bool(row) and sorted(row[0]) == sorted(a[2])
        elif k == "ms":
            ok = one(
                con, "SELECT state FROM month_strength WHERE month_branch=? AND element=?", a[1], a[2]
            ) == a[3]
        elif k == "liushen":
            if not d:
                return False, "缺日辰"
            ok = one(con, "SELECT spirit FROM liushen WHERE day_stem=? AND position=?", str(d)[0], a[1]) == a[2]
        else:
            return False, f"未知断言 {k}"
    except Exception as e:  # noqa: BLE001
        return False, f"异常 {e}"

    got_hint = ""
    return bool(ok), got_hint


def main() -> int:
    ap = argparse.ArgumentParser(description="增删卜易 30 应期例 · 跑到 4-Strength 查表核对")
    ap.add_argument("--json", type=Path, help="写出 JSON 报告路径")
    args = ap.parse_args()

    if not WINDOW_JSON.exists() or not BOOK_CASES_PY.exists():
        print(f"找不到 Jingfang-v5 样例：{V5}", file=sys.stderr)
        return 2

    window = json.loads(WINDOW_JSON.read_text(encoding="utf-8"))
    ids = [row["id"] for row in window["rows"]]
    cases_all = {c["id"]: c for c in load_book_cases()}
    forces_map = {}
    if FORCES_JSON.exists():
        forces_map = {r["id"]: r for r in json.loads(FORCES_JSON.read_text(encoding="utf-8")).get("rows", [])}

    con = open_gua()
    report = {
        "source": "window-replay 30",
        "ids": ids,
        "pipeline": ["1-Identify(变卦/盘)", "3-Yongshen(原忌表)", "4-Strength(日月断言)"],
        "cases": [],
        "summary": {},
    }

    n_id_fail = n_str_fail = n_yong_fail = n_ok = 0
    divergences: list[dict] = []

    print(f"应期 30 例 id={ids}")
    print(f"查表：{GUA_SQL}")
    print()

    for cid in ids:
        case = cases_all.get(cid)
        if not case:
            divergences.append({"id": cid, "step": "load", "detail": "book_cases 无此 id"})
            continue

        mask = sum(1 << (p - 1) for p in (case.get("mv") or []))
        row_out: dict = {
            "id": cid,
            "q": case.get("q"),
            "base": case["base"],
            "mv": case.get("mv") or [],
            "mask": mask,
            "label": case.get("label"),
            "m": case.get("m"),
            "d": case.get("d"),
            "note": case.get("note"),
            "fails": [],
            "skip": [],
            "yongshen": None,
            "roles": None,
            "forces": forces_map.get(cid),
        }

        # —— 1-Identify：变卦 ——
        chg = one(
            con,
            "SELECT changed_name FROM hexagram_change WHERE base_name=? AND move_mask=?",
            case["base"],
            mask,
        )
        if chg != case["label"]:
            row_out["fails"].append(
                {"step": "1-Identify", "assert": "变卦", "detail": f"库={chg} 书={case['label']}"}
            )
            n_id_fail += 1

        hid = one(con, "SELECT hexagram_id FROM hexagrams WHERE name=?", case["base"])
        if hid is None:
            row_out["fails"].append({"step": "1-Identify", "assert": "本卦", "detail": "hexagrams 无此名"})

        # —— 3-Yongshen：用神与原忌仇 ——
        yong, ypos, ysrc = pick_yongshen(case)
        row_out["yongshen"] = {"relative": yong, "position": ypos, "source": ysrc}
        if not yong:
            row_out["skip"].append({"step": "3-Yongshen", "detail": "无法推定用神"})
            n_yong_fail += 1
        else:
            roles = con.execute(
                "SELECT yuanshen, jishen, choushen FROM yongshen_roles WHERE yongshen=?",
                (yong,),
            ).fetchone()
            if not roles:
                row_out["fails"].append({"step": "3-Yongshen", "assert": "yongshen_roles", "detail": yong})
                n_yong_fail += 1
            else:
                row_out["roles"] = {
                    "用": yong,
                    "原": roles["yuanshen"],
                    "忌": roles["jishen"],
                    "仇": roles["choushen"],
                }

        # —— 4-Strength / Identify 盘面断言 ——
        for a in case.get("a") or ():
            k = a[0]
            if k in LATER_KEYS:
                row_out["skip"].append({"step": "later", "assert": list(a), "detail": "超出当前步骤（六神/三合局可后置）"})
                # still verify sanhe if present in DB for info
            ok, hint = check_assert(con, case, a)
            if not ok:
                step = (
                    "4-Strength" if k in STRENGTH_KEYS
                    else "1-Identify" if k in IDENTIFY_KEYS
                    else "later"
                )
                # kong with incomplete day (only branch): soft
                if k == "kong" and case.get("d") and len(str(case["d"])) == 1:
                    row_out["skip"].append({"step": "4-Strength", "assert": list(a), "detail": "日辰仅地支，无法定旬空"})
                    continue
                if k == "yuepo" and not case.get("m"):
                    row_out["skip"].append({"step": "4-Strength", "assert": list(a), "detail": "缺月建"})
                    continue
                row_out["fails"].append({"step": step, "assert": list(a), "detail": hint or "与 gua.sql 不符"})
                if step == "4-Strength":
                    n_str_fail += 1
                elif step == "1-Identify":
                    n_id_fail += 1

        # —— 力度口径（书 vs forces 基线，非 gua.sql）——
        fr = forces_map.get(cid) or {}
        if fr.get("class") in {"conflict", "review"}:
            row_out["fails"].append(
                {
                    "step": "4-Strength/forces口径",
                    "assert": fr.get("class"),
                    "detail": (
                        f"tone={fr.get('tone')} rooted={fr.get('primary_rooted')} "
                        f"原={fr.get('yuan_force')} 忌={fr.get('ji_force')}；"
                        f"{';'.join(fr.get('notes') or [])}"
                    ),
                }
            )
            n_str_fail += 1

        if case.get("note"):
            row_out["skip"].append({"step": "book_note", "detail": case["note"]})

        if not row_out["fails"]:
            n_ok += 1
        else:
            divergences.append(
                {
                    "id": cid,
                    "q": case.get("q"),
                    "fails": row_out["fails"],
                    "note": case.get("note"),
                    "j": case.get("j"),
                    "o": case.get("o"),
                    "l": case.get("l"),
                }
            )

        report["cases"].append(row_out)

        status = "OK" if not row_out["fails"] else "DIFF"
        print(f"#{cid:>2} [{status}] {case['base']} mask={mask} → {case['label']} | {case.get('q')}")
        for f in row_out["fails"]:
            print(f"     × {f['step']}: {f['assert']} {f.get('detail') or ''}")
        for s in row_out["skip"]:
            if s["step"] == "book_note":
                print(f"     · 书注: {s['detail']}")

    report["summary"] = {
        "total": len(ids),
        "ok": n_ok,
        "with_diff": len(divergences),
        "identify_fail_hits": n_id_fail,
        "yongshen_unresolved": n_yong_fail,
        "strength_fail_hits": n_str_fail,
    }

    print()
    print("======== 汇总 ========")
    print(f"30 例中完全通过（查表断言 + 无 forces review/conflict）: {n_ok}")
    print(f"有出入的例数: {len(divergences)}")
    print(f"断言失败次数：Identify={n_id_fail} Strength/口径={n_str_fail} 用神未推定={n_yong_fail}")
    print()
    if divergences:
        print("—— 出入清单 ——")
        for d in divergences:
            print(f"\n#{d['id']} {d['q']}")
            if d.get("note"):
                print(f"  书注: {d['note']}")
            for f in d["fails"]:
                print(f"  [{f['step']}] {f['assert']} — {f.get('detail')}")
            print(f"  断语: {d.get('j')}")
            print(f"  应验: {d.get('o')}")
            print(f"  法则: {d.get('l')}")

    out_path = args.json or (ROOT / "output" / "book30_report.json")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n报告: {out_path}")

    # Markdown 摘要
    md_path = ROOT / "output" / "book30_divergences.md"
    lines = [
        "# 增删卜易应期 30 例 · 跑到 4-Strength 出入",
        "",
        f"- 通过 {n_ok} / 30；有出入 {len(divergences)}",
        f"- Identify 断言失败次数 {n_id_fail}；Strength/口径 {n_str_fail}；用神未推定 {n_yong_fail}",
        "",
        "| # | 问事 | 步骤 | 出入 |",
        "| --- | --- | --- | --- |",
    ]
    for d in divergences:
        for f in d["fails"]:
            lines.append(
                f"| {d['id']} | {d['q']} | {f['step']} | `{f['assert']}` {f.get('detail') or ''} |"
            )
    if not divergences:
        lines.append("| — | — | — | 无 |")
    lines.append("")
    lines.append("说明：SQL 断言对 `gua.sql`；`4-Strength/forces口径` 来自 Jingfang-v5 `forces-baseline`（书例调 vs 程序原忌力度），属断语层待核而非盘面查表错。")
    md_path.write_text("\n".join(lines), encoding="utf-8")
    print(f"摘要: {md_path}")

    con.close()
    return 0 if not divergences else 1


if __name__ == "__main__":
    sys.exit(main())
