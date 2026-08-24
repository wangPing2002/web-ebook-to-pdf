from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha1
from time import monotonic

from playwright.sync_api import (
    BrowserContext,
    Error as PlaywrightError,
    Locator,
    Page,
    Playwright,
)

from web_ebook_to_pdf.config import AppConfig


class AccessLimitReached(RuntimeError):
    """
    当前页面已经进入试读结束 / 无全文权限状态。

    这是正常停止条件，不用于绕过网站访问控制。
    """


@dataclass(slots=True)
class BrowserSession:
    context: BrowserContext
    page: Page

    def close(self) -> None:
        self.context.close()


def launch_browser(
    playwright: Playwright,
    config: AppConfig,
) -> BrowserSession:
    """
    使用本机 Microsoft Edge 启动持久化浏览器会话。

    reader_profile 会保存正常登录后的 Cookie / 会话信息，
    但程序不会绕过登录、付费墙或其它访问限制。
    """

    config.profile_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    context = playwright.chromium.launch_persistent_context(
        user_data_dir=str(
            config.profile_dir
        ),
        channel=config.browser.channel,
        headless=config.browser.headless,
        viewport={
            "width": config.browser.viewport_width,
            "height": config.browser.viewport_height,
        },
    )

    if context.pages:
        page = context.pages[0]
    else:
        page = context.new_page()

    return BrowserSession(
        context=context,
        page=page,
    )


def access_limit_message(
    page: Page,
    config: AppConfig,
) -> str | None:
    """
    检查当前页面是否出现“试读结束 / 无全文权限”等提示。

    找到时返回具体提示文字；
    没找到时返回 None。
    """

    for text in config.reader.access_limit_texts:
        try:
            locator = page.get_by_text(
                text,
                exact=False,
            )

            if (
                locator.count() > 0
                and locator.first.is_visible()
            ):
                return text

        except PlaywrightError:
            # 页面导航 / DOM 重建期间，元素查询可能暂时失败。
            continue

    return None


def raise_if_access_limited(
    page: Page,
    config: AppConfig,
) -> None:
    message = access_limit_message(
        page,
        config,
    )

    if message is not None:
        raise AccessLimitReached(
            f"检测到访问限制提示：{message}"
        )


def hide_reader_scrollbar(
    page: Page,
    config: AppConfig,
) -> None:
    """
    只隐藏 reader 的滚动条外观，不禁用程序化滚动。
    页面发生导航后需要重新注入。
    """

    page.evaluate(
        """
        ({ selector, styleId }) => {
            if (document.getElementById(styleId)) {
                return;
            }

            const style = document.createElement("style");
            style.id = styleId;

            style.textContent = `
                ${selector} {
                    scrollbar-width: none !important;
                }

                ${selector}::-webkit-scrollbar {
                    width: 0 !important;
                    height: 0 !important;
                    display: none !important;
                }
            `;

            const target =
                document.head
                || document.documentElement;

            target.appendChild(style);
        }
        """,
        {
            "selector": config.reader.reader_selector,
            "styleId": "ebook-hide-reader-scrollbar",
        },
    )


def wait_for_reader_ready(
    page: Page,
    config: AppConfig,
    *,
    stable_checks: int = 2,
) -> Locator:
    """
    等待 reader 存在、可见、尺寸有效，并且 scrollHeight 连续稳定。

    仅 wait_for(state="visible") 不够：
    某些动态页面会先出现临时 reader，然后重新替换 DOM。
    """

    timeout_ms = (
        config.capture.reader_ready_timeout_ms
    )

    deadline = (
        monotonic()
        + timeout_ms / 1000
    )

    last_scroll_height: int | None = None
    stable_count = 0

    while monotonic() < deadline:
        raise_if_access_limited(
            page,
            config,
        )

        try:
            reader = page.locator(
                config.reader.reader_selector
            )

            if reader.count() == 0:
                page.wait_for_timeout(250)
                continue

            if not reader.is_visible():
                page.wait_for_timeout(250)
                continue

            metrics = reader.evaluate(
                """
                el => ({
                    scrollHeight: el.scrollHeight,
                    clientHeight: el.clientHeight,
                    clientWidth: el.clientWidth
                })
                """
            )

            scroll_height = int(
                metrics["scrollHeight"]
            )

            client_height = int(
                metrics["clientHeight"]
            )

            client_width = int(
                metrics["clientWidth"]
            )

            if (
                scroll_height <= 0
                or client_height <= 0
                or client_width <= 0
            ):
                last_scroll_height = None
                stable_count = 0
                page.wait_for_timeout(250)
                continue

            if (
                scroll_height
                == last_scroll_height
            ):
                stable_count += 1
            else:
                last_scroll_height = (
                    scroll_height
                )
                stable_count = 0

            if stable_count >= stable_checks:
                # 返回前重新创建 Locator，
                # 减少持有旧 DOM 引用的风险。
                return page.locator(
                    config.reader.reader_selector
                )

        except PlaywrightError:
            last_scroll_height = None
            stable_count = 0

        page.wait_for_timeout(250)

    raise RuntimeError(
        "等待 reader 稳定超时："
        f"{timeout_ms} ms"
    )


