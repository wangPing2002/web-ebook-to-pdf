from playwright.sync_api import sync_playwright

from web_ebook_to_pdf.browser import launch_browser
from web_ebook_to_pdf.capture import capture_chapters
from web_ebook_to_pdf.config import load_config


def main() -> None:
    config = load_config()

    # 当前只是验收 capture.py，
    # 所以强制只采集 1 个章节。
    # 这里只修改内存中的配置，不会改 config.json。
    config.capture.max_chapters = 1

    with sync_playwright() as playwright:
        session = launch_browser(
            playwright,
            config,
        )

        print()
        print("=" * 60)
        print("capture.py 模块测试")
        print("=" * 60)

        print(
            "请在 Edge 中打开一个当前有权访问的正文章节。"
        )

        input(
            "\n准备好后按 Enter 开始采集 1 个章节..."
        )

        results = capture_chapters(
            session.page,
            config,
        )

        print()
        print(
            f"测试完成，共得到 {len(results)} 个章节结果。"
        )

        if results:
            result = results[0]

            print(
                "章节目录：",
                result.chapter_dir,
            )

            print(
                "positions.json：",
                result.metadata_path,
            )

            print(
                "截图数量：",
                result.screenshot_count,
            )

        input(
            "\n检查 output/captures 后按 Enter 关闭浏览器..."
        )

        session.close()


if __name__ == "__main__":
    main()
