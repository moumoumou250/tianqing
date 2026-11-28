"""按 Skill 验收同一份看板，session.json 只镜像交接字段。"""
from __future__ import annotations

import argparse
import json
import re
import sys
from contextlib import closing
from pathlib import Path
from tempfile import NamedTemporaryFile


SKILLS = ("1-Identify", "2-Record", "3-Yongshen", "4-List", "5-Dongyao", "6-Influence")
DONE, PENDING, NEW, STALE = "已完成", "有待核", "未执行", "待复核"
PROGRESS_TITLE = "## 流程进度"
DAY_REVIEW_APPENDIX = """
## 附录 L · 日冲复核

| 爻位 | 原始日冲与月日旬空 | 横向证据或缺项 | 定性与依据 |
| --- | --- | --- | --- |
|  |  |  |  |
"""


def initial_progress(focus: dict) -> dict[str, tuple[str, str]]:
    progress = dict.fromkeys(SKILLS, (NEW, "—"))
    progress[SKILLS[0]] = (DONE, "固定盘已核对本卦、动爻与变卦")
    progress[SKILLS[1]] = (DONE, "六爻固定盘已入表")
    if focus.get("status") == "confirmed":
        progress[SKILLS[2]] = (DONE, "主用神爻位与依据已写入占头")
    else:
        progress[SKILLS[2]] = (NEW, "开案已写六亲体系，待复核主用神")
    return progress


def progress_section(progress: dict[str, tuple[str, str]]) -> str:
    lines = [PROGRESS_TITLE, "", "| Skill | 状态 | 说明 |", "| --- | --- | --- |"]
    for skill, (status, reason) in progress.items():
        safe_reason = " ".join(reason.splitlines()).replace("|", "／")
        lines.append(f"| {skill} | {status} | {safe_reason or '—'} |")
    return "\n".join(lines)


def session_progress(progress: dict[str, tuple[str, str]]) -> dict:
    remaining = [skill for skill, (status, _) in progress.items() if status in {NEW, STALE}]
    finished = [skill for skill, (status, _) in progress.items() if status in {DONE, PENDING}]
    return {
        "pipeline_stop": finished[-1] if finished else None,
        "next_skills": remaining[:1],
        "done_skills": [skill for skill, (status, _) in progress.items() if status == DONE],
        "skill_status": {skill: status for skill, (status, _) in progress.items()},
    }


def require(valid: bool, message: str) -> None:
    if not valid:
        raise ValueError(message)


def cells(line: str) -> list[str]:
    return [part.strip() for part in line.strip()[1:-1].split("|")]


def table(text: str) -> list[list[str]]:
    rows = [cells(line) for line in text.splitlines() if line.startswith("|")]
    require(len(rows) >= 2, "缺少表头或分隔行")
    require(all(len(row) == len(rows[0]) for row in rows), "表格列数不一致，格内请使用全角斜线／")
    return [rows[0], *(row for row in rows[2:] if any(row))]


