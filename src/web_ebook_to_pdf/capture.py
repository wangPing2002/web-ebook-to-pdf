from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import TypedDict

from playwright.sync_api import (
    Error as PlaywrightError,
    Page,
)

from web_ebook_to_pdf.browser import (
    AccessLimitReached,
    go_to_next_chapter,
    hide_reader_scrollbar,
    raise_if_access_limited,
    reader_screenshot_bytes,
    reset_reader_to_top,
    wait_for_reader_ready,
)
from web_ebook_to_pdf.config import AppConfig


class ScreenshotRecord(TypedDict):
    file: str
    scrollTop: int


@dataclass(slots=True)
class ReaderMetrics:
    scroll_height: int
    client_height: int
    client_width: int
    scroll_top: int


@dataclass(slots=True)
class ChapterCaptureResult:
    chapter_number: int
    chapter_dir: Path
    metadata_path: Path
    screenshot_count: int


def get_reader_metrics(
    page: Page,
    config: AppConfig,
) -> ReaderMetrics:
    """
    读取 reader 当前的滚动尺寸信息。
    """

    reader = wait_for_reader_ready(
        page,
        config,
    )

    metrics = reader.evaluate(
        """
        el => ({
            scrollHeight: el.scrollHeight,
            clientHeight: el.clientHeight,
            clientWidth: el.clientWidth,
            scrollTop: el.scrollTop
        })
        """
    )

    return ReaderMetrics(
        scroll_height=int(
            metrics["scrollHeight"]
        ),
        client_height=int(
            metrics["clientHeight"]
        ),
        client_width=int(
            metrics["clientWidth"]
        ),
        scroll_top=int(
            metrics["scrollTop"]
        ),
    )


def prepare_chapter_dir(
    chapter_dir: Path,
) -> None:
    """
    创建章节目录，并清理当前程序上一次留下的截图与 positions.json。

    不删除其它未知文件。
    """

    chapter_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    for image_path in chapter_dir.glob(
        "screen_*.png"
    ):
        image_path.unlink()

    metadata_path = (
        chapter_dir
        / "positions.json"
    )

    if metadata_path.exists():
        metadata_path.unlink()


def save_reader_screenshot(
    page: Page,
    config: AppConfig,
    path: Path,
) -> None:
    """
    安全取得 reader PNG bytes 并保存到文件。
    """

    image_bytes = reader_screenshot_bytes(
        page,
        config,
    )

    path.write_bytes(
        image_bytes
    )


