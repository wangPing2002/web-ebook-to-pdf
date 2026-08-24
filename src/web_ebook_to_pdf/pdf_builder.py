from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from PIL import Image
from reportlab.lib.pagesizes import A4  # type: ignore[import-untyped]
from reportlab.lib.units import mm  # type: ignore[import-untyped]
from reportlab.lib.utils import ImageReader  # type: ignore[import-untyped]
from reportlab.pdfgen import canvas  # type: ignore[import-untyped]

from web_ebook_to_pdf.config import AppConfig


@dataclass(slots=True)
class PdfBuildResult:
    output_path: Path
    page_count: int
    file_size_bytes: int
    scale: float


def _numeric_suffix(
    path: Path,
) -> int:
    """
    从：
        chapter_001
        page_002.png

    中提取末尾数字，用于自然排序。
    """

    match = re.search(
        r"(\d+)(?:\.[^.]+)?$",
        path.name,
    )

    if match is None:
        return 0

    return int(
        match.group(1)
    )


def collect_page_images(
    pages_dir: Path,
) -> list[Path]:
    """
    按章节和页码顺序收集所有分页图片。

    顺序示例：
        chapter_001/page_001.png
        chapter_001/page_002.png
        ...
        chapter_002/page_001.png
    """

    if not pages_dir.exists():
        raise FileNotFoundError(
            f"找不到分页目录：{pages_dir}"
        )

    chapter_dirs = sorted(
        (
            path
            for path in pages_dir.iterdir()
            if (
                path.is_dir()
                and path.name.startswith(
                    "chapter_"
                )
            )
        ),
        key=_numeric_suffix,
    )

    if not chapter_dirs:
        raise RuntimeError(
            "没有找到 chapter_xxx 分页目录。"
        )

    page_paths: list[Path] = []

    for chapter_dir in chapter_dirs:
        chapter_pages = sorted(
            chapter_dir.glob(
                "page_*.png"
            ),
            key=_numeric_suffix,
        )

        if not chapter_pages:
            print(
                f"警告：{chapter_dir.name} 中没有 page_*.png"
            )
            continue

        page_paths.extend(
            chapter_pages
        )

    if not page_paths:
        raise RuntimeError(
            "没有找到任何可加入 PDF 的分页图片。"
        )

    return page_paths


def read_image_sizes(
    page_paths: list[Path],
) -> list[tuple[Path, int, int]]:
    """
    读取每张分页图片的像素尺寸。
    """

    result: list[
        tuple[
            Path,
            int,
            int,
        ]
    ] = []

    for page_path in page_paths:
        with Image.open(
            page_path
        ) as image:
            width = int(
                image.width
            )
            height = int(
                image.height
            )

        if width <= 0 or height <= 0:
            raise RuntimeError(
                f"图片尺寸异常：{page_path}"
            )

        result.append(
            (
                page_path,
                width,
                height,
            )
        )

    return result


def calculate_uniform_scale(
    page_info: list[
        tuple[
            Path,
            int,
            int,
        ]
    ],
    margin_mm: float,
) -> float:
    """
    为整本 PDF 使用统一 px -> pt 缩放比例。

    这样可以避免：
        某页字体很大
        下一页字体突然变小

    同时保证所有图片完整落在 A4 页面内部。
    """

    if not page_info:
        raise ValueError(
            "page_info 不能为空。"
        )

    if margin_mm < 0:
        raise ValueError(
            "margin_mm 不能小于 0。"
        )

    pdf_width, pdf_height = A4

    margin = (
        margin_mm
        * mm
    )

    usable_width = (
        pdf_width
        - 2 * margin
    )

    usable_height = (
        pdf_height
        - 2 * margin
    )

    if usable_width <= 0 or usable_height <= 0:
        raise ValueError(
            "PDF 页边距过大，已经没有可用页面区域。"
        )

    max_width = max(
        width
        for _, width, _ in page_info
    )

    max_height = max(
        height
        for _, _, height in page_info
    )

    width_scale = (
        usable_width
        / max_width
    )

    height_scale = (
        usable_height
        / max_height
    )

    scale = min(
        width_scale,
        height_scale,
    )

    if scale <= 0:
        raise RuntimeError(
            "计算得到的 PDF 缩放比例无效。"
        )

    return float(
        scale
    )


def build_pdf(
    config: AppConfig,
) -> PdfBuildResult:
    """
    将 output/pages 下的所有分页图片合并为 A4 PDF。

    输出：
        output/final/ebook.pdf
    """

    page_paths = collect_page_images(
        config.pages_dir
    )

    page_info = read_image_sizes(
        page_paths
    )

    scale = calculate_uniform_scale(
        page_info,
        config.pdf.margin_mm,
    )

    pdf_width, pdf_height = A4

    output_path = (
        config.output_pdf
    )

    output_path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    # 如果上一次生成过同名 PDF，直接覆盖。
    if output_path.exists():
        output_path.unlink()

    print()
    print("=" * 60)
    print("生成 A4 PDF")
    print("=" * 60)

    print(
        "图片页数：",
        len(page_info),
    )

    print(
        "统一缩放比例：",
        round(
            scale,
            4,
        ),
        "pt/px",
    )

    print(
        "输出文件：",
        output_path,
    )

    pdf = canvas.Canvas(
        str(
            output_path
        ),
        pagesize=A4,
        pageCompression=1,
    )

    pdf.setTitle(
        config.pdf.title
    )

    total_pages = len(
        page_info
    )

    try:
        for index, (
            page_path,
            image_width,
            image_height,
        ) in enumerate(
            page_info,
            start=1,
        ):
            draw_width = (
                image_width
                * scale
            )

            draw_height = (
                image_height
                * scale
            )

            # A4 页面中水平、垂直居中。
            x = (
                pdf_width
                - draw_width
            ) / 2

            y = (
                pdf_height
                - draw_height
            ) / 2

            image_reader = ImageReader(
                str(
                    page_path
                )
            )

            pdf.drawImage(
                image_reader,
                x,
                y,
                width=draw_width,
                height=draw_height,
                preserveAspectRatio=True,
                mask="auto",
            )

            pdf.showPage()

            print(
                f"[{index:03d}/{total_pages:03d}] "
                f"{page_path.parent.name}/"
                f"{page_path.name}"
            )

    finally:
        pdf.save()

    file_size_bytes = (
        output_path.stat().st_size
    )

    file_size_mb = (
        file_size_bytes
        / 1024
        / 1024
    )

    print()
    print("=" * 60)
    print("PDF 生成完成")
    print("=" * 60)

    print(
        "总页数：",
        total_pages,
    )

    print(
        "文件大小：",
        f"{file_size_mb:.2f} MB",
    )

    print(
        "PDF：",
        output_path,
    )

    return PdfBuildResult(
        output_path=output_path,
        page_count=total_pages,
        file_size_bytes=file_size_bytes,
        scale=scale,
    )
