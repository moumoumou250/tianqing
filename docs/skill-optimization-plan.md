# Skill 优化实施方案（第一批）

范围：总章程、next/revise、judgments.json、总断分层+证伪、报告护栏。  
（规则快照、应期、应验登记按用户决定不做。）

---

## 方案 1 · 新增 AGENTS.md（施工总章程）

**位置**：项目根 `E:/京房/tianqing/AGENTS.md`。这是全局入口，各 SKILL.md 只写本步细节，不再重复全局约定。

**内容大纲**（约 60–80 行）：

```markdown
# 天青 · 解卦流程总章程

## 起卦前
- 所问须含「用神」，用户指定

## 步骤链与门禁
- 顺序：1-Identify →（2-Record 仅 CLI 后备）→ 3-Yongshen → 4-List → 5-Dongyao → 6-Influence → 7-report。
- 上一步 board_progress finish 验收通过前，不得开始下一步。
- 1-Identify 未过（有冲突）→ 停步，资料存 output/认卦_*.md。

## 中断与续跑
- `python -m database.board_progress status "<看板路径>"` 查进度。
- 从第一个「未执行」或「待复核」的步骤继续；已完成步骤不重跑。

## 更正流程
- 上游事实有误：先改看板上游字段，再 `revise`（见方案 2）把下游置「待复核」，顺序重验。
- 不开新案；同一卦重新判断才开新案目录。

## 解读红线（6、7 两步必须遵守）
- 只断用神、原忌仇、世应的状态与作用方向；不预言所问事项的结局。
- 可说「用神月破无根，原神有力也难生」；不说「这次求职必失败 / 会复合 / 会痊愈」。
- 总断必须带证伪条件（见方案 5）。

## 交付前核对（7-report 完成、答复用户前）
1. 重读总断：有无事项结局句 → 有则改。
2. 每条白话与看板方向一致；待核项未补全。
3. 报告含免责声明。
4. `board_progress status` 全步已验收或待核项均已登记。
```

**配套改动**：`skills/README.md` 顶部加一行「全局约定见根目录 AGENTS.md」；各 SKILL.md 中与上面重复的全局性句子删除（如 7-report 交付核对并入章程，skill 内只留引用）。

---

## 方案 2 · board_progress 增加 `next` 与 `revise`

**改动文件**：`database/board_progress.py`（新增两个子命令）；`skills/0-Board/SKILL.md`「逐步验收」一节更新用法。

### `next` —— 下一步提示

```bash
python -m database.board_progress next "<看板路径>"
```

输出 JSON：

```json
{
  "next_step": 5,
  "skill": "skills/5-Dongyao/SKILL.md",
  "reads": ["占头月建/日辰/move_mask/yongshen_focus", "主表日月旬空列", "附录A/B"],
  "writes": ["主表暗动/伏神/冲合·墓绝", "附录C–J、L"],
  "pending_from_upstream": ["四爻日冲待核·日支未定"]
}
```

实现要点：进度→步骤映射表硬编码在 board_progress.py（与 0-Board 落点表一致，六步的小字典即可）；`pending_from_upstream` 从 session 镜像里已登记的 `--pending` 读取。全部已验收时输出 `{"next_step": 7, "skill": "skills/7-report/SKILL.md"}`。

### `revise` —— 上游更正后下游置待复核

```bash
python -m database.board_progress revise "<看板路径>" 4 --reason "日辰由未改为申"
```

行为：把编号 > 4 的所有步骤状态置「待复核」，在看板进度区和 session 同步记录原因与时间；列出受影响字段（按 0-Board 落点表的静态映射）。返回非 0 的情况：步骤编号非法、该步尚未 finish（此时无需 revise，直接改即可）。

---

## 方案 3 · judgments.json（结构化结论）

**位置**：案目录内，与看板、session 并列：`output/<案>/judgments.json`。

**Schema**（一个 JSON 数组，每条一结论）：

```json
[
  {
    "step": 3,
    "topic": "yongshen_focus",
    "target": "三爻·辰土·父母",
    "conclusion": "confirmed",
    "basis_refs": ["书例索引5·原文取临月建之辰土"],
    "status": "accepted",
    "updated_at": "2026-11-28T17:30:00"
  },
  {
    "step": 5, "topic": "richong", "target": "四爻·申金",
    "conclusion": "日冲暗动", "basis_refs": ["附录L·四爻行"],
    "status": "accepted", "updated_at": "..."
  }
]
```

**topic 取值表**（写进 0-Board）：

| 步骤 | topic                                           | conclusion 取值         |
| -- | ----------------------------------------------- | --------------------- |
| 3  | `yongshen_focus`                                | confirmed / pending   |
| 4  | `month_day`（逐爻一条）                               | 旺衰+月日关系摘要             |
| 5  | `richong` / `fushen` / `dongyao`                | 日冲定性 / 伏神定位 / 动爻清单    |
| 6  | `yuan` / `ji` / `chou` / `shiyong` / `zongduan` | 有力/无力/中和；总断为对象（见方案 5） |

**写入方式**：各步把结论同步追加/替换进 judgments.json（同 step+topic+target 只留一条）。`board_progress finish` 时校验：该步规定的必填 topic 是否齐全、status 是否合法——缺项则 finish 报错并列出缺什么。

**消费方式**：7-report 优先从 judgments.json 组数据契约，看板散文只用于补充说明和依据原文。

