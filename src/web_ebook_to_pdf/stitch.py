from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from PIL import Image

from web_ebook_to_pdf.config import AppConfig


@dataclass(slots=True)
class StitchResult:
    chapter_number: int
    chapter_dir: Path
    output_path: Path
    screenshot_count: int
    output_width: int
    output_height: int


def _load_metadata(
    chapter_dir: Path,
) -> dict[str, Any]:
    """
    读取章节的 positions.json。
    """

    metadata_path = (
        chapter_dir
        / "positions.json"
    )

    if not metadata_path.exists():
        raise FileNotFoundError(
            f"找不到 positions.json：{metadata_path}"
        )

    raw = json.loads(
        metadata_path.read_text(
            encoding="utf-8"
        )
    )

    if not isinstance(
        raw,
        dict,
    ):
        raise TypeError(
            f"{metadata_path} 顶层必须是 JSON 对象。"
        )

    return raw


def _read_int(
    data: dict[str, Any],
    key: str,
) -> int:
    """
    从 metadata 中安全读取整数配置。
    """

    value = data.get(
        key
    )

    if not isinstance(
        value,
        int,
    ):
        raise TypeError(
            f'positions.json 中 "{key}" 必须是整数。'
        )

    return value


def _load_screenshot_records(
    metadata: dict[str, Any],
) -> list[tuple[str, int]]:
    """
    将 screenshots 记录转换为：
        [
            ("screen_001.png", 0),
            ("screen_002.png", 793),
            ...
        ]
    """

    raw_records = metadata.get(
        "screenshots"
    )

    if not isinstance(
        raw_records,
        list,
    ):
        raise TypeError(
            'positions.json 中 "screenshots" 必须是数组。'
        )

    records: list[
        tuple[
            str,
            int,
        ]
    ] = []

    for index, raw_record in enumerate(
        raw_records,
        start=1,
    ):
        if not isinstance(
            raw_record,
            dict,
        ):
            raise TypeError(
                f"第 {index} 条 screenshots 记录必须是对象。"
            )

        file_name = raw_record.get(
            "file"
        )

        scroll_top = raw_record.get(
            "scrollTop"
        )

        if not isinstance(
            file_name,
            str,
        ):
            raise TypeError(
                f"第 {index} 条记录的 file 必须是字符串。"
            )

        if not isinstance(
            scroll_top,
            int,
        ):
            raise TypeError(
                f"第 {index} 条记录的 scrollTop 必须是整数。"
            )

        records.append(
            (
                file_name,
                scroll_top,
            )
        )

    if not records:
        raise RuntimeError(
            "positions.json 中没有截图记录。"
        )

    return records


def chapter_number_from_name(
    chapter_dir: Path,
) -> int:
    """
    从 chapter_001 提取 1。
    """

    prefix = "chapter_"

    if not chapter_dir.name.startswith(
        prefix
    ):
        raise ValueError(
            f"非法章节目录名：{chapter_dir.name}"
        )

    suffix = chapter_dir.name[
        len(prefix):
    ]

    if not suffix.isdigit():
        raise ValueError(
            f"章节目录缺少数字编号：{chapter_dir.name}"
        )

    return int(
        suffix
    )


