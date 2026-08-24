from web_ebook_to_pdf.config import load_config
from web_ebook_to_pdf.pdf_builder import build_pdf


def main() -> None:
    config = load_config()

    print()
    print("=" * 60)
    print("pdf_builder.py 模块测试")
    print("=" * 60)

    print(
        "输入目录：",
        config.pages_dir,
    )

    print(
        "输出 PDF：",
        config.output_pdf,
    )

    result = build_pdf(
        config
    )

    print()
    print(
        "测试完成。"
    )

    print(
        "总页数：",
        result.page_count,
    )

    print(
        "文件：",
        result.output_path,
    )


if __name__ == "__main__":
    main()