class Board:
    def __init__(self, path: Path):
        self.path = path
        self.original = path.read_text(encoding="utf-8-sig")
        self.sections = re.split(r"(?m)(?=^## )", self.original)
        headers, *rows = table(self.sections[0])
        names = ("上爻", "五爻", "四爻", "三爻", "二爻", "初爻")
        require([row[0] for row in rows] == list(names), "主表须为上爻到初爻共六行")
        self.rows = {position: dict(zip(headers, row)) for position, row in enumerate(reversed(rows), 1)}
        self.values = {}
        for line in self.sections[0].splitlines():
            if not line.startswith("> ") or "=" not in line:
                continue
            if line.startswith(("> yongshen_focus=", "> 补充说明=")):
                parts = [line[2:]]
            elif line.startswith("> 所问="):
                parts = line[2:].rsplit(" · 占次出处=", 1)
                if len(parts) > 1:
                    parts[1] = "占次出处=" + parts[1]
            else:
                parts = line[2:].split(" · ")
            for part in parts:
                key, sep, value = part.partition("=")
                if sep:
                    self.values[key] = value.strip()

        self.base_name, self.base_id = self.hexagram("本卦")
        self.changed_name, self.changed_id = self.hexagram("变卦")
        self.mask = int(self.values["move_mask"])
        require(0 <= self.mask <= 63, "move_mask 须在 0–63")
        self.moves = [position for position in self.rows if self.mask & (1 << (position - 1))]
        self.focus = json.loads(self.values.get("yongshen_focus", "{}"))
        require(isinstance(self.focus, dict), "yongshen_focus 须为 JSON 对象")

    def hexagram(self, key: str) -> tuple[str, int]:
        match = re.fullmatch(r"(.+)（id=([0-9]+)）", self.values.get(key, ""))
        require(match is not None, f"占头缺少{key}名称或 ID")
        return match[1], int(match[2])

    def section_index(self, prefix: str) -> int | None:
        return next((i for i, text in enumerate(self.sections) if text.startswith(prefix)), None)

    def progress(self) -> dict[str, tuple[str, str]]:
        index = self.section_index(PROGRESS_TITLE)
        if index is None:
            # 旧案没有逐步验收，开案记录仍可复用。
            return initial_progress({})
        rows = table(self.sections[index])[1:]
        require([row[0] for row in rows] == list(SKILLS), "流程进度表须保留 1–6 的固定顺序")
        require(all(row[1] in {DONE, PENDING, NEW, STALE} for row in rows), "看板流程状态无效")
        return {skill: (status, reason) for skill, status, reason in rows}

    def appendix(self, key: str, *, allow_empty: bool = True) -> list[list[str]]:
        index = self.section_index(f"## 附录 {key} ·")
        require(index is not None, f"缺少附录 {key}")
        rows = table(self.sections[index])[1:]
        require(bool(rows), f"附录 {key} 尚未填写，无条目时写「—」或「不适用」")
        if len(rows) == 1 and rows[0][0] in {"—", "不适用"} and not any(rows[0][1:]):
            require(allow_empty, f"附录 {key} 有应填记录")
            return []
        require(all(all(row) for row in rows), f"附录 {key} 有缺列，待核项请写明原因")
        return rows

    def text_with_progress(self, progress: dict[str, tuple[str, str]]) -> str:
        sections = self.sections.copy()
        section = progress_section(progress) + "\n\n"
        index = self.section_index(PROGRESS_TITLE)
        if index is None:
            sections.insert(1, section)
        else:
            sections[index] = section
        text = "".join(sections)
        if self.section_index("## 附录 L ·") is None:
            text = text.rstrip() + "\n" + DAY_REVIEW_APPENDIX
        return text


def query(db, sql: str, *values) -> list[dict]:
    return db.execute(sql.replace("?", db.ph), values)


def check_fixed(board: Board, db):
    from database.start_case import run_checks

    report = run_checks(
        db, hexagram_id=board.base_id, move_mask=board.mask,
        positions=board.moves, yongshen=board.values["用神"],
    )
    require(report.ok, "；".join(report.errors))
    require(
        (board.base_name, board.changed_name, board.changed_id)
        == (report.base_name, report.changed_name, report.changed_id),
        "本卦或变卦与固定盘及 move_mask 不符",
    )
    for key, expected in {
        "宫": f"{report.palace}·{report.palace_element}",
        "世爻位": str(report.shi_line), "应爻位": str(report.ying_line),
        "本卦上下卦": f"{report.upper_trigram}/{report.lower_trigram}",
        "变卦上下卦": f"{report.changed_upper_trigram}/{report.changed_lower_trigram}",
        "动爻位次": ",".join(map(str, report.positions)) or "—",
    }.items():
        if key in board.values or key in {"宫", "世爻位", "应爻位"}:
            require(board.values.get(key) == expected, f"占头「{key}」与固定盘不符")
    for line in report.lines:
        row = board.rows[line["position"]]
        for key, expected in {
            "是否（世/应）": line["shi_ying"], "爻名": line["line_title"],
            "爻位（动/静）": line["motion"], "六亲": line["relative"],
            "地支五行": line["branch"] + line["element"],
        }.items():
            require(row[key] == expected or (not expected and row[key] == "—"), f"{row['爻位']}「{key}」不符")
        change = line["change_note"] or "—"
        require(row["动变情况"] == change or (change != "—" and row["动变情况"].startswith(change + "；")),
                f"{row['爻位']}动变与固定盘不符")
    return report


