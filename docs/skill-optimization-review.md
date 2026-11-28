# 天青（tianqing）× Jingfang-v5 · Skill 对比与优化建议

对比范围：当前项目 `skills/`（0-Board ~ 7-report，含 references/templates）、`database/` CLI、`tests/`；
参考项目 `skills/`（jingfang-01 ~ 06）、`AGENTS.md`、`jingfang` CLI、`support/`、`docs/`。

## 一、当前项目做得好的地方（保留，勿回退）

| 点 | 说明 |
| --- | --- |
| 渐进式披露结构 | SKILL.md 作入口 + `references/` 放细则，比参考项目把全部规则塞进单个 SKILL.md 更符合 Skill 规范，token 更省 |
| 看板单一存储 | `看板.md` 主表 + 附录 A–L，字段「谁写/谁读」矩阵清晰，交接主键明确 |
| 开案自检 CLI | `start_case.py` 自检 + `--dry-run` + 退出码语义，优于参考项目的手工拼盘 |
| 逐步验收 | `board_progress finish/status` 有状态机雏形（未执行/已完成/有待核/待复核） |

**总策略：保留现有结构优势，吸收参考项目的「机制层」能力。** 以下问题按优先级排列。

---

## 二、P0 — 影响流程正确性，建议优先落地

### P0-1 缺少顶层编排契约（对标 AGENTS.md）

- **具体表现**：当前 `skills/README.md` 只有一张 7 行导航表。参考项目 `AGENTS.md`（77 行）定义了：起卦前输入校验（`question` 去标点 <6 字拒绝、核心事项与所求结果缺一先问）、单 Agent 顺序执行契约、断点续跑规则、`revise` 更正重走流程、交付前核对清单、解读范围红线。当前这些全靠各 SKILL.md 零散提及或完全没有。
- **影响范围**：全流程。LLM 执行时无全局约束，容易跳步、超范围解读、输入不校验直接开案。
- **优化方案**：新增项目根 `AGENTS.md`，内容含：① 起卦前问题校验规则；② 步骤链与「以上游验收状态为门禁」的执行契约；③ 中断续跑与 `revise` 更正约定；④ 解读红线（见 P1-3）；⑤ 交付前核对清单；⑥ 改进记录流程（见 P2-2）。

### P0-2 流程推进靠 LLM 自觉，缺 next/context 机制

- **具体表现**：`board_progress` 只有 `status/finish`。参考项目 `jingfang next <编号>` 返回下一步该做什么、`context <编号>` 下发**冻结版 Skill 路径 + 上游证据**，`submit` 校验通过并原子写盘后才放行下一步。当前「下一步做什么、需要哪些上游字段」要 LLM 自己从看板和多个 SKILL.md 推断。
- **影响范围**：步骤 3–6 每一次交接；中断恢复场景。
- **优化方案**：给 `board_progress` 增加两个子命令：
  - `next "<看板路径>"`：按进度输出下一步 skill 路径、本步必读字段清单、未决待核项；
  - `revise "<看板路径>" <步骤>`：上游更正后自动把下游步骤状态置「待复核」并列出受影响字段（当前只有手工约定「重验上游后重新审读下游」，无工具支撑）。

---

## 三、P1 — 影响结论质量与可信度

### P1-1 中间结论只有散文，无结构化回写

- **具体表现**：用神定位、日冲定性、原忌有力无力等关键结论只写进看板 Markdown 散文。参考项目有 `record_judgment` 机制：`yongshen_judge` / `month_day_judge` / `kong_po_judge` 等结构化表，MD 为权威文本、结构化结果供程序核对和导出直接消费。当前 7-report 要从散文重新手工组织 JSON 数据契约，最容易产生「报告与看板不一致」。
- **影响范围**：步骤 3→4→5→6 的证据传递；7-report 生成；回归测试粒度（当前 tests 只核到 Skill3，部分原因即下游结论无结构化落点）。
- **优化方案**：案目录增加 `judgments.json`（固定 schema：`step / topic / target / conclusion / basis_refs[] / status`），各步 `finish` 时由 CLI 校验必填键后写入；7-report 改为优先读 `judgments.json`、看板散文只作补充说明。

### P1-2 无规则库版本冻结

- **具体表现**：各步直接查 live 的 `ref_gua.sqlite3` / `gua.sql`；看板占头未记录所用规则库版本。规则库一旦修订，同一卦前后步骤可能读到不同值，且事后无法复盘「当时依据的是哪版规则」。1-Identify 提到「交叉核对冻结库」，但 `database/` 下并无快照生成机制。
- **影响范围**：全部查表步骤；书例回归测试的可复现性。
- **优化方案**：`start_case` 开案时计算 `gua.sql` 的 hash（或复制为案目录 `frozen_gua.sql`）写入占头与 session；各步查表优先读案内冻结副本。

### P1-3 总断无「分层 + 证伪条件」，报告无解读红线

- **具体表现**：附录 K 总断行只要求「一句话回应所问」；7-report 无范围约束与免责声明要求。参考项目：① `verdict` 必须含 `direction` + 非空 `layers` + `falsifier`（10–120 字证伪条件）；② AGENTS.md 明确「只分析用神状态，不预言事项结局」并给正反例；③ 交付前核对清单逐条过。
- **影响范围**：6-Influence 结论质量；7-report 面向初学者的误导风险。
- **优化方案**：① K 表总断行拆为三格：方向 / 分层（每层：名称、条件、状态、依据条目）/ 证伪条件；② 7-report 的 SKILL.md 增加「解读范围」一节 + 页面免责声明自检项 + 交付前核对清单。

### P1-4 应期能力整体缺失

