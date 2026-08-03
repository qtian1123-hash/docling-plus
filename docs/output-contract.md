# 输出契约 v1

## manifest.json

`schema_version=docling-plus-manifest.v1`。核心字段：

- `package_status`: `pass|fail`，仅指转换包。
- `source`: 绝对路径、文件名、字节数、SHA-256。
- `runtime`: docling-plus、Docling、Python 和平台版本。
- `options`: 长单元格阈值、文件/页数上限和用户预期。
- `artifacts`: 相对路径、字节数、SHA-256。

生成过程使用同盘暂存目录。五个派生产物先完成写入，`manifest.json` 作为完成标记最后提交；默认不覆盖已有包，`--force` 也不会删除输出目录中的未知文件。

## qa-report.json

| 门 | 检查 |
|---|---|
| Q00 | 源文件存在且已哈希 |
| Q01 | Docling 转换成功 |
| Q02 | DoclingDocument JSON 合法 |
| Q03 | 原生/优化 Markdown 非空 |
| Q04 | JSON 中全部表均进入索引 |
| Q05 | 全部嵌套表均有递归路径 |
| Q06 | 叶子文字和非 rich-cell 单元格保留率不低于 99.5% |
| Q07 | 表路径唯一 |
| Q08 | 用户声明的表数、嵌套数和路径预期满足 |

## table-index.json

每张表记录：

- `table_path`: 如 `9`、`9.1`、`9.2`；
- `docling_ref` / `parent_ref`；
- `rows` / `cols`；
- `render_mode`: `grid|record`；
- `title`。

## Markdown 原文锚点

显示层允许把窄表转换为记录式排版。为保留逐行反查，文件中写入：

```html
<!-- source_header: 序号 | 岗位名称 | 人数 | 岗位职责与要求 -->
<!-- source_row: 1 | 项目经理 | 1 | 1、…… -->
```

这些锚点是派生证据，不替代源 DOCX/PDF 和 Docling JSON。
