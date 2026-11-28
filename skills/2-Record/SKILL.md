---
name: 2-Record
description: 【CLI 后备】认卦成功后手写完整内容看板 MD 与 session；优先用 database/start_case.py。
---

# 看板开案（CLI 后备）

**优先**：`1-Identify` 认完后调 `python database/start_case.py …`（已含本步 + 用神属性）。仅当 CLI 不可用时，才按本 skill 手写看板。

消费认卦交接：查固定盘拼六爻行，在独立案目录写完整看板与 session JSON。已有案按同一看板续跑，保留先前证据。用神原忌仇见 `3-Yongshen`，模板与列映射见 `0-Board`。

固定盘只读。通过 database.start_case.open_db() 查询本地固定盘，结果写入本案看板。

## 前置与时机

**必收**：本卦全名（或 `hexagram_id`）、`move_mask`、推出的变卦名（或 `changed_hexagram_id`）、动爻位次；已有则复用 Identify 的固定盘查询结果。

**可空**：`month_branch`、`day_ganzhi` 或 `day_branch`、`question`、`source`（写入占头与 session）。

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

本步填实值的列：**是否（世/应）、爻名、爻位（动/静）、动变情况、六亲、地支五行、属性（若已定用神）、爻身份（已定主用写「主用神」，否则留空待 `4`）**。占头须含宫、上下卦、世应位、动爻位次和已知的用神体系。分析列留空，附录 A–L 建空表头。逐行核对后按 `0-Board` 登记 1、2 的状态，已定主用神且有依据才可登记 3 已完成。

`session.json` 字段对齐 `start_case.write_session`（含 `case_dir`、`board_path`、`storage: board_md`）。同时在案目录建 `judgments.json`，内容为 `[]`（后续各步按 `0-Board` 第四节追加）。

## 输出

回传：目录路径、看板路径、session 路径、本卦名、变卦名、`move_mask`。后续 skill 在同目录改 `看板.md`，按 `0-Board` 约定。
