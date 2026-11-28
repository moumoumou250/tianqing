---
name: 2-Record
description: 【CLI 后备】认卦成功后手写完整内容看板 MD 与 session；优先用 database/start_case.py。
---

# 看板开案（CLI 后备）

**优先**：`1-Identify` 认完后调 `python database/start_case.py …`（已含本步 + 用神属性）。仅当 CLI 不可用时，才按本 skill 手写看板。

消费认卦交接：查固定盘拼六爻行，写/覆盖完整内容看板，并写 session JSON。不重新认卦、不判冲突；用神原忌仇见 `3-Yongshen`（或 CLI 已写入则跳过）；不填六神/日月/旬空/冲合墓绝。看板模板与列映射以 `0-Board` 为准。

固定盘只读：`.env` 中 `DB_ENGINE=mysql` → 云库（`database/connect.py`）；不可达时用本地 `database/ref_gua.sqlite3` 或 `DB_ENGINE=sqlite`。远程无视图时，用与本地视图等价的 `JOIN`。

## 前置与时机

**必收**：本卦全名（或 `hexagram_id`）、`move_mask`、推出的变卦名（或 `changed_hexagram_id`）、动爻位次；已有则复用 Identify 的固定盘查询结果。

**可空**：`month_branch`、`day_ganzhi`、`question`（写入文件头 / session）。

**写看板**：Identify 已核对无冲突，且本卦 / `move_mask` / 变卦齐全。

**不写**：仍有冲突，或缺少本卦 / `move_mask` / 变卦 → 不建看板；退回 Identify 或仅保留 `output/认卦_*.md`。

静卦：`move_mask = 0`，变卦即本卦。

## 查固定盘（只读）

```sql
-- 本卦 / 变卦 id
SELECT hexagram_id FROM hexagrams WHERE name = ?;
SELECT changed_id FROM hexagram_change
 WHERE base_name = ? AND move_mask = ?;

-- 固定盘（有视图）
SELECT position, shi_ying, line_title, relative, branch, element
FROM hexagram_board WHERE name = ? ORDER BY position;

-- 动爻变化；拼动变情况
SELECT position, base_stem, base_branch, base_element, base_relative,
       changed_stem, changed_branch, changed_element, changed_relative, huitou
FROM change_board WHERE base_name = ? AND move_mask = ?;

-- 用原忌仇（有用神时）
SELECT yongshen, yuanshen, jishen, choushen
FROM yongshen_roles WHERE yongshen = ?;
```

约束：`(move_mask = 0) = (变卦 id = 本卦 id)`。

动变情况写法：动爻 `{本干}{本支}{本五行}{本六亲}→{变干}{变支}{变五行}{变六亲}`，有 `huitou` 则追加 `；{huitou}`；静爻写 `—`。

属性：按本卦六亲对照用/原/忌/仇填 `用`/`原`/`忌`/`仇`；闲神留空。未指定用神时属性列可暂空，交 `3-Yongshen`。

## 写看板

在 `output/<时间戳>[_tag]_<本卦>_<变卦>/` 下写 `看板.md` 与 `session.json`（目录命名见 `0-Board`）。表头、行序（上→初）、文件头字段见 `0-Board`。

本步填实值的列：**是否（世/应）、爻名、爻位（动/静）、动变情况、六亲、地支五行、属性（若已定用神）**。占头须含宫、世应位、用神体系。暗动、阴/阳动、爻身份、六神、月令、月建影响、日辰影响、旬空、伏神、冲合·墓绝留空；附录 A–K 建空表头。

`session.json` 字段对齐 `start_case.write_session`（含 `case_dir`、`board_path`、`storage: board_md`）。

## 输出

回传：目录路径、看板路径、session 路径、本卦名、变卦名、`move_mask`。后续 skill 在同目录改 `看板.md`，按 `0-Board` 约定。
