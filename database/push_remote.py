"""把 database/*.sql 载入本地 SQLite，再把基表推到远程 MySQL。

用法：
  1. 在 .env 填好 DB_HOST / DB_PORT / DB_USER / DB_PASSWORD / DB_NAME
  2. python database/push_remote.py
  3. 仅测连接：python database/push_remote.py --ping
  4. 只建库不推表：python database/push_remote.py --create-db

说明：
  gua.sql / record.sql / flag.sql 是 SQLite 方言（PRAGMA、VIRTUAL 生成列、视图等），
  不能直接在 MySQL 执行。本脚本先本地 sqlite3 执行，再按表拷贝数据。
  视图与触发器不推送；查询请继续用本地 ref 库或后续单独建 MySQL 视图。
"""
from __future__ import annotations

import argparse
import re
import sqlite3
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SQL_DIR = ROOT / "database"
SQL_FILES = ("gua.sql", "record.sql", "flag.sql")

# sqlite3.Connection 不允许挂自定义属性，用 id(con) 记录临时库路径
_TMP_PATHS: dict[int, Path] = {}

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from database.connect import db_settings, get_connection, ping  # noqa: E402


def _sqlite_type_to_mysql(decl: str | None) -> str:
    d = (decl or "TEXT").upper()
    if "INT" in d:
        return "BIGINT"
    if "REAL" in d or "FLOA" in d or "DOUB" in d:
        return "DOUBLE"
    if "BLOB" in d:
        return "LONGBLOB"
    if "CHAR" in d:
        # VARCHAR(n) 等保留声明长度
        m = re.search(r"\((\d+)\)", decl or "")
        return f"VARCHAR({m.group(1)})" if m else "VARCHAR(191)"
    return "TEXT"


def _quote_ident(name: str) -> str:
    return "`" + name.replace("`", "``") + "`"


def load_local_sqlite(sql_files: tuple[str, ...] = SQL_FILES) -> sqlite3.Connection:
    """在临时库执行 SQL 文件，返回已打开的连接（调用方负责 close）。"""
    tmp = tempfile.NamedTemporaryFile(prefix="tianqing_", suffix=".sqlite3", delete=False)
    tmp.close()
    path = Path(tmp.name)
    con = sqlite3.connect(path)
    con.execute("PRAGMA foreign_keys = ON")
    for name in sql_files:
        fp = SQL_DIR / name
        if not fp.exists():
            raise FileNotFoundError(fp)
        print(f"载入 {fp.name} …")
        con.executescript(fp.read_text(encoding="utf-8"))
    con.commit()
    # 记录临时库路径，便于结束后清理
    _TMP_PATHS[id(con)] = path
    return con


def list_base_tables(sqlite_con: sqlite3.Connection) -> list[str]:
    rows = sqlite_con.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
    ).fetchall()
    return [r[0] for r in rows]


def ensure_database() -> None:
    cfg = db_settings()
    name = cfg["database"]
    if not name or not re.fullmatch(r"[A-Za-z0-9_]+", name):
        raise SystemExit(f"非法 DB_NAME: {name!r}")
    conn = get_connection(database=None)
    try:
        with conn.cursor() as cur:
            # 已存在就直接用：普通业务账号没有全局 CREATE 权限，
            # 盲目执行 CREATE DATABASE 会报 Access denied。
            cur.execute(
                "SELECT SCHEMA_NAME FROM information_schema.SCHEMATA WHERE SCHEMA_NAME=%s",
                (name,),
            )
            if cur.fetchone():
                print(f"数据库已存在: {name}")
                return
            cur.execute(
                f"CREATE DATABASE {_quote_ident(name)} "
                "DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
            )
        conn.commit()
        print(f"已创建数据库: {name}")
    finally:
        conn.close()


