-- 占测六爻分析表（每条占测固定 6 行）。依赖：先执行 gua.sql，再执行 record.sql。
-- 六神按「日天干」排（record.sql day_ganzhi 首字 → gua.sql liushen），与纳甲天干无关。
PRAGMA foreign_keys = ON;

CREATE TABLE gua_record_yao (
    record_id        INTEGER NOT NULL REFERENCES gua_record(id) ON DELETE CASCADE,
    position         INTEGER NOT NULL CHECK (position BETWEEN 1 AND 6),  -- 1=初 … 6=上
    shi_ying         TEXT NOT NULL DEFAULT '' CHECK (shi_ying IN ('','世','应')),
    line_title       TEXT NOT NULL,                                       -- 如初九；固定盘快照
    motion           TEXT NOT NULL CHECK (motion IN ('动','静')),
    change_note      TEXT,                                                -- 动变情况；静爻可空
    relative         TEXT NOT NULL CHECK (relative IN ('父母','兄弟','子孙','妻财','官鬼')),
    spirit           TEXT CHECK (spirit IS NULL                           -- 六神（依日天干，≠ 纳甲天干）
                                OR spirit IN ('青龙','朱雀','勾陈','螣蛇','白虎','玄武')),
    branch           TEXT NOT NULL REFERENCES dizhi(branch),
    element          TEXT NOT NULL CHECK (element IN ('木','火','土','金','水')),
    role             TEXT NOT NULL DEFAULT '' CHECK (role IN ('','用','原','忌','仇')),
    month_effect     TEXT,                                                -- 月建影响（做了什么）
    day_effect       TEXT,                                                -- 日辰影响（做了什么）
    is_kong          INTEGER NOT NULL DEFAULT 0 CHECK (is_kong IN (0, 1)), -- 旬空
    chong_he_mu_jue  TEXT,                                                -- 冲合·墓绝等汇总
    PRIMARY KEY (record_id, position),
    -- 五行随地支（与 gua.sql hexagram_lines 同式）
    CHECK (instr('子丑寅卯辰巳午未申酉戌亥', branch) > 0
           AND element = substr('水土木木土火火土金金土水',
                                instr('子丑寅卯辰巳午未申酉戌亥', branch), 1))
);

CREATE INDEX ix_record_yao_role ON gua_record_yao(record_id, role);

-- 示例：接 gua_record.id=1（天雷无妄 mask=3）；世四应初；动变摘自 change_board
-- 六神/用忌仇/日月/旬空等未齐，留空待后续 skill 填入
INSERT INTO gua_record_yao (
    record_id, position, shi_ying, line_title, motion, change_note,
    relative, spirit, branch, element, role,
    month_effect, day_effect, is_kong, chong_he_mu_jue
) VALUES
(1, 1, '应', '初九', '动', '庚子水父母→戊寅木兄弟；动生变',
 '父母', NULL, '子', '水', '', NULL, NULL, 0, NULL),
(1, 2, '',  '六二', '动', '庚寅木兄弟→戊辰土妻财；动克变',
 '兄弟', NULL, '寅', '木', '', NULL, NULL, 0, NULL),
(1, 3, '',  '六三', '静', NULL,
 '妻财', NULL, '辰', '土', '', NULL, NULL, 0, NULL),
(1, 4, '世', '九四', '静', NULL,
 '子孙', NULL, '午', '火', '', NULL, NULL, 0, NULL),
(1, 5, '',  '九五', '静', NULL,
 '官鬼', NULL, '申', '金', '', NULL, NULL, 0, NULL),
(1, 6, '',  '上九', '静', NULL,
 '妻财', NULL, '戌', '土', '', NULL, NULL, 0, NULL);