def reset_reader_to_top(
    page: Page,
    config: AppConfig,
) -> Locator:
    """
    等待 reader 稳定，并把滚动位置重置到顶部。
    """

    reader = wait_for_reader_ready(
        page,
        config,
    )

    hide_reader_scrollbar(
        page,
        config,
    )

    reader = page.locator(
        config.reader.reader_selector
    )

    reader.evaluate(
        "el => { el.scrollTop = 0; }"
    )

    page.wait_for_timeout(250)

    return page.locator(
        config.reader.reader_selector
    )


def reader_screenshot_bytes(
    page: Page,
    config: AppConfig,
) -> bytes:
    """
    获取 reader PNG 截图 bytes。

    这里主要用于章节视觉指纹。
    正式正文截图逻辑之后会放在 capture.py。
    """

    last_error: Exception | None = None

    for attempt in range(
        1,
        config.capture.screenshot_retries + 1,
    ):
        try:
            reader = wait_for_reader_ready(
                page,
                config,
            )

            hide_reader_scrollbar(
                page,
                config,
            )

            reader = page.locator(
                config.reader.reader_selector
            )

            return reader.screenshot()

        except (
            PlaywrightError,
            RuntimeError,
        ) as exc:
            last_error = exc

            if (
                attempt
                < config.capture.screenshot_retries
            ):
                page.wait_for_timeout(400)

    raise RuntimeError(
        "多次尝试后仍无法截取 reader。"
        f"最后一次错误：{last_error}"
    )


def reader_fingerprint(
    page: Page,
    config: AppConfig,
) -> str:
    """
    使用章节顶部 reader 截图计算 SHA1 指纹。

    它只用于判断“点击下一章后正文是否真的发生变化”。
    """

    reset_reader_to_top(
        page,
        config,
    )

    image_bytes = reader_screenshot_bytes(
        page,
        config,
    )

    return sha1(
        image_bytes
    ).hexdigest()


def find_next_button(
    page: Page,
    config: AppConfig,
) -> Locator | None:
    """
    找到当前可见的“下一章节”按钮。

    没有按钮或按钮不可见时返回 None。
    """

    try:
        button = page.locator(
            config.reader.next_button_selector
        )

        if button.count() == 0:
            return None

        if not button.first.is_visible():
            return None

        return button.first

    except PlaywrightError:
        return None


def wait_for_chapter_change(
    page: Page,
    config: AppConfig,
    old_fingerprint: str,
) -> str:
    """
    等待点击“下一章节”后的正文真正变化。

    返回新章节指纹。

    如果出现访问限制：
        抛出 AccessLimitReached。

    如果超时：
        抛出 RuntimeError。
    """

    timeout_ms = (
        config.capture.chapter_change_timeout_ms
    )

    deadline = (
        monotonic()
        + timeout_ms / 1000
    )

    while monotonic() < deadline:
        raise_if_access_limited(
            page,
            config,
        )

        try:
            new_fingerprint = (
                reader_fingerprint(
                    page,
                    config,
                )
            )

            if (
                new_fingerprint
                != old_fingerprint
            ):
                return new_fingerprint

        except AccessLimitReached:
            raise

        except (
            PlaywrightError,
            RuntimeError,
        ):
            # 导航 / DOM 重建阶段继续等待。
            pass

        page.wait_for_timeout(350)

    raise RuntimeError(
        "等待新章节正文变化超时："
        f"{timeout_ms} ms"
    )


def go_to_next_chapter(
    page: Page,
    config: AppConfig,
) -> bool:
    """
    尝试进入下一章节。

    返回：
        True  -> 成功进入新章节
        False -> 当前没有可见的下一章节按钮

    访问受限时抛出 AccessLimitReached；
    页面长时间没有变化时抛出 RuntimeError。
    """

    raise_if_access_limited(
        page,
        config,
    )

    old_fingerprint = (
        reader_fingerprint(
            page,
            config,
        )
    )

    button = find_next_button(
        page,
        config,
    )

    if button is None:
        return False

    button.click(
        timeout=5000
    )

    # 给页面一次开始更新 DOM 的机会。
    page.wait_for_timeout(300)

    wait_for_chapter_change(
        page,
        config,
        old_fingerprint,
    )

    reset_reader_to_top(
        page,
        config,
    )

    return True