def recreate_and_copy_table(
    sqlite_con: sqlite3.Connection,
    mysql_con,
    table: str,
    *,
    batch_size: int = 500,
) -> int:
    cols = sqlite_con.execute(f"PRAGMA table_info({table})").fetchall()
    # cid, name, type, notnull, dflt_value, pk
    # 跳过 SQLite GENERATED 列：hidden 字段在 table_xinfo
    try:
        xcols = sqlite_con.execute(f"PRAGMA table_xinfo({table})").fetchall()
        # xinfo: cid, name, type, notnull, dflt_value, pk, hidden
        # hidden: 0=普通, 2/3=生成列
        real_cols = [c for c in xcols if (c[6] if len(c) > 6 else 0) == 0]
        if not real_cols:
            real_cols = cols
    except sqlite3.Error:
        real_cols = cols

    col_names = [c[1] for c in real_cols]
    if not col_names:
        print(f"  skip empty schema: {table}")
        return 0

    col_defs = []
    pk_cols = [c[1] for c in real_cols if c[5]]
    # MySQL 的 TEXT/BLOB 做主键必须指定长度；utf8mb4 下索引上限 3072 字节，
    # 这里按主键中 TEXT 列数量均分（留出余量用 760 字符 ≈ 3040 字节）。
    base_types = {c[1]: _sqlite_type_to_mysql(c[2]) for c in real_cols}
    pk_text = [n for n in pk_cols if base_types[n] == "TEXT"]
    pk_text_len = min(191, 760 // len(pk_text)) if pk_text else None

    for c in real_cols:
        name, decl, notnull = c[1], c[2], c[3]
        if pk_text_len and name in pk_text:
            col_type = f"VARCHAR({pk_text_len})"
        else:
            col_type = base_types[name]
        piece = f"{_quote_ident(name)} {col_type}"
        if notnull and name not in pk_cols:
            piece += " NOT NULL"
        col_defs.append(piece)

    pk_sql = ""
    if pk_cols:
        pk_sql = f", PRIMARY KEY ({', '.join(_quote_ident(c) for c in pk_cols)})"

    ddl = (
        f"CREATE TABLE {_quote_ident(table)} ("
        + ", ".join(col_defs)
        + pk_sql
        + ") ENGINE=InnoDB DEFAULT CHARSET=utf8mb4"
    )

    placeholders = ", ".join(["%s"] * len(col_names))
    insert_sql = (
        f"INSERT INTO {_quote_ident(table)} ("
        + ", ".join(_quote_ident(c) for c in col_names)
        + f") VALUES ({placeholders})"
    )
    select_sql = "SELECT " + ", ".join(f'"{c}"' for c in col_names) + f' FROM "{table}"'

    with mysql_con.cursor() as cur:
        cur.execute(f"DROP TABLE IF EXISTS {_quote_ident(table)}")
        cur.execute(ddl)

    rows = sqlite_con.execute(select_sql).fetchall()
    if not rows:
        return 0

    with mysql_con.cursor() as cur:
        for i in range(0, len(rows), batch_size):
            chunk = rows[i : i + batch_size]
            cur.executemany(insert_sql, chunk)
    return len(rows)


def push_all(*, create_db: bool = True) -> None:
    if create_db:
        ensure_database()

    sqlite_con = load_local_sqlite()
    mysql_con = None
    try:
        tables = list_base_tables(sqlite_con)
        print(f"本地基表 {len(tables)} 张，开始推送到 MySQL …")
        mysql_con = get_connection()
        # 拷贝时暂关外键，避免顺序问题
        with mysql_con.cursor() as cur:
            cur.execute("SET FOREIGN_KEY_CHECKS=0")
        total = 0
        for table in tables:
            n = recreate_and_copy_table(sqlite_con, mysql_con, table)
            total += n
            print(f"  {table}: {n} 行")
        with mysql_con.cursor() as cur:
            cur.execute("SET FOREIGN_KEY_CHECKS=1")
        mysql_con.commit()
        print(f"完成，共推送 {total} 行（不含视图/触发器）")
    except Exception:
        if mysql_con is not None:
            mysql_con.rollback()
        raise
    finally:
        path = _TMP_PATHS.pop(id(sqlite_con), None)
        sqlite_con.close()
        if mysql_con is not None:
            mysql_con.close()
        if path:
            try:
                Path(path).unlink(missing_ok=True)
            except OSError:
                pass


def verify_all() -> int:
    """逐表对比本地 SQLite 与远程 MySQL 的行数，返回不一致的表数。"""
    sqlite_con = load_local_sqlite()
    mysql_con = None
    bad = 0
    try:
        tables = list_base_tables(sqlite_con)
        mysql_con = get_connection()
        with mysql_con.cursor() as cur:
            cur.execute(
                "SELECT table_name FROM information_schema.tables WHERE table_schema=DATABASE()"
            )
            remote = {r["table_name"] if isinstance(r, dict) else r[0] for r in cur.fetchall()}
        print(f"{'表':<26}{'本地':>8}{'远程':>8}  结果")
        for table in tables:
            local_n = sqlite_con.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
            if table not in remote:
                print(f"{table:<26}{local_n:>8}{'-':>8}  缺失")
                bad += 1
                continue
            with mysql_con.cursor() as cur:
                cur.execute(f"SELECT COUNT(*) AS c FROM {_quote_ident(table)}")
                remote_n = cur.fetchone()["c"]
            ok = local_n == remote_n
            bad += 0 if ok else 1
            print(f"{table:<26}{local_n:>8}{remote_n:>8}  {'OK' if ok else '不一致'}")
        only_remote = sorted(remote - set(tables))
        if only_remote:
            print(f"远程多出（本地无此表）: {', '.join(only_remote)}")
        print(f"校验完成：{len(tables)} 张表，{bad} 张异常")
    finally:
        path = _TMP_PATHS.pop(id(sqlite_con), None)
        sqlite_con.close()
        if mysql_con is not None:
            mysql_con.close()
        if path:
            try:
                Path(path).unlink(missing_ok=True)
            except OSError:
                pass
    return bad


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="推送 tianqing database/*.sql 到远程 MySQL")
    parser.add_argument("--ping", action="store_true", help="只测连通")
    parser.add_argument("--create-db", action="store_true", help="只创建数据库")
    parser.add_argument("--no-create-db", action="store_true", help="推送时不自动建库")
    parser.add_argument("--verify", action="store_true", help="逐表对比本地与远程行数")
    args = parser.parse_args(argv)

    cfg = db_settings()
    print(f"目标 {cfg['host']}:{cfg['port']} / {cfg['database']} user={cfg['user'] or '(未设)'}")

    if args.ping:
        info = ping()
        print(f"OK version={info.get('version')} db={info.get('db')}")
        return 0
    if args.create_db:
        ensure_database()
        return 0
    if args.verify:
        return 1 if verify_all() else 0

    push_all(create_db=not args.no_create_db)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
