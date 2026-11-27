---
name: 3-Yongshen
description: 查用神六亲与原忌仇，交接主用神的爻位、地支和取用依据。优先使用开案结果，支持补定、改选和主用待定。
---

# 用神 · 原忌仇

开案时用 `start_case.py -Y …` 写 `yongshen_relative` 与各爻 `role`。已知本卦主用神爻位和取用依据时，开案可同时传 `--yongshen-position` 和 `--yongshen-basis`。六亲已落库但主用尚待定、收到补充依据或需要改选时，用本步完善交接。

前置为已有 `record_id`。读取该占的六亲选择、已核对的本卦爻位及取用依据，按冻结表取原、忌、仇。伏神位次与旬空由 `5-Dongyao` 查证。

规则出处：用神元神忌神仇神章第九——**元神生用神，忌神克用神，仇神克元神而生忌神**（库表列名用「原」对应元神）。查冻结表 `yongshen_roles`，勿手推。

默认云库（`database/connect.py`）；离线同前。远程无该表时不可臆造，须先确认基表已推送。

## 输入

| 项 | 要求 |
| --- | --- |
| `record_id` | 必填 |
| 用神 | 用户指定，且必须是 `父母` / `兄弟` / `子孙` / `妻财` / `官鬼` 之一 |
| 主用神爻位、取用依据 | 已确定时成对提供。爻位用 1–6 标识，依据注明指定者、书例索引或实际核实的资料 |

所问事项可作提示，但**用神六亲以用户明确指定为准**。未指定或取值非法 → 停步，不写库。

## 主用神如何确定和交接

1. **依用户或书例的明确取用**。按原盘核验所选爻位、地支与该六亲。书例记录索引号、本次所选爻及原文理由。用户明确指定以世、应取用时，先按 `shi_ying` 定爻位，再核对六亲。
2. **已有明确六亲但还没定爻**。列出同类明爻的爻位，确认只取明爻且仅一处明现时，可注明「本卦唯一明现」作为依据。多处明现时保留候选，依据可写实际查实的临月、临日、动静、空破等。证据有冲突时记待定，交后续复核。开案的默认官鬼和同类的 `role='用'` 都只提供六亲线索。
3. **同类明爻缺位**。主用保持待定，交 `5-Dongyao` 查全盘伏神。若用户或原书明确取伏神，由 `5-Dongyao` 核验伏藏位置和伏神自身地支后确认。

例如书例索引 5 占父近病，乾卦上爻戌土和三爻辰土都是父母。原书取临月的三爻辰土，交接时写爻位 3、地支辰、六亲父母，依据写「书例索引 5，原文取临月建之辰土」。

将交接存到 `gua_record.note` 独立一行 `yongshen_focus=<JSON>`。已有文字备注照存，更新时替换同名交接行，只留一条。开案 session 中的同名字段是初始快照，续跑以该占数据库备注为准。

| 状态 | JSON 内容 |
| --- | --- |
| 待定 | `{"status":"pending","relative":"父母"}` |
| 已定明爻 | `{"status":"confirmed","kind":"base","position":3,"branch":"辰","relative":"父母","basis":"书例索引 5，辰土临月"}` |
| 已定伏神 | `status` 为 `confirmed`，`kind` 为 `hidden`，`position` 为伏藏位置，`branch` 和 `relative` 均取伏神自身，`basis` 记明确来源 |

旧卦无此记录、记录与当前六亲不一致，或已改取用但依据未确认时，按待定交接。六亲或选定爻后续变更时，与角色写入同一事务更新这条记录。

## 查表

```sql
SELECT yongshen, yuanshen, jishen, choushen
FROM yongshen_roles
WHERE yongshen = ?;
```

固定五行对应（与库一致，仅供对照；执行时仍以 SQL 为准）：

| 用神 | 原神 | 忌神 | 仇神 |
| --- | --- | --- | --- |
| 父母 | 官鬼 | 妻财 | 子孙 |
| 兄弟 | 父母 | 官鬼 | 妻财 |
| 子孙 | 兄弟 | 父母 | 官鬼 |
| 妻财 | 子孙 | 兄弟 | 父母 |
| 官鬼 | 妻财 | 子孙 | 兄弟 |

未命中行 → 停步。五个六亲中有一个不在用/原/忌/仇内，为**闲神**，对应爻 `role` 保持 `''`。

## 写库

1. 主表记用神：

```sql
UPDATE gua_record
SET yongshen_relative = ?
WHERE id = ?;
```

2. 按本卦六亲给各爻打标（先清空再写，避免改用神后残留）：

```sql
UPDATE gua_record_yao SET role = '' WHERE record_id = ?;

UPDATE gua_record_yao SET role = '用' WHERE record_id = ? AND relative = ?;  -- 用神
UPDATE gua_record_yao SET role = '原' WHERE record_id = ? AND relative = ?;  -- yuanshen
UPDATE gua_record_yao SET role = '忌' WHERE record_id = ? AND relative = ?;  -- jishen
UPDATE gua_record_yao SET role = '仇' WHERE record_id = ? AND relative = ?;  -- choushen
```

同一六亲多爻按本卦 `relative` 同标。主用神爻位与依据另写 `gua_record.note`。一次事务提交。

## 更新看板

打开已有 `output/看板_<卦名>_mask<N>.md`（或按 `0-Board` 路径）。六爻「属性（用/原/忌/仇）」列全部标 `✓`（已按 `relative` 写入，含闲神确认空串）。其它列不动。格内仍只放进度符，不写「用/原/忌/仇」文字。

## 输出

回传 `record_id`、用神六亲、原神、忌神、仇神、闲神和看板路径。附 `yongshen_focus` 的状态、已定爻位与依据，待定时附候选爻和需要核对的问题。
