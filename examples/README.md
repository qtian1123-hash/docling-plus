# 示例

完整转换并声明结构预期：

```bash
docling-plus convert "/path/to/input.docx" -o "/path/to/output-package" \
  --expect-tables 20 \
  --expect-nested 2 \
  --expect-path 9.1 \
  --expect-path 9.2
```

转换成功后独立复验源文件和五个派生产物的 SHA-256：

```bash
docling-plus verify "/path/to/output-package/manifest.json"
```

如只需调整 Markdown 排版，可保留原始解析结果并重渲染：

```bash
docling-plus render-json "/path/to/document.docling.json" \
  -o "/path/to/document.optimized.md" \
  --index-output "/path/to/table-index.json"
```
