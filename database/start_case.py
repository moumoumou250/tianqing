"""占测开案自检 CLI。

用户必须提供：本卦 id、变爻、用神。全部自检通过后，写出完整内容看板 MD
与 session JSON，作为后续 skill 的入口。占测内容只写看板 MD。

用法：
  python database/start_case.py --hexagram 25 --moves 1,2
  python database/start_case.py --name 天雷无妄 --mask 3 --yongshen 妻财 --yes
  python database/start_case.py --dry-run --hexagram 25 --moves 初,二
  python database/start_case.py          # 交互输入

用神未指定时默认「官鬼」。
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
import tempfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
SQL_DIR = ROOT / "database"
OUTPUT_DIR = ROOT / "output"
POS_NAMES = {1: "初爻", 2: "二爻", 3: "三爻", 4: "四爻", 5: "五爻", 6: "上爻"}
YONGSHEN_OK = ("父母", "兄弟", "子孙", "妻财", "官鬼")
RELATIVES_ALL = set(YONGSHEN_OK)

POS_ALIASES = {
    "1": 1, "初": 1, "一": 1, "初爻": 1,
    "2": 2, "二": 2, "二爻": 2,
    "3": 3, "三": 3, "三爻": 3,
    "4": 4, "四": 4, "四爻": 4,
    "5": 5, "五": 5, "五爻": 5,
    "6": 6, "上": 6, "六": 6, "上爻": 6,
}

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from database.board_progress import (  # noqa: E402
    DAY_REVIEW_APPENDIX,
    initial_progress,
    progress_section,
    query,
    session_progress,
)



# ---------------------------------------------------------------------------
# 解析
# ---------------------------------------------------------------------------

def parse_moves(text: str | None, *, mask: int | None = None) -> tuple[int, list[int]]:
    """返回 (move_mask, positions)。mask 优先；否则解析变爻位次。"""
    if mask is not None:
        if not (0 <= mask <= 63):
            raise ValueError(f"move_mask 须在 0–63，收到 {mask}")
        positions = [i for i in range(1, 7) if mask & (1 << (i - 1))]
        return mask, positions

    raw = (text or "").strip()
    if raw in {"", "0", "静", "静卦", "无", "无动"}:
        return 0, []

    # 纯数字且 >6：当作 mask（避免与单爻位 1–6 混淆）
    if raw.isdigit():
        n = int(raw)
        if n > 6:
            if n > 63:
                raise ValueError(f"move_mask 须在 0–63，收到 {n}")
            positions = [i for i in range(1, 7) if n & (1 << (i - 1))]
            return n, positions

    parts = [p for p in raw.replace("，", ",").replace("、", ",").replace(" ", ",").split(",") if p]
    # 无分隔的中文连写：初二三
    if len(parts) == 1 and not parts[0].isdigit():
        token = parts[0]
        found: list[int] = []
        i = 0
        while i < len(token):
            matched = False
            for key in sorted(POS_ALIASES, key=len, reverse=True):
                if token.startswith(key, i) and key not in {"1", "2", "3", "4", "5", "6"}:
                    found.append(POS_ALIASES[key])
                    i += len(key)
                    matched = True
                    break
            if not matched:
                ch = token[i]
                if ch in POS_ALIASES:
                    found.append(POS_ALIASES[ch])
                    i += 1
                else:
                    raise ValueError(f"无法解析变爻片段：{token!r}")
        parts = [str(p) for p in found] if found else parts

    positions: list[int] = []
    for p in parts:
        key = p.strip()
        if key not in POS_ALIASES:
            raise ValueError(f"无效爻位：{key!r}（可用 1–6 / 初二三四五上）")
        pos = POS_ALIASES[key]
        if pos not in positions:
            positions.append(pos)
    positions.sort()
    move_mask = sum(1 << (p - 1) for p in positions)
    return move_mask, positions


def normalize_yongshen(text: str) -> str:
    s = (text or "").strip()
    aliases = {
        "父": "父母", "母": "父母", "兄": "兄弟", "弟": "兄弟",
        "子": "子孙", "孙": "子孙", "财": "妻财", "妻": "妻财",
        "官": "官鬼", "鬼": "官鬼",
    }
    if s in YONGSHEN_OK:
        return s
    if s in aliases:
        return aliases[s]
    raise ValueError(f"用神须为 { '/'.join(YONGSHEN_OK) }，收到 {text!r}")


# ---------------------------------------------------------------------------
# 数据库
# ---------------------------------------------------------------------------

class Db:
    """本地 SQLite 游标接口（Dict 行）。"""

    def __init__(self, backend: str, conn: Any, *, cleanup: Path | None = None):
        self.backend = backend
        self.conn = conn
        self.cleanup = cleanup

    def execute(self, sql: str, params: tuple | list = ()) -> list[dict]:
        cur = self.conn.execute(sql, params)
        cols = [d[0] for d in cur.description] if cur.description else []
        return [dict(zip(cols, row)) for row in cur.fetchall()]

    def execute_write(self, sql: str, params: tuple | list = ()) -> None:
        self.conn.execute(sql, params)

    def executemany(self, sql: str, seq: list[tuple]) -> None:
        self.conn.executemany(sql, seq)

    def commit(self) -> None:
        self.conn.commit()

    def rollback(self) -> None:
        self.conn.rollback()

    def close(self) -> None:
        try:
            self.conn.close()
        finally:
            if self.cleanup and self.cleanup.exists():
                try:
                    self.cleanup.unlink()
                except OSError:
                    pass

    def table_exists(self, name: str) -> bool:
        rows = self.execute(
            "SELECT 1 AS ok FROM sqlite_master WHERE type IN ('table','view') AND name = ? LIMIT 1",
            (name,),
        )
        return bool(rows)

    @property
    def ph(self) -> str:
        return "?"


def open_db() -> Db:
    # SQLite：优先已有 ref；否则临时载入 gua.sql（固定盘）
    ref = SQL_DIR / "ref_gua.sqlite3"
    if ref.exists():
        con = sqlite3.connect(ref)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys = ON")
        return Db("sqlite", con)

    tmp = tempfile.NamedTemporaryFile(prefix="tianqing_case_", suffix=".sqlite3", delete=False)
    tmp.close()
    path = Path(tmp.name)
    con = sqlite3.connect(path)
    con.execute("PRAGMA foreign_keys = ON")
    fp = SQL_DIR / "gua.sql"
    if not fp.exists():
        con.close()
        path.unlink(missing_ok=True)
        raise FileNotFoundError(fp)
    print(f"载入 {fp.name} …")
    con.executescript(fp.read_text(encoding="utf-8"))
    con.commit()
    con.row_factory = sqlite3.Row
    return Db("sqlite", con, cleanup=path)


# ---------------------------------------------------------------------------
# 自检结果
# ---------------------------------------------------------------------------

@dataclass
class CheckReport:
    ok: bool = True
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    hexagram_id: int = 0
    base_name: str = ""
    changed_id: int = 0
    changed_name: str = ""
    move_mask: int = 0
    positions: list[int] = field(default_factory=list)
    yongshen: str = ""
    yongshen_focus: dict = field(default_factory=dict)
    yuanshen: str = ""
    jishen: str = ""
    choushen: str = ""
    xianshen: str = ""
    palace: str = ""
    palace_element: str = ""
    upper_trigram: str = ""
    lower_trigram: str = ""
    changed_upper_trigram: str = ""
    changed_lower_trigram: str = ""
    shi_line: int = 0
    ying_line: int = 0
    lines: list[dict] = field(default_factory=list)
    changes: dict[int, dict] = field(default_factory=dict)
    question: str | None = None
    month_branch: str | None = None
    day_ganzhi: str | None = None
    day_branch: str | None = None
    source: str | None = None
    case_tag: str | None = None
    note_extra: str | None = None
    backend: str = ""

    def fail(self, msg: str) -> None:
        self.ok = False
        self.errors.append(msg)

    def warn(self, msg: str) -> None:
        self.warnings.append(msg)


def _role_for(relative: str, report: CheckReport) -> str:
    if relative == report.yongshen:
        return "用"
    if relative == report.yuanshen:
        return "原"
    if relative == report.jishen:
        return "忌"
    if relative == report.choushen:
        return "仇"
    return ""


def run_checks(
    db: Db,
    *,
    hexagram_id: int,
    move_mask: int,
    positions: list[int],
    yongshen: str,
    question: str | None = None,
    yongshen_position: int | None = None,
    yongshen_basis: str | None = None,
) -> CheckReport:
    r = CheckReport(
        hexagram_id=hexagram_id,
        move_mask=move_mask,
        positions=positions,
        yongshen=yongshen,
        yongshen_focus={"status": "pending", "relative": yongshen},
        question=question or None,
        backend=db.backend,
    )
    ph = db.ph

    required = [
        "hexagrams",
        "hexagram_lines",
        "hexagram_transition",
        "moving_line_change",
        "yongshen_roles",
    ]
    for t in required:
        if not db.table_exists(t):
            r.fail(f"缺少表 {t}（请检查本地固定盘或重新载入 gua.sql）")
    if r.errors:
        return r

    if not (1 <= hexagram_id <= 64):
        r.fail(f"本卦 id 须在 1–64，收到 {hexagram_id}")
        return r

    rows = db.execute(
        f"SELECT hexagram_id, name, palace, palace_element, shi_line, ying_line, "
        f"upper_trigram, lower_trigram, hexagram_relation "
        f"FROM hexagrams WHERE hexagram_id = {ph}",
        (hexagram_id,),
    )
    if not rows:
        r.fail(f"hexagrams 中无 id={hexagram_id}")
        return r
    h = rows[0]
    r.base_name = h["name"]
    r.palace = h["palace"]
    r.palace_element = h["palace_element"]
    r.upper_trigram = h["upper_trigram"]
    r.lower_trigram = h["lower_trigram"]
    r.shi_line = int(h["shi_line"])
    r.ying_line = int(h["ying_line"])

    if not (0 <= move_mask <= 63):
        r.fail(f"move_mask 非法：{move_mask}")
        return r
    expected_pos = [i for i in range(1, 7) if move_mask & (1 << (i - 1))]
    if positions != expected_pos:
        r.fail(f"变爻位次与 mask 不一致：positions={positions} mask→{expected_pos}")

    tr = db.execute(
        f"SELECT changed_hexagram_id FROM hexagram_transition "
        f"WHERE hexagram_id = {ph} AND move_mask = {ph}",
        (hexagram_id, move_mask),
    )
    if not tr:
        r.fail(f"无变卦：hexagram_id={hexagram_id} move_mask={move_mask}")
        return r
    r.changed_id = int(tr[0]["changed_hexagram_id"])
    if (move_mask == 0) != (r.changed_id == hexagram_id):
        r.fail("静卦/动卦约束失败：mask=0 须变卦=本卦，有动须变卦≠本卦")

    ch = db.execute(
        f"SELECT name, upper_trigram, lower_trigram FROM hexagrams WHERE hexagram_id = {ph}",
        (r.changed_id,),
    )
    if not ch:
        r.fail(f"变卦 id={r.changed_id} 不在 hexagrams")
        return r
    r.changed_name = ch[0]["name"]
    r.changed_upper_trigram = ch[0]["upper_trigram"]
    r.changed_lower_trigram = ch[0]["lower_trigram"]

    roles = db.execute(
        f"SELECT yongshen, yuanshen, jishen, choushen FROM yongshen_roles WHERE yongshen = {ph}",
        (yongshen,),
    )
    if not roles:
        r.fail(f"yongshen_roles 无用神 {yongshen!r}")
        return r
    rr = roles[0]
    r.yuanshen = rr["yuanshen"]
    r.jishen = rr["jishen"]
    r.choushen = rr["choushen"]
    used = {r.yongshen, r.yuanshen, r.jishen, r.choushen}
    idle = RELATIVES_ALL - used
    r.xianshen = next(iter(idle)) if idle else ""

    lines = db.execute(
        f"SELECT position, polarity, line_title, stem, branch, element, relative "
        f"FROM hexagram_lines WHERE hexagram_id = {ph} ORDER BY position",
        (hexagram_id,),
    )
    if len(lines) != 6:
        r.fail(f"本卦应有 6 爻，实际 {len(lines)} 行")
        return r

    for line in lines:
        pos = int(line["position"])
        shi_ying = ""
        if pos == r.shi_line:
            shi_ying = "世"
        elif pos == r.ying_line:
            shi_ying = "应"
        moving = bool(move_mask & (1 << (pos - 1)))
        entry = {
            **{k: line[k] for k in ("position", "polarity", "line_title", "stem", "branch", "element", "relative")},
            "shi_ying": shi_ying,
            "motion": "动" if moving else "静",
            "role": _role_for(line["relative"], r),
            "change_note": None,
        }
        r.lines.append(entry)

    basis = (yongshen_basis or "").strip()
    if yongshen_position is None:
        if basis:
            r.fail("指定主用神依据时须同时提供爻位")
    else:
        focus = next((line for line in r.lines if line["position"] == yongshen_position), None)
        if focus is None or focus["relative"] != yongshen:
            r.fail(f"主用神爻位 {yongshen_position} 的六亲须为{yongshen}")
        elif not basis:
            r.fail("指定主用神爻位时须提供取用依据")
        else:
            r.yongshen_focus = {
                "status": "confirmed",
                "kind": "base",
                "position": focus["position"],
                "branch": focus["branch"],
                "relative": focus["relative"],
                "basis": basis,
            }

    if move_mask:
        chg_rows = db.execute(
            f"SELECT position, base_stem, base_branch, base_element, base_relative, "
            f"changed_stem, changed_branch, changed_element, changed_relative, huitou "
            f"FROM moving_line_change WHERE hexagram_id = {ph} AND move_mask = {ph}",
            (hexagram_id, move_mask),
        )
        by_pos = {int(x["position"]): x for x in chg_rows}
        missing = [p for p in positions if p not in by_pos]
        if missing:
            r.fail(f"moving_line_change 缺动爻位次：{missing}")
        for pos, row in by_pos.items():
            huitou = row.get("huitou") or ""
            note = (
                f"{row['base_stem']}{row['base_branch']}{row['base_element']}{row['base_relative']}"
                f"→{row['changed_stem']}{row['changed_branch']}{row['changed_element']}{row['changed_relative']}"
            )
            if huitou:
                note = f"{note}；{huitou}"
            r.changes[pos] = dict(row)
            for line in r.lines:
                if int(line["position"]) == pos:
                    line["change_note"] = note

    return r


# ---------------------------------------------------------------------------
# 看板与交接（MD 主存储）
# ---------------------------------------------------------------------------

def _safe_name(text: str) -> str:
    """文件夹名：去掉路径分隔与空白。"""
    s = (text or "").strip()
    for ch in ('/', '\\', ':', '*', '?', '"', '<', '>', '|', '\n', '\r', '\t'):
        s = s.replace(ch, "")
    return s.replace(" ", "") or "未名"


def case_dir_name(report: CheckReport, *, when: datetime | None = None) -> str:
    """output 子目录：时间戳_本卦_变卦（有 case_tag 则夹在时间戳后）。"""
    ts = (when or datetime.now()).strftime("%Y%m%d-%H%M%S")
    base = _safe_name(report.base_name)
    changed = _safe_name(report.changed_name)
    if report.case_tag:
        return f"{ts}_{_safe_name(report.case_tag)}_{base}_{changed}"
    return f"{ts}_{base}_{changed}"


def ensure_case_dir(report: CheckReport, *, when: datetime | None = None) -> Path:
    path = OUTPUT_DIR / case_dir_name(report, when=when)
    path.parent.mkdir(parents=True, exist_ok=True)
    stem = path.name
    suffix = 1
    while True:
        try:
            path.mkdir()
            return path
        except FileExistsError:
            suffix += 1
            path = path.with_name(f"{stem}_{suffix}")


def _md_cell(value: Any) -> str:
    """Markdown 表格单元格：空→空白；禁裸 |。"""
    if value is None:
        return ""
    s = str(value).strip()
    if not s:
        return ""
    return s.replace("|", "／").replace("\n", " ")


BOARD_HEADER = (
    "| 爻位 | 是否（世/应） | 爻名 | 爻位（动/静） | 暗动 | 动变情况 | 六亲 | "
    "爻身份 | 地支五行 | 属性（用/原/忌/仇） | 月令旺衰 | 月建影响 | "
    "日辰影响 | 旬空 | 伏神 | 冲合·墓绝 |"
)
BOARD_SEP = (
    "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | "
    "--- | --- | --- | --- | --- |"
)

BOARD_APPENDICES = """
## 附录 A · 三刑证据

