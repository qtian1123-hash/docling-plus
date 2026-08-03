# 成都七中真实验收

验收日期：2026-08-03

项目版本：docling-plus 0.1.0（本地候选版）

Docling：2.117.0

```bash
export DOCLING_PLUS_QIZHONG_SOURCE="/path/to/qizhong-tender.docx"

docling-plus convert \
  "$DOCLING_PLUS_QIZHONG_SOURCE" \
  -o "/path/to/docling-plus-qizhong" \
  --expect-tables 20 \
  --expect-nested 2 \
  --expect-path 9.1 \
  --expect-path 9.2
```

## 实测结果

| 验收项 | 结果 |
|---|---:|
| 源文件 SHA-256 | `7fc4755389a57ac372722c07f03507cf0ecf5060abd62ed85b3f91f3b9e1b580` |
| 表总数 | 20/20 |
| 嵌套表 | 2/2（`9.1`、`9.2`） |
| 岗位与人数 | 14 岗、76 人 |
| 要求原子严格命中 | 434/434 |
| 评分原子严格命中 | 29/29 |
| 主观评分结构 | 4 个父项、22 个最小给分子项 |
| 文字保全率 Q06 | 1.000000 |
| 岗位表标题重复 | Docling 原生 4 次 → 优化版 1 次 |
| 考核表标题重复 | Docling 原生 6 次 → 优化版 2 次 |
| `IS022000` | 原样保留 |
| manifest 复验 | 5/5 产物及源文件通过 |

真实验收源文件和持久验收包只保存在本地，不进入公开仓库。设置
`DOCLING_PLUS_QIZHONG_SOURCE` 后，`tests/test_real_qizhong.py` 会自动启用该项集成测试。

本验收只证明物理转换能力，不签署 `coverage_confirmed`。