def hidden_spirits(board: Board, db) -> dict[int, dict]:
    return {int(line["position"]): line for line in query(
        db, "SELECT position, stem, branch, element, relative FROM hidden_spirits WHERE hexagram_id = ?",
        board.base_id,
    )}


def check_focus(board: Board, db, report) -> list[str]:
    for key, expected in {"原": report.yuanshen, "忌": report.jishen,
                          "仇": report.choushen, "闲": report.xianshen}.items():
        require(board.values.get(key) == expected, f"占头「{key}」与用神六亲不符")
    candidates = []
    for line in report.lines:
        row = board.rows[line["position"]]
        role = line["role"]
        seen = row["属性（用/原/忌/仇）"]
        require(seen == role or (not role and seen in {"闲", "—"}), f"{row['爻位']}属性与用神六亲不符")
        if role == "用":
            candidates.append(row["爻位"] + row["地支五行"])
    focus = board.focus
    require(focus.get("relative") == report.yongshen, "yongshen_focus 六亲与占头用神不符")
    if focus.get("status") == "pending":
        candidate_text = "、".join(candidates) or "无同类明爻，交 5-Dongyao 核验伏神"
        return [f"主用神待定，明爻候选 {candidate_text}"]
    position = focus.get("position")
    basis = focus.get("basis")
    require(focus.get("status") == "confirmed" and type(position) is int and position in board.rows
            and isinstance(basis, str) and bool(basis.strip()), "主用神缺有效状态、爻位或取用依据")
    require(focus.get("kind") in {"base", "hidden"}, "主用神须标明明爻或伏神")
    source = (report.lines[position - 1] if focus["kind"] == "base"
              else hidden_spirits(board, db).get(position, {}))
    require((focus.get("branch"), focus["relative"]) == (source.get("branch"), source.get("relative")),
            "主用神地支或六亲与对应明爻／伏神不符")
    return []


def branch_facts(db, actor: str | None, *, monthly: bool) -> dict[str, set[str]]:
    if actor is None:
        return {}
    rows = query(db, """
        SELECT t.branch, r.relation, cs.stage, c.branch_b AS clash, h.branch_b AS combined
          FROM dizhi a CROSS JOIN dizhi t
          JOIN wuxing_relation r ON r.subject = a.element AND r.object = t.element
          LEFT JOIN changsheng cs ON cs.branch = a.branch AND cs.element = t.element
          LEFT JOIN dizhi_chong c ON c.branch_a = a.branch AND c.branch_b = t.branch
          LEFT JOIN dizhi_he h ON h.branch_a = a.branch AND h.branch_b = t.branch
         WHERE a.branch = ?
        """, actor)
    period = "月" if monthly else "日"
    facts = {}
    for row in rows:
        evidence = set()
        relation = row["relation"]
        if row["branch"] == actor:
            evidence.add("临" + period)
        elif relation in {"生", "克", "比和"}:
            evidence.add(period + relation[0])
        if row["clash"]:
            evidence.add("月破" if monthly else "日冲")
        if row["combined"]:
            evidence.add(period + "合")
        stage = row["stage"]
        if stage in {"墓", "绝"}:
            evidence.add(period + stage)
        elif stage and not monthly:
            evidence.add(stage)
        facts[row["branch"]] = evidence
    return facts


def check_facts(value: str, expected: set[str], place: str, *, monthly: bool) -> None:
    require(bool(value), f"{place}缺值")
    prefix = "月" if monthly else "日"
    terms = {"临" + prefix, *(prefix + term for term in "生克比合墓绝")}
    terms.update({"月破"} if monthly else {"日冲", "长生", "帝旺"})
    actual = {term for term in terms if term in value}
    require(actual == expected, f"{place}与固定盘不符，应有 {'、'.join(sorted(expected)) or '—'}")


def check_calendar(board: Board, db) -> tuple[dict, list[str]]:
    month = board.values.get("月建", "—")
    day = board.values.get("日辰", "—")
    day_info = query(db, "SELECT stem, branch, kong_1, kong_2 FROM jiazi WHERE ganzhi = ?", day)
    branches = {row["branch"] for row in query(db, "SELECT branch FROM dizhi")}
    require(month == "—" or month in branches, "占头月建须为已核实地支，未核实时写「—」")
    require(day == "—" or day in branches or bool(day_info), "占头日辰须为已核实的干支或日支，未核实写「—」")
    calendar = day_info[0] if day_info else {"branch": day if day in branches else None}
    empty = {calendar["kong_1"], calendar["kong_2"]} if day_info else set()
    strengths = {row["element"]: row["state"] for row in query(
        db, "SELECT element, state FROM month_strength WHERE month_branch = ?", month,
    )}
    month_facts = branch_facts(db, month if month != "—" else None, monthly=True)
    day_facts = branch_facts(db, calendar["branch"], monthly=False)
    pending_places = []
    for pos, row in board.rows.items():
        place = row["爻位"]
        branch, element = row["地支五行"]
        strength = strengths.get(element, "待核")
        require(row["月令旺衰"] == strength or row["月令旺衰"].startswith(strength + "（"), f"{place}月令旺衰不符")
        expected = ("空" if branch in empty else "不空") if day_info else "待核"
        require(row["旬空"] == expected, f"{place}旬空应填「{expected}」")
        for column, facts, monthly in (("月建影响", month_facts, True), ("日辰影响", day_facts, False)):
            if facts:
                check_facts(row[column], facts[branch], place + column, monthly=monthly)
            else:
                require(row[column].startswith("待核"), f"{place}「{column}」需标待核")
        if (month_facts and "待核" in row["月建影响"]) or (day_facts and "待核" in row["日辰影响"]):
            pending_places.append(place)
        if expected == "空" and "日冲" in row["日辰影响"]:
            require("冲空" in row["日辰影响"], f"{place}值旬空又逢日冲，须保留冲空事实")
        identity = row["爻身份"]
        focus = board.focus
        is_primary = focus.get("status") == "confirmed" and focus.get("kind") == "base" and focus.get("position") == pos
        require(bool(identity) and ("主用神" in identity) == is_primary, f"{place}爻身份与主用神记录不符")
        if row["属性（用/原/忌/仇）"] == "用" and not is_primary:
            require("用神候选" in identity, f"{place}须保留用神候选身份")
    reasons = []
    for key in "AB":
        if any("待核" in cell for row in board.appendix(key) for cell in row):
            reasons.append(f"附录 {key} 有待核证据")
    if month == "—":
        reasons.append("月建待核")
    if not day_info:
        reasons.append("仅有日支，旬空待核" if calendar["branch"] else "日辰与旬空待核")
    if pending_places:
        reasons.append("、".join(pending_places) + "月日关系定性待核")
    return calendar, reasons


