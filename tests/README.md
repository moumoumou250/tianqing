# tests

书例回归与 Skill 核对脚本。依赖项目根目录、`database/`、以及同级的 Jingfang-v5 书例夹具（`../Jingfang-v5/tests/fixtures/book_cases.py`）。

产出默认写到 `output/`（报告、看板样例不进本目录）。

| 脚本 | 作用 |
| --- | --- |
| `run_book_to_skill3.py` | 53 书例正式取用神 → 开案落库 → 看板（止于 Skill3） |
| `check_book30.py` | 应期 30 例查表断言（Identify / Yongshen / Strength SQL + forces 口径） |
| `check_yongshen_vs_book.py` | 对照 Skill3 结果的 用/原/忌/仇/闲 与书侧是否一致 |

```bash
# 在项目根目录执行
python tests/run_book_to_skill3.py --dry-run
python tests/run_book_to_skill3.py --no-fallback
python tests/check_yongshen_vs_book.py
python tests/check_book30.py
```

生产开案 CLI 仍在 `database/start_case.py`，不属于本目录。
