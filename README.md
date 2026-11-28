# 天青

京房八宫纳甲 / 《增删卜易》固定查表资料 + Django 5.2 站点骨架。  
固定盘以 SQLite 方言 `gua.sql` 维护；占测分析写入 `output/<时间戳>_本卦_变卦/`（见 `skills/0-Board`）。

## 目录结构

```
tianqing/
├── manage.py                 # Django 入口（默认 dev）
├── run.bat                   # Windows 一键启动
├── requirements.txt          # Django
├── .env（可选）       # 环境变量（.env 不入库）
├── config/                   # 项目配置
│   ├── settings/             # base / dev / prod / env
│   ├── urls.py
│   ├── wsgi.py
│   └── asgi.py
├── apps/
│   └── core/                 # Web：首页、健康检查
│       ├── views.py          # index / health
│       └── urls.py           # /  /health/
├── templates/
│   └── core/index.html
├── database/                 # 固定盘与工具
│   ├── gua.sql               # 固定盘、变卦、五行干支等
│   ├── board_progress.py     # 验收逐步落盘（status / next / finish / revise），更新进度与 session 镜像
│   └── start_case.py         # 开案自检 CLI（写完整看板 MD + session + 空 judgments.json）
├── tests/                    # 书例回归 / Skill 核对（见 tests/README.md）
│   ├── run_book_to_skill3.py
│   ├── check_book30.py
│   └── check_yongshen_vs_book.py
├── skills/                   # Agent Skill（按步认卦 / 编排）
│   ├── 0-Board/              # 六爻内容看板（MD 唯一存储 + judgments.json + 验收 CLI 规范）
│   ├── 1-Identify/           # 认卦：本卦、动爻、变卦
│   ├── 2-Record/             # 【后备】手写完整看板 MD
│   ├── 3-Yongshen/           # 用神 → 原 / 忌 / 仇（写看板）
│   ├── 4-List/               # 月令、月建、日辰、旬空（写看板）
│   ├── 5-Dongyao/            # 动爻、伏神、日冲等（写看板）
│   ├── 6-Influence/          # 综合证据、待核和结论（写附录 K）
│   └── 7-report/             # 白话解读 HTML（只读；含证伪条件与免责声明）
├── docs/                     # Skill 对比评审与优化方案
├── reference/增删卜易/        # 原文全文、分卷、书例切分（见下文）
├── output/                   # 认卦；每案目录 时间戳_本卦_变卦/（看板.md + session.json + judgments.json）
└── db.sqlite3                # Django 本地数据库
```

全局流程约定（起卦校验、步骤门禁、续跑、更正、解读红线、交付核对）见 [`AGENTS.md`](AGENTS.md)。

运行后还会出现 `logs/`、`media/`、`staticfiles/` 等目录（按需生成）。

## 快速开始

```bash
# 1. 虚拟环境
python -m venv .venv
.venv\Scripts\activate          # Windows
# source .venv/bin/activate     # macOS / Linux

# 2. 依赖
pip install -r requirements.txt

# 3. 环境变量
# 可选：在项目根目录创建 .env
# 按需修改 .env 中的密钥 

# 4. Django 库
python manage.py migrate
python manage.py createsuperuser   # 可选

# 5. 启动
python manage.py runserver
# 或双击 run.bat
```

| 地址 | 说明 |
| --- | --- |
| http://127.0.0.1:8000/ | 首页 |
| http://127.0.0.1:8000/health/ | 健康检查 `{"status":"ok"}` |
| http://127.0.0.1:8000/admin/ | 后台 |

## 卦库（database/）

资料依《增删卜易》（1925 上海文明书局石印本脉络），只收不随某次占卜变化的固定内容；月建、日辰、动爻与分析结果由 skill 写入看板 MD。

| 文件 | 内容 |
| --- | --- |
| `gua.sql` | 五行、干支、八卦、64 卦盘、变卦、视图等（固定盘） |

**固定盘数据源**：优先读取本地 `database/ref_gua.sqlite3`，缺省时从 `database/gua.sql` 建立临时 SQLite 库。

离线参考库（可选）：

```bash
sqlite3 database/ref_gua.sqlite3 < database/gua.sql
```

动爻用 `move_mask`：初爻=1、二=2、三=4、四=8、五=16、上=32，按位相加；无动爻为 0。例：初、二爻动 → `3`。

常用查询见 `skills/1-Identify/SKILL.md`。

### 原文与书例（`reference/增删卜易/`）

| 内容 | 位置 |
| --- | --- |
| 全文（UTF-8，约 12.7 万字） | `reference/增删卜易/增删卜易_全文.txt` |
| 分卷正文 | `reference/增删卜易/增删卜易_卷之一~卷之四.txt` |
| 四卷 130 章目录 | `reference/增删卜易/目录.md` |
| 单例（296 例，按卷/章归档） | `reference/增删卜易/书例/`，索引 `书例/索引.md` |
| 切分脚本 | `reference/增删卜易/拆分书例.py` |

