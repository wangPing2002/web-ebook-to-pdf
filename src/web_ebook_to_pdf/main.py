from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from playwright.sync_api import sync_playwright

from web_ebook_to_pdf.browser import (
    BrowserSession,
    launch_browser,
)
from web_ebook_to_pdf.capture import (
    ChapterCaptureResult,
    capture_chapters,
)
from web_ebook_to_pdf.config import (
    AppConfig,
    load_config,
)
from web_ebook_to_pdf.paginate import (
    ChapterPaginationResult,
    paginate_all_chapters,
)
from web_ebook_to_pdf.pdf_builder import (
    PdfBuildResult,
    build_pdf,
)
from web_ebook_to_pdf.stitch import (
    StitchResult,
    stitch_all_chapters,
)


@dataclass(slots=True)
class PipelineResult:
    captured_chapters: int
    stitched_chapters: int
    paginated_chapters: int
    pdf_pages: int
    pdf_path: Path


def print_banner() -> None:
    print()
    print("=" * 64)
    print("Web Ebook → PDF")
    print("=" * 64)
    print()
    print(
        "本程序只处理当前浏览器会话中正常有权访问的内容。"
    )
    print(
        "如果网站显示试读结束、无全文权限或其它访问限制，"
    )
    print(
        "采集会正常停止，不尝试绕过访问控制。"
    )


def print_config_summary(
    config: AppConfig,
) -> None:
    print()
    print("-" * 64)
    print("当前配置")
    print("-" * 64)

    print(
        "reader：",
        config.reader.reader_selector,
    )

    print(
        "下一章按钮：",
        config.reader.next_button_selector,
    )

    if config.capture.max_chapters == 0:
        max_chapters_text = (
            "不主动限制，由停止条件结束"
        )
    else:
        max_chapters_text = str(
            config.capture.max_chapters
        )

    print(
        "最大章节数：",
        max_chapters_text,
    )

    print(
        "截图重叠：",
        config.capture.overlap,
        "CSS px",
    )

    print(
        "采集目录：",
        config.captures_dir,
    )

    print(
        "拼接目录：",
        config.merged_dir,
    )

    print(
        "分页目录：",
        config.pages_dir,
    )

    print(
        "最终 PDF：",
        config.output_pdf,
    )


def run_capture_stage(
    config: AppConfig,
) -> list[ChapterCaptureResult]:
    """
    阶段 1：
    启动 Edge，并完成网页章节采集。

    浏览器只在采集阶段保持打开。
    后面的拼接、分页、PDF 生成都不再需要浏览器。
    """

    print()
    print("=" * 64)
    print("阶段 1 / 4：网页采集")
    print("=" * 64)

    with sync_playwright() as playwright:
        session: BrowserSession = launch_browser(
            playwright,
            config,
        )

        try:
            print()
            print(
                "Microsoft Edge 已启动。"
            )

            print(
                "请在这个 Edge 窗口中打开你当前有权访问的电子书章节。"
            )

            print(
                "如果需要正常登录，请先手动完成登录。"
            )

            input(
                "\n页面准备好后，回到 PowerShell 按 Enter 开始采集..."
            )

            results = capture_chapters(
                session.page,
                config,
            )

            return results

        finally:
            print()
            print(
                "网页采集阶段结束，正在关闭 Edge..."
            )
            session.close()


def run_processing_stages(
    config: AppConfig,
) -> tuple[
    list[StitchResult],
    list[ChapterPaginationResult],
    PdfBuildResult,
]:
    """
    阶段 2~4：
    截图去重拼接 → 智能分页 → PDF。
    """

    print()
    print("=" * 64)
    print("阶段 2 / 4：截图去重拼接")
    print("=" * 64)

    stitch_results = stitch_all_chapters(
        config
    )

    print()
    print("=" * 64)
    print("阶段 3 / 4：智能分页")
    print("=" * 64)

    pagination_results = (
        paginate_all_chapters(
            config
        )
    )

    print()
    print("=" * 64)
    print("阶段 4 / 4：生成 PDF")
    print("=" * 64)

    pdf_result = build_pdf(
        config
    )

    return (
        stitch_results,
        pagination_results,
        pdf_result,
    )


def run_pipeline(
    config: AppConfig,
) -> PipelineResult:
    """
    执行完整流水线：

        网页采集
            ↓
        截图去重拼接
            ↓
        智能分页
            ↓
        A4 PDF
    """

    capture_results = run_capture_stage(
        config
    )

    if not capture_results:
        raise RuntimeError(
            "没有采集到任何章节，因此不会继续生成 PDF。"
        )

    (
        stitch_results,
        pagination_results,
        pdf_result,
    ) = run_processing_stages(
        config
    )

    return PipelineResult(
        captured_chapters=len(
            capture_results
        ),
        stitched_chapters=len(
            stitch_results
        ),
        paginated_chapters=len(
            pagination_results
        ),
        pdf_pages=pdf_result.page_count,
        pdf_path=pdf_result.output_path,
    )


def print_success(
    result: PipelineResult,
) -> None:
    print()
    print("=" * 64)
    print("全部流程完成")
    print("=" * 64)

    print(
        "采集章节：",
        result.captured_chapters,
    )

    print(
        "拼接章节：",
        result.stitched_chapters,
    )

    print(
        "分页章节：",
        result.paginated_chapters,
    )

    print(
        "PDF 页数：",
        result.pdf_pages,
    )

    print()
    print(
        "最终文件："
    )

    print(
        result.pdf_path.resolve()
    )


def main() -> None:
    print_banner()

    try:
        config = load_config()

        print_config_summary(
            config
        )

        result = run_pipeline(
            config
        )

    except KeyboardInterrupt:
        print()
        print()
        print(
            "用户中断了程序。"
        )
        return

    except Exception as exc:
        print()
        print()
        print("=" * 64)
        print("流程未完成")
        print("=" * 64)

        print(
            type(exc).__name__,
            ":",
            exc,
        )

        print()
        print(
            "已经成功写入磁盘的截图或中间文件会保留，"
            "便于排查或之后继续处理。"
        )

        return

    print_success(
        result
    )


if __name__ == "__main__":
    main()
