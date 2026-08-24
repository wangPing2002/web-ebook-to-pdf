from playwright.sync_api import sync_playwright

from web_ebook_to_pdf.browser import (
    AccessLimitReached,
    access_limit_message,
    launch_browser,
    reset_reader_to_top,
)
from web_ebook_to_pdf.config import load_config


def main() -> None:
    config = load_config()

    with sync_playwright() as playwright:
        session = launch_browser(
            playwright,
            config,
        )

        page = session.page

        print()
        print("=" * 60)
        print("browser.py 模块测试")
        print("=" * 60)

        print(
            "Edge 已启动。"
        )

        print(
            "请在浏览器中打开有权访问的电子书页面。"
        )

        input(
            "\n准备好后按 Enter 检查 reader..."
        )

        message = access_limit_message(
            page,
            config,
        )

        if message is not None:
            print(
                f"检测到访问限制：{message}"
            )
            session.close()
            return

        try:
            reader = reset_reader_to_top(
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

            print()
            print("reader 检测成功：")
            print(metrics)

        except AccessLimitReached as exc:
            print(exc)

        finally:
            input(
                "\n按 Enter 关闭浏览器..."
            )
            session.close()


if __name__ == "__main__":
    main()
