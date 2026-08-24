from web_ebook_to_pdf.config import load_config
from web_ebook_to_pdf.stitch import stitch_all_chapters


def main() -> None:
    config = load_config()

    print()
    print("=" * 60)
    print("stitch.py 模块测试")
    print("=" * 60)

    print(
        "输入目录：",
        config.captures_dir,
    )

    print(
        "输出目录：",
        config.merged_dir,
    )

    results = stitch_all_chapters(
        config
    )

    print()
    print(
        f"测试完成，共拼接 {len(results)} 个章节。"
    )

    for result in results:
        print(
            f"chapter_{result.chapter_number:03d}: "
            f"{result.output_width} × "
            f"{result.output_height}"
        )


if __name__ == "__main__":
    main()
