from web_ebook_to_pdf.config import load_config
from web_ebook_to_pdf.paginate import paginate_all_chapters


def main() -> None:
    config = load_config()

    print()
    print("=" * 60)
    print("paginate.py 模块测试")
    print("=" * 60)

    print(
        "输入目录：",
        config.merged_dir,
    )

    print(
        "输出目录：",
        config.pages_dir,
    )

    results = paginate_all_chapters(
        config
    )

    total_pages = sum(
        result.page_count
        for result in results
    )

    print()
    print(
        f"测试完成，共处理 {len(results)} 个章节，"
        f"生成 {total_pages} 页。"
    )

    for result in results:
        print(
            f"chapter_{result.chapter_number:03d}: "
            f"{result.page_count} 页"
        )


if __name__ == "__main__":
    main()
