---
name: 0-Board
description: 六爻分析内容看板规范：完整 Markdown 为唯一存储；主表 + 附录覆盖 1–6 全部业务字段；格内写实值；附 judgments.json 结构化结论与 board_progress 验收 CLI（status／next／finish／revise）。
---

# 看板

每卦的 `看板.md` 是该次占测分析的**唯一存储**。每次开案写入独立目录：

`output/<时间戳>[_<case标签>]_<本卦>_<变卦>/`

例：`output/20251128-101530_天雷无妄_天水讼/`。

展示顺序：上爻 → 初爻。位次：1=初 … 6=上。交接主键 = **目录路径**或其中的看板路径。全局流程（步骤门禁、续跑、更正、红线）见根目录 `AGENTS.md`。

## 一、案目录固定文件

| 文件 | 内容 | 谁写 |
| --- | --- | --- |
| `看板.md` | 主表 + 附录 + 流程进度（格式见[占头、主表与附录格式](references/board-layout.md)） | 开案 + 各步 |
| `session.json` | 占头与流程进度镜像；读取以看板为准 | `start_case` / `board_progress` |
| `judgments.json` | 各步结构化结论（见第四节）；开案为 `[]` | 各步追加，`board_progress finish` 校验 |

固定盘查表仍可读 `gua.sql` 基表；结论字段一律写进本目录的 `看板.md` 与 `judgments.json`。

## 二、格内约定

| 状态 | 写法 |
| --- | --- |
| 未做 | 留空 |
| 待核 | `待核`（可附原因，如 `待核·日冲`） |
| 已确认无内容 | `—` |
| 已查定 | 实际值 |

不用 `✓`/`·` 代替结果。单元格禁裸 `|`（改 `／`）。多源证据先读再合并，保留各自来源，同一条不要重复。上游更正使旧证据失效时，按来源撤下失效条目并重验下游。已查完、无条目的附录表只在首格写 `—` 或 `不适用`，其余各格留空；尚未执行时整行留空。

## 三、逐步验收（CLI）

开案自动登记 `1-Identify` 和 `2-Record`。开案已核实主用神具体爻位、地支及依据时，自动登记 `3-Yongshen`；只有用神六亲时，从 `3-Yongshen` 继续。

每次在同一 `看板.md` 填本步负责的字段、同步写 `judgments.json`，核对格内实值、书例出处和未决项，再从项目根目录执行：

```bash
python -m database.board_progress status "<看板路径>"                       # 查进度
python -m database.board_progress next "<看板路径>"                         # 下一步：skill 路径、读写字段、上游待核
python -m database.board_progress finish "<看板路径>" 3 [--pending "原因"]   # 验收本步（编号 3–6）
python -m database.board_progress revise "<看板路径>" 4 --reason "日辰更正"  # 上游更正后，下游置「待复核」
```

| 命令 | 行为 |
| --- | --- |
| `status` | 打印流程进度表 |
| `next` | JSON 输出：下一步编号与 skill 路径、本步读／写字段、上游遗留的待核与待复核项；全部验收后指向 `7-report` |
| `finish N` | 校验看板字段 + `judgments.json` 必填 topic，更新进度与 session；下游已验收步骤自动置「待复核」 |
| `revise N --reason` | 不校验，只把 N 之后已验收的步骤置「待复核」并记录原因（session `revise_log`），打印受影响字段；随后按顺序重新 `finish` |

`finish` 规则：有查表能确认的事实先填，依赖未齐的格写 `待核`；需额外交接的疑点用 `--pending "待核原因"` 登记，并把对应证据写进看板。`judgments.json` 确实无法补写时可用 `--skip-judgments`，并须在 `--pending` 注明原因。本步未验收通过时，修正报错后再继续。CLI 确实不可用时按同样的验收条件人工记录状态和原因，并同步 session 镜像。

| 状态 | 含义 |
| --- | --- |
| 未执行 | 本步尚未验收，空白字段继续留空 |
| 已完成 | 本步字段齐全，已核对可查证的值 |
| 有待核 | 本步已录入证据，仍有具体疑点，下一步可按证据限度使用 |
| 待复核 | 上游已重验或已更正（`finish` 重验 / `revise`），本步旧内容需重新复核后再用 |

重验上游后，重新审读下游对应字段，再顺序验收。各步仅编辑自己的字段与明确允许的补核项。后续结论引用主表爻位或附录，不从 session 读取旧结论。

## 四、judgments.json（结构化结论）

案目录 `judgments.json` 是 JSON 数组，每条一个结论；看板 Markdown 仍是权威文本，本文件供 `finish` 校验与 `7-report` 直接消费。**同一 `step + topic + target` 只留一条**，更新时替换。

```json
{
  "step": 3,
  "topic": "yongshen_focus",
  "target": "三爻·辰土·父母",
  "conclusion": "confirmed",
  "basis_refs": ["书例索引5·原文取临月建之辰土"],
  "status": "accepted",
  "updated_at": "2026-11-28T17:30:00"
}
```

| 字段 | 要求 |
| --- | --- |
| `step` | 3／4／5／6 |
| `topic` | 见下表 |
| `target` | 结论对象，写爻位·地支·六亲或角色名 |
| `conclusion` | 字符串；`zongduan` 为对象（见下） |
| `basis_refs` | 数组，指向看板主表爻位或附录条目 |
| `status` | `accepted` / `pending`（pending 会在 `finish` 时转为待核原因） |
| `updated_at` | ISO 时间 |

