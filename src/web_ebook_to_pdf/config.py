from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


SOURCE_PROJECT_ROOT = Path(__file__).resolve().parents[2]


def default_config_path() -> Path:
    """
    优先读取当前工作目录中的 config.json。

    如果从源码项目根目录运行，则回退到源码根目录 config.json。
    """
    cwd_config = Path.cwd() / "config.json"

    if cwd_config.exists():
        return cwd_config.resolve()

    source_config = SOURCE_PROJECT_ROOT / "config.json"

    if source_config.exists():
        return source_config.resolve()

    return cwd_config.resolve()


def _as_dict(
    data: dict[str, Any],
    key: str,
) -> dict[str, Any]:
    value = data.get(key, {})

    if not isinstance(value, dict):
        raise TypeError(
            f'配置项 "{key}" 必须是 JSON 对象。'
        )

    return value


@dataclass(slots=True)
class BrowserConfig:
    channel: str = "msedge"
    headless: bool = False
    viewport_width: int = 1600
    viewport_height: int = 950
    profile_dir: str = "reader_profile"


@dataclass(slots=True)
class ReaderConfig:
    reader_selector: str = "#readerContent"
    next_button_selector: str = "a.btn-next-part"

    access_limit_texts: list[str] = field(
        default_factory=lambda: [
            "试读部分已看完",
            "非授权用户暂无法获得全文内容",
            "暂无法获得全文内容",
        ]
    )


@dataclass(slots=True)
class CaptureConfig:
    # 0 = 不主动限制章节数，由正常停止条件结束。
    max_chapters: int = 3
    overlap: int = 80
    scroll_wait_ms: int = 500
    bottom_tolerance: int = 5
    reader_ready_timeout_ms: int = 15000
    chapter_change_timeout_ms: int = 15000
    screenshot_retries: int = 4


@dataclass(slots=True)
class PaginationConfig:
    page_ratio: float = 297 / 210
    search_window: int = 180
    scan_step: int = 4
    band_height: int = 8
    analysis_width: int = 240
    min_page_ratio: float = 0.72


@dataclass(slots=True)
class PdfConfig:
    title: str = "Web Ebook Export"
    margin_mm: float = 10.0


@dataclass(slots=True)
class PathConfig:
    captures_dir: str = "output/captures"
    merged_dir: str = "output/merged"
    pages_dir: str = "output/pages"
    final_dir: str = "output/final"
    output_pdf_name: str = "ebook.pdf"


@dataclass(slots=True)
class AppConfig:
    browser: BrowserConfig
    reader: ReaderConfig
    capture: CaptureConfig
    pagination: PaginationConfig
    pdf: PdfConfig
    paths: PathConfig
    project_root: Path

    @classmethod
    def from_dict(
        cls,
        data: dict[str, Any],
        *,
        project_root: Path,
    ) -> "AppConfig":
        config = cls(
            browser=BrowserConfig(
                **_as_dict(data, "browser")
            ),
            reader=ReaderConfig(
                **_as_dict(data, "reader")
            ),
            capture=CaptureConfig(
                **_as_dict(data, "capture")
            ),
            pagination=PaginationConfig(
                **_as_dict(data, "pagination")
            ),
            pdf=PdfConfig(
                **_as_dict(data, "pdf")
            ),
            paths=PathConfig(
                **_as_dict(data, "paths")
            ),
            project_root=project_root,
        )

        config.validate()
        return config

    def validate(self) -> None:
        if not self.reader.reader_selector:
            raise ValueError(
                "reader_selector 不能为空。"
            )

        if not self.reader.next_button_selector:
            raise ValueError(
                "next_button_selector 不能为空。"
            )

        if self.capture.max_chapters < 0:
            raise ValueError(
                "max_chapters 不能小于 0。"
            )

        if self.capture.overlap < 0:
            raise ValueError(
                "overlap 不能小于 0。"
            )

        if self.capture.scroll_wait_ms < 0:
            raise ValueError(
                "scroll_wait_ms 不能小于 0。"
            )

        if self.capture.bottom_tolerance < 0:
            raise ValueError(
                "bottom_tolerance 不能小于 0。"
            )

        if self.capture.screenshot_retries <= 0:
            raise ValueError(
                "screenshot_retries 必须大于 0。"
            )

        if self.pagination.page_ratio <= 0:
            raise ValueError(
                "page_ratio 必须大于 0。"
            )

        if not (
            0
            < self.pagination.min_page_ratio
            <= 1
        ):
            raise ValueError(
                "min_page_ratio 必须位于 (0, 1]。"
            )

        if self.pdf.margin_mm < 0:
            raise ValueError(
                "margin_mm 不能小于 0。"
            )

        if not self.paths.output_pdf_name.lower().endswith(
            ".pdf"
        ):
            raise ValueError(
                "output_pdf_name 必须以 .pdf 结尾。"
            )

    def resolve_path(
        self,
        value: str,
    ) -> Path:
        path = Path(value)

        if path.is_absolute():
            return path

        return (
            self.project_root
            / path
        ).resolve()

    @property
    def profile_dir(self) -> Path:
        return self.resolve_path(
            self.browser.profile_dir
        )

    @property
    def captures_dir(self) -> Path:
        return self.resolve_path(
            self.paths.captures_dir
        )

    @property
    def merged_dir(self) -> Path:
        return self.resolve_path(
            self.paths.merged_dir
        )

    @property
    def pages_dir(self) -> Path:
        return self.resolve_path(
            self.paths.pages_dir
        )

    @property
    def final_dir(self) -> Path:
        return self.resolve_path(
            self.paths.final_dir
        )

    @property
    def output_pdf(self) -> Path:
        return (
            self.final_dir
            / self.paths.output_pdf_name
        )


def load_config(
    config_path: str | Path | None = None,
) -> AppConfig:
    """
    读取配置文件。

    默认优先使用当前工作目录中的 config.json。
    """
    if config_path is None:
        path = default_config_path()
    else:
        path = Path(config_path)

        if not path.is_absolute():
            path = (
                Path.cwd()
                / path
            )

        path = path.resolve()

    if not path.exists():
        raise FileNotFoundError(
            f"找不到配置文件：{path}"
        )

    raw = json.loads(
        path.read_text(
            encoding="utf-8"
        )
    )

    if not isinstance(
        raw,
        dict,
    ):
        raise TypeError(
            "config.json 顶层必须是 JSON 对象。"
        )

    return AppConfig.from_dict(
        raw,
        project_root=path.parent,
    )