def check_motion(board: Board, db, report, calendar: dict) -> list[str]:
    hidden = hidden_spirits(board, db)
    spirits = {int(row["position"]): row["spirit"] for row in query(
        db, "SELECT position, spirit FROM liushen WHERE day_stem = ?", calendar.get("stem"),
    )}
    active = set(board.moves)
    clashes = set()
    reasons = []
    for line in report.lines:
        pos = line["position"]
        row = board.rows[pos]
        place = row["爻位"]
        moving = pos in board.moves
        ghost = hidden.get(pos)
        expected = "—" if ghost is None else "".join(ghost[k] for k in ("stem", "branch", "element", "relative"))
        require(row["伏神"] == expected, f"{place}伏神摘要与固定盘不符")
        require(row["阴/阳动"] == (line["polarity"] + "动" if moving else "—"), f"{place}阴阳动与固定盘不符")
        require(row["六神"] == spirits.get(pos, "待核"), f"{place}六神与日干不符")
        status = row["暗动"]
        allowed = {"—"} if moving else {"否", "日冲暗动", "待核"}
        require(status in allowed, f"{place}暗动状态无效")
        require(bool(row["冲合·墓绝"]), f"{place}冲合·墓绝未填写，无作用写「—」")
        if "日冲" in row["日辰影响"]:
            clashes.add(pos)
        if status == "日冲暗动":
            require(pos in clashes and "暗动" in row["日辰影响"] and "待核" not in row["日辰影响"],
                    f"{place}暗动缺明确日冲定性")
            active.add(pos)
        if status == "待核":
            reasons.append(f"{place}暗动待核")
        if not calendar.get("branch") and not moving:
            require(status == "待核", f"{place}日支未知，暗动待核")
        elif not moving and pos not in clashes:
            require(status == "否", f"{place}未受日冲，暗动栏应填「否」")
    for key, expected in {"C": set(hidden), "D": active, "E": set(board.moves),
                          "H": set(board.moves), "L": clashes}.items():
        rows = board.appendix(key, allow_empty=not expected)
        positions = [
            next((pos for pos, row in board.rows.items()
                  if entry[0].startswith((row["爻位"], row["爻名"]))), None)
            for entry in rows
        ]
        require(len(positions) == len(expected) and set(positions) == expected, f"附录 {key} 爻位缺漏、重复或与本盘不符")
        for pos, entry in zip(positions, rows):
            if key == "D":
                main = board.rows[pos]
                expected_source = "明动" if pos in board.moves else "暗动"
                expected_evidence = [main[col] for col in ("月令旺衰", "月建影响", "日辰影响", "旬空")]
                require(entry[1:] == [expected_source, *expected_evidence], f"附录 D 的{main['爻位']}日月证据与主表不符")
            if key in {"E", "H"}:
                change = report.changes[pos]
                target = entry[1].replace("·", "").replace(" ", "")
                expected_change = change["changed_branch"]
                if key == "E":
                    expected_change += change["changed_element"] + change["changed_relative"]
                require(target in {expected_change, change["changed_stem"] + expected_change},
                        f"附录 {key} 的{board.rows[pos]['爻位']}变支或六亲与固定盘不符")
        # 日冲复核的原始状态保留在 L，当前定性以末列为准。
        if any("待核" in cell for row in rows for cell in (row[-1:] if key == "L" else row)):
            reasons.append(f"附录 {key} 有待核证据")
    for key in "FGIJ":
        if any("待核" in cell for row in board.appendix(key, allow_empty=key != "J") for cell in row):
            reasons.append(f"附录 {key} 有待核证据")
    if not spirits:
        reasons.append("日干未定，六神待核")
    return reasons


def check_step(board: Board, step: int) -> tuple[list[str], dict]:
    from database.start_case import open_db

    with closing(open_db()) as db:
        report = check_fixed(board, db)
        focus_reasons = check_focus(board, db, report)
        if step == 3:
            return focus_reasons, {}
        calendar, day_reasons = check_calendar(board, db)
        if step == 4:
            return day_reasons, calendar
        motion_reasons = check_motion(board, db, report, calendar)
        if step == 5:
            return focus_reasons + day_reasons + motion_reasons, calendar
        rows = board.appendix("K", allow_empty=False)
        labels = ['主用神与旺衰', '月破与日破', '本位动变与进退', '三合局', '整卦六合与六冲', '飞神与伏神', '原神有力无力', '忌神有力无力', '世用关系', '动爻接续', '应期', '总断']
        require([row[0] for row in rows] == labels, "附录 K 须按最新看板模板逐项填写十二项结论")
        require(all(len(row) == 3 and row[1] != "—" and row[2] != "—" for row in rows),
                "附录 K 每项须写结论及依据，不适用须说明原因")
        if focus_reasons or board.values.get("所问", "—") == "—":
            require(rows[-1][1].startswith("待核"), "所问或主用神未定时，总断须写明待核原因")
        return [label + "待核" for label, result, reason in rows if "待核" in result or "待核" in reason], calendar


