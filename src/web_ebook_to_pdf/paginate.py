from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageStat

from web_ebook_to_pdf.config import AppConfig


@dataclass(slots=True)
class PageImageResult:
    chapter_number: int
    page_number: int
    output_path: Path
    width: int
    height: int
    start_y: int
    end_y: int


@dataclass(slots=True)
class ChapterPaginationResult:
    chapter_number: int
    source_path: Path
    output_dir: Path
    page_count: int
    pages: list[PageImageResult]


def chapter_number_from_image(
    image_path: Path,
) -> int:
    """
    从 chapter_001.png 提取章节编号 1。
    """

    prefix = "chapter_"

    if not image_path.stem.startswith(
        prefix
    ):
        raise ValueError(
            f"非法章节长图文件名：{image_path.name}"
        )

    suffix = image_path.stem[
        len(prefix):
    ]

    if not suffix.isdigit():
        raise ValueError(
            f"章节长图缺少数字编号：{image_path.name}"
        )

    return int(
        suffix
    )


def find_chapter_images(
    merged_dir: Path,
) -> list[Path]:
    """
    自动发现 output/merged 下的 chapter_*.png，
    并按章节数字顺序排列。
    """

    if not merged_dir.exists():
        raise FileNotFoundError(
            f"找不到章节长图目录：{merged_dir}"
        )

    candidates = [
        path
        for path in merged_dir.glob(
            "chapter_*.png"
        )
        if path.is_file()
    ]

    numbered: list[
        tuple[
            int,
            Path,
        ]
    ] = []

    for path in candidates:
        try:
            number = chapter_number_from_image(
                path
            )
        except ValueError:
            continue

        numbered.append(
            (
                number,
                path,
            )
        )

    numbered.sort(
        key=lambda item: item[0]
    )

    return [
        path
        for _, path in numbered
    ]


def cut_score(
    gray_image: Image.Image,
    y: int,
    band_height: int,
) -> float:
    """
    给某个候选切点打分。

    分数越高：
        该位置越接近空白区域，
        越适合作为分页切点。

    评分依据：
    1. 平均灰度越高（越白）越好；
    2. 深色像素占比越低越好。
    """

    half_band = max(
        1,
        band_height // 2,
    )

    top = max(
        0,
        y - half_band,
    )

    bottom = min(
        gray_image.height,
        y + half_band,
    )

    if bottom <= top:
        return float(
            "-inf"
        )

    band = gray_image.crop(
        (
            0,
            top,
            gray_image.width,
            bottom,
        )
    )

    try:
        mean_gray = float(
            ImageStat.Stat(
                band
            ).mean[0]
        )

        histogram = band.histogram()

        # 0~219 视为“较深色”像素。
        dark_pixels = sum(
            histogram[:220]
        )

        total_pixels = (
            band.width
            * band.height
        )

        if total_pixels <= 0:
            return float(
                "-inf"
            )

        dark_ratio = (
            dark_pixels
            / total_pixels
        )

        return (
            mean_gray
            - dark_ratio * 120
        )

    finally:
        band.close()


def find_best_cut(
    gray_image: Image.Image,
    *,
    page_start: int,
    ideal_cut: int,
    target_page_height: int,
    search_window: int,
    scan_step: int,
    band_height: int,
    min_page_ratio: float,
) -> int:
    """
    在理想切点附近寻找最接近空白的分页位置。

    这样比固定每隔 N 像素切一刀更不容易把一行文字切断。
    """

    image_height = (
        gray_image.height
    )

    minimum_cut = int(
        page_start
        + target_page_height
        * min_page_ratio
    )

    search_start = max(
        minimum_cut,
        ideal_cut - search_window,
    )

    search_end = min(
        image_height,
        ideal_cut + search_window,
    )

    if search_end <= search_start:
        return min(
            ideal_cut,
            image_height,
        )

    best_y = min(
        ideal_cut,
        image_height,
    )

    best_score = float(
        "-inf"
    )

    for y in range(
        search_start,
        search_end + 1,
        max(
            1,
            scan_step,
        ),
    ):
        score = cut_score(
            gray_image,
            y,
            band_height,
        )

        if score > best_score:
            best_score = score
            best_y = y

    return best_y


def clear_old_pages(
    chapter_output_dir: Path,
) -> None:
    """
    清理当前章节上一次分页生成的 page_*.png。
    """

    chapter_output_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    for page_path in chapter_output_dir.glob(
        "page_*.png"
    ):
        page_path.unlink()