- **具体表现**：K 表应期行固定「本次暂缓」，6-Influence 明示「本轮不推算日期」。参考项目 `jingfang-05-timing` 有完整通道体系（值/合/冲/填实/冲墓/当令/克神受克/化出之支值）+ 按 branch+unit 聚合置信度 + 书例回放校准（`window_check.py`）。
- **影响范围**：「什么时候有结果」类问题完全无法回答——实际占测高频需求。
- **优化方案**：新增 `8-Timing` skill（放在 6 之后、7 之前，避免重编号：命名 `6b-Timing` 或调整流水线为 1–8），附录 K 应期行改为「通道 + 条件 + 待核」必填；tests 增加应期书例回放脚本。若短期不做，应在 README 明确标注为「规划内能力」而非散落在 K 表注释里。

---

## 四、P2 — 影响可维护性与长期演进

### P2-1 0-Board 混入开发期残留、内容偏肿

- **具体表现**：`0-Board/SKILL.md` 的「四、Skill 字段核查表」带「核查 OK」状态列——这是开发自审快照，不是运行期指引；「逐步验收」的 CLI 用法与 3/4/5/6 各 skill 内重复；全文 106 行，是各 skill 入口中最长的。
- **影响范围**：每次加载 0-Board 的 token 成本；「OK」列易被误读为当前状态。
- **优化方案**：删除「核查 OK」列（审计结论移入 `docs/`）；字段落点表保留；CLI 用法在 0-Board 写一次，各步 skill 只写 `finish <本步编号>` 一行。

### P2-2 无应验登记、无改进记录闭环

- **具体表现**：`output/` 案目录只有看板 + session；项目无 `docs/improve`。参考项目：`outcome` 命令追加应验记录（区分强弱证据）、`docs/improve/` 一项问题一份 MD（含 Skill 路径、触发条件、判例依据、验收条件）、`docs/rule-conflicts/` 台账。
- **影响范围**：规则准确率无法校准；skill 措辞歧义、书例冲突等问题没有登记渠道，改进靠记忆。
- **优化方案**：① 案目录加 `应验.md` 模板（日期、各层实际、证据强度）；② 新建 `docs/improve/README.md` + 记录模板，写进 AGENTS.md（P0-1）作为强制流程。

### P2-3 规则细则密度低于参考项目

- **具体表现**：6-Influence 的 references 仅 5–16 行/篇，多为流程性指引；参考项目 `jingfang-03-strength` 一个文件就包含月破章「破爻动则仍能伤爻，出月不破，实破之日、逢合之日不破」、旬空章真空条件、原忌有力无力的全部判例条件（均带章节出处）。当前 LLM 综合判断时缺少可直接套用的判例细则。
- **影响范围**：4-List / 5-Dongyao / 6-Influence 的定性质量。
- **优化方案**：把参考项目 skill 中带章节出处的规则细则迁移进当前对应 references 文件（保持当前「入口管流程、references 管规则」的分层，只补内容不改结构）。

### P2-4 测试只覆盖到 Skill3

- **具体表现**：`tests/run_book_to_skill3.py` 止于 Skill3；参考项目有 `forces_check.py`（元忌力度对照）、`window_check.py`（应期回放）写 `docs/verification/`。
- **优化方案**：结合 P1-1 的 `judgments.json`，把书例回放扩展到 4–6 步，输出对照报告到 `docs/verification/`。

### P2-5 六神被撤除但决策未显式化

- **具体表现**：board-layout.md 仅一行「已撤主表列：六神、阴/阳动」。参考项目保留六神（按日干查 `liushen`），定位「只作辨事参考，不定吉凶」。
- **优化方案**：撤除是合理取舍，但应在 README 或 0-Board 写明决策与理由；若要忠实原书体系，可恢复为只读参考列（不进判断链路）。

---

## 五、P3 — 规范与一致性

| # | 问题 | 表现 | 方案 |
| --- | --- | --- | --- |
| P3-1 | 命名不一致 | `0-Board`（大写）vs `7-report`（小写）；无项目前缀（参考统一 `jingfang-` 前缀，多 skill 环境下可识别来源） | 统一为 `tq-01-identify` 式命名，或至少统一大小写风格 |
| P3-2 | description 缺触发词 | 部分 description 是内部术语（如「格内写实值」），未写「何时使用」 | 按「做什么 + 何时触发」重写各 frontmatter description |
| P3-3 | 样板重复 | 「固定盘只读。通过 database.start_case.open_db()…」在 2-Record、3-Yongshen 等重复出现 | 收敛到 0-Board，各 skill 引用 |
| P3-4 | 2-Record 双实现漂移 | 手写看板后备与 `start_case.py` 是两套 schema 实现，看板格式变更要双改 | 2-Record 改为调 `start_case` 库函数组装，或标注「仅紧急使用」并精简到最小字段集 |
| P3-5 | 白话规则硬编码 | 7-report 术语对照表、折叠规则全在 SKILL.md；参考项目抽到 `rules.json` + `config.json`（`enabled_blocks` 可开关） | 7-report 增加 `config.json` 管理启用块与术语表 |

---

## 六、落地顺序建议

1. **第一批（1 次迭代）**：P0-1 AGENTS.md + P2-1 0-Board 瘦身 + P3-1/2/3 命名与样板 —— 纯文档改动，无代码风险。
2. **第二批**：P1-3 总断分层/证伪 + P0-2 board_progress 加 `next`/`revise` —— CLI 小改 + K 表格式改。
3. **第三批**：P1-1 judgments.json + P1-2 规则冻结 + P2-4 测试扩展 —— 涉及 CLI 与 7-report 数据契约。
4. **第四批**：P1-4 应期 skill + P2-2 应验/改进闭环 —— 新能力建设。
