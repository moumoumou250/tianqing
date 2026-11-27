import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from config.settings.env import load_env
from database.connect import get_connection

load_env()
c = get_connection()
cur = c.cursor()
for table in ("month_strength", "branch_interaction", "liushen", "change_board", "hexagram_board", "sanhe"):
    try:
        cur.execute(f"SHOW COLUMNS FROM {table}")
        rows = cur.fetchall()
        cols = []
        for r in rows:
            if isinstance(r, dict):
                cols.append(r.get("Field") or list(r.values())[0])
            else:
                cols.append(r[0])
        print(table, cols)
    except Exception as e:
        print(table, "ERR", e)
c.close()
