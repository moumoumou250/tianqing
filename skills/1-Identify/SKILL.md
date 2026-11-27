---
name: 1-Identify
description: 从已有卦图辨认本卦、上下卦和动爻，由动爻推出变卦并与图中标出的变卦核对；无冲突后调用 start_case 开案。
---

# 认卦

默认使用云库：`.env` 中 `DB_ENGINE=mysql` → `117.72.199.2` / `tianqing`（`database/connect.py` 取连接）。已认卦后，以本卦全名查询固定盘（有视图：`SELECT * FROM hexagram_board WHERE name = ? ORDER BY position`；远程无视图则用 `hexagrams` + `hexagram_lines` 等价 JOIN）。初爻为 1、上爻为 6。已有本次查询结果时直接复用。云库不可达时，才用本地 `database/ref_gua.sqlite3`（由 `database/gua.sql` 载入）或离线 `DB_ENGINE=sqlite`。

提交认卦后交叉核对冻结库。有冲突时，资料先保存在 `output/认卦_*.md`，**停在本步，不调 CLI**。月建/日辰未齐仍可认卦成功；库不可用时继续用 Markdown 与已有查表证据。

核对卦名与爻画后再查固定盘。仅知爻画时，以六位卦码查 `SELECT name, hexagram_id FROM hexagram_code WHERE code = ?`（无视图则自 `hexagram_lines` 拼码）；仅知上下卦时按 `hexagrams.upper_trigram` / `lower_trigram` 定位，并取出 `hexagram_id`。另读本卦宫、宫五行、卦序和六合六冲。变卦由动爻推出：`hexagram_change` / `hexagram_transition` + `move_mask`（初1、二2、三4、四8、五16、上32；无动为 0）。图中标有变卦时反查核对，与盘面动爻不等即为冲突。

本 skill **不手写** `INSERT gua_record`。核对无冲突后走 **开案 CLI**（见下）；`2-Record` / `3-Yongshen` 仅作 CLI 不可用时的手写后备。

## 操作

以本卦栏为准，下三爻为内卦，上三爻为外卦。各经卦自下而上读取，阳记1、阴记0，六位卦码也自下而上。乾111、兑110、离101、震100、巽011、坎010、艮001、坤000。初爻为第1爻（最下），上爻为第6爻（最上）。

动爻标记按变化前的阴阳读取：○为老阳，动变阴；×（ㄨ）为老阴，动变阳；⚊、⚋为静爻（动变章）。所有动爻同时翻转，只得一个变卦；无动爻为静卦，变卦即本卦，不再查变卦。变卦栏里非动爻位置的地支随卦换，但不是变爻，不当作动。

图中信息互相矛盾时，依爻画 > 上下卦名 > 单写的卦名取信。推出的变卦与图标变卦不符、或卦名与爻画不符时，停在本步，不往下装卦。原刻只画爻画（○×、）而无干支时照样按爻画认卦；原刻爻画偶与题文不合（卦变生克墓绝章“巽卦变坎卦”图多标一爻动），以题文所说的经卦之变与爻画互校，不合即注明。

月建只取地支。日辰须记干支，旬空要用日干（旬空章）；只给日支时注明旬空无法定。题头出现两个“日”（如“戌日丙午日”），前一个多为“月”之误，须对原刻；只写“六月”等月序的，按夏历月建换算（正月建寅，六月建未）；“午建”即午月。

## 认完 → 调 CLI

无冲突且已得本卦后：

1. 解析出 **`hexagram_id`**（优先）或本卦全名、**动爻位次** / `move_mask`、推出的变卦（仅作对照）。
2. **用神**：用户已指定六亲则采用，未指定沿用开案默认官鬼。若用户或书例还明确指定了本卦主用神爻位，同时传 `--yongshen-position <1–6>` 和 `--yongshen-basis <取用依据>`。只有六亲时，开案记录为主用神待定。
3. 执行开案（Agent 用 Shell；非交互加 `--yes`）：

```bash
# 有 id（推荐）
python database/start_case.py -H <hexagram_id> -m <位次如1,2> -Y <用神> --yes

# 仅有卦名
python database/start_case.py --name <本卦全名> -m <位次> -Y <用神> --yes

# 可先自检
python database/start_case.py -H <id> -m <位次> -Y <用神> --dry-run
```

静卦：`-m 0`。CLI 退出码非 0 → 报告错误，不假装已开案。

4. 成功后以 CLI 打印的 `record_id`、看板和 session 路径继续。六亲角色已落库，主用神读取 `gua_record.note` 中的 `yongshen_focus`。已有待定焦点、需要补取用依据或改选时，按 `3-Yongshen` 更新；CLI 不可用时走手写开案后备。

已知 id、不问图时：跳过本 skill 读图步骤，直接调 `start_case`。

## 输出与排错

输出本卦名、`hexagram_id`、上卦、下卦、宫与世应、动爻位次、`move_mask`、推出的变卦及原图所列变卦。例：上乾下震为天雷无妄（id=25）。冲突时保留两处原文，指出冲突的爻位和依据哪一项判定；不调 CLI。

成功示例交接字段：`hexagram_id`、`base_name`、`move_mask`、`moving_positions`、`changed_name`、`yongshen`（默认官鬼）、`record_id`（CLI 返回）、看板路径、session 路径。
