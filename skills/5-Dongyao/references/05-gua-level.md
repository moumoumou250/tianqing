# 卦级动变（附录 J · 固定三行，只录库值）

按本卦与 `move_mask` 查 `hexagram_change`（视图含 `base_relation`、`changed_relation`、`relation_change`、`inner_fanfu`、`outer_fanfu`、`gua_change`、`gua_fanyin`）。只有基表时，读取 `hexagram_transition` 同名字段，并从本卦和变卦的 `hexagrams.hexagram_relation` 取六冲、六合。`move_mask=0` 时只列本卦标签（冲合变化写「—」，内外反伏与卦变/卦反吟无值写「—」）。只录库值原词，不断「成而败」「皆以凶推」等吉凶语义，交 `6-Influence`。表二的 `line_fanfu` 按爻位照列，与本表内外反伏分别核对。

| 项 | 库字段 | 格内写法 |
| --- | --- | --- |
| 冲合变化 | `base_relation` / `changed_relation` / `relation_change` | 有变时写 `relation_change` 原词（如「六合变六冲」）；可并列本卦、变卦关系。无变或空值写「—」 |
| 内外反伏 | `inner_fanfu` / `outer_fanfu` | 有则写「内卦反吟」/「外卦伏吟」等；无则「—」 |
| 卦变 / 卦反吟 | `gua_change` / `gua_fanyin` | `gua_change` 原词（化生/化克/比和/化去生/化去不克）；`gua_fanyin` 有则并列「卦反吟」。皆空写「—」 |

| 项 | 结果 |
| --- | --- |
| 冲合变化 |  |
| 内外反伏 |  |
| 卦变 / 卦反吟 |  |

索引 36 地泽临变风泽中孚，库载「外卦反吟」，内外反伏行填「外卦反吟」。本表**只交接、不写看板主表**。
