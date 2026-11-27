---
name: 3-Yongshen
description: 【CLI 后备】按用神写原/忌/仇；优先由 start_case 一次完成（用神默认官鬼）。
---

# 用神 · 原忌仇

**优先**：开案时用 `start_case.py -Y …`（省略则默认 **官鬼**）已写入 `yongshen_relative` 与各爻 `role`。仅 CLI 未带用神或需改用神时，再跑本 skill。

前置：已有 `record_id`。本步**只**根据用神六亲推出原 / 忌 / 仇并落库；不改固定盘其它列，不排六神、日月、旬空。

规则出处：用神元神忌神仇神章第九——**元神生用神，忌神克用神，仇神克元神而生忌神**（库表列名用「原」对应元神）。查冻结表 `yongshen_roles`，勿手推。

默认云库（`database/connect.py`）；离线同前。远程无该表时不可臆造，须先确认基表已推送。

## 输入

| 项 | 要求 |
| --- | --- |
| `record_id` | 必填 |
| 用神 | 用户指定，且必须是 `父母` / `兄弟` / `子孙` / `妻财` / `官鬼` 之一 |

所问事项可作提示，但**用神六亲以用户明确指定为准**。未指定或取值非法 → 停步，不写库。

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

同一六亲多爻（含动变后仍看本卦 `relative` 快照）同标。伏神不在本步处理。一次事务提交。

## 更新看板

打开已有 `output/看板_<卦名>_mask<N>.md`（或按 `0-Board` 路径）。六爻「属性（用/原/忌/仇）」列全部标 `✓`（已按 `relative` 写入，含闲神确认空串）。其它列不动。格内仍只放进度符，不写「用/原/忌/仇」文字。

## 输出

回传：`record_id`、用神、原神、忌神、仇神、闲神（五者减去用原忌仇）、看板路径。例：用神=妻财 → 原=子孙、忌=兄弟、仇=父母、闲=官鬼。