### 开案自检 CLI（必做入口）

分析前须提供 **本卦 id、变爻、用神**；`start_case.py` 连固定盘自检通过后写出完整看板与 session。后续 skill 以**看板路径**为准。

```bash
python database/start_case.py --hexagram 25 --moves 1,2 --yes
python database/start_case.py --name 天雷无妄 --mask 3 --dry-run
python database/start_case.py -H 25 -m 1,2 -Y 妻财 --yes
python database/start_case.py -H 25 -m 1,2 --month 寅 --day 未 --question "问事业" --source "用户提供卦图" --yes
python database/start_case.py
```

自检项：固定盘表齐全、卦 id∈1–64（或 `--name`）、变爻→`move_mask`、变卦与动静约束、用神∈`yongshen_roles`（默认官鬼）、六爻与动变行齐备。

### 书例测试（`tests/`）

```bash
python tests/run_book_to_skill3.py --dry-run
python tests/run_book_to_skill3.py   # 写看板 MD（止于 Skill3）
python tests/check_yongshen_vs_book.py
python tests/check_book30.py
```

详见 [`tests/README.md`](tests/README.md)。

## Skills

| Skill | 作用 |
| --- | --- |
| `0-Board` | 看板 MD 唯一存储（主表 + 附录）+ judgments.json 结构化结论 + 验收 CLI |
| `1-Identify` | 认卦；无冲突后调 `start_case` |
| `2-Record` | 【后备】手写完整看板 MD |
| `3-Yongshen` | 用神 / 原忌仇 → 看板 |
| `4-List` | 月令、月建、日辰、旬空 → 看板 |
| `5-Dongyao` | 动爻、伏神、日冲等 → 看板 |
| `6-Influence` | 综合结论与依据 → 附录 K（总断拆为方向／分层／证伪条件／回应所问） |
| `7-report` | 白话解读 HTML；只读看板与 judgments，只断用神状态、不预言事项结局 |

认卦冲突写 `output/认卦_*.md` 并停在认卦。无冲突后开案生成 `看板.md`、`session.json` 与空 `judgments.json`。按看板进度执行 `3-Yongshen`、`4-List`、`5-Dongyao`、`6-Influence`。开案已核实主用爻及依据时，可从 `4-List` 开始。

每步先按对应 Skill 把实值、出处和待核项写进同一份看板，同步写 `judgments.json`，再执行验收。流程状态和下一步以看板为准，session 同步交接字段。上游重验后，下游已有结果标为「待复核」。

```bash
python -m database.board_progress status "<看板路径>"                    # 查进度
python -m database.board_progress next "<看板路径>"                      # 下一步 skill、读写字段、上游待核
python -m database.board_progress finish "<看板路径>" 4                  # 验收（校验看板 + judgments.json）
python -m database.board_progress revise "<看板路径>" 4 --reason "日辰更正"  # 上游更正 → 下游置待复核
```

`finish` 的末尾编号为本次完成的步骤（3–6）。可附 `--pending "待核原因"`。只有日支时照常记录日辰对爻，旬空待核。各步落点与 judgments topic 见 [`skills/0-Board/SKILL.md`](skills/0-Board/SKILL.md)。

## 配置说明

由 `config/settings/env.py` 读取 `.env`：

| 变量 | 说明 |
| --- | --- |
| `DJANGO_SECRET_KEY` | 密钥，生产必须更换 |
| `DJANGO_DEBUG` | 调试开关，生产设为 `false` |
| `DJANGO_ALLOWED_HOSTS` | 允许的域名/IP，逗号分隔 |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | 生产 CSRF 受信来源 |
| `DJANGO_SECURE_SSL_REDIRECT` | 强制 HTTPS |
| `DJANGO_SECURE_COOKIES` | Cookie 仅 HTTPS |
| `DJANGO_SECURE_HSTS` | HSTS |


## 新增业务应用

```bash
python manage.py startapp orders apps/orders
```

1. 在 `apps/orders/apps.py` 把 `name` 改成 `"apps.orders"`；  
2. 在 `config/settings/base.py` 的 `LOCAL_APPS` 中加入 `"apps.orders"`。

## 生产部署要点

1. `DJANGO_DEBUG=false`，填好 `DJANGO_ALLOWED_HOSTS`、`DJANGO_SECRET_KEY`。  
2. 用 WSGI 托管，勿用 `runserver`：

   ```bash
   pip install waitress          # Windows
   waitress-serve --port=8000 config.wsgi:application

   pip install gunicorn          # Linux
   gunicorn config.wsgi:application -w 4 -b 127.0.0.1:8000
   ```

3. 收集静态文件：`python manage.py collectstatic --noinput`  
4. 日志同时写控制台与 `logs/django.log`（10MB × 5 轮转）。
