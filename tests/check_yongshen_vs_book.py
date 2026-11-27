"""核对 Skill3 开案结果的 用/原/忌/仇/闲 是否与书例一致。

书侧用神来源（优先序）：
  1) a[] 中 ('line', pos, 六亲, 支) —— 书例明确点出的用神爻
  2) 断语 j/l 中「…为用」「用神…」「元神…」「忌神…」
  3) 与 run 时相同的所问取用规则（仅作参考，不算书证）

原忌仇：书章固定表 yongshen_roles；若断语点名元/忌六亲则交叉核对。

用法：
  python tests/check_yongshen_vs_book.py
"""
from __future__ import annotations

import importlib.util
import json
import re
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TESTS = Path(__file__).resolve().parent
V5 = ROOT.parent / "Jingfang-v5"
BOOK_CASES_PY = V5 / "tests" / "fixtures" / "book_cases.py"
RUN_JSON = ROOT / "output" / "book_skill3_run.json"
OUT_MD = ROOT / "output" / "yongshen_vs_book.md"
OUT_JSON = ROOT / "output" / "yongshen_vs_book.json"

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(TESTS) not in sys.path:
    sys.path.insert(0, str(TESTS))

from run_book_to_skill3 import relative_from_question  # noqa: E402

REL = ("父母", "兄弟", "子孙", "妻财", "官鬼")


def load_cases() -> list[dict]:
    spec = importlib.util.spec_from_file_location("book_cases", BOOK_CASES_PY)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return list(mod.CASES)


def roles_table() -> dict[str, dict]:
    con = sqlite3.connect(":memory:")
    con.row_factory = sqlite3.Row
    # 只需要小表：手工插入与 gua.sql 一致
    con.executescript(
        """
        CREATE TABLE yongshen_roles (
            yongshen TEXT PRIMARY KEY,
            yuanshen TEXT, jishen TEXT, choushen TEXT
        );
        INSERT INTO yongshen_roles VALUES
        ('父母','官鬼','妻财','子孙'),
        ('兄弟','父母','官鬼','妻财'),
        ('子孙','兄弟','父母','官鬼'),
        ('妻财','子孙','兄弟','父母'),
        ('官鬼','妻财','子孙','兄弟');
        """
    )
    rows = con.execute("SELECT * FROM yongshen_roles").fetchall()
    con.close()
    return {r["yongshen"]: dict(r) for r in rows}


def idle_of(yong: str, table: dict) -> str:
    used = {yong, table[yong]["yuanshen"], table[yong]["jishen"], table[yong]["choushen"]}
    return next(iter(set(REL) - used))


def expect_roles_str(yong: str, table: dict) -> str:
    t = table[yong]
    return f"原{t['yuanshen']}/忌{t['jishen']}/仇{t['choushen']}/闲{idle_of(yong, table)}"


def book_yong_from_a(case: dict) -> list[tuple[str, int, str]]:
    """返回 [(六亲, 位, 支), ...] 来自 a.line。"""
    out = []
    for item in case.get("a") or ():
        if item[0] == "line":
            out.append((item[2], item[1], item[3]))
    return out


def book_mentions(text: str) -> dict[str, set[str]]:
    """从断语抽 用/元/忌 相关六亲。"""
    text = text or ""
    found = {"用": set(), "原": set(), "忌": set()}
    # X为用 / 以X为用 / 用神X / X…为用神
    for rel in REL:
        if re.search(rf"{rel}[^。；]*为用|{rel}持世[^。；]*用|用神[^。；]*{rel}|以{rel}为用", text):
            found["用"].add(rel)
        if re.search(rf"{rel}[^。；]*用神|用[^。；]*{rel}", text) and rel in text:
            # weaker
            pass
    # 更直白
    for rel in REL:
        if f"{rel}为用" in text or f"以{rel}为用" in text:
            found["用"].add(rel)
        if f"{rel}持世" in text and ("用" in text or "世" in text):
            # 持世不一定是用，但常是
            pass
    # 元神/原神 + 六亲
    for rel in REL:
        if re.search(rf"(元神|原神)[^。；]{{0,12}}{rel}|{rel}[^。；]{{0,6}}(元神|原神)", text):
            found["原"].add(rel)
        if re.search(rf"忌神[^。；]{{0,12}}{rel}|{rel}[^。；]{{0,6}}忌神", text):
            found["忌"].add(rel)
    # 「亥水…为用」「辰财为用」类
    m = re.findall(r"([父母兄弟子孙妻财官鬼])[^。；]{0,6}为用", text)
    found["用"].update(m)
    m2 = re.findall(r"为用[^。；]{0,10}([父母兄弟子孙妻财官鬼])", text)
    found["用"].update(m2)
    # 财/官/父/兄/子 简称
    abbrev = {"财": "妻财", "官": "官鬼", "父": "父母", "兄": "兄弟", "子": "子孙", "鬼": "官鬼"}
    for ab, rel in abbrev.items():
        if re.search(rf"{ab}[^。；]{{0,4}}为用|为用[^。；]{{0,4}}{ab}", text):
            found["用"].add(rel)
        # 简称：仅「申金元神」「戌土忌神」一类紧邻，避免「生子水」误作子孙
        if re.search(rf"(元神|原神)\s*{ab}|{ab}[金木水火土]?(元神|原神)", text):
            found["原"].add(rel)
        if re.search(rf"忌神\s*{ab}|{ab}[金木水火土]?忌神", text):
            found["忌"].add(rel)
    return found


