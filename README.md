# Web Ebook to PDF

一个基于 **Playwright + Microsoft Edge + Pillow + ReportLab** 的网页电子书采集与 PDF 生成项目。

> 仅处理你当前浏览器会话中正常有权访问的内容。程序不会绕过登录、付费墙、试读限制、DRM 或其它访问控制。

## 功能

```text
网页正文
  ↓
Playwright 自动滚动截图
  ↓
记录真实 scrollTop
  ↓
截图去重拼接
  ↓
章节长图
  ↓
智能分页
  ↓
A4 PDF
```

程序还会检测“试读部分已看完”“非授权用户暂无法获得全文内容”等提示，并把它们视为正常停止条件。

## 标准项目结构

```text
web_ebook_to_pdf/
├─ src/
│  └─ web_ebook_to_pdf/
│     ├─ __init__.py
│     ├─ __main__.py
│     ├─ main.py
│     ├─ config.py
│     ├─ browser.py
│     ├─ capture.py
│     ├─ stitch.py
│     ├─ paginate.py
│     └─ pdf_builder.py
├─ tests/
│  └─ manual/
├─ config.json
├─ config.example.json
├─ pyproject.toml
├─ .gitignore
└─ README.md
```

## 安装

在项目根目录：

```powershell
uv sync
```

本项目使用本机 Microsoft Edge：

```python
channel="msedge"
```

因此通常不需要额外下载 Playwright Chromium。

## 类型检查

```powershell
uv run python -m mypy src\web_ebook_to_pdf
```

## 运行

正式 CLI：

```powershell
uv run ebook-to-pdf
```

也可以：

```powershell
uv run python -m web_ebook_to_pdf
```

程序启动 Edge 后：

1. 在该 Edge 窗口中正常登录（如果需要）
2. 打开当前有权访问的起始章节
3. 回到 PowerShell 按 Enter
4. 程序自动执行采集、拼接、分页和 PDF 生成

最终文件：

```text
output/final/ebook.pdf
```

## 常用配置

`config.json`：

```json
{
  "capture": {
    "max_chapters": 3,
    "overlap": 80
  }
}
```

`max_chapters`：

- `3`：最多采集 3 章，适合测试
- `0`：不主动限制章节数，由正常停止条件结束

## 输出结构

```text
output/
├─ captures/
│  └─ chapter_001/
│     ├─ screen_001.png
│     └─ positions.json
├─ merged/
│  └─ chapter_001.png
├─ pages/
│  └─ chapter_001/
│     └─ page_001.png
└─ final/
   └─ ebook.pdf
```

## 模块职责

- `config.py`：配置读取与校验
- `browser.py`：Edge、reader 稳定等待、翻章、访问限制检测
- `capture.py`：滚动截图与 `positions.json`
- `stitch.py`：基于真实 `scrollTop` 去重并拼接
- `paginate.py`：在接近 A4 的位置寻找较空白区域分页
- `pdf_builder.py`：统一缩放并生成 A4 PDF
- `main.py`：完整流水线入口
