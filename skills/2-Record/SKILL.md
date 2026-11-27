---
name: 2-Record
description: 【CLI 后备】认卦成功后手写 gua_record / gua_record_yao 并更新看板；优先用 database/start_case.py。
---

# 落库与看板

**优先**：`1-Identify` 认完后调 `python database/start_case.py …`（已含本步 + 用神落库）。仅当 CLI 不可用时，才按本 skill 手写 SQL。

消费认卦交接：写入占测主表与六爻行，再建/更新进度看板。不重新认卦、不判冲突；用神原忌仇见 `3-Yongshen`（或 CLI 已写入则跳过）；不填六神/日月/旬空/冲合墓绝。看板模板与列映射以 `0-Board` 为准。

默认云库：`.env` 中 `DB_ENGINE=mysql` → `117.72.199.2` / `tianqing`（`database/connect.py`）。云库不可达时用本地 `database/ref_gua.sqlite3` 或 `DB_ENGINE=sqlite`。远程无视图时，用与本地视图等价的 `JOIN`。

## 前置与时机

**必收**：本卦全名、`move_mask`、推出的变卦名（或 `changed_hexagram_id`）、动爻位次；已有则复用 Identify 的固定盘查询结果。

**可空**：`month_branch`、`day_ganzhi`、`question`（主表对应字段 `NULL`）。

**写库**：Identify 已核对无冲突，且本卦 / `move_mask` / 变卦齐全。

**不写**：仍有冲突，或缺少本卦 / `move_mask` / 变卦 → 不 INSERT、不建看板入库进度；退回 Identify 或仅保留 `output/认卦_*.md`。

静卦：`move_mask = 0`，变卦即本卦（`changed_hexagram_id = base_hexagram_id`）。

## 写 gua_record

| 字段 | 来源 |
| --- | --- |
| `id` | `SELECT COALESCE(MAX(id),0)+1 FROM gua_record` |
| `base_hexagram_id` | `SELECT hexagram_id FROM hexagrams WHERE name = ?` |
| `changed_hexagram_id` | `hexagram_change` / `hexagram_transition` 按本卦 + `move_mask`；或 `hexagrams.name = 变卦全名` |
| `move_mask` | 交接值（0–63） |
| `month_branch` / `day_ganzhi` / `question` | 有则填，无则 `NULL` |
| `yongshen_relative` | 本步保持 `NULL` |
| `note` | 可选溯源（如 `2-Record` + 卦名 + mask） |

```sql
-- 取号
SELECT COALESCE(MAX(id), 0) + 1 AS new_id FROM gua_record;

-- 本卦 / 变卦 id（变卦亦可用 hexagram_change.changed_id）
SELECT hexagram_id FROM hexagrams WHERE name = ?;  -- 本卦全名
SELECT changed_id FROM hexagram_change
 WHERE base_name = ? AND move_mask = ?;

INSERT INTO gua_record (
    id, base_hexagram_id, changed_hexagram_id, move_mask,
    month_branch, day_ganzhi, question, yongshen_relative, note
) VALUES (?, ?, ?, ?, ?, ?, ?, NULL, ?);
```

约束：`(move_mask = 0) = (changed_hexagram_id = base_hexagram_id)`。

## 写 gua_record_yao（六行）

对 `position` 1–6 各插一行。固定盘来自 `hexagram_board`（或 `hexagrams` + `hexagram_lines`）；动变文来自 `change_board` / `moving_line_change`。

| 字段 | 来源 |
| --- | --- |
| `record_id` | 上步新 `id` |
| `position` | 1=初 … 6=上 |
| `shi_ying` | `''` / `'世'` / `'应'` |
| `line_title` | 如初九、六二 |
| `motion` | `(move_mask >> (position-1)) & 1` → `'动'` / `'静'` |
| `change_note` | 动爻：`{本干}{本支}{本五行}{本六亲}→{变干}{变支}{变五行}{变六亲}；{huitou}`；静爻 `NULL` |
| `relative` / `branch` / `element` | 本卦固定盘 |
| `spirit` / `role` / `month_effect` / `day_effect` / `chong_he_mu_jue` | `NULL` / `''` |
| `is_kong` | `0` |

```sql
-- 固定盘（有视图）
SELECT position, shi_ying, line_title, relative, branch, element
FROM hexagram_board WHERE name = ? ORDER BY position;

-- 动爻变化（有视图）；拼 change_note
SELECT position, base_stem, base_branch, base_element, base_relative,
       changed_stem, changed_branch, changed_element, changed_relative, huitou
FROM change_board WHERE base_name = ? AND move_mask = ?;

INSERT INTO gua_record_yao (
    record_id, position, shi_ying, line_title, motion, change_note,
    relative, spirit, branch, element, role,
    month_effect, day_effect, is_kong, chong_he_mu_jue
) VALUES (
    ?, ?, ?, ?, ?, ?,
    ?, NULL, ?, ?, '',
    NULL, NULL, 0, NULL
);
-- 共 6 行；一次事务提交
```

例（天雷无妄 `move_mask=3`，初爻）：`change_note = '庚子水父母→戊寅木兄弟；动生变'`。

## 更新看板

落库成功后写/覆盖 `output/看板_<本卦全名>_mask<N>.md`（`N` = `move_mask`）。表头与行序（上→初）固定见 `0-Board`。文件头注明 `record_id`、本卦、变卦、`move_mask`。

本步标 `✓` 的列：**是否（世/应）、爻名、爻位（动/静）、动变情况、六亲、地支五行**。静爻无动变内容也标 `✓`（已确认无需填写）。其余列（六神、用忌仇、日月、旬空、冲合墓绝）保持空。格内只放进度符，不抄字段值。

样例见 `output/看板_天雷无妄_mask3.md`。

## 输出

回传：`record_id`、看板路径、本卦名、变卦名、`move_mask`。后续 skill 改库后按 `0-Board` 同步对应格为 `✓` / `·`。
