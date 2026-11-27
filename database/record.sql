-- 占测主表（每次占卜一行）。依赖：先在同一 SQLite 库执行 gua.sql。
-- 固定盘（宫、世应、纳甲六亲等）不在此重复；查询时 JOIN hexagrams / hexagram_lines。
-- 日天干 ≠ 纳甲天干：日天干取自本表 day_ganzhi 首字；纳甲天干在 gua.sql（najia / hexagram_lines.stem）。
PRAGMA foreign_keys = ON;

CREATE TABLE gua_record (
    id                   INTEGER PRIMARY KEY,
    base_hexagram_id     INTEGER NOT NULL REFERENCES hexagrams(hexagram_id),
    changed_hexagram_id  INTEGER NOT NULL REFERENCES hexagrams(hexagram_id),
    move_mask            INTEGER NOT NULL CHECK (move_mask BETWEEN 0 AND 63),
    month_branch         TEXT REFERENCES dizhi(branch),          -- 月建地支；未齐可空
    day_ganzhi           TEXT REFERENCES jiazi(ganzhi),          -- 日辰干支；首字=日天干（≠ 纳甲天干）；未齐可空（旬空/六神皆依日干）
    question             TEXT,                                   -- 所问
    yongshen_relative    TEXT CHECK (yongshen_relative IS NULL
                                    OR yongshen_relative IN ('父母','兄弟','子孙','妻财','官鬼')),
    created_at           TEXT NOT NULL DEFAULT (datetime('now')),
    note                 TEXT,
    -- 静卦：变卦即本卦；有动爻：变卦 ≠ 本卦
    CHECK ((move_mask = 0) = (changed_hexagram_id = base_hexagram_id))
);

CREATE INDEX ix_gua_record_base ON gua_record(base_hexagram_id);
CREATE INDEX ix_gua_record_changed ON gua_record(changed_hexagram_id);

-- 示例：认卦测例 · 天雷无妄 初二三爻动 mask=3 → 天水讼（月建/日辰未齐）
INSERT INTO gua_record (
    id, base_hexagram_id, changed_hexagram_id, move_mask,
    month_branch, day_ganzhi, question, yongshen_relative, note
) VALUES (
    1, 25, 6, 3,
    NULL, NULL, NULL, NULL,
    'skills/1-identify 测例：天雷无妄 move_mask=3'
);
