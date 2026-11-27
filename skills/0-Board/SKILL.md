---
name: 0-Board
description: 六爻分析进度看板：只标各爻各列是否已写入数据库；具体内容落在 gua_record / gua_record_yao，看板不复述字段值。
---

# 看板

本看板**仅标记进度**。世应、爻名、动静、动变、六亲六神、地支五行、用忌仇、日月影响、旬空、冲合墓绝等**一律写进数据库**（默认云库 `117.72.199.2` / `tianqing` 的 `gua_record` + `gua_record_yao`，见 `record.sql` / `flag.sql`；经 `database/connect.py` 连接）。看板格内不写业务内容，只标该格是否已落库。读内容时查 SQL，不从看板猜。

展示顺序：上爻 → 初爻。库内 `position`：1=初 … 6=上。

## 进度标记

| 标记 | 含义 |
| --- | --- |
| （空） | 未做 |
| `·` | 进行中 / 待补齐 |
| `✓` | 已写入数据库 |

整列或整行全空时可保持空白，不必逐格填「未做」。静爻的「动变情况」无内容可标 `✓`（已确认无需填写）或留空待确认。

## 看板模板

| 爻位 | 是否（世/应） | 爻名 | 爻位（动/静） | 动变情况 | 六亲 | 六神 | 地支五行 | 属性（用/原/忌/仇） | 月建影响（做了什么） | 日辰影响（做了什么） | 旬空 | 冲合·墓绝 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 上爻 |  |  |  |  |  |  |  |  |  |  |  |  |
| 五爻 |  |  |  |  |  |  |  |  |  |  |  |  |
| 四爻 |  |  |  |  |  |  |  |  |  |  |  |  |
| 三爻 |  |  |  |  |  |  |  |  |  |  |  |  |
| 二爻 |  |  |  |  |  |  |  |  |  |  |  |  |
| 初爻 |  |  |  |  |  |  |  |  |  |  |  |  |

由 `start_case`（或后备 `2-Record`）落库成功后建六行，并按已写入列标 `✓`；进度文件放 `output/看板_<卦名>_mask<N>.md`，表头与行序固定如上。模板与列映射以本 skill 为准。

## 列 ↔ 库字段

| 看板列 | `gua_record_yao` |
| --- | --- |
| 爻位 | `position`（展示名；库内 1–6） |
| 是否（世/应） | `shi_ying` |
| 爻名 | `line_title` |
| 爻位（动/静） | `motion` |
| 动变情况 | `change_note` |
| 六亲 | `relative` |
| 六神 | `spirit` |
| 地支五行 | `branch` + `element` |
| 属性（用/原/忌/仇） | `role` |
| 月建影响（做了什么） | `month_effect` |
| 日辰影响（做了什么） | `day_effect` |
| 旬空 | `is_kong` |
| 冲合·墓绝 | `chong_he_mu_jue` |

主表 `gua_record` 管本卦 / 变卦 / `move_mask` / 月建 / 日辰 / 用神六亲等占头；六爻逐格只动 `gua_record_yao`。

## 查库（读内容）

```sql
SELECT position, shi_ying, line_title, motion, change_note,
       relative, spirit, branch, element, role,
       month_effect, day_effect, is_kong, chong_he_mu_jue
FROM gua_record_yao
WHERE record_id = ?
ORDER BY position DESC;  -- 上→初，与看板同序
```

按列是否已写入刷新进度。日冲判定仍待核时，日辰影响标 `·`。旬空列以 `4-List` 用有效日干支查定并落库为准，`is_kong` 的默认 `0` 无法证明已查。看板格内只填进度符号。

## 写入约定

`start_case`（或 `2-Record` + `3-Yongshen`）落库后，固定盘列与「属性（用/原/忌/仇）」标 `✓`（用神默认官鬼）。`4-List` 按六爻逐行同步「月建影响」「日辰影响」「旬空」，查定并落库标 `✓`，待核标 `·`。`5-Dongyao` 同步本次补核的日辰影响与已写入的六神。尚未开始的格保留空白。