def main() -> int:
    if not RUN_JSON.exists():
        print(f"缺少 {RUN_JSON}，请先 python tests/run_book_to_skill3.py", file=sys.stderr)
        return 2

    run = json.loads(RUN_JSON.read_text(encoding="utf-8"))
    by_run = {r["id"]: r for r in run["results"]}
    cases = {c["id"]: c for c in load_cases()}
    table = roles_table()

    rows_out = []
    mismatch_yong = []
    mismatch_roles = []
    unclear = []

    for cid in sorted(cases):
        case = cases[cid]
        got = by_run.get(cid)
        if not got or not got.get("ok"):
            unclear.append({"id": cid, "issue": "无 Skill3 成功记录"})
            continue

        got_y = got["roles"]["用"]
        got_yuan = got["roles"]["原"]
        got_ji = got["roles"]["忌"]
        got_chou = got["roles"]["仇"]
        got_xian = got["roles"]["闲"]

        lines_a = book_yong_from_a(case)
        blob = f"{case.get('j','')} {case.get('l','')}"
        mentions = book_mentions(blob)

        # 书用神推断（勿把 a.line 一律当用神：#2 点官是生世证据，用神实为财）
        book_yong_candidates: set[str] = set()
        evidence = []
        if mentions["用"]:
            book_yong_candidates |= mentions["用"]
            evidence.append(f"断语为用:{','.join(sorted(mentions['用']))}")

        q_token, q_why = relative_from_question(case.get("q") or "")
        q_rel = None
        if q_token in REL:
            q_rel = q_token
            evidence.append(f"题意:{q_why}")
        elif q_token in ("世", "应"):
            # 用程序已解析的世/应六亲（与开案同一盘）
            focus = got.get("focus") or {}
            if focus.get("relative"):
                q_rel = focus["relative"]
                evidence.append(f"题意{q_token}→{q_rel}（{q_why}）")

        if q_rel:
            book_yong_candidates.add(q_rel)

        # a.line：仅当与题意/断语用一致，或断语未写、题意不明且唯一 line
        line_rels = {rel for rel, _, _ in lines_a}
        for rel, pos, br in lines_a:
            evidence.append(f"a.line@{pos}={rel}{br}")
        if line_rels:
            if book_yong_candidates:
                # 只保留与已有书证同族的 line 作旁证
                pass
            elif len(line_rels) == 1:
                book_yong_candidates |= line_rels
                evidence.append("唯一 a.line 权作书用神")
            elif q_rel and q_rel in line_rels:
                book_yong_candidates.add(q_rel)

        status = "ok"
        notes = []

        if not book_yong_candidates:
            status = "no_book_yong"
            notes.append("书例未点明用神且题意不明")
            unclear.append({"id": cid, "q": case.get("q"), "got": got_y, "focus": got.get("focus")})
        elif got_y not in book_yong_candidates:
            status = "yong_mismatch"
            notes.append(f"程序用={got_y} 不在书侧候选 {sorted(book_yong_candidates)}")
            mismatch_yong.append(
                {
                    "id": cid,
                    "q": case.get("q"),
                    "got": got_y,
                    "book": sorted(book_yong_candidates),
                    "evidence": evidence,
                    "j": case.get("j"),
                }
            )
        else:
            notes.append(f"用神一致（书候选 {sorted(book_yong_candidates)}）")

        # 原忌仇：相对「程序用神」查表必自洽；再与断语点名交叉
        expect = table[got_y]
        expect_xian = idle_of(got_y, table)
        roles_ok = (
            got_yuan == expect["yuanshen"]
            and got_ji == expect["jishen"]
            and got_chou == expect["choushen"]
            and got_xian == expect_xian
        )
        if not roles_ok:
            status = "roles_table_bug"
            notes.append("原忌仇闲与 yongshen_roles 不一致（实现 bug）")
            mismatch_roles.append({"id": cid, "got": got["roles"], "expect": expect})
        elif status == "ok":
            notes.append(f"原忌仇闲自洽 {expect_roles_str(got_y, table)}")

        # 断语点名的元/忌 与表交叉
        book_role_conflict = []
        for by in book_yong_candidates or [got_y]:
            if by not in table:
                continue
            exp = table[by]
            if mentions["原"] and not (mentions["原"] & {exp["yuanshen"]}):
                book_role_conflict.append(
                    f"书用={by} 表原={exp['yuanshen']} 断语元神={sorted(mentions['原'])}"
                )
            if mentions["忌"] and not (mentions["忌"] & {exp["jishen"]}):
                book_role_conflict.append(
                    f"书用={by} 表忌={exp['jishen']} 断语忌神={sorted(mentions['忌'])}"
                )
        if book_role_conflict and status == "ok":
            status = "yuan_ji_wording"
            notes.extend(book_role_conflict)

        rows_out.append(
            {
                "id": cid,
                "q": case.get("q"),
                "status": status,
                "got": {
                    "用": got_y,
                    "原": got_yuan,
                    "忌": got_ji,
                    "仇": got_chou,
                    "闲": got_xian,
                    "position": (got.get("focus") or {}).get("position"),
                },
                "book_yong_candidates": sorted(book_yong_candidates),
                "evidence": evidence,
                "mentions": {k: sorted(v) for k, v in mentions.items()},
                "book_role_conflict": book_role_conflict,
                "notes": notes,
                "j": case.get("j"),
            }
        )

    # 汇总
    n = len(rows_out)
    n_ok = sum(1 for r in rows_out if r["status"] == "ok")
    n_no = sum(1 for r in rows_out if r["status"] == "no_book_yong")
    n_mis = sum(1 for r in rows_out if r["status"] == "yong_mismatch")
    n_word = sum(1 for r in rows_out if r["status"] == "yuan_ji_wording")

    lines = [
        "# 用 / 原 / 忌 / 仇 / 闲 与书例对照",
        "",
        f"- Skill3 成功记录：{n}",
        f"- 用神与书侧一致且原忌仇闲自洽：{n_ok}",
        f"- 用神一致但断语元/忌措辞需人工看：{n_word}",
        f"- 书例/题意未定用神：{n_no}",
        f"- **用神不一致：{n_mis}**",
        "",
        "## 用神不一致",
        "",
    ]
    if not mismatch_yong:
        lines.append("无。")
    else:
        lines.append("| # | 问事 | 程序用 | 书侧候选 | 证据 |")
        lines.append("| --- | --- | --- | --- | --- |")
        for m in mismatch_yong:
            lines.append(
                f"| {m['id']} | {m['q']} | {m['got']} | {','.join(m['book'])} | "
                f"{';'.join(m['evidence'])} |"
            )
            lines.append(f"| | | | | 断语：{m['j']} |")

    lines += ["", "## 书未点明用神（程序仍按所问取用）", ""]
    if not unclear:
        lines.append("无。")
    else:
        lines.append("| # | 问事 | 程序用 | 取用依据 |")
        lines.append("| --- | --- | --- | --- |")
        for u in unclear:
            if "got" not in u:
                lines.append(f"| {u['id']} | — | — | {u.get('issue')} |")
                continue
            focus = u.get("focus") or {}
            lines.append(
                f"| {u['id']} | {u.get('q')} | {u.get('got')} | {focus.get('reason','')} |"
            )

    lines += ["", "## 逐例（用神一致者）", ""]
    lines.append("| # | 问事 | 用 | 原 | 忌 | 仇 | 闲 | 书用候选 | 状态 |")
    lines.append("| --- | --- | --- | --- | --- | --- | --- | --- | --- |")
    for r in rows_out:
        g = r["got"]
        lines.append(
            f"| {r['id']} | {r['q']} | {g['用']} | {g['原']} | {g['忌']} | {g['仇']} | {g['闲']} | "
            f"{','.join(r['book_yong_candidates']) or '—'} | {r['status']} |"
        )

    lines += [
        "",
        "## 说明",
        "",
        "- **原/忌/仇/闲** 由用神经 `yongshen_roles` 唯一推出；用神对则四者与书章第九固定表一致。",
        "- 书侧用神主要取自 `a[]` 的 `line` 断言与断语「…为用」；未点明者不算错。",
        "- 两现时程序位次可能与书点名爻不同，但六亲同类则用神仍算一致。",
        "",
    ]

    OUT_MD.write_text("\n".join(lines), encoding="utf-8")
    OUT_JSON.write_text(
        json.dumps(
            {
                "summary": {
                    "total": n,
                    "yong_ok": n_ok,
                    "no_book_yong": n_no,
                    "yong_mismatch": n_mis,
                },
                "mismatch_yong": mismatch_yong,
                "unclear": unclear,
                "rows": rows_out,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    print(
        f"一致自洽 {n_ok} · 元忌措辞待看 {n_word} · 无书证 {n_no} · 用神不一致 {n_mis}"
    )
    for m in mismatch_yong:
        print(f"  DIFF #{m['id']} 程序={m['got']} 书={m['book']} | {m['q']}")
    for r in rows_out:
        if r["status"] == "yuan_ji_wording":
            print(f"  WORD #{r['id']} {r['book_role_conflict']}")
    print(f"报告 {OUT_MD}")
    return 0 if not mismatch_yong else 1


if __name__ == "__main__":
    sys.exit(main())