def replace_text(path: Path, content: str) -> None:
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as file:
        temp = Path(file.name)
        file.write(content)
    try:
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def write_progress(board: Board, step: int, pending: str | None) -> None:
    progress = board.progress()
    skill = SKILLS[step - 1]
    require(all(progress[name][0] in {DONE, PENDING} for name in SKILLS[:step - 1]),
            f"先按顺序验收 {skill} 的前序步骤")
    reasons, calendar = check_step(board, step)
    if pending and pending.strip():
        reasons.append(pending.strip())
    progress[skill] = (PENDING, "；".join(reasons)) if reasons else (DONE, "本步字段与证据已入表")
    for name in SKILLS[step:]:
        if progress[name][0] != NEW:
            progress[name] = (STALE, f"{skill} 已重验，复核本步证据后再使用")
    if step == 5 and progress[SKILLS[2]][0] == PENDING and board.focus.get("kind") == "hidden":
        progress[SKILLS[2]] = (DONE, "5-Dongyao 已核实伏藏主用神，依据见占头及附录 C")

    session_path = board.path.with_name("session.json")
    session = json.loads(session_path.read_text(encoding="utf-8-sig")) if session_path.is_file() else {}
    session.update(session_progress(progress))
    session.update({
        "case_dir": board.path.parent.as_posix(), "board_path": board.path.as_posix(), "storage": "board_md",
        "base_hexagram_id": board.base_id, "base_name": board.base_name,
        "changed_hexagram_id": board.changed_id, "changed_name": board.changed_name,
        "move_mask": board.mask, "moving_positions": board.moves, "yongshen_focus": board.focus,
    })
    for key, label in {"yongshen": "用神", "yuanshen": "原", "jishen": "忌", "choushen": "仇",
                       "xianshen": "闲", "month_branch": "月建", "source": "占次出处",
                       "question": "所问", "note_extra": "补充说明", "case_tag": "case"}.items():
        if label in board.values:
            session[key] = board.values[label] if board.values[label] != "—" else None
    if step >= 4:
        session["day_branch"] = calendar.get("branch")
        session["day_ganzhi"] = board.values.get("日辰") if calendar.get("stem") else None

    require(board.path.read_text(encoding="utf-8-sig") == board.original, "看板已被同时修改，请重新读取并验收")
    replace_text(board.path, board.text_with_progress(progress))
    replace_text(session_path, json.dumps(session, ensure_ascii=False, indent=2) + "\n")
    print(progress_section(progress))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="读取或验收天青看板。先按 Skill 写入 Markdown，再验收并更新流程进度。")
    parser.add_argument("action", choices=("status", "finish"))
    parser.add_argument("board", type=Path, help="看板路径或个案目录")
    parser.add_argument("step", type=int, nargs="?", choices=range(3, 7), help="要验收的 Skill 编号")
    parser.add_argument("--pending", help="已录证据之外仍需交下游的待核原因")
    args = parser.parse_args(argv)
    if args.action == "finish" and args.step is None:
        parser.error("finish 须提供 Skill 编号")
    path = args.board.resolve()
    if path.is_dir():
        path /= "看板.md"
    try:
        board = Board(path)
        if args.action == "status":
            print(progress_section(board.progress()))
        else:
            write_progress(board, args.step, args.pending)
    except (KeyError, ValueError, OSError, RuntimeError) as error:
        print(f"看板验收失败：{error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    # `python -m database.board_progress` 从项目根目录运行。
    sys.exit(main())