def capture_one_chapter(
    page: Page,
    config: AppConfig,
    chapter_number: int,
) -> ChapterCaptureResult:
    """
    采集一个章节。

    输出：
        output/captures/chapter_001/
            screen_001.png
            screen_002.png
            ...
            positions.json
    """

    raise_if_access_limited(
        page,
        config,
    )

    chapter_dir = (
        config.captures_dir
        / f"chapter_{chapter_number:03d}"
    )

    prepare_chapter_dir(
        chapter_dir
    )

    # 每章必须从顶部开始。
    reset_reader_to_top(
        page,
        config,
    )

    metrics = get_reader_metrics(
        page,
        config,
    )

    scroll_height = (
        metrics.scroll_height
    )

    client_height = (
        metrics.client_height
    )

    client_width = (
        metrics.client_width
    )

    step = max(
        1,
        client_height
        - config.capture.overlap,
    )

    max_scroll_top = max(
        0,
        scroll_height
        - client_height,
    )

    print()
    print("=" * 60)
    print(
        f"采集章节 chapter_{chapter_number:03d}"
    )
    print("=" * 60)

    print(
        "scrollHeight =",
        scroll_height,
    )

    print(
        "clientHeight =",
        client_height,
    )

    print(
        "clientWidth =",
        client_width,
    )

    print(
        "step =",
        step,
    )

    print(
        "maxScrollTop =",
        max_scroll_top,
    )

    screenshot_records: list[
        ScreenshotRecord
    ] = []

    requested_position = 0
    last_position = -1
    screenshot_number = 1

    while True:
        raise_if_access_limited(
            page,
            config,
        )

        reader = wait_for_reader_ready(
            page,
            config,
        )

        hide_reader_scrollbar(
            page,
            config,
        )

        # DOM 有可能刚刚重建，所以重新定位。
        reader = page.locator(
            config.reader.reader_selector
        )

        reader.evaluate(
            "(el, y) => { el.scrollTop = y; }",
            requested_position,
        )

        page.wait_for_timeout(
            config.capture.scroll_wait_ms
        )

        # 再次重新定位，读取浏览器实际接受的 scrollTop。
        reader = page.locator(
            config.reader.reader_selector
        )

        actual_position = int(
            reader.evaluate(
                "el => el.scrollTop"
            )
        )

        print()
        print(
            f"  第 {screenshot_number:03d} 张"
        )

        print(
            "  请求 scrollTop =",
            requested_position,
        )

        print(
            "  实际 scrollTop =",
            actual_position,
        )

        # 防止网页已经不能继续滚动导致死循环。
        if actual_position == last_position:
            print(
                "  滚动位置没有变化，结束当前章节。"
            )
            break

        screenshot_path = (
            chapter_dir
            / f"screen_{screenshot_number:03d}.png"
        )

        save_reader_screenshot(
            page,
            config,
            screenshot_path,
        )

        screenshot_records.append(
            ScreenshotRecord(
                file=screenshot_path.name,
                scrollTop=actual_position,
            )
        )

        print(
            "  保存：",
            screenshot_path.name,
        )

        last_position = (
            actual_position
        )

        current_bottom = (
            actual_position
            + client_height
        )

        if (
            current_bottom
            >= scroll_height
            - config.capture.bottom_tolerance
        ):
            print(
                "  当前章节已经到底。"
            )
            break

        requested_position = min(
            actual_position + step,
            max_scroll_top,
        )

        screenshot_number += 1

    metadata = {
        "chapterNumber": chapter_number,
        "scrollHeight": scroll_height,
        "clientHeight": client_height,
        "clientWidth": client_width,
        "overlap": config.capture.overlap,
        "screenshots": screenshot_records,
    }

    metadata_path = (
        chapter_dir
        / "positions.json"
    )

    metadata_path.write_text(
        json.dumps(
            metadata,
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    print()
    print(
        "位置记录：",
        metadata_path,
    )

    print(
        "截图数量：",
        len(screenshot_records),
    )

    return ChapterCaptureResult(
        chapter_number=chapter_number,
        chapter_dir=chapter_dir,
        metadata_path=metadata_path,
        screenshot_count=len(
            screenshot_records
        ),
    )


def capture_chapters(
    page: Page,
    config: AppConfig,
) -> list[ChapterCaptureResult]:
    """
    连续采集章节。

    停止条件：
    1. 达到 max_chapters（当 max_chapters > 0）；
    2. 找不到可见的“下一章节”按钮；
    3. 网站显示试读结束 / 无全文权限；
    4. 下一章节正文长时间没有发生变化。

    这里只采集当前正常可访问的内容，不绕过访问限制。
    """

    config.captures_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    results: list[
        ChapterCaptureResult
    ] = []

    chapter_number = 1

    while True:
        if (
            config.capture.max_chapters > 0
            and chapter_number
            > config.capture.max_chapters
        ):
            break

        try:
            result = capture_one_chapter(
                page,
                config,
                chapter_number,
            )

        except AccessLimitReached as exc:
            print()
            print(
                "检测到访问限制，停止采集："
            )
            print(exc)
            break

        results.append(
            result
        )

        # 达到测试 / 用户配置的章节数后，
        # 不再额外点击一次下一章。
        if (
            config.capture.max_chapters > 0
            and chapter_number
            >= config.capture.max_chapters
        ):
            print()
            print(
                "已经达到 max_chapters，停止采集。"
            )
            break

        print()
        print(
            "准备进入下一章节..."
        )

        try:
            changed = go_to_next_chapter(
                page,
                config,
            )

        except AccessLimitReached as exc:
            print()
            print(
                "当前可访问内容已经结束："
            )
            print(exc)
            break

        except (
            PlaywrightError,
            RuntimeError,
        ) as exc:
            print()
            print(
                "进入下一章节失败，停止采集："
            )
            print(exc)
            break

        if not changed:
            print()
            print(
                "没有找到可见的下一章节按钮，停止采集。"
            )
            break

        chapter_number += 1

    print()
    print("=" * 60)
    print("章节采集结束")
    print("=" * 60)

    print(
        "成功采集章节数：",
        len(results),
    )

    print(
        "输出目录：",
        config.captures_dir,
    )

    return results