**配套改动**：`board_progress.py`（finish 加校验）、`0-Board`（topic 表）、3/4/5/6 各 SKILL.md「写看板」节加一句「同步写 judgments.json」、`7-report`「输入」节改优先级。

---

## 方案 5 · 总断分层 + 证伪条件

**改动文件**：`skills/0-Board/references/board-layout.md`（K 表模板）、`skills/6-Influence/SKILL.md`（填写要求与自检）。

K 表「总断」一行拆为四行：

```markdown
| 总断·方向 | 吉 / 凶 / 参半 / 待核 | 一句话概括 |
| 总断·分层 | 每层：名称、条件、状态（成立/不成立/待核）、依据条目 | 逐层列，refs 指向附录条目 |
| 总断·证伪条件 | 10–120 字：出现什么情况则本断不成立 | 必填，不得写「无」 |
| 总断·回应所问 | 一句人话回应所问，主语落在用神状态 | 不写事项结局（红线见 AGENTS.md） |
```

6-Influence 自检增加：方向非空；分层至少一层且每层有依据；证伪条件 10–120 字；回应所问不含事项结局断言。

---

## 方案 6 · 7-report 报告护栏

**改动文件**：`skills/7-report/SKILL.md`、`skills/7-report/templates/report.html`。

1. **新增「解读范围」一节**（放在「白话转换规则」之前）：
   - 只分析用神及直接相关的原忌仇、世应结构；不写所问事项的结局句。
   - 禁词自检：生成后扫描文案，出现「必/一定会/注定 + 事项动词（升职、复合、痊愈、发财…）」的断言句 → 改为用神状态表述。
   - `question` 只用于页面标题与取用神核对，不编进解读故事。
2. **免责声明**：模板 `report.html` 底部固定一行：「本页仅呈现卦盘结构与用神状态，不对所问事情作结果预言。」自检项加一条「免责声明存在」。
3. **证伪条件上页面**：从 judgments.json 的 `zongduan` 读取分层与证伪条件，渲染在结论区末尾（新增小节「什么情况下这个判断不成立」）。
4. **交付前核对清单**并入 AGENTS.md（方案 1），skill 内只留引用一行。

---

## 实施顺序与工作量

| 批次 | 内容                                      | 改动文件                                     | 风险                       |
| -- | --------------------------------------- | ---------------------------------------- | ------------------------ |
| ①  | 方案 1 AGENTS.md + README 引用 + 各 skill 去重 | 新建 1 + 改 ~7 个 MD                         | 纯文档，无风险                  |
| ②  | 方案 5 K 表格式 + 方案 6 报告护栏                  | board-layout.md、6/7 SKILL.md、report.html | 文档+模板，旧案看板兼容（旧格式总断行保留可读） |
| ③  | 方案 2 next/revise + 方案 3 judgments.json  | board_progress.py、0-Board、3–7 SKILL.md   | 有代码，需跑 tests/ 回归         |

建议按 ① → ② → ③ 顺序执行，每批完成跑一遍 `tests/run_book_to_skill3.py --dry-run` 确认无回归。

---

## 实施记录（2026-11-28 完成）

| 方案 | 调整位置 | 最终结构 / 说明 |
| --- | --- | --- |
| 1 总章程 | 新建 `AGENTS.md`；`skills/README.md` 顶部加引用 | 六节：起卦前 / 步骤链与门禁 / 中断与续跑 / 更正流程 / 解读红线 / 交付前核对 |
| 2 next·revise | `database/board_progress.py` | 新增 `STEP_GUIDE` 映射、`next_guide()`、`revise()`；抽 `persist()` 统一原子写回；`revise` 记录到 session `revise_log` 并打印受影响字段 |
| 3 judgments | `start_case.write_session` 建空文件；`board_progress.check_judgments()` 在 `finish` 校验 | `REQUIRED_JUDGMENTS` 按步规定 topic（3: yongshen_focus；4: month_day；5: richong/fushen/dongyao；6: yuan/ji/chou/shiyong/zongduan）；zongduan 校验 direction/layers/falsifier(10–120 字)/response；`--skip-judgments` 为显式逃生口 |
| 5 总断分层 | `start_case.BOARD_APPENDICES`、`board_progress.check_step`、`board-layout.md`、`6-Influence/SKILL.md` | K 表 12 行 → 15 行（总断拆四行）；旧板 12 行格式仍可验收（`K_LABELS_LEGACY`） |
| 6 报告护栏 | `7-report/SKILL.md` 重写为七节；`templates/report.html` | 新增「解读范围」红线与禁词自检、第 ⑥ 节「什么情况下这个判断不成立」（`verdict` 数据契约）、免责声明固定展示（缺省用内置文案）、数据优先读 judgments.json |

Skill 文档同步：`0-Board/SKILL.md` 重排为七节（固定文件 / 格内约定 / CLI / judgments.json / 格式 / 落点表 / 写入约定），`2-Record`、`3-Yongshen`、`4-List`、`5-Dongyao` 各加一行 judgments 写入约定；根 `README.md` 更新目录、Skills 表与 CLI 用法。

验证：`py_compile` 通过；`tests/run_book_to_skill3.py --dry-run` 53/53；CLI 端到端（开案 → next → 缺 judgments 报错 → 补写通过 → revise 下游置待复核 → 错误分支）；模板示例 JSON 可解析、内嵌 JS 语法通过。
