# docling-plus

`docling-plus` 是建立在 [Docling](https://github.com/docling-project/docling) 之上的独立增强层。Docling 负责多格式文档解析；本项目解决复杂 Word/PDF 转 Markdown 时最容易丢失的部分：嵌套表、长单元格、原文锚点、质量门和可审计交付包。

当前版本：`0.2.0`。

## 为什么不是直接 fork Docling

- 保留 Docling 上游解析、OCR、格式支持和升级路径。
- 增强逻辑集中在 JSON 后处理，不修改 Docling 内核。
- 上游升级时只需回归 JSON 契约和渲染器，不必长期维护大型分叉。
- `docling-plus` 的转换包状态与业务发布状态分离：转换通过不等于招标解析发布、正文冻结或平台提交。

## 主要改进

- 按 Docling `parent/children` 引用重建嵌套表，生成 `9 → 9.1 / 9.2` 递归路径。
- rich cell 使用真实子节点顺序，不再输出父单元格中的压平重复文本。
- 普通短表使用 GFM 表格；嵌套表和长职责表自动切换为逐项“记录式排版”。
- 用隐藏 `source_header/source_row` 保存原始行锚点，显示层优化不牺牲严格反查。
- 同时交付 Docling JSON、原生 Markdown、优化 Markdown、表索引、QA 报告和 SHA-256 清单。
- 已有输出默认拒绝覆盖；`--force` 也只替换项目已知的六个产物。
- 先在同盘临时目录完整生成，再提交正式目录；`manifest.json` 最后写入，避免半包冒充完成包。

## 安装

建议使用独立 Python 3.12 环境：

```bash
python3.12 -m venv .venv
.venv/bin/pip install -e .
```

在已有 Docling 虚拟环境中可直接安装源码：

```bash
.venv/bin/python -m pip install --no-build-isolation -e /path/to/docling-plus
```

构建可安装 wheel：

```bash
python -m pip wheel --no-deps --no-build-isolation --wheel-dir dist .
```

## 使用

### 本地拖拽工作台

从 GitHub Release 安装 Web 版本：

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install \
  'docling-plus[web] @ https://github.com/qtian1123-hash/docling-plus/releases/download/v0.2.0/docling_plus-0.2.0-py3-none-any.whl'
```

开发环境安装 Web 可选依赖：

```bash
python -m pip install -e '.[web]'
```

启动工作台：

```bash
docling-plus web
```

浏览器会自动打开 `http://127.0.0.1:8765`。文件只进入本机临时目录，停止服务后清理；默认不监听局域网地址。

安全边界和参数详见 [docs/web-workspace.md](docs/web-workspace.md)。

### 转换完整文档包

```bash
docling-plus convert "input.docx" -o output/package
```

带验收预期：

```bash
docling-plus convert "input.docx" -o output/package \
  --expect-tables 20 \
  --expect-nested 2 \
  --expect-path 9.1 \
  --expect-path 9.2
```

### 只重渲染已有 Docling JSON

```bash
docling-plus render-json document.docling.json \
  -o document.optimized.md \
  --index-output table-index.json
```

### 校验哈希

```bash
docling-plus verify output/package/manifest.json
```

## 输出包

| 文件 | 角色 |
|---|---|
| `document.docling.json` | Docling 结构化解析真源 |
| `document.native.md` | Docling 原生 Markdown 对照面 |
| `document.optimized.md` | 嵌套表优化的人读/检索视图 |
| `table-index.json` | 表路径、父引用、行列数和渲染模式 |
| `qa-report.json` | Q00-Q08 转换质量门 |
| `manifest.json` | 源文件与产物哈希、版本、参数和耗时 |

输出契约详见 [docs/output-contract.md](docs/output-contract.md)。

## 质量边界

`qa-report.json: status=pass` 只证明本次转换包满足结构和哈希要求。它不证明：

- 招标源包、附件或更正公告齐全；
- 要求原子化、评分拆分或独立盲审完成；
- `intake-release.yml` 已发布；
- 正文可写、投标文件已冻结或平台已提交。

## 测试

```bash
python -m unittest discover -s tests -v
```

成都七中真实验收命令见 [docs/qizhong-acceptance.md](docs/qizhong-acceptance.md)。
通用命令组合见 [examples/README.md](examples/README.md)。