| 步骤 | topic | 条数 | conclusion 取值 |
| --- | --- | --- | --- |
| 3 | `yongshen_focus` | 1 | `confirmed` / `pending`；target 写主用爻或候选 |
| 4 | `month_day` | 逐爻一条（6 条） | 旺衰 + 月日关系摘要，如 `旺／临月／日克／不空` |
| 5 | `richong` | 每个受日冲静爻一条；无则一条 target=`—`、conclusion=`不适用` | `日冲暗动` / `日破` / `冲空` / `待核` |
| 5 | `fushen` | 每个伏神位一条；无则一条 `不适用` | 伏神干支六亲 + 飞伏关系摘要 |
| 5 | `dongyao` | 每个明动／暗动爻一条；无则一条 `不适用` | `明动` / `暗动` + 对焦点作用摘要 |
| 6 | `yuan` / `ji` / `chou` | 各角色爻各一条 | `有力` / `无力` / `中和` / `不适用` |
| 6 | `shiyong` | 1 | 世用关系摘要（生／克／比和／持世／世用同爻） |
| 6 | `zongduan` | 1 | 对象：`{"direction","layers","falsifier","response"}` |

`zongduan.conclusion` 与附录 K 总断四行一一对应：

```json
{
  "direction": "吉",
  "layers": [{"name": "用神自身", "condition": "…", "status": "成立", "refs": ["三爻·主表月令旺衰"]}],
  "falsifier": "若出空后忌神得生扶有力，或用神逢月破无救，则本断不成立。",
  "response": "用神正当季有根，对手伤不到它。"
}
```

`direction` 以 吉／凶／参半／待核 开头；`layers` 至少一层且带 `refs`；`falsifier` 10–120 字。

## 五、占头、主表与附录格式

开案建表及核对列名时，按原顺序使用[占头、主表与附录格式](references/board-layout.md)。

## 六、字段落点表

| 字段 / 结构 | 落点 | 写入 skill |
| --- | --- | --- |
| 本卦、变卦、mask、动爻位次 | 占头 | 开案 |
| 宫、世应线号 | 占头 | 开案 |
| 用原忌仇闲 | 占头 + 主表属性 | 开案 / `3` |
| yongshen_focus | 占头 + judgments | 开案 / `3` / `5` |
| 月建、日辰 | 占头 | 开案 / `4` |
| 所问、case | 占头 | 开案 |
| 占次出处 | 占头 | 开案预填 / `4` 核对 |
| 世应、爻名、动静、六亲、地支五行 | 主表 | 开案 |
| 动变情况（开案串，后步不改） | 主表 | 开案 |
| 属性用原忌仇 | 主表 | 开案 / `3` |
| 月令旺衰 | 主表 + judgments `month_day` | `4` |
| 爻身份（仅主用/候选/—） | 主表 | `4` |
| 月建影响、日辰影响、旬空 | 主表 | `4`（`5` 补日冲） |
| 暗动 | 主表 + judgments `richong` | `5` |
| 伏神摘要 | 主表 + judgments `fushen` | `5` |
| 冲合·墓绝（G 的摘要） | 主表 | `5` 自 G 同步 |
| 三刑证据 | 附录 A | `4`（`5` 并入 I 后不回写） |
| 补充证据 / 应日 | 附录 B | `4` |
| 伏神全表 | 附录 C | `5` |
| 动爻清单 | 附录 D + judgments `dongyao` | `5` |
| 变→动细目 | 附录 E | `5`（回头权威） |
| 动×动 | 附录 F | `5` |
| 动→焦点详表 | 附录 G | `5`（权威） |
| 日月对变支 | 附录 H | `5` |
| 三合三刑候选 | 附录 I | `5` |
| 卦级冲合/反伏/卦变 | 附录 J | `5` |
| 原忌有力、世用 | 附录 K + judgments `yuan/ji/chou/shiyong` | `6` |
| 应期 | 附录 K | `6`（本轮「本次暂缓」） |
| 总断四行（方向／分层／证伪／回应） | 附录 K + judgments `zongduan` | `6` |
| 原始日冲、横向补核、定性依据 | 附录 L | `5` |
| 认卦冲突原文 | `output/认卦_*.md` | `1`（停步，不进本案看板） |

## 七、写入约定（按步）

1. **开案**（`start_case` / `2-Record`）：占头、主表固定盘列与属性、已确认的主用神身份及流程进度；其余分析格留空；附录 A–L 建空表头；`judgments.json` 建为 `[]`。
2. **`3-Yongshen`**：占头用神体系 + `yongshen_focus`；主表属性列；爻身份只标主用/候选，不写世应；judgments `yongshen_focus`。
3. **`4-List`**：占头月建日辰、占次出处；主表月令、爻身份、月建影响、日辰影响、旬空；附录 A、B；judgments `month_day`。
4. **`5-Dongyao`**：主表暗动、伏神摘要、日冲补核、冲合·墓绝（自 G）；附录 C–J、L；**不改**动变情况；伏神定用时改 `yongshen_focus`；judgments `richong`／`fushen`／`dongyao`。
5. **`6-Influence`**：只写附录 K（及必要的主表/附录只读综合）；不新增查表项；judgments `yuan`／`ji`／`chou`／`shiyong`／`zongduan`。

`1-Identify` 不写看板；无冲突后调开案 CLI。`7-report` 只读看板与 judgments，不写任何文件。