def paginate_one_chapter(
    image_path: Path,
    config: AppConfig,
) -> ChapterPaginationResult:
    """
    将一个章节长图切成多张接近 A4 比例的页面图片。

    输入：
        output/merged/chapter_001.png

    输出：
        output/pages/chapter_001/
            page_001.png
            page_002.png
            ...
    """

    if not image_path.exists():
        raise FileNotFoundError(
            f"章节长图不存在：{image_path}"
        )

    chapter_number = (
        chapter_number_from_image(
            image_path
        )
    )

    chapter_output_dir = (
        config.pages_dir
        / f"chapter_{chapter_number:03d}"
    )

    clear_old_pages(
        chapter_output_dir
    )

    with Image.open(
        image_path
    ) as source:
        image = source.convert(
            "RGB"
        )

    width = image.width
    height = image.height

    if width <= 0 or height <= 0:
        image.close()
        raise RuntimeError(
            f"章节长图尺寸异常：{image_path}"
        )

    target_page_height = max(
        1,
        round(
            width
            * config.pagination.page_ratio
        ),
    )

    print()
    print("=" * 60)
    print(
        f"开始分页：{image_path.name}"
    )
    print("=" * 60)

    print(
        "长图尺寸：",
        width,
        "×",
        height,
    )

    print(
        "目标页高：",
        target_page_height,
        "px",
    )

    # --------------------------------------------------------
    # 分析图只缩小宽度，不改变高度。
    #
    # 因此 y 坐标和原图完全一致，
    # 但扫描空白区域会快很多。
    # --------------------------------------------------------

    analysis_width = min(
        config.pagination.analysis_width,
        width,
    )

    gray_image = (
        image
        .convert("L")
        .resize(
            (
                analysis_width,
                height,
            )
        )
    )

    pages: list[
        PageImageResult
    ] = []

    page_start = 0
    page_number = 1

    try:
        while page_start < height:
            remaining_height = (
                height
                - page_start
            )

            # 最后一页直接保留所有剩余内容。
            if (
                remaining_height
                <= target_page_height
            ):
                page_end = height

            else:
                ideal_cut = (
                    page_start
                    + target_page_height
                )

                page_end = find_best_cut(
                    gray_image,
                    page_start=page_start,
                    ideal_cut=ideal_cut,
                    target_page_height=target_page_height,
                    search_window=(
                        config.pagination.search_window
                    ),
                    scan_step=(
                        config.pagination.scan_step
                    ),
                    band_height=(
                        config.pagination.band_height
                    ),
                    min_page_ratio=(
                        config.pagination.min_page_ratio
                    ),
                )

                # 极端情况下避免死循环。
                if page_end <= page_start:
                    page_end = min(
                        page_start
                        + target_page_height,
                        height,
                    )

            page_image = image.crop(
                (
                    0,
                    page_start,
                    width,
                    page_end,
                )
            )

            page_path = (
                chapter_output_dir
                / f"page_{page_number:03d}.png"
            )

            page_image.save(
                page_path
            )

            page_height = (
                page_end
                - page_start
            )

            pages.append(
                PageImageResult(
                    chapter_number=chapter_number,
                    page_number=page_number,
                    output_path=page_path,
                    width=page_image.width,
                    height=page_image.height,
                    start_y=page_start,
                    end_y=page_end,
                )
            )

            print(
                f"第 {page_number:03d} 页："
                f"y={page_start} -> {page_end}，"
                f"高度={page_height}px"
            )

            page_image.close()

            page_start = page_end
            page_number += 1

    finally:
        gray_image.close()
        image.close()

    print()
    print(
        f"分页完成，共 {len(pages)} 页。"
    )

    return ChapterPaginationResult(
        chapter_number=chapter_number,
        source_path=image_path,
        output_dir=chapter_output_dir,
        page_count=len(
            pages
        ),
        pages=pages,
    )


def paginate_all_chapters(
    config: AppConfig,
) -> list[ChapterPaginationResult]:
    """
    批量分页 output/merged 中的全部章节长图。
    """

    chapter_images = find_chapter_images(
        config.merged_dir
    )

    if not chapter_images:
        raise RuntimeError(
            "没有找到任何 chapter_*.png 章节长图。"
        )

    config.pages_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    print()
    print("=" * 60)
    print("批量智能分页")
    print("=" * 60)

    print(
        "发现章节数：",
        len(chapter_images),
    )

    results: list[
        ChapterPaginationResult
    ] = []

    total_pages = 0

    for image_path in chapter_images:
        result = paginate_one_chapter(
            image_path,
            config,
        )

        results.append(
            result
        )

        total_pages += (
            result.page_count
        )

    print()
    print("=" * 60)
    print("全部章节分页完成")
    print("=" * 60)

    print(
        "章节数：",
        len(results),
    )

    print(
        "总页数：",
        total_pages,
    )

    print(
        "输出目录：",
        config.pages_dir,
    )

    return results
