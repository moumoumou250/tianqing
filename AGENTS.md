# 天青 · 解卦流程总章程

本文件是全局入口，约束每一次解卦的协作行为；各 `skills/*/SKILL.md` 只写本步细节，不再重复本章程。

## 起卦前

- 所问须含「核心事项 + 所求结果」，缺一先问一句、不起卦。
- `question` 去标点后少于 6 字 → 拒绝，请用户补充。
- 一次多问取用户最关心的一项；用神六亲以用户明确指定为准。

## 步骤链与门禁

- 顺序：`1-Identify` →（`2-Record` 仅 CLI 后备）→ `3-Yongshen` → `4-List` → `5-Dongyao` → `6-Influence` → `7-report`。
- 上一步 `board_progress finish` 验收通过前，不得开始下一步。下一步该做什么用：

```bash
python -m database.board_progress next "<看板路径>"
```

- `1-Identify` 未通过（认卦冲突）→ 停在本步，资料存 `output/认卦_*.md`，不调开案 CLI。

## 中断与续跑

- `python -m database.board_progress status "<看板路径>"` 查进度。
- 从第一个「未执行」或「待复核」的步骤继续；已完成的步骤不重跑。

## 更正流程

- 上游事实有误：先改看板上游字段，再执行：

```bash
python -m database.board_progress revise "<看板路径>" <已更正步骤编号> --reason "更正说明"
```

- `revise` 把该步骤之后的所有步骤置「待复核」，然后按顺序重新验收下游。
- 同一卦更正不开新案；只有同一卦**重新起卦判断**才开新案目录。

## 解读红线（6-Influence、7-report 必须遵守）

- 只断用神、原忌仇、世应的状态与作用方向；**不预言所问事项的结局**。
- 可说「用神月破无根，原神有力也难生」；不说「这次求职必失败 / 会复合 / 会痊愈」。
- `question` 只用于取用神与核对范围，不编进解读故事。
- 总断必须带证伪条件（见 `skills/0-Board/references/board-layout.md` 附录 K）。

## 交付前核对（7-report 完成、答复用户前）

1. 重读总断与报告白话：有无事项结局句 → 有则改。
2. 每条白话与看板方向一致（旺衰、有力/无力、生克方向、成立与否）；「待核」项未推测补全。
3. 报告含免责声明与证伪条件区。
4. `board_progress status` 确认各步已验收，待核项均已登记 `--pending`。
