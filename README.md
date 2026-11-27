# 天青

京房八宫纳甲 / 《增删卜易》固定查表资料 + Django 5.2 站点骨架。  
卦库以 SQLite 方言 SQL 维护；Web 侧默认本地 SQLite；可用脚本把基表推到远程 MySQL。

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
│   └── core/                 # Web：首页、健康检查、卦盘页
│       ├── views.py          # index / health / hexagram_view
│       ├── hexagram.py       # 从 DB 组装 reading + chart
│       └── urls.py           # /  /health/  /gua/<id>/
├── templates/
│   ├── core/index.html
│   └── hexagram_view.html    # 六爻对照 + 六爻判断表（无内嵌样例）
├── database/                 # 卦库与远程工具
│   ├── gua.sql               # 固定盘、变卦、五行干支等（主库）
│   ├── record.sql            # 占测主表 gua_record
│   ├── flag.sql              # 占测六爻表 gua_record_yao
│   ├── connect.py            # 远程 MySQL 连接 / 测通
│   ├── push_remote.py        # 本地载入 SQL → 推基表到 MySQL
│   └── start_case.py         # 开案自检 CLI（卦 id + 变爻 + 用神）
├── tests/                    # 书例回归 / Skill 核对（见 tests/README.md）
│   ├── run_book_to_skill3.py
│   ├── check_book30.py
│   └── check_yongshen_vs_book.py
├── skills/                   # Agent Skill（按步认卦 / 编排）
│   ├── 0-Board/              # 六爻进度看板（只标是否入库）
│   ├── 1-Identify/           # 认卦：本卦、动爻、变卦
│   ├── 2-Record/             # 落库 gua_record + 更新看板
│   ├── 3-Yongshen/           # 用神 → 原 / 忌 / 仇
│   ├── 4-List/               # 六爻月令、月建、日辰作用与旬空
│   ├── 5-Dongyao/            # 动爻专项罗列（含变爻受日月、动×动、六神）
│   └── 6-Influence/          # 综合分析（占位）
├── reference/增删卜易/        # 原文全文、分卷、书例切分（见下文）
├── output/                   # 认卦、看板、测试报告（Markdown/JSON）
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
| http://127.0.0.1:8000/gua/&lt;record_id&gt;/ | 六爻对照 + 判断表（实时读库） |
| http://127.0.0.1:8000/gua/10/ | 示例：book9 谒贵 · 山风蛊 |
| http://127.0.0.1:8000/admin/ | 后台 |

## 卦库（database/）

资料依《增删卜易》（1925 上海文明书局石印本脉络），只收不随某次占卜变化的固定内容；月建、日辰、动爻由 skill 现场代入。

| 文件 | 内容 | 执行顺序 |
| --- | --- | --- |
| `gua.sql` | 五行、干支、八卦、64 卦盘、变卦 `hexagram_change`、视图等 | 1 |
| `record.sql` | `gua_record`（本卦 / 变卦 / move_mask / 月日等） | 2 |
| `flag.sql` | `gua_record_yao`（六爻分析行） | 3 |

**默认数据源**：`.env` 中 `DB_ENGINE=mysql` → `117.72.199.2` / `tianqing`（账号 `tianqing_app`）。Skill 与 Django ORM 均走这套云库；`DB_ENGINE=sqlite` 才用本地 `db.sqlite3`。

离线参考库（可选）：

```bash
sqlite3 database/ref_gua.sqlite3 < database/gua.sql
# 需要占测表时再依次导入 record.sql、flag.sql
```

动爻用 `move_mask`：初爻=1、二=2、三=4、四=8、五=16、上=32，按位相加；无动爻为 0。例：初、二爻动 → `3`。

常用查询见 `skills/1-Identify/SKILL.md`（本卦盘、卦码、变卦正查/反查等）。

### 原文与书例（`reference/增删卜易/`）

《增删卜易》全文与按卦例切分的单例文件（供 skills / 测试核对原文）：

| 内容 | 位置 |
| --- | --- |
| 全文（UTF-8，约 12.7 万字） | `reference/增删卜易/增删卜易_全文.txt` |
| 分卷正文 | `reference/增删卜易/增删卜易_卷之一~卷之四.txt` |
| 四卷 130 章目录 | `reference/增删卜易/目录.md` |
| 单例（296 例，按卷/章归档） | `reference/增删卜易/书例/`，索引 `书例/索引.md` |
| 切分脚本 | `reference/增删卜易/拆分书例.py` |

书例中「占例」275 例带占测起头与断语，「卦象示例」21 例为装卦/动变图解。每例记录起头、原文行号与原文，便于按章定位。

### 开案自检 CLI（必做入口）

分析前须提供 **本卦 id、变爻、用神**；`start_case.py` 连库自检通过后才写入 `gua_record` / `gua_record_yao`、看板与交接 JSON，后续 skill 以该 `record_id` 为准。

```bash
# 参数模式（用神省略则默认官鬼）
python database/start_case.py --hexagram 25 --moves 1,2 --yes

# 卦名 + mask；只自检
python database/start_case.py --name 天雷无妄 --mask 3 --dry-run

# 指定用神
python database/start_case.py -H 25 -m 1,2 -Y 妻财 --yes

# 交互输入
python database/start_case.py
```

