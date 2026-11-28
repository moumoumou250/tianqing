# 天青

京房八宫纳甲 / 《增删卜易》固定查表资料 + Django 5.2 站点骨架。  
固定盘以 SQLite 方言 `gua.sql` 维护；占测分析写入 `output/<时间戳>_本卦_变卦/`（见 `skills/0-Board`）。可用脚本把固定盘基表推到远程 MySQL。

## 目录结构

```
tianqing/
├── manage.py                 # Django 入口（默认 dev）
├── run.bat                   # Windows 一键启动
├── requirements.txt          # Django、PyMySQL
├── .env / .env.example       # 环境变量（.env 不入库）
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
│   ├── connect.py            # 远程 MySQL 连接 / 测通
│   ├── push_remote.py        # 本地载入 gua.sql → 推基表到 MySQL
│   └── start_case.py         # 开案自检 CLI（写完整看板 MD + session）
├── tests/                    # 书例回归 / Skill 核对（见 tests/README.md）
│   ├── run_book_to_skill3.py
│   ├── check_book30.py
│   └── check_yongshen_vs_book.py
├── skills/                   # Agent Skill（按步认卦 / 编排）
│   ├── 0-Board/              # 六爻内容看板（MD 唯一存储）
│   ├── 1-Identify/           # 认卦：本卦、动爻、变卦
│   ├── 2-Record/             # 【后备】手写完整看板 MD
│   ├── 3-Yongshen/           # 用神 → 原 / 忌 / 仇（写看板）
│   ├── 4-List/               # 月令、月建、日辰、旬空（写看板）
│   ├── 5-Dongyao/            # 动爻、伏神、六神等（写看板）
│   └── 6-Influence/          # 综合分析（占位）
├── reference/增删卜易/        # 原文全文、分卷、书例切分（见下文）
├── output/                   # 认卦；每案目录 时间戳_本卦_变卦/（看板.md + session.json）
└── db.sqlite3                # 仅 DB_ENGINE=sqlite 时用（离线）
```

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
copy .env.example .env          # Windows
# cp .env.example .env          # macOS / Linux
# 按需修改 .env 中的密钥与 DB_* 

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

**默认数据源**：`.env` 中 `DB_ENGINE=mysql` → 云库（固定盘查表）。占测六爻分析**只写** `output/<时间戳>_本卦_变卦/`，不写占测表。`DB_ENGINE=sqlite` 才用本地 `db.sqlite3`。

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
python database/start_case.py
```

自检项：固定盘表齐全、卦 id∈1–64（或 `--name`）、变爻→`move_mask`、变卦与动静约束、用神∈`yongshen_roles`（默认官鬼）、六爻与动变行齐备。

### 书例测试（`tests/`）

```bash
python tests/run_book_to_skill3.py --dry-run
python tests/run_book_to_skill3.py --no-fallback   # 写看板 MD（止于 Skill3）
python tests/check_yongshen_vs_book.py
python tests/check_book30.py
```

详见 [`tests/README.md`](tests/README.md)。

### 推送到远程 MySQL

`gua.sql` 为 SQLite 方言，不能直接在 MySQL 执行。`push_remote.py` 先在临时 SQLite 载入，再拷贝**基表**到远端。

```bash
python database/connect.py
python database/push_remote.py --ping
python database/push_remote.py
```

## Skills

| Skill | 作用 |
| --- | --- |
| `0-Board` | 看板 MD 唯一存储（主表 + 附录） |
| `1-Identify` | 认卦；无冲突后调 `start_case` |
| `2-Record` | 【后备】手写完整看板 MD |
| `3-Yongshen` | 用神 / 原忌仇 → 看板 |
| `4-List` | 月令、月建、日辰、旬空 → 看板 |
| `5-Dongyao` | 动爻、伏神、六神等 → 看板 |
| `6-Influence` | 【占位】综合结论 → 附录 K |

认卦冲突写 `output/认卦_*.md`；无冲突执行 `start_case` 生成看板与 `session_*.json`；再跑 `4-List`、`5-Dongyao`。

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
| `DB_ENGINE` | `mysql`（默认）或 `sqlite` |
| `DB_HOST` / `DB_PORT` / `DB_NAME` | 远程 MySQL |
| `DB_USER` / `DB_PASSWORD` | 远程账号 |
| `DB_CHARSET` / `DB_CONNECT_TIMEOUT` | 字符集与连接超时 |

固定盘查表连远程；占测分析写看板 MD。`DB_ENGINE=sqlite` 时用根目录 `db.sqlite3`。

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