| 爻位与本支 | 参与来源 | 已查关系及出处 | 需复核 |
| --- | --- | --- | --- |
|  |  |  |  |

## 附录 B · 补充证据

| 爻位与对象 | 时点 | 关系 | 依据 |
| --- | --- | --- | --- |
|  |  |  |  |

## 附录 C · 伏神全表

| 伏藏爻位 | 飞神（本支、动静、月日、旬空） | 伏神（干支、五行、六亲） | 伏神月令与月建 | 伏神日辰 | 伏神旬空 | 飞→伏 / 伏→飞及联动 |
| --- | --- | --- | --- | --- | --- | --- |
|  |  |  |  |  |  |  |

## 附录 D · 动爻清单

| 动爻（位次·支·六亲） | 来源 |
| --- | --- |
|  |  |

## 附录 E · 表二 变爻对动爻

| 动爻 | 变爻（支·五行·六亲） | 本位作用及方向 |
| --- | --- | --- |
|  |  |  |

## 附录 F · 表三 动爻×动爻

| 动爻（actor） | → 动爻（target） | 作用 |
| --- | --- | --- |
|  |  |  |

## 附录 G · 表四 动爻对焦点

| 动爻 | → 焦点 | 作用 |
| --- | --- | --- |
|  |  |  |

## 附录 H · 表五 日月对变爻

| 动爻 | 变支 | 月建对变支 | 日辰对变支 | 旬空 |
| --- | --- | --- | --- | --- |
|  |  |  |  |  |

## 附录 I · 三合·三刑候选

| 候选组合 | 参与来源（时点、对象、爻位、地支） | 已查关系与出处 | 缺支、空破或待核 |
| --- | --- | --- | --- |
|  |  |  |  |

## 附录 J · 卦级动变

| 项 | 结果 |
| --- | --- |
| 冲合变化 |  |
| 内外反伏 |  |
| 卦变 / 卦反吟 |  |

## 附录 K · 综合结论

| 项 | 结论 | 依据或待核原因 |
| --- | --- | --- |
| 主用神与旺衰 |  |  |
| 月破与日破 |  |  |
| 本位动变与进退 |  |  |
| 三合局 |  |  |
| 整卦六合与六冲 |  |  |
| 飞神与伏神 |  |  |
| 原神有力无力 |  |  |
| 忌神有力无力 |  |  |
| 世用关系 |  |  |
| 动爻接续 |  |  |
| 应期 |  |  |
| 总断·方向 |  |  |
| 总断·分层 |  |  |
| 总断·证伪条件 |  |  |
| 总断·回应所问 |  |  |
""".lstrip("\n")


def write_board(report: CheckReport, case_dir: Path | None = None) -> Path:
    """写出完整内容看板到 case 目录：固定盘列与属性已填；其余主表列与附录留空。"""
    out_dir = case_dir or ensure_case_dir(report)
    path = out_dir / "看板.md"
    progress = initial_progress(report.yongshen_focus)
    by_pos = {int(line["position"]): line for line in report.lines}
    rows_md: list[str] = []
    for pos in range(6, 0, -1):
        line = by_pos[pos]
        change = line.get("change_note") or ("—" if line.get("motion") == "静" else "")
        branch_el = f"{line.get('branch') or ''}{line.get('element') or ''}"
        identity = "主用神" if report.yongshen_focus.get("position") == pos else ""
        rows_md.append(
            "| "
            + " | ".join(
                [
                    POS_NAMES[pos],
                    _md_cell(line.get("shi_ying")),
                    _md_cell(line.get("line_title")),
                    _md_cell(line.get("motion")),
                    "",  # 暗动
                    _md_cell(change),
                    _md_cell(line.get("relative")),
                    identity,
                    _md_cell(branch_el),
                    _md_cell(line.get("role")),
                    "",  # 月令旺衰
                    "",  # 月建影响
                    "",  # 日辰影响
                    "",  # 旬空
                    "",  # 伏神
                    "",  # 冲合·墓绝
                ]
            )
            + " |"
        )
    focus_json = json.dumps(report.yongshen_focus, ensure_ascii=False)
    body = "\n".join(
        [
            f"# 看板 · {report.base_name}",
            "",
            (
                f"> 本卦={report.base_name}（id={report.hexagram_id}） · "
                f"变卦={report.changed_name}（id={report.changed_id}） · "
                f"move_mask={report.move_mask}"
            ),
            (
                f"> 宫={report.palace or '—'}·{report.palace_element or '—'} · "
                f"世爻位={report.shi_line or '—'} · 应爻位={report.ying_line or '—'}"
            ),
            (
                f"> 本卦上下卦={report.upper_trigram}/{report.lower_trigram} · "
                f"变卦上下卦={report.changed_upper_trigram}/{report.changed_lower_trigram} · "
                f"动爻位次={','.join(map(str, report.positions)) or '—'}"
            ),
            (
                f"> 用神={report.yongshen} · 原={report.yuanshen} · "
                f"忌={report.jishen} · 仇={report.choushen} · 闲={report.xianshen}"
            ),
            (
                f"> 月建={report.month_branch or '—'} · "
                f"日辰={report.day_ganzhi or report.day_branch or '—'} · "
                f"case={_md_cell(report.case_tag) or '—'}"
            ),
            f"> 所问={_md_cell(report.question) or '—'} · 占次出处={_md_cell(report.source) or '—'}",
            f"> 补充说明={_md_cell(report.note_extra) or '—'}",
            f"> yongshen_focus={focus_json}",
            f"> 来源：`database/start_case.py` · backend={report.backend}",
            "",
            BOARD_HEADER,
            BOARD_SEP,
            *rows_md,
            "",
            progress_section(progress),
            "",
            BOARD_APPENDICES,
            DAY_REVIEW_APPENDIX,
        ]
    )
    with path.open("x", encoding="utf-8") as file:
        file.write(body)
    return path


def write_session(report: CheckReport, board_path: Path) -> Path:
    case_dir = board_path.parent
    path = case_dir / "session.json"
    payload = {
        "case_tag": report.case_tag,
        "case_dir": str(case_dir.as_posix()),
        "base_hexagram_id": report.hexagram_id,
        "base_name": report.base_name,
        "changed_hexagram_id": report.changed_id,
        "changed_name": report.changed_name,
        "move_mask": report.move_mask,
        "moving_positions": report.positions,
        "yongshen": report.yongshen,
        "yongshen_focus": report.yongshen_focus,
        "yuanshen": report.yuanshen,
        "jishen": report.jishen,
        "choushen": report.choushen,
        "xianshen": report.xianshen,
        "palace": report.palace,
        "palace_element": report.palace_element,
        "shi_line": report.shi_line,
        "ying_line": report.ying_line,
        "month_branch": report.month_branch,
        "day_ganzhi": report.day_ganzhi,
        "day_branch": report.day_ganzhi[-1] if report.day_ganzhi else report.day_branch,
        "source": report.source,
        "question": report.question,
        "note_extra": report.note_extra,
        "board_path": str(board_path.as_posix()),
        "backend": report.backend,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "ready": True,
        **session_progress(initial_progress(report.yongshen_focus)),
        "storage": "board_md",
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    # 结构化结论文件：开案为空数组，各步按 0-Board 的 topic 表追加（schema 见 0-Board）。
    judgments_path = case_dir / "judgments.json"
    if not judgments_path.exists():
        judgments_path.write_text("[]\n", encoding="utf-8")
    return path


def print_report(report: CheckReport) -> None:
    status = "通过" if report.ok else "失败"
    print()
    print(f"======== 自检{status} ========")
    print(f"后端：{report.backend}")
    print(f"本卦：id={report.hexagram_id} {report.base_name}（{report.palace}宫·{report.palace_element}）")
    print(f"世/应：第{report.shi_line}爻 / 第{report.ying_line}爻")
    print(f"动爻：{report.positions or '无'}  move_mask={report.move_mask}")
    print(f"变卦：id={report.changed_id} {report.changed_name}")
    print(
        f"用神体系：用={report.yongshen} 原={report.yuanshen} "
        f"忌={report.jishen} 仇={report.choushen} 闲={report.xianshen}"
    )
    focus = report.yongshen_focus
    if focus.get("status") == "confirmed":
        print(f"主用神：{POS_NAMES[focus['position']]}{focus['branch']}，依据 {focus['basis']}")
    elif focus.get("status") == "pending":
        print("主用神爻位：待定")
    if report.question:
        print(f"所问：{report.question}")
    print("—— 六爻 ——")
    for line in reversed(report.lines):
        tag = line["shi_ying"] or "　"
        role = line["role"] or "闲"
        note = line["change_note"] or ""
        print(
            f"  {POS_NAMES[int(line['position'])]} [{tag}] {line['line_title']} "
            f"{line['stem']}{line['branch']}{line['element']} {line['relative']} "
            f"{line['motion']}/{role}"
            + (f" | {note}" if note else "")
        )
    if report.warnings:
        print("警告：")
        for w in report.warnings:
            print(f"  - {w}")
    if report.errors:
        print("错误：")
        for e in report.errors:
            print(f"  - {e}")
    print("==========================")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def prompt_inputs(args: argparse.Namespace) -> argparse.Namespace:
    if args.hexagram is None and not args.name:
        raw = input("本卦 id (1–64) 或留空改输卦名：").strip()
        if raw:
            args.hexagram = int(raw)
        else:
            args.name = input("本卦全名：").strip()
    if args.mask is None and args.moves is None:
        args.moves = input("变爻（如 1,2 / 初二；静卦 0）：").strip()
    if args.yongshen is None:
        raw_y = input("用神（回车默认官鬼）：").strip()
        args.yongshen = raw_y or "官鬼"
    if args.question is None and sys.stdin.isatty():
        q = input("所问（可选，回车跳过）：").strip()
        args.question = q or None
    return args


def resolve_hexagram_id(db: Db, *, hexagram_id: int | None, name: str | None) -> int:
    ph = db.ph
    if hexagram_id is not None:
        return int(hexagram_id)
    n = (name or "").strip()
    if not n:
        raise ValueError("须提供 --hexagram 或 --name")
    rows = db.execute(
        f"SELECT hexagram_id FROM hexagrams WHERE name = {ph}",
        (n,),
    )
    if not rows:
        raise ValueError(f"hexagrams 中无卦名 {n!r}")
    return int(rows[0]["hexagram_id"])


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="天青开案自检：校验本卦 id/名 + 变爻 + 用神（默认官鬼），通过后写出完整看板 MD 与 session",
    )
    p.add_argument("--hexagram", "-H", type=int, help="本卦 hexagram_id（1–64）")
    p.add_argument("--name", "-N", help="本卦全名（与 --hexagram 二选一；同时给时以 id 为准）")
    p.add_argument("--moves", "-m", help="变爻位次，如 1,2 或 初,二；静卦 0")
    p.add_argument("--mask", type=int, help="直接给 move_mask（0–63）；优先于 --moves")
    p.add_argument(
        "--yongshen",
        "-Y",
        default="官鬼",
        help="用神六亲（默认官鬼）",
    )
    p.add_argument("--yongshen-position", type=int, choices=POS_NAMES, help="已选定的本卦主用神爻位，1为初爻、6为上爻")
    p.add_argument("--yongshen-basis", help="主用神的取用依据，与 --yongshen-position 一起提供")
    p.add_argument("--question", "-q", default=None, help="所问（可选）")
    p.add_argument("--month", help="月建地支（可选）")
    p.add_argument("--day", help="日辰干支或已核实的日支（可选，旬空需干支）")
    p.add_argument("--source", help="占次出处（可选，如卦图或书例索引及占次）")
    p.add_argument("--case-tag", help="案例标签，写入看板文件名与 session（如 book2）")
    p.add_argument("--note", default=None, help="附加说明写入看板与 session")
    p.add_argument("--dry-run", action="store_true", help="只自检，不写看板与 session")
    p.add_argument("--yes", action="store_true", help="通过后不询问直接写看板")
    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    # yongshen 已有默认「官鬼」；缺的是卦与变爻
    missing = (args.hexagram is None and not args.name) or (
        args.mask is None and args.moves is None
    )
    if missing:
        if not sys.stdin.isatty():
            parser.error("非交互模式须提供 (--hexagram 或 --name)、(--moves 或 --mask)；用神可省略（默认官鬼）")
        args = prompt_inputs(args)

    try:
        move_mask, positions = parse_moves(args.moves, mask=args.mask)
        yongshen = normalize_yongshen(args.yongshen or "官鬼")
    except (TypeError, ValueError) as e:
        print(f"输入错误：{e}", file=sys.stderr)
        return 1

    try:
        db = open_db()
    except Exception as e:
        print(f"数据库不可用：{e}", file=sys.stderr)
        return 2

    try:
        try:
            hexagram_id = resolve_hexagram_id(db, hexagram_id=args.hexagram, name=args.name)
        except ValueError as e:
            print(f"输入错误：{e}", file=sys.stderr)
            return 1

        report = run_checks(
            db,
            hexagram_id=hexagram_id,
            move_mask=move_mask,
            positions=positions,
            yongshen=yongshen,
            question=args.question,
            yongshen_position=args.yongshen_position,
            yongshen_basis=args.yongshen_basis,
        )
        report.month_branch = args.month.strip() if args.month else None
        day = args.day.strip() if args.day else ""
        report.day_ganzhi = day if len(day) > 1 else None
        report.day_branch = day if len(day) == 1 else None
        report.source = args.source or None
        report.case_tag = args.case_tag or None
        report.note_extra = args.note or None
        if report.month_branch and not query(db, "SELECT branch FROM dizhi WHERE branch = ?", report.month_branch):
            report.fail("月建须为已核实的地支")
        if report.day_ganzhi and not query(db, "SELECT ganzhi FROM jiazi WHERE ganzhi = ?", report.day_ganzhi):
            report.fail("日辰干支未命中六十甲子，须核对原始出处")
        if report.day_branch and not query(db, "SELECT branch FROM dizhi WHERE branch = ?", report.day_branch):
            report.fail("只提供日支时，须为已核实的地支")
        print_report(report)
        if not report.ok:
            return 1

        if args.dry_run:
            print("dry-run：未写看板。自检通过，可去掉 --dry-run 开案。")
            return 0

        if db.cleanup is not None:
            print("当前为临时本地库：固定盘自检可用；看板与 session 仍会写入 output/。")

        if not args.yes and sys.stdin.isatty():
            ans = input("自检通过。生成完整看板 MD 与 session？[Y/n] ").strip().lower()
            if ans in {"n", "no"}:
                print("已取消写入。")
                return 0

        case_dir = ensure_case_dir(report)
        board_path = write_board(report, case_dir)
        session_path = write_session(report, board_path)
        print()
        print("开案成功（看板 MD 主存储）")
        print(f"目录：{case_dir}")
        print(f"看板：{board_path}")
        print(f"交接：{session_path}")
        print("后续 skill 请以该目录 / 看板路径为准。")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