自检项：库表齐全、卦 id∈1–64（或 `--name`）、变爻→`move_mask`、变卦与动静约束、用神∈`yongshen_roles`（**默认官鬼**）、六爻与动变行齐备。`1-Identify` 认完无冲突后应调本 CLI 开案；`2-Record` / `3-Yongshen` 为 CLI 后备。

### 书例测试（`tests/`）

依赖同级仓库 `Jingfang-v5` 的 `book_cases` 夹具。报告写入 `output/`。

```bash
python tests/run_book_to_skill3.py --dry-run      # 53 例取用神自检
python tests/run_book_to_skill3.py --no-fallback # 正式落库 + 看板（止于 Skill3）
python tests/check_yongshen_vs_book.py           # 用/原/忌/仇/闲 对书
python tests/check_book30.py                     # 应期 30 例查表至 Strength
```

详见 [`tests/README.md`](tests/README.md)。

### 推送到远程 MySQL

`gua.sql` 等为 SQLite 方言（PRAGMA、生成列、视图等），不能直接在 MySQL 执行。  
`push_remote.py` 先在临时 SQLite 载入，再拷贝**基表**到远端（视图 / 触发器不推送）。

```bash
# .env 中填好 DB_HOST / DB_PORT / DB_USER / DB_PASSWORD / DB_NAME（默认已指向 117）
python database/connect.py                 # 测通
python database/push_remote.py --ping      # 同上
python database/push_remote.py --create-db # 只建库
python database/push_remote.py             # 建库（若需要）并推表
python database/push_remote.py --no-create-db
```

日常查询默认连远程 `tianqing`；本地 ref 库仅作离线兜底。

## Skills

| Skill | 作用 |
| --- | --- |
| `0-Board` | 六爻进度看板（只标是否已入库；内容在 gua_record_yao） |
| `1-Identify` | 认卦；无冲突后调 `start_case` 开案 |
| `2-Record` | 【CLI 后备】手写 `gua_record` / 看板 |
| `3-Yongshen` | 【CLI 后备】改用神或补写原/忌/仇 |
| `4-List` | 逐爻列出月令、月建、日辰作用与旬空（含日冲待核） |
| `5-Dongyao` | 动爻专项罗列：日月对动爻与变爻、变爻反向、动×动、动对焦点、六神等附加属性 |
| `6-Influence` | 【占位】综合分析：原忌有力无力、世用关系、应期 |

认卦冲突写 `output/认卦_*.md`；无冲突执行 `start_case`（用神默认官鬼）生成 `record_id`、看板与 `session_*.json`；再依次跑 `4-List`、`5-Dongyao`（需月建日辰）。

### 卦盘页（Django 实时读库）

页面只展示两块，模板自 Jingfang-v5 `hexagram-view.html` 精简：

1. **六爻对照** — 本卦 / 变卦、世应、动静  
2. **六爻判断表** — 列对齐 `gua_record_yao` / 看板（属性、日月影响、旬空、动变、冲合墓绝）

**不是**离线导出再填 JSON。请求命中后由 Django 查默认库并渲染：

| 环节 | 位置 | 作用 |
| --- | --- | --- |
| 路由 | `apps/core/urls.py` | `/gua/<int:record_id>/` → `hexagram_view` |
| 视图 | `apps/core/views.py` | 调组装逻辑，把 JSON 注入模板 |
| 读库 | `apps/core/hexagram.py` | `load_hexagram_payload(record_id)` |
| 模板 | `templates/hexagram_view.html` | `#reading-data` / `#chart-data` 占位，无样例数据 |

读库表：`gua_record`、`gua_record_yao`，并 JOIN `hexagrams` / `hexagram_lines` / `moving_line_change` / `yongshen_roles`（固定盘与动变、用原忌仇闲）。`record_id` 来自 `start_case` 落库结果（书例 session 里也有，如 book9 → `10`）。

```bash
python manage.py runserver
# http://127.0.0.1:8000/gua/10/   book9 谒贵 · 山风蛊之山水蒙
# http://127.0.0.1:8000/gua/<id>/  换成任意已落库的 gua_record.id
```

缺记录或缺六爻行时返回 404；日月等尚未写入的列在表中显示「—」。

## 配置说明

由 `config/settings/env.py` 读取 `.env`（无需 python-dotenv）：

| 变量 | 说明 |
| --- | --- |
| `DJANGO_SECRET_KEY` | 密钥，生产必须更换 |
| `DJANGO_DEBUG` | 调试开关，生产设为 `false` |
| `DJANGO_ALLOWED_HOSTS` | 允许的域名/IP，逗号分隔 |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | 生产 CSRF 受信来源 |
| `DJANGO_SECURE_SSL_REDIRECT` | 强制 HTTPS |
| `DJANGO_SECURE_COOKIES` | Cookie 仅 HTTPS |
| `DJANGO_SECURE_HSTS` | HSTS（HTTPS 稳定后再开） |
| `DB_ENGINE` | `mysql`（默认，117 云库）或 `sqlite`（离线） |
| `DB_HOST` / `DB_PORT` / `DB_NAME` | 远程 MySQL（默认 117.72.199.2 / tianqing） |
| `DB_USER` / `DB_PASSWORD` | 远程账号（`tianqing_app`） |
| `DB_CHARSET` / `DB_CONNECT_TIMEOUT` | 字符集与连接超时 |

默认 ORM 与 skill 查库均连远程；`DB_ENGINE=sqlite` 时才用根目录 `db.sqlite3`。`database/*.sql` 仍是推送/离线载入的源。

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
#   t i a n q i n g  
 