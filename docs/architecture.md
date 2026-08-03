# 架构

```text
DOCX / PDF / PPTX / HTML / image
              │
      ┌───────┴────────┐
      │                │
      CLI        local Web UI
      │          upload / download
      └───────┬────────┘
              ▼
        Docling converter
              │
      DoclingDocument JSON
              │
      ┌───────┴────────┐
      ▼                ▼
native Markdown   docling-plus renderer
                         │
               recursive table graph
                         │
              grid / record layout
                         │
      optimized Markdown + table index
                         │
                QA gates + manifest
```

## 所有权

- Docling：格式解析和统一文档对象。
- docling-plus：递归路径、rich-cell 去重、可读渲染、QA 和哈希交付包。
- 下游业务系统：语义原子化、评分映射、业务审核和正式发布。

`docling-plus` 不修改 Docling 安装包，也不把显示优化后的 Markdown 伪装成原始二进制文档。
