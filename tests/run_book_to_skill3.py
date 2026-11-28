"""《增删卜易》全部书例正式跑到 Skill3：取用神 → start_case 写看板 MD。

取用规则对齐 jingfang-02-focus：
  ① 按所问对象取六亲；② 自占 / 再占看世爻六亲；③ 无亲属名分看应；
  ④ 两现时优先临月建、动爻、不空。

用法：
  python tests/run_book_to_skill3.py              # 写看板 + session
  python tests/run_book_to_skill3.py --dry-run    # 只自检
  python tests/run_book_to_skill3.py --ids 2,27
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
V5 = ROOT.parent / "Jingfang-v5"
BOOK_CASES_PY = V5 / "tests" / "fixtures" / "book_cases.py"
OUT_DIR = ROOT / "output"
STEMS = "甲乙丙丁戊己庚辛壬癸"
BRANCHES = "子丑寅卯辰巳午未申酉戌亥"

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from database.start_case import (  # noqa: E402
    open_db,
    parse_moves,
    print_report,
    run_checks,
    write_board,
    write_session,
)


def load_cases() -> list[dict]:
    spec = importlib.util.spec_from_file_location("book_cases", BOOK_CASES_PY)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return list(mod.CASES)


def normalize_day(d: str | None) -> str | None:
    if not d:
        return None
    d = str(d).strip()
    if len(d) >= 2 and d[0] in STEMS and d[1] in BRANCHES:
        return d[:2]
    # 仅地支：不能写入 jiazi FK
    return None


def day_branch_only(d: str | None) -> str | None:
    if not d:
        return None
    d = str(d).strip()
    if len(d) == 1 and d in BRANCHES:
        return d
    if len(d) >= 2 and d[1] in BRANCHES:
        return d[1]
    return None


def board_lines(db, name: str) -> list[dict]:
    ph = db.ph
    # Prefer view; fallback join
    if db.table_exists("hexagram_board"):
        return db.execute(
            f"SELECT position, shi_ying, relative, branch, element, polarity "
            f"FROM hexagram_board WHERE name = {ph} ORDER BY position",
            (name,),
        )
    return db.execute(
        f"SELECT l.position, "
        f"CASE l.position WHEN h.shi_line THEN '世' WHEN h.ying_line THEN '应' ELSE '' END AS shi_ying, "
        f"l.relative, l.branch, l.element, l.polarity "
        f"FROM hexagrams h JOIN hexagram_lines l ON l.hexagram_id = h.hexagram_id "
        f"WHERE h.name = {ph} ORDER BY l.position",
        (name,),
    )


def kong_set(db, day_ganzhi: str | None) -> set[str]:
    if not day_ganzhi:
        return set()
    ph = db.ph
    rows = db.execute(
        f"SELECT kong_1, kong_2 FROM jiazi WHERE ganzhi = {ph}",
        (day_ganzhi,),
    )
    if not rows:
        return set()
    return {rows[0]["kong_1"], rows[0]["kong_2"]}


def relative_from_question(q: str) -> tuple[str | None, str]:
    """返回 (六亲或 '世'/'应' 哨兵, 理由)."""
    q = q or ""
    # 再占 / 同事再占 → 看世
    if "再占" in q or q.strip() in {"（同事再占）", "同事再占"}:
        return "世", "再占看世"
    # 自占类
    if any(k in q for k in ("自占", "开铺", "出门", "出外经商", "远行", "自陈")):
        return "世", "自占/本人处境看世"
    # 无亲属名分
    if any(k in q for k in ("延师", "谒贵", "仆人", "仆何日", "贼来")):
        if "谒贵" in q or "升" in q or "官" in q:
            return "官鬼", "功名官府类取官鬼"
        if "延师" in q:
            return "应", "延师以应为用"
        if "仆" in q:
            return "妻财", "仆役属妻财"
        if "贼" in q:
            return "官鬼", "盗贼属官鬼"

    rules: list[tuple[tuple[str, ...], str, str]] = [
        (("求财", "得财", "经商", "开铺"), "妻财", "求财/货物取妻财"),
        (("涨水", "冲麦", "防涨"), "子孙", "田禾水患以子孙为用"),
        (("升迁", "功名", "谒贵", "上任", "乡试", "会试", "连捷", "有官", "承袭", "自陈", "考核"), "官鬼", "功名官府取官鬼"),
        (("妻占夫", "占夫", "夫病"), "官鬼", "妻占夫取官鬼"),
        (("妻病", "妻母", "占妻", "悔婚", "成婚"), "妻财", "妻妾/婚嫁（男侧）取妻财"),
        (("父", "母", "延师", "文书", "祖坟", "外任", "迎父", "候文书", "出外一载"), "父母", "尊长/文书/房屋取父母"),
        (("兄", "弟", "妹占兄"), "兄弟", "兄弟同辈取兄弟"),
        (("子出痘", "女出痘", "子病", "子久出", "训子", "临产", "生产", "占生产", "涨水"), "子孙", "子女/医药/福德取子孙"),
        (("占病", "占父官事", "重罪", "被拿", "赦免"), "官鬼", "官讼/病鬼类默认官鬼（可再按对象覆盖）"),
    ]
    # 更细的亲属覆盖「占病」
    if "父" in q and "病" in q:
        return "父母", "父病取父母"
    if ("母" in q or "妻母" in q) and "病" in q:
        return "父母", "母/妻母病取父母"
    if ("兄" in q or "弟" in q) and ("病" in q or "讼" in q or "官事" in q):
        return "兄弟", "兄弟病/讼取兄弟"
    if ("子" in q or "女" in q) and ("病" in q or "痘" in q):
        return "子孙", "子女病/痘取子孙"
    if "妻" in q and "病" in q and "夫" not in q:
        return "妻财", "妻病取妻财"
    if "自占病" in q or (q.strip() == "占病"):
        return "世", "自占病看世"

    for keys, rel, why in rules:
        if any(k in q for k in keys):
            return rel, why

    if "占病" in q:
        return "世", "占病未指对象，看世"
    return None, "未能从所问推定"


def pick_line(
    lines: list[dict],
    relative: str,
    *,
    month: str | None,
    moves: set[int],
    voids: set[str],
) -> dict | None:
    cands = [x for x in lines if x["relative"] == relative]
    if not cands:
        return None
    if len(cands) == 1:
        return cands[0]

    def score(row: dict) -> tuple:
        # 两现：临月建 > 动 > 世 > 野鹤偏好空破（多应空破爻）> 位次
        pos = int(row["position"])
        br = row["branch"]
        return (
            1 if month and br == month else 0,
            1 if pos in moves else 0,
            1 if row.get("shi_ying") == "世" else 0,
            1 if br in voids else 0,
            -pos,
        )

    return sorted(cands, key=score, reverse=True)[0]


def resolve_yongshen(
    db,
    case: dict,
    lines: list[dict],
) -> dict:
    q = case.get("q") or ""
    month = case.get("m")
    day_gz = normalize_day(case.get("d"))
    voids = kong_set(db, day_gz)
    moves = set(case.get("mv") or [])

    token, why = relative_from_question(q)
    shi = next((x for x in lines if x.get("shi_ying") == "世"), None)
    ying = next((x for x in lines if x.get("shi_ying") == "应"), None)

    if token == "世":
        if not shi:
            return {"ok": False, "error": "盘无世爻", "reason": why}
        rel = shi["relative"]
        line = shi
        why = f"{why} → 世为{rel}"
    elif token == "应":
        if not ying:
            return {"ok": False, "error": "盘无应爻", "reason": why}
        rel = ying["relative"]
        line = ying
        why = f"{why} → 应为{rel}"
    elif token:
        rel = token
        line = pick_line(lines, rel, month=month, moves=moves, voids=voids)
        if line is None:
            # 伏神：仍用该六亲写 role（Skill3），爻位记 hidden
            return {
                "ok": True,
                "relative": rel,
                "position": None,
                "branch": None,
                "reason": f"{why}；本卦明爻无{rel}（可能伏藏，Skill3 仍按六亲打标）",
                "hidden": True,
            }
        why = f"{why}；两现择第{line['position']}爻{line['branch']}" if sum(
            1 for x in lines if x["relative"] == rel
        ) > 1 else why
    else:
        # 兜底：看世
        if not shi:
            return {"ok": False, "error": "无法取用神", "reason": why}
        rel = shi["relative"]
        line = shi
        why = f"{why}；兜底看世 → {rel}"

    return {
        "ok": True,
        "relative": rel,
        "position": int(line["position"]),
        "branch": line["branch"],
        "element": line["element"],
        "shi_ying": line.get("shi_ying") or "",
        "reason": why,
        "hidden": False,
    }


def open_one(db, case: dict, *, dry_run: bool) -> dict:
    cid = case["id"]
    name = case["base"]
    mv = case.get("mv") or []
    mask = sum(1 << (p - 1) for p in mv)
    moves_arg = ",".join(str(p) for p in sorted(mv)) if mv else "0"
    month = case.get("m")
    day_gz = normalize_day(case.get("d"))
    day_br = day_branch_only(case.get("d"))

    lines = board_lines(db, name)
    if len(lines) != 6:
        return {"id": cid, "ok": False, "error": f"固定盘行数={len(lines)}"}

    focus = resolve_yongshen(db, case, lines)
    if not focus.get("ok"):
        return {"id": cid, "ok": False, "error": focus.get("error"), "focus": focus}

    yong = focus["relative"]
    question = case.get("q")
    note_extra = f"取用: {focus['reason']}"
    if case.get("d") and not day_gz:
        note_extra += f"；日辰仅支={day_br}，旬空待核"
    if case.get("note"):
        note_extra += f"；书注:{case['note'][:40]}"

    # resolve id via checks
    from database.start_case import resolve_hexagram_id

    hid = resolve_hexagram_id(db, hexagram_id=None, name=name)
    _, positions = parse_moves(moves_arg)
    token, _ = relative_from_question(question or "")
    confirmed = focus["position"] is not None and (
        token in {"世", "应"} or (token == yong and sum(line["relative"] == yong for line in lines) == 1)
    )
    report = run_checks(
        db,
        hexagram_id=hid,
        move_mask=mask,
        positions=positions,
        yongshen=yong,
        question=question,
        yongshen_position=focus["position"] if confirmed else None,
        yongshen_basis=f"回归书例 {cid}，{focus['reason']}" if confirmed else None,
    )
    report.month_branch = month
    report.day_ganzhi = day_gz
    report.day_branch = day_br
    report.case_tag = f"book{cid}"
    report.source = f"回归书例夹具 ID {cid}"
    report.note_extra = note_extra

    out = {
        "id": cid,
        "q": question,
        "base": name,
        "label": case.get("label"),
        "mask": mask,
        "mv": mv,
        "month": month,
        "day": case.get("d"),
        "day_ganzhi_written": day_gz,
        "focus": focus,
        "roles": {
            "用": report.yongshen,
            "原": report.yuanshen,
            "忌": report.jishen,
            "仇": report.choushen,
            "闲": report.xianshen,
        },
        "check_ok": report.ok,
        "check_errors": list(report.errors),
    }
    if not report.ok:
        out["ok"] = False
        out["error"] = "自检失败"
        print_report(report)
        return out

    if dry_run:
        out["ok"] = True
        out["dry_run"] = True
        print(f"#book{cid} DRY {name} mask={mask} 用={yong}@{focus.get('position')} | {focus['reason']}")
        return out

    from database.start_case import ensure_case_dir

    case_dir = ensure_case_dir(report)
    board_path = write_board(report, case_dir)
    session_path = write_session(report, board_path)
    out.update(
        {
            "ok": True,
            "case_dir": str(case_dir.as_posix()),
            "board": str(board_path.as_posix()),
            "session": str(session_path.as_posix()),
        }
    )
    print(
        f"#book{cid} OK dir={case_dir.name} {name}→{report.changed_name} "
        f"用={yong} 原={report.yuanshen} 忌={report.jishen} 仇={report.choushen} | {focus['reason']}"
    )
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="书例全量正式开案到 Skill3（写看板 MD）")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--ids", help="只跑这些 id，逗号分隔")
    args = ap.parse_args()

    if not BOOK_CASES_PY.exists():
        print(f"缺少 {BOOK_CASES_PY}", file=sys.stderr)
        return 2

    cases = load_cases()
    if args.ids:
        want = {int(x) for x in args.ids.split(",") if x.strip()}
        cases = [c for c in cases if c["id"] in want]

    db = open_db()
    results = []
    try:
        if db.cleanup is not None and not args.dry_run:
            print("提示：当前为临时库；固定盘自检可用，看板仍写入 output/。")
        for case in cases:
            try:
                results.append(open_one(db, case, dry_run=args.dry_run))
            except Exception as e:  # noqa: BLE001
                results.append({"id": case["id"], "ok": False, "error": str(e), "q": case.get("q")})
                print(f"#book{case['id']} FAIL {e}")
    finally:
        db.close()

    ok_n = sum(1 for r in results if r.get("ok"))
    fail = [r for r in results if not r.get("ok")]
    report = {
        "pipeline_stop": "3-Yongshen",
        "dry_run": args.dry_run,
        "total": len(results),
        "ok": ok_n,
        "fail": len(fail),
        "results": results,
    }
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    path = OUT_DIR / ("book_skill3_dryrun.json" if args.dry_run else "book_skill3_run.json")
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    md = OUT_DIR / ("book_skill3_dryrun.md" if args.dry_run else "book_skill3_run.md")
    lines = [
        "# 书例 → Skill3 正式开案",
        "",
        f"- 合计 {len(results)} · 成功 {ok_n} · 失败 {len(fail)} · dry_run={args.dry_run}",
        "",
        "| # | 问事 | 用神 | 原 | 忌 | 仇 | 目录 | 取用依据 |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for r in results:
        if not r.get("ok"):
            lines.append(
                f"| {r.get('id')} | {r.get('q','')} | — | — | — | — | FAIL | {r.get('error')} |"
            )
            continue
        roles = r.get("roles") or {}
        focus = r.get("focus") or {}
        case_dir = r.get("case_dir") or r.get("board") or ("dry" if r.get("dry_run") else "")
        dir_cell = Path(case_dir).name if case_dir and case_dir != "dry" else case_dir
        lines.append(
            f"| {r['id']} | {r.get('q')} | {roles.get('用')}@{focus.get('position') or '伏?'} | "
            f"{roles.get('原')} | {roles.get('忌')} | {roles.get('仇')} | "
            f"{dir_cell} | {focus.get('reason','')} |"
        )
    md.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print()
    print(f"成功 {ok_n}/{len(results)} → {path}")
    print(f"摘要 {md}")
    return 0 if not fail else 1


if __name__ == "__main__":
    sys.exit(main())