def stitch_one_chapter(
    chapter_dir: Path,
    output_path: Path,
) -> StitchResult:
    """
    将一个章节的滚动截图去重并拼成长图。

    去重不使用固定裁剪高度，
    而是根据每张截图的真实 scrollTop 差值计算。
    """

    if not chapter_dir.exists():
        raise FileNotFoundError(
            f"章节目录不存在：{chapter_dir}"
        )

    metadata = _load_metadata(
        chapter_dir
    )

    client_height = _read_int(
        metadata,
        "clientHeight",
    )

    if client_height <= 0:
        raise ValueError(
            "clientHeight 必须大于 0。"
        )

    records = _load_screenshot_records(
        metadata
    )

    pieces: list[
        Image.Image
    ] = []

    previous_position: int | None = None

    print()
    print("=" * 60)
    print(
        f"开始拼接：{chapter_dir.name}"
    )
    print("=" * 60)

    print(
        "clientHeight：",
        client_height,
    )

    print(
        "截图数量：",
        len(records),
    )

    try:
        for index, (
            file_name,
            current_position,
        ) in enumerate(
            records,
            start=1,
        ):
            image_path = (
                chapter_dir
                / file_name
            )

            if not image_path.exists():
                raise FileNotFoundError(
                    f"截图不存在：{image_path}"
                )

            with Image.open(
                image_path
            ) as source:
                image = source.convert(
                    "RGB"
                )

            print()
            print(
                f"第 {index:03d} 张：{file_name}"
            )

            print(
                "scrollTop：",
                current_position,
            )

            # ------------------------------------------------
            # 第一张完整保留
            # ------------------------------------------------

            if previous_position is None:
                pieces.append(
                    image.copy()
                )

                previous_position = (
                    current_position
                )

                print(
                    "第一张完整保留。"
                )

                image.close()
                continue

            # ------------------------------------------------
            # 真实新增滚动距离
            # ------------------------------------------------

            delta_css = (
                current_position
                - previous_position
            )

            print(
                "相对上一张移动：",
                delta_css,
                "CSS px",
            )

            if delta_css <= 0:
                print(
                    "没有新增内容，跳过。"
                )

                previous_position = (
                    current_position
                )

                image.close()
                continue

            # ------------------------------------------------
            # CSS 像素和截图真实像素可能不完全相同
            # ------------------------------------------------

            scale_y = (
                image.height
                / client_height
            )

            overlap_css = max(
                0,
                client_height
                - delta_css,
            )

            overlap_pixels = round(
                overlap_css
                * scale_y
            )

            overlap_pixels = min(
                max(
                    0,
                    overlap_pixels,
                ),
                image.height,
            )

            print(
                "重复区域：",
                overlap_css,
                "CSS px",
            )

            print(
                "裁掉顶部：",
                overlap_pixels,
                "image px",
            )

            if overlap_pixels >= image.height:
                print(
                    "整张图片都是重复内容，跳过。"
                )

                previous_position = (
                    current_position
                )

                image.close()
                continue

            cropped = image.crop(
                (
                    0,
                    overlap_pixels,
                    image.width,
                    image.height,
                )
            )

            pieces.append(
                cropped.copy()
            )

            print(
                "保留新增高度：",
                cropped.height,
                "px",
            )

            cropped.close()
            image.close()

            previous_position = (
                current_position
            )

        if not pieces:
            raise RuntimeError(
                f"{chapter_dir.name} 没有可拼接内容。"
            )

        canvas_width = max(
            piece.width
            for piece in pieces
        )

        canvas_height = sum(
            piece.height
            for piece in pieces
        )

        output_path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        merged = Image.new(
            "RGB",
            (
                canvas_width,
                canvas_height,
            ),
            "white",
        )

        try:
            y = 0

            for piece in pieces:
                x = (
                    canvas_width
                    - piece.width
                ) // 2

                merged.paste(
                    piece,
                    (
                        x,
                        y,
                    ),
                )

                y += piece.height

            merged.save(
                output_path
            )

        finally:
            merged.close()

        chapter_number = (
            chapter_number_from_name(
                chapter_dir
            )
        )

        print()
        print(
            "拼接完成：",
            output_path,
        )

        print(
            "长图尺寸：",
            canvas_width,
            "×",
            canvas_height,
        )

        return StitchResult(
            chapter_number=chapter_number,
            chapter_dir=chapter_dir,
            output_path=output_path,
            screenshot_count=len(
                records
            ),
            output_width=canvas_width,
            output_height=canvas_height,
        )

    finally:
        for piece in pieces:
            piece.close()


def find_chapter_dirs(
    captures_dir: Path,
) -> list[Path]:
    """
    自动发现 output/captures 下所有 chapter_xxx 目录，
    并按数字顺序排列。
    """

    if not captures_dir.exists():
        raise FileNotFoundError(
            f"找不到采集目录：{captures_dir}"
        )

    chapter_dirs = [
        path
        for path in captures_dir.iterdir()
        if (
            path.is_dir()
            and path.name.startswith(
                "chapter_"
            )
        )
    ]

    valid_dirs: list[
        tuple[
            int,
            Path,
        ]
    ] = []

    for chapter_dir in chapter_dirs:
        try:
            number = (
                chapter_number_from_name(
                    chapter_dir
                )
            )
        except ValueError:
            continue

        valid_dirs.append(
            (
                number,
                chapter_dir,
            )
        )

    valid_dirs.sort(
        key=lambda item: item[0]
    )

    return [
        path
        for _, path in valid_dirs
    ]


def stitch_all_chapters(
    config: AppConfig,
) -> list[StitchResult]:
    """
    批量处理 output/captures 中的所有章节。

    输出：
        output/merged/
            chapter_001.png
            chapter_002.png
            ...
    """

    chapter_dirs = find_chapter_dirs(
        config.captures_dir
    )

    if not chapter_dirs:
        raise RuntimeError(
            "没有找到任何 chapter_xxx 采集目录。"
        )

    config.merged_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    print()
    print("=" * 60)
    print("批量章节拼接")
    print("=" * 60)

    print(
        "发现章节数：",
        len(chapter_dirs),
    )

    results: list[
        StitchResult
    ] = []

    for chapter_dir in chapter_dirs:
        output_path = (
            config.merged_dir
            / f"{chapter_dir.name}.png"
        )

        result = stitch_one_chapter(
            chapter_dir,
            output_path,
        )

        results.append(
            result
        )

    print()
    print("=" * 60)
    print("全部章节拼接完成")
    print("=" * 60)

    print(
        "成功章节数：",
        len(results),
    )

    print(
        "输出目录：",
        config.merged_dir,
    )

    return results
