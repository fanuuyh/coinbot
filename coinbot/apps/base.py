from __future__ import annotations

import logging
import re
import time
from contextlib import contextmanager
from typing import TYPE_CHECKING

from .. import safety
from ..ui import Node, Ui

if TYPE_CHECKING:
    from ..worker import Worker

AD = ("看广告得金币", "看广告赚金币", "看广告领金币")
AD_FEED = ("刷广告视频得金币", "刷广告视频赚金币", "刷广告视频领金币")
AD_ACTIONS = ("领福利", "去观看", "看广告", "去完成", "立即观看")
VIDEO = ("看视频赚金币", "看视频领金币", "看视频得金币", "连续看视频7天", "连续看视频30天")
DOUYIN_VIDEO = ("新人看视频赚金币", "专属看视频赚金币", "看视频赚专属金币")
CLAIM = ("立即领取", "领取", "领金币", "一键领取")
START_VIDEO = ("去看视频", "去观看", "去看", "去完成", "去着视频", "立即观看")
VIDEO_TIMER = re.compile(r"看(?:(\d+)分钟)?(?:(\d+)秒)?可领\d+(?:个)?金币")
AD_TIMER = re.compile(r"(\d+)\s*[s秒]后可?领(?:取)?(?:\d+金币|奖励|福利)?")
AD_FEED_PROGRESS = re.compile(r"(\d{1,2})[/／]50")
AD_FEED_COUNT_ID = "award_shopping_count_text_view"
RECEIPT = re.compile(r"(?:已领取|已获得|成功领取|恭喜获得)\D{0,5}\d+金币")
AD_DONE = re.compile(r"(?:已领取|已获得|成功领取|恭喜获得)\D{0,5}\d+金币|领取成功|已领取奖励|奖励已领取")
AD_ZERO_RECEIPT = re.compile(r"(?:已领取|已获得|成功领取|恭喜获得)0金币[。！!]?")
MIN_AD_COINS = 10
UPDATE_TITLE = re.compile(
    r"(?:(?:检测到|发现|已有|有)?新版(?:本)?(?:更新|发布|来了|可用|提示)?"
    r"|(?:应用|软件|版本)(?:更新|升级)|(?:更新|升级)(?:提醒|提示)|有可用更新)"
    r"(?:[:：]?[Vv]?\d+(?:[.．]\d+){1,5})?"
)
DEFER_UPDATE = {"暂不更新", "暂不升级", "稍后更新", "稍后再更新", "稍后升级", "以后再更新", "稍后再说", "下次再说"}
CONFIRM_UPDATE = {"立即更新", "马上更新", "现在更新", "更新", "立即升级", "马上升级", "立即下载", "前往更新"}
CLOSE_ICON = {"×", "✕", "✖", "✗", "x", "关闭", "关闭弹窗", "关闭更新提示"}
CLOSE_ID = {
    "close", "close_view", "close_button", "btn_close", "iv_close",
    "iv_update_close", "dialog_close", "popup_close", "close_icon", "close_img",
}
UNEXPECTED_CLOSE_LABELS = {"关闭弹窗", "close_view", "×", "✕", "✖", "✗"}
OCR_CLOSE_LABELS = {"×", "✕", "✖", "✗", "x"}
PROTECTED_DIALOG_LABELS = {
    "任务完成奖励", "恭喜获得看视频奖励", "开宝箱奖励", "明日签到可领",
    "瓜分百亿金币", "爪分百亿金币",
}
CHECKIN_CLAIM = {
    "立即领取", "立即签到", "领取奖励", "立即领取奖励", "领取签到奖励", "签到领奖励", "签到领金币",
    "点击签到", "立即签到领金币",
}
CHECKIN_AMOUNT_BUTTON = re.compile(r"立即签到领[¥￥]?\d+(?:金币)?|签到最高领\d+(?:[.．·]\d+)?元")
INLINE_CHECKIN_TITLES = (
    "新人7天签到", "新人签到领金币", "签到30天", "签到领金币",
    "今日签到", "每日签到", "连续签到", "签到7天", "天天签到",
)
INLINE_CHECKIN_ACTIONS = ("立即签到", "去签到", "立即领取", "去领取", "签到", "领取")
INLINE_CHECKIN_VIEW_TITLES = ("新人签到领金币", "签到30天")
INLINE_CHECKIN_DONE = {"已签到", "今日已签到", "今日已完成", "已完成", "明日再来", "明日可领", "明日签到可领", "已领完", "查看日历"}
INLINE_CHECKIN_SKIP_WORDS = ("明日", "邀请", "提醒", "预约")
CHECKIN_TITLE = re.compile(
    r"(?:每日|今日|连续|新人)?(?:\d{1,2}天)?签到(?:\d{1,2}天)?(?:最高|最多)?"
    r"(?:(?:可)?(?:领|得)(?:取)?(?:金币|现金|奖励|福利|好礼|\d+(?:[.．·]\d+)?元?)?|奖励|福利)?"
    r"|(?:恭喜)?签到(?:成功|完成)"
    r"|签到30天[,，]必赚\d+(?:[.．·]\d+)?元"
    r"|今日签到领\d+金币"
)
NEWCOMER_CHECKIN_TITLE = re.compile(r"新人福利\d{1,2}天领\d+(?:[.．·]\d+)?元")
CHECKIN_DAY = re.compile(r"第\d{1,2}天")
CHECKIN_RECEIPT = re.compile(
    r"(?:(?:恭喜|今日|今天)?(?:签到成功|签到完成)|(?:今日|今天)?已签到(?:\d+(?:[/／]\d+)?天)?"
    r"|(?:签到)?奖励已领取|领取成功)"
    r"(?=$|[!！:：，,。+＋]|(?:获得|领取)\d)"
)
CHECKIN_STREAK = re.compile(r"已连签(\d{1,2})[/／]\d{1,2}天")
CHEST_RECEIPT = re.compile(r"(?:恭喜)?(?:获得)?开宝箱奖励(?:(?:已)?到账|已领取)?")
CHEST_COOLDOWN = re.compile(r"(?:\d+分)?\d+秒(?:后(?:可)?领(?:取)?)?|\d{1,2}[:：]\d{2}(?:领\d+|后开)?")
PENDING = re.compile(r"(\d+)金币待领取")
PROGRESS = re.compile(r"已攒(\d+)/(\d+)金币")


def label(node: Node) -> str:
    return "".join(node.label.split())


def _heading(text: str) -> str:
    text = text.strip("›>〉<〈‹《")
    return re.sub(r"[（(][^）)]*[）)]$", "", text)


def _valid_coins(raw: str) -> int | None:
    digits = raw.replace(",", "").replace("，", "")
    if digits.isascii() and digits.isdigit() and 1 <= len(digits) <= 9 and "0123456789" not in digits:
        return int(digits)
    return None


def popup_control(candidates: list[Node]) -> Node | None:
    words = [n for n in candidates if not n.pkg] or candidates
    return words[0] if len(words) == 1 else None


def countdown(labels: list[str]) -> int | None:
    for text in labels:
        match = VIDEO_TIMER.search(text)
        if match and any(match.groups()):
            minutes, seconds = match.groups()
            return int(minutes or 0) * 60 + int(seconds or 0)
    return None


class BaseApp:
    id: str
    name: str
    package: str
    task_center_texts = ("去赚钱", "赚钱", "任务中心")
    task_center_headings = ("任务中心", "赚钱任务", "金币收益", "我的金币", "金币任务")
    task_button_max_y = 1.0
    special_video = False
    ad_titles: tuple[str, ...] = AD
    ad_actions: tuple[str, ...] = AD_ACTIONS
    ad_feed_titles: tuple[str, ...] = AD_FEED
    rewarded_video_titles: tuple[str, ...] = ()
    video_titles: tuple[str, ...] = VIDEO
    inline_checkin_titles = INLINE_CHECKIN_TITLES
    inline_checkin_aliases: dict[str, tuple[str, ...]] = {}
    chest_action = re.compile(r"开宝箱(?:得金币)?")
    chest_y_range = (0.76, 0.98)

    def __init__(self, ui: Ui, worker: Worker, cfg):
        self.ui = ui
        self.worker = worker
        self.cfg = cfg
        self.log = logging.getLogger(f"app.{self.id}")
        self._update_attempted = False
        self._checkin_attempted: set[tuple[str, str]] = set()
        self._inline_checkin_attempted: set[str] = set()
        self._checkins_confirmed = 0
        self._popup_checkin_clicks = 0
        self._checkin_balance: int | None = None
        self._defer_other_rewards = False
        self._chest_attempted = False
        self._unexpected_close_attempted: set[tuple[int, int]] = set()

    def _cfg_float(self, key: str, default: float) -> float:
        val = self.cfg.get(key, default) if hasattr(self.cfg, "get") else default
        return float(val) if isinstance(val, (int, float)) else default

    def _cfg_int(self, key: str, default: int) -> int:
        val = self.cfg.get(key, default) if hasattr(self.cfg, "get") else default
        return int(val) if isinstance(val, (int, float)) else default

    def guard(self) -> bool:
        self.worker.gate()
        safety.check(self.ui, self.cfg.get("safety.stop_keywords", []))
        return self.ui.adb.foreground_package() == self.package

    def wait(self, seconds: float):
        deadline = time.monotonic() + seconds
        while (left := deadline - time.monotonic()) > 0:
            self.worker.gate()
            time.sleep(min(0.5, left))

    def tap(self, node: Node, action: str) -> bool:
        if not self.guard():
            return False
        if self.worker.observe:
            self.worker.note(f"观察到 {action}")
            return False
        self.ui.click_node(node)
        self.worker.count_click()
        self.worker.note(action)
        self.log.info("%s", action)
        return True

    def _read_page(self) -> list[Node]:
        if not self.guard():
            return []
        tree = self.ui.dump()
        return [
            n for n in tree.nodes if n.pkg == self.package
            and (n.label or n.clickable and n.rid.rsplit("/", 1)[-1] in CLOSE_ID)
        ] + self.ui.screen_text()

    def _update_title(self, screen: list[Node]) -> Node | None:
        width, height = self.ui.width, self.ui.height
        return next(
            (n for n in screen if UPDATE_TITLE.fullmatch(label(n).rstrip("!！:："))
             and abs(n.center[0] - width / 2) < width * 0.25
             and height * 0.13 < n.center[1] < height * 0.70),
            None,
        )

    def _update_button(self, nodes: list[Node], title: Node) -> Node | None:
        width, height = self.ui.width, self.ui.height
        title_x, title_y = title.center
        below_title = [n for n in nodes if abs(n.center[0] - title_x) <= width * 0.37
                       and height * 0.035 < n.center[1] - title_y < height * 0.52]
        later = [n for n in below_title if label(n) in DEFER_UPDATE]
        if later:
            return popup_control(later)

        update = [n for n in below_title if label(n) in CONFIRM_UPDATE]
        regions = [(
            int(max(title.bounds[2] + width * 0.02, width * 0.63)),
            int(max(title_y - height * 0.105, height * 0.125)),
            int(width * 0.95),
            int(title_y + height * 0.085),
        )]
        if update:
            bottom = max(n.bounds[3] for n in update)
            regions.append((int(width * 0.38), int(bottom + height * 0.008),
                            int(width * 0.62), int(min(bottom + height * 0.17, height * 0.93))))
        closes = [
            n for n in nodes
            if (label(n).casefold() in CLOSE_ICON or n.clickable and n.rid.rsplit("/", 1)[-1] in CLOSE_ID)
            and n.bounds[2] - n.bounds[0] < width * 0.16
            and n.bounds[3] - n.bounds[1] < height * 0.1
            and any(left <= n.center[0] <= right and top <= n.center[1] <= bottom
                    for left, top, right, bottom in regions)
        ]
        if closes:
            return popup_control(closes)
        return self.ui.close_icon(regions) if update else None

    def _dismiss_update(self, nodes: list[Node], title: Node) -> list[Node]:
        if self._update_attempted:
            return []
        button = self._update_button(nodes, title)
        if button is None:
            self.worker.note("更新弹窗的关闭按钮待确认")
            return []
        if not self._tap_popup(nodes, button, "请求跳过更新"):
            return []
        self._update_attempted = True
        for _ in range(3):
            self.wait(0.7)
            after = self._read_page()
            screen = [n for n in after if not n.pkg]
            if screen and self._update_title(screen) is None:
                self._update_attempted = False
                self.worker.note("已跳过更新")
                self.log.info("已跳过更新")
                return after
        self.worker.note("更新弹窗的关闭结果待确认")
        return []

    def _checkin_popup(self, screen: list[Node], fallback: list[Node] | None = None) -> tuple[Node, Node] | None:
        sources = [screen]
        if fallback:
            sources.append(fallback)
        width, height = self.ui.width, self.ui.height
        for source in sources:
            buttons = [
                n for n in source if (label(n) in CHECKIN_CLAIM or CHECKIN_AMOUNT_BUTTON.fullmatch(label(n)))
                and abs(n.center[0] - width / 2) < width * 0.13
                and height * 0.33 <= n.center[1] <= height * (
                    0.94 if CHECKIN_AMOUNT_BUTTON.fullmatch(label(n)) else 0.88
                )
            ]
            if buttons:
                bx, by = buttons[0].center
                if all(abs(n.center[0] - bx) <= 48 and abs(n.center[1] - by) <= 48 for n in buttons):
                    button = min(buttons, key=lambda n: (not n.clickable,
                                                         (n.bounds[2] - n.bounds[0]) * (n.bounds[3] - n.bounds[1])))
                    x, y = button.center
                    for title in source:
                        title_x, title_y = title.center
                        if (abs(title_x - x) >= width * 0.14 or title_y < height * 0.17
                                or not height * 0.07 <= y - title_y <= height * 0.52):
                            continue
                        text = label(title).rstrip("!！")
                        if CHECKIN_TITLE.fullmatch(text):
                            return title, button
                        if NEWCOMER_CHECKIN_TITLE.fullmatch(text):
                            days = {label(n) for n in source if title_y < n.center[1] < y
                                    and CHECKIN_DAY.fullmatch(label(n))}
                            if len(days) >= 2:
                                return title, button
                    # The stylized 30-day title can be unreadable even when both captions are clear.
                    if label(button).startswith("立即签到领") and any(
                        label(n).startswith("签满30天额外得") and height * 0.62 < n.center[1] < y
                        for n in source
                    ):
                        caption = next(
                            (n for n in source if label(n) == "每天都能领金币"
                             and abs(n.center[0] - x) < width * 0.16
                             and height * 0.30 < n.center[1] < height * 0.62),
                            None,
                        )
                        if caption is not None:
                            return caption, button

            labels = {label(n) for n in source}
            direct = [
                n for n in source if label(n) == "直接领取"
                and width * 0.16 <= n.center[0] <= width * 0.58
                and height * 0.45 <= n.center[1] <= height * 0.88
            ]
            if len(direct) == 1 and ({"翻倍领取", "今日可领"} & labels):
                button = direct[0]
                bx, by = button.center
                for title in source:
                    ty = title.center[1]
                    if (title.center[0] < width * 0.65 and height * 0.17 <= ty
                            and height * 0.10 <= by - ty <= height * 0.55
                            and CHECKIN_TITLE.fullmatch(label(title).rstrip("!！"))):
                        return title, button
            if "今日签到可领" in labels or any(t.startswith("额外领") for t in labels):
                direct_signin = [
                    n for n in source if label(n) == "立即签到"
                    and width * 0.16 <= n.center[0] <= width * 0.43
                    and height * 0.46 <= n.center[1] <= height * 0.85
                ]
                title = next(
                    (n for n in source if re.fullmatch(r"今日签到领\d+金币", label(n))
                     and width * 0.12 <= n.center[0] <= width * 0.62
                     and height * 0.16 <= n.center[1] <= height * 0.43),
                    None,
                )
                if title is not None and (button := popup_control(direct_signin)) is not None:
                    return title, button
        return None

    def page(self) -> list[Node]:
        nodes = self._read_page()
        if self.worker.observe:
            return nodes
        for _ in range(6):
            # The accessibility tree can still expose the page behind the popup.
            if not nodes:
                return []
            screen = [n for n in nodes if not n.pkg]
            update = self._update_title(screen)
            if update is not None:
                nodes = self._dismiss_update(nodes, update)
                continue
            if screen:
                self._update_attempted = False
            if self._update_attempted:
                return []
            if self._is_widget_offer(nodes):
                decline = popup_control([n for n in nodes if label(n) in {"暂不添加", "取消"}])
                if decline is None or not self._tap_popup(nodes, decline, "跳过添加桌面组件"):
                    return []
                self.wait(1.0)
                nodes = self._read_page()
                if self._is_widget_offer(nodes):
                    return []
                continue
            if self._is_notification_offer(nodes):
                nodes = self._close_reward_dialog(nodes, "关闭打开通知邀请")
                if self._is_notification_offer(nodes):
                    return []
                continue
            if self._chest_receipt(nodes):
                return nodes
            native = [n for n in nodes if n.pkg]
            signin = self._checkin_popup(screen, fallback=native)
            if signin is None:
                if screen:
                    self._checkin_attempted.clear()
                    self._checkin_balance = None
                if self._checkin_attempted:
                    return []
                if self._checkin_success_overlay(nodes):
                    nodes = self._close_reward_dialog(nodes, "关闭签到回执")
                    if self._checkin_success_overlay(nodes):
                        return []
                    continue
                dismissed = self._dismiss_unexpected_popup(nodes, allow_ocr=False)
                if dismissed is not None:
                    nodes = dismissed
                    continue
                return nodes
            title, button = signin
            if self._defer_other_rewards:
                return nodes
            action = (label(title), label(button))
            if action in self._checkin_attempted:
                return []
            nodes = self._claim_checkin(nodes, button, action)
        return []

    @staticmethod
    def _is_widget_offer(nodes: list[Node]) -> bool:
        texts = {label(n) for n in nodes}
        return {"暂不添加", "立即添加"} <= texts or any(
            re.fullmatch(r"添加[「“]?福利组件[」”]?到桌面|添加到主屏幕", text) for text in texts
        )

    @staticmethod
    def _is_notification_offer(nodes: list[Node]) -> bool:
        return any(label(n) in {"打开系统通知得奖励", "去打开系统通知"} for n in nodes)

    @staticmethod
    def _checkin_success_overlay(nodes: list[Node]) -> bool:
        texts = {label(n) for n in nodes}
        return (
            "今日签到成功" in texts and any(t.startswith("看视频再领") for t in texts)
            or "去赚更多" in texts and any(CHECKIN_STREAK.match(t) for t in texts)
            or {"好的", "每天都能领金币"} <= texts and any(t.startswith("签满30天额外得") for t in texts)
        )

    def _close_reward_dialog(self, nodes: list[Node], action: str) -> list[Node]:
        w, h = self.ui.width, self.ui.height
        close = popup_control([
            n for n in nodes if label(n) in {"开心收下", "好的"}
            and w * 0.35 <= n.center[0] <= w * 0.65 and h * 0.48 <= n.center[1] <= h * 0.93
        ])
        if close is None:
            close = popup_control([
                n for n in nodes if (label(n).casefold() in CLOSE_ICON
                                     or n.rid.rsplit("/", 1)[-1] in CLOSE_ID)
                and (
                    w * 0.70 <= n.center[0] <= w * 0.98 and h * 0.14 <= n.center[1] <= h * 0.52
                    or w * 0.39 <= n.center[0] <= w * 0.61 and h * 0.65 <= n.center[1] <= h * 0.94
                )
            ])
        if close is None:
            close = self.ui.close_icon([
                (int(w * 0.70), int(h * 0.14), int(w * 0.98), int(h * 0.52)),
                (int(w * 0.39), int(h * 0.65), int(w * 0.61), int(h * 0.94)),
            ])
        if close is None or not self._tap_popup(nodes, close, action):
            return []
        self.wait(1.0)
        return self._read_page()

    def _unexpected_popup_close(self, nodes: list[Node], allow_ocr: bool = False) -> Node | None:
        if self.worker.observe or not nodes:
            return None
        labels = {label(n) for n in nodes if label(n)}
        if labels & PROTECTED_DIALOG_LABELS:
            return None
        if self._ad_feed_count(nodes) is not None:
            return None
        if any("欢迎来到直播间" in t or AD_TIMER.search(t) or AD_DONE.search(t)
               or re.search(r"\d+\s*[s秒]后可?领", t) for t in labels):
            return None

        w, h = self.ui.width, self.ui.height
        def _close_attempted(n: Node) -> bool:
            cx, cy = n.center
            return any(abs(cx - ax) <= 24 and abs(cy - ay) <= 24 for ax, ay in self._unexpected_close_attempted)

        native = [
            n for n in nodes
            if n.pkg == self.package
            and (label(n).casefold() in UNEXPECTED_CLOSE_LABELS
                 or (n.clickable and n.rid.rsplit("/", 1)[-1].casefold() in CLOSE_ID))
            and 0 < n.bounds[2] - n.bounds[0] < w * 0.18
            and 0 < n.bounds[3] - n.bounds[1] < h * 0.11
            and h * 0.10 <= n.center[1] <= h * 0.90
            and not _close_attempted(n)
        ]
        if native:
            nx, ny = native[0].center
            if all(abs(n.center[0] - nx) <= 48 and abs(n.center[1] - ny) <= 48 for n in native):
                return min(native, key=lambda n: (not n.clickable,
                                                  (n.bounds[2] - n.bounds[0]) * (n.bounds[3] - n.bounds[1])))
            return None

        if not allow_ocr:
            return None

        ocr_closes = [
            n for n in nodes
            if not n.pkg and label(n).casefold() in OCR_CLOSE_LABELS
            and 0 < n.bounds[2] - n.bounds[0] < w * 0.12
            and 0 < n.bounds[3] - n.bounds[1] < h * 0.08
            and h * 0.12 <= n.center[1] <= h * 0.92
            and not _close_attempted(n)
        ]
        if len(ocr_closes) == 1:
            return ocr_closes[0]
        if ocr_closes:
            return None

        close_icon = getattr(self.ui, "close_icon", None)
        if callable(close_icon):
            regions = [
                (int(w * 0.70), int(h * 0.14), int(w * 0.96), int(h * 0.45)),
                (int(w * 0.38), int(h * 0.68), int(w * 0.62), int(h * 0.92)),
            ]
            icon = close_icon(regions)
            if icon and not _close_attempted(icon):
                return icon
        return None

    def _dismiss_unexpected_popup(self, nodes: list[Node], allow_ocr: bool = False) -> list[Node] | None:
        close = self._unexpected_popup_close(nodes, allow_ocr=allow_ocr)
        if close is None:
            return None
        self._unexpected_close_attempted.add(close.center)
        if not self._tap_popup(nodes, close, "关闭预期外弹窗"):
            return []
        self.wait(1.0)
        return self._read_page()

    def _tap_popup(self, nodes: list[Node], button: Node, action: str) -> bool:
        texts = {label(n) for n in nodes}
        for keyword in self.cfg.get("safety.stop_keywords", []):
            if keyword and any(keyword in text for text in texts):
                raise safety.SafetyStop(keyword)
        return self.tap(button, action)

    def _claim_checkin(self, nodes: list[Node], button: Node, action: tuple[str, str]) -> list[Node]:
        before = self._checkin_balance
        if before is None:
            before = self.balance(nodes)
        if not self._tap_popup(nodes, button, f"点击签到弹窗的{label(button)}"):
            return []
        self._popup_checkin_clicks += 1
        self._checkin_attempted.add(action)
        cleared = False
        after: list[Node] = []
        for _ in range(3):
            self.wait(0.8)
            after = self._read_page()
            screen = [n for n in after if not n.pkg]
            native = [n for n in after if n.pkg]
            followup = self._checkin_popup(screen, fallback=native)
            if followup is not None and (label(followup[0]), label(followup[1])) not in self._checkin_attempted:
                self._checkin_balance = before
                return after
            cleared = bool(after and followup is None)
            if cleared and self._checkin_confirmed(nodes, after):
                self._record_checkin("签到已确认")
                break
        else:
            self.worker.note("已点击签到，领取结果待确认")
            self.log.warning("已点击签到，领取结果待确认")
        if cleared:
            self._checkin_attempted.clear()
        self._checkin_balance = None
        receipt = after
        if before is not None and self._checkin_success_overlay(after):
            with self._settling_reward():
                after = self._close_reward_dialog(after, "关闭签到回执")
                if self._is_widget_offer(after) or self._is_notification_offer(after):
                    after = self.page()
        if before is not None:
            after = self._balance_page(after)
        if self.verify_reward(before, after, "签到", receipt=receipt):
            after = self._read_page()
        return after if cleared else []

    def _checkin_confirmed(self, previous: list[Node], after: list[Node], *, generic_receipt: bool = True) -> bool:
        old = {label(n) for n in previous}
        new = {label(n) for n in after} - old
        if any(CHECKIN_RECEIPT.match(t) or (generic_receipt and RECEIPT.search(t)) for t in new):
            return True
        old_streak = max((int(m[1]) for t in old if (m := CHECKIN_STREAK.match(t))), default=0)
        if old_streak and any(int(m[1]) > old_streak for t in new if (m := CHECKIN_STREAK.match(t))):
            return True
        before, current = self.balance(previous), self.balance(after)
        return before is not None and current is not None and current > before

    def _record_checkin(self, message: str):
        self._checkins_confirmed += 1
        self.worker.mark_checkin()
        self.worker.note(message)
        self.log.info("%s", message)

    def _inline_checkin_target(self, nodes: list[Node]) -> tuple[str, Node] | None:
        for key in self.inline_checkin_titles:
            if key in self._inline_checkin_attempted:
                continue
            actions = INLINE_CHECKIN_ACTIONS + (("去查看",) if key in INLINE_CHECKIN_VIEW_TITLES else ())
            for title in nodes:
                text = label(title)
                if (not text.startswith(key) and text not in self.inline_checkin_aliases.get(key, ())
                        or title.center[0] > self.ui.width * 0.68):
                    continue
                if any(skip in text for skip in INLINE_CHECKIN_SKIP_WORDS):
                    continue
                if self.row(nodes, (text,), tuple(INLINE_CHECKIN_DONE)) is not None:
                    continue
                ty = title.center[1]
                if key in INLINE_CHECKIN_VIEW_TITLES and any(
                    label(n) in {"明日领", "明天领", "明日可领", "明日再来", "已签到"}
                    and ty < n.center[1] < ty + self.ui.height * 0.14
                    for n in nodes
                ):
                    continue
                button = self.row(nodes, (text,), actions)
                if button is not None and button.center[1] <= self.ui.height * self.task_button_max_y:
                    return key, button
        return None

    def claim_inline_checkin(self) -> int:
        if self.worker.observe:
            return 0
        nodes = self.open_earnings()
        if not self.is_earnings(nodes):
            return 0
        claimed = 0
        scrolled = 0
        back_count = 0
        scan_balance = None
        try:
            for page_idx in range(5):
                if nodes and not self.is_earnings(nodes):
                    dismissed = self._dismiss_unexpected_popup(nodes, allow_ocr=True)
                    if dismissed is not None:
                        nodes = dismissed
                    elif back_count < 2 and self.guard():
                        self.ui.back()
                        self.wait(1.0)
                        nodes = self.page()
                        back_count += 1
                if not self.is_earnings(nodes):
                    break
                nodes = self._claim_treasure_chest(nodes)
                if not self.is_earnings(nodes):
                    break
                visible_balance = self.balance(nodes)
                if visible_balance is not None:
                    scan_balance = visible_balance
                while claimed < 3:
                    target = self._inline_checkin_target(nodes)
                    if target is None:
                        break
                    key, button = target
                    self._inline_checkin_attempted.add(key)
                    before_count = self._checkins_confirmed
                    before_clicks = self._popup_checkin_clicks
                    before = self.balance(nodes)
                    if before is None:
                        before = scan_balance
                    if not self._tap_popup(nodes, button, f"行内签到：{key}（{label(button)}）"):
                        return claimed
                    self._checkin_balance = before
                    try:
                        self.wait(1.5)
                        after = self.page()
                    finally:
                        self._checkin_balance = None
                    if self._popup_checkin_clicks > before_clicks:
                        claimed += self._checkins_confirmed - before_count
                    elif self._checkin_confirmed(nodes, after, generic_receipt=False) or (
                        self.row(nodes, (key,), tuple(INLINE_CHECKIN_DONE)) is None
                        and self.row(after, (key,), tuple(INLINE_CHECKIN_DONE)) is not None
                    ):
                        self._record_checkin(f"行内签到已确认：{key}")
                        claimed += 1
                    else:
                        self.worker.note(f"{key}：签到结果未确认")
                        self.log.warning("%s：签到结果未确认", key)
                    if self._popup_checkin_clicks == before_clicks:
                        with self._settling_reward():
                            receipt = after
                            if not self.is_earnings(after):
                                after = self.open_earnings(returning=True)
                                scrolled = 0
                            if before is not None:
                                after = self._balance_page(after)
                            if self.verify_reward(before, after, key, receipt=receipt):
                                after = self._read_page()
                    elif not self.is_earnings(after):
                        after = self.open_earnings(returning=True)
                        scrolled = 0
                    nodes = after
                    if self.is_earnings(nodes):
                        nodes = self._claim_treasure_chest(nodes)
                    scan_balance = self.balance(nodes)
                if page_idx == 4:
                    break
                self.scroll(up=True)
                scrolled += 1
                nodes = self.page()
        finally:
            for _ in range(min(scrolled, 4)):
                if not self.guard():
                    break
                self.scroll(up=False)
        return claimed + self._claim_additional_checkins(nodes)

    def _claim_additional_checkins(self, nodes: list[Node]) -> int:
        return 0

    def _in_chest_area(self, node: Node) -> bool:
        x, y = node.center
        low, high = self.chest_y_range
        return (
            self.ui.width * 0.73 <= x <= self.ui.width * 0.98
            and self.ui.height * low <= y <= self.ui.height * high
        )

    def _chest_button(self, nodes: list[Node]) -> Node | None:
        if any(self._in_chest_area(n) and CHEST_COOLDOWN.fullmatch(label(n)) for n in nodes):
            return None
        ready = [n for n in nodes if self._in_chest_area(n) and self.chest_action.fullmatch(label(n))]
        if not ready:
            # The coin icon can split the painted "开宝箱得金币" label into two OCR nodes.
            ready = [
                n for n in nodes if label(n) == "箱得金币" and self._in_chest_area(n)
                and any(label(start) in {"开", "开宝"} and self._in_chest_area(start)
                        and 0 < n.center[0] - start.center[0] < self.ui.width * 0.18
                        and abs(n.center[1] - start.center[1]) <= self.ui.height * 0.012
                        for start in nodes)
            ]
        return popup_control(ready)

    @staticmethod
    def _chest_receipt(nodes: list[Node]) -> bool:
        texts = {label(n) for n in nodes}
        if any(t != "开宝箱奖励" and CHEST_RECEIPT.fullmatch(t) for t in texts):
            return True
        if "恭喜获得新人大额奖励" in texts and any(t.startswith("前三天首开宝箱") for t in texts):
            return True
        return {"开宝箱奖励", "看视频领更多"} <= texts and not {"直接领", "直接领取"} & texts

    def _close_chest_receipt(self, nodes: list[Node]) -> list[Node]:
        after = self._close_reward_dialog(nodes, "关闭宝箱回执")
        if self._is_notification_offer(after) or self._is_widget_offer(after):
            return self.page()
        return [] if self._chest_receipt(after) else after

    def _claim_treasure_chest(self, nodes: list[Node]) -> list[Node]:
        if self.worker.observe or self._chest_attempted:
            return nodes
        button = self._chest_button(nodes)
        if button is not None and self.balance(nodes) is None:
            with self._settling_reward():
                nodes = self._balance_page(nodes)
            button = self._chest_button(nodes) if self.is_earnings(nodes) else None
        if button is None or not self._tap_popup(nodes, button, "开宝箱"):
            return nodes
        self._chest_attempted = True
        before = self.balance(nodes)
        after = nodes
        direct_claimed = False
        for _ in range(4):
            self.wait(1.0)
            after = self._read_page()
            if self._chest_receipt(after):
                receipt = after
                with self._settling_reward():
                    after = self._close_chest_receipt(after)
                    if before is not None:
                        after = self._balance_page(after)
                    if self.verify_reward(before, after, "宝箱", receipt=receipt):
                        after = self._read_page()
                return after
            texts = {label(n) for n in after}
            if {"开宝箱奖励", "看视频领更多"} <= texts:
                direct = popup_control([n for n in after if label(n) in {"直接领", "直接领取"}
                                        and self.ui.width * 0.1 < n.center[0] < self.ui.width * 0.6])
                if not direct_claimed and direct is not None:
                    direct_claimed = self._tap_popup(after, direct, "直接领取宝箱奖励")
                continue
            cooling = any(self._in_chest_area(n) and CHEST_COOLDOWN.fullmatch(label(n)) for n in after)
            if cooling:
                if before is not None:
                    after = self._balance_page(after)
                if self.verify_reward(before, after, "宝箱"):
                    after = self._read_page()
                return after
        self.worker.mark_unverified_reward()
        self.worker.note("已点击宝箱，入账待核实")
        self.log.warning("宝箱入账待核实（before=%s after=%s）", before, self.balance(after))
        return self.page() if {"开宝箱奖励", "看视频领更多"} <= {label(n) for n in after} else after

    def is_earnings(self, nodes: list[Node]) -> bool:
        if not self._has_earnings_header(nodes):
            return False
        labels = {label(n) for n in nodes}
        if ("明天再来" in labels and "签到提醒" in labels) or any(
            label(n).startswith("明日签到")
            and abs(n.center[0] - self.ui.width / 2) < self.ui.width * 0.25
            and self.ui.height * 0.15 < n.center[1] < self.ui.height * 0.65
            for n in nodes
        ):
            return False
        screen = [n for n in nodes if not n.pkg]
        native = [n for n in nodes if n.pkg]
        return not (
            self._chest_receipt(nodes) or self._checkin_success_overlay(nodes)
            or self._is_widget_offer(nodes) or self._is_notification_offer(nodes)
            or self._checkin_popup(screen, fallback=native)
        )

    def _has_earnings_header(self, nodes: list[Node]) -> bool:
        return any(
            _heading(label(n)) in self.task_center_headings and n.center[1] < self.ui.height * 0.24
            or re.fullmatch(r"金币(?:收益)?[:：]?[\d,，]+(?:[|丨].*)?", _heading(label(n)))
            and n.center[1] < self.ui.height * 0.18
            for n in nodes
        )

    def nav(self, nodes: list[Node]) -> Node | None:
        return next(
            (n for n in nodes if label(n) in self.task_center_texts and n.center[1] > self.ui.height * 0.82),
            None,
        )

    def open_earnings(self, returning=False) -> list[Node]:
        last_nav: str | None = None
        nav_taps = 0
        sent_back = False
        chest_tab_pressed = False
        chest_tab_before = None
        for _ in range(6 if returning else 5):
            nodes = self.page()
            if not self.worker.observe and self._chest_receipt(nodes):
                if chest_tab_pressed and not self._chest_attempted:
                    self._chest_attempted = True
                    receipt = nodes
                    with self._settling_reward():
                        nodes = self._close_chest_receipt(nodes)
                        if chest_tab_before is not None:
                            nodes = self._balance_page(nodes)
                        if self.verify_reward(chest_tab_before, nodes, "宝箱", receipt=receipt):
                            nodes = self._read_page()
                else:
                    nodes = self._close_chest_receipt(nodes)
            if self.is_earnings(nodes):
                self._unexpected_close_attempted.clear()
                self.report_progress(nodes)
                return nodes
            nav_nodes = [n for n in nodes if label(n) != "开宝箱"] if self._defer_other_rewards else nodes
            entry = self.nav(nav_nodes)
            if entry and nav_taps < 2 and (nav_taps == 0 or label(entry) != last_nav):
                if self.tap(entry, "打开赚钱页"):
                    last_nav = label(entry)
                    nav_taps += 1
                    if last_nav == "开宝箱":
                        chest_tab_pressed = True
                        chest_tab_before = self.balance(nodes)
            else:
                dismissed = self._dismiss_unexpected_popup(nodes, allow_ocr=True)
                if dismissed is not None:
                    continue
                if returning and nodes and nav_taps == 0 and not sent_back and not self.on_feed_home(nodes):
                    if self.guard() and not self.worker.observe:
                        self.ui.back()
                        sent_back = True
            self.wait(1.5)
        return []

    def on_feed_home(self, nodes: list[Node]) -> bool:
        return any(label(n) == "首页" and n.center[1] > self.ui.height * 0.82 for n in nodes)

    def report_progress(self, nodes: list[Node]):
        labels = [label(n) for n in nodes]
        pending = next((match for text in labels if (match := PENDING.search(text))), None)
        progress = next((match for text in labels if (match := PROGRESS.search(text))), None)
        self.worker.set_coins(int(pending[1]) if pending else 0)
        if progress:
            self.worker.set_progress(int(progress[1]), int(progress[2]))

    def scroll(self, up: bool):
        if self.worker.observe or not self.guard():
            return
        w, h = self.ui.width, self.ui.height
        if up:
            start, end = int(h * 0.75), int(h * 0.34)
        else:
            start, end = int(h * 0.28), int(h * 0.78)
        self.ui.adb.swipe(w // 2, start, w // 2, end, 450)
        self.wait(0.9)

    def scroll_to_top(self, nodes: list[Node] | None = None):
        if self.worker.observe:
            return
        top_btn = next(
            (n for n in (nodes or [])
             if label(n) == "返回顶部" and n.center[1] < self.ui.height * 0.25),
            None,
        )
        if top_btn is not None and self.tap(top_btn, "返回任务页顶部"):
            self.wait(1.0)
            return
        for _ in range(4):
            self.scroll(up=False)

    def row(self, nodes: list[Node], titles: tuple[str, ...], actions: tuple[str, ...], tall=False):
        for title in nodes:
            if not label(title).startswith(titles) or title.center[0] > self.ui.width * 0.68:
                continue
            x, y = title.center
            limit = y + self.ui.height * 0.035
            if tall and label(title).startswith(("连续看视频7天", "连续看视频30天")):
                limit = min(
                    (n.center[1] for n in nodes if label(n) in ("日常任务", "限时任务", "限时专区") and n.center[1] > y),
                    default=y + self.ui.height * 0.20,
                )
                limit = min(limit, y + self.ui.height * 0.20)
            matches = [
                n for n in nodes if label(n) in actions
                and n.center[0] > max(x + self.ui.width * 0.14, self.ui.width * 0.58)
                and y - self.ui.height * 0.025 <= n.center[1] <= limit
            ]
            if matches:
                return min(matches, key=lambda n: (abs(n.center[1] - y), not n.clickable))
        return None

    def find_task(self, titles: tuple[str, ...], actions: tuple[str, ...], tall=False,
                  *, starting_at: list[Node] | None = None):
        if not titles:
            return [], None
        nodes = self.open_earnings() if starting_at is None else starting_at
        back_count = 0
        for i in range(6):
            if nodes and not self.is_earnings(nodes):
                if not self.worker.observe:
                    dismissed = self._dismiss_unexpected_popup(nodes, allow_ocr=True)
                    if dismissed is not None:
                        nodes = dismissed
                    elif back_count < 2 and self.guard():
                        self.ui.back()
                        self.wait(1.0)
                        nodes = self.page()
                        back_count += 1
            if not self.is_earnings(nodes):
                break
            button = self.row(nodes, titles, actions, tall)
            if not self.worker.observe and button is None and i == 0:
                dismissed = self._dismiss_unexpected_popup(nodes, allow_ocr=True)
                if dismissed is not None:
                    nodes = dismissed
                    if not self.is_earnings(nodes):
                        break
                    button = self.row(nodes, titles, actions, tall)
            if self.worker.observe or (button and button.center[1] <= self.ui.height * self.task_button_max_y):
                return nodes, button
            self.scroll(up=True)
            nodes = self.page()
        return [], None

    def balance(self, nodes: list[Node]) -> int | None:
        for anchor in nodes:
            text = _heading(label(anchor))
            sticky = re.match(r"金币(?:收益)?[:：]?([\d,，]+)", text)
            if sticky and anchor.center[1] < self.ui.height * 0.2:
                val = _valid_coins(sticky[1])
                if val is not None:
                    return val
            if text not in ("金币收益", "我的金币") or anchor.center[1] > self.ui.height * 0.25:
                continue
            x, y = anchor.bounds[:2]
            for value in nodes:
                raw = label(value).rstrip("›>〉").removesuffix("金币")
                val = _valid_coins(raw)
                if (val is not None and abs(value.bounds[0] - x) < self.ui.width * 0.10
                        and 0 < value.bounds[1] - y < self.ui.height * 0.085):
                    return val
        return None

    @contextmanager
    def _settling_reward(self):
        previous = self._defer_other_rewards
        self._defer_other_rewards = True
        try:
            yield
        finally:
            self._defer_other_rewards = previous

    def _balance_page(self, nodes: list[Node]) -> list[Node]:
        if self.is_earnings(nodes) and self.balance(nodes) is None:
            self.scroll_to_top(nodes)
            return self._read_page()
        return nodes

    def verify_reward(self, before: int | None, nodes: list[Node], name: str, *,
                      receipt: list[Node] | None = None, expected: int | None = None,
                      zero_receipt: bool = False) -> int | None:
        after = self.balance(nodes) if self.is_earnings(nodes) else None
        if before is not None:
            previous = None
            for attempt in range(5):
                if after is not None and after == previous:
                    coins = after - before
                    if coins > 0 and (expected is None or coins == expected):
                        self.worker.mark_reward(coins)
                        self.worker.note(f"{name}：到账 +{coins} 金币")
                        self.log.info("%s 金币 %s → %s", name, before, after)
                        return coins
                    if attempt == 4 and coins == 0 and zero_receipt:
                        return 0
                if attempt == 4:
                    break
                previous = after
                self.wait(2.0)
                nodes = self._read_page()
                after = self.balance(nodes) if self.is_earnings(nodes) else None
        seen_receipt = bool(receipt and any(AD_DONE.search(label(n)) for n in receipt))
        result = "有领取回执，入账待核实" if seen_receipt else "入账待核实"
        self.worker.mark_unverified_reward()
        self.worker.note(f"{name}：{result}")
        self.log.info("%s：%s（before=%s after=%s）", name, result, before, after)
        return None

    def close_rewarded_ad(self, nodes: list[Node]) -> bool:
        for node in nodes:
            if node.center[1] > self.ui.height * 0.25:
                continue
            text = label(node)
            if text in ("关闭广告", "关闭", "关闭弹窗", "close_view"):
                return self.tap(node, "关闭已播放广告")
            if text.casefold() in OCR_CLOSE_LABELS and node.center[0] > self.ui.width * 0.60:
                return self.tap(node, "关闭已播放广告")
            if "领取成功" in text and "关闭" in text:
                return self.tap(node, "关闭已播放广告")
            if text.endswith(("×", "✕", "✖", "✗")) and (RECEIPT.search(text) or "领取成功" in text):
                _, top, right, bottom = node.bounds
                size = max(bottom - top, 24)
                close = Node("关闭广告", "", "", "", self.package, False, (right - size, top, right, bottom))
                return self.tap(close, "关闭已播放广告")
        close_icon = getattr(self.ui, "close_icon", None)
        if callable(close_icon) and any(AD_DONE.search(label(n)) for n in nodes):
            w, h = self.ui.width, self.ui.height
            icon = close_icon([(int(w * 0.72), int(h * 0.04), int(w * 0.98), int(h * 0.23))])
            if icon:
                return self.tap(icon, "关闭已播放广告")
        return False

    def close_ad_offer(self, nodes: list[Node]) -> bool:
        labels = {label(n) for n in nodes}
        if "领取奖励" in labels and ({"再看1个", "再看一个"} & labels):
            close = next((n for n in nodes if label(n) == "close_view" and n.clickable), None)
            if close:
                return self.tap(close, "关闭追加广告邀请")
        if any("再看一个" in t or "再看1个" in t or "额外获得" in t for t in labels):
            quit_btn = next(
                (n for n in nodes if label(n) in ("坚持退出", "直接退出", "放弃奖励")),
                None,
            )
            if quit_btn:
                return self.tap(quit_btn, "坚持退出追加广告")
        return False

    def ad(self, titles: tuple[str, ...], budget: float, feed=False) -> bool:
        if not titles or budget <= 0:
            return False
        name = titles[0]
        regular_ad = not feed and name in AD
        if regular_ad and self.id in self.worker.stopped_ad_apps:
            self.worker.note(f"{name}：本次运行已停止")
            return False
        start = self.open_earnings()
        with self._settling_reward():
            start = self._balance_page(start)
            nodes, button = self.find_task(titles, self.ad_actions, starting_at=start)
            if not button:
                self.log.info("%s：未找到可执行入口", name)
                return False
            before = self.balance(nodes)
            if before is None and self.is_earnings(start):
                before = self.balance(start)
            if before is None:
                self.worker.note(f"{name}：余额未读到，本轮稍后复查")
                self.log.info("%s：缺少领取前余额，本轮跳过", name)
                return False
            if not self.tap(button, name):
                return False
            coins = self._finish_ad(before, name, budget, feed)
        if regular_ad and coins is not None and coins < MIN_AD_COINS:
            self.worker.stopped_ad_apps.add(self.id)
            message = f"{name}：单次到账 {coins} 金币，低于 {MIN_AD_COINS}，本次运行停止此项"
            self.worker.note(message)
            self.log.info("%s", message)
        return coins is not None

    def _finish_ad(self, before: int, name: str, budget: float, feed: bool) -> int | None:
        self.wait(2)
        receipt = []
        if feed:
            cap = self._cfg_float("budget.ad_feed_seconds", 300.0)
            self.watch(min(budget, cap), ad_feed=True)
        else:
            until = time.monotonic() + min(budget, 75)
            countdown_seen = False
            missed_timer = 0
            left_earnings = False
            still_on_earnings = 0
            while self.guard() and time.monotonic() < until:
                nodes = self.page()
                if self.is_earnings(nodes):
                    if left_earnings:
                        break
                    still_on_earnings += 1
                    if still_on_earnings >= 3:
                        break
                    self.wait(2)
                    continue
                left_earnings = True
                labels = [label(n) for n in nodes]
                has_timer = any(AD_TIMER.search(text) for text in labels)
                if has_timer:
                    countdown_seen = True
                    missed_timer = 0
                if any(AD_DONE.search(text) for text in labels):
                    receipt = nodes
                    break
                if countdown_seen and not has_timer:
                    missed_timer += 1
                    if missed_timer >= 2:
                        break
                self.wait(2)
        if not feed:
            for _ in range(3):
                current = self.page()
                if self.is_earnings(current) or not current:
                    break
                if self.close_ad_offer(current):
                    self.wait(1.3)
                    continue
                if any(AD_DONE.search(label(n)) for n in current):
                    receipt = current
                    if self.close_rewarded_ad(current):
                        self.wait(1.5)
                        if self.close_ad_offer(self.page()):
                            self.wait(1.3)
                        break
                self.wait(0.8)
        earnings = self.open_earnings(returning=True)
        if not earnings and receipt and self.guard():
            self.ui.adb.force_stop(self.package)
            if self.ui.launch(self.package, wait=10):
                self.wait(1.5)
                earnings = self.open_earnings()
        zero_receipt = not feed and name in AD and any(AD_ZERO_RECEIPT.fullmatch(label(n)) for n in receipt)
        return self.verify_reward(before, self._balance_page(earnings), name,
                                  receipt=receipt, zero_receipt=zero_receipt)

    def _ad_feed_count(self, nodes: list[Node]) -> int | None:
        if self.is_earnings(nodes):
            return None
        matches = [(n, int(m[1])) for n in nodes
                   if (m := AD_FEED_PROGRESS.fullmatch(label(n))) and int(m[1]) <= 50]
        native = {count for n, count in matches if n.pkg == self.package
                  and n.rid.rsplit("/", 1)[-1] == AD_FEED_COUNT_ID}
        # The same count can also appear in OCR. Ignore conflicting fallback reads.
        counts = native or {count for n, count in matches if n.pkg or n.center[1] < self.ui.height * 0.65}
        return next(iter(counts)) if len(counts) == 1 else None

    def _wait_for_ad_feed_count(self, until: float) -> int | None:
        retry_until = min(until, time.monotonic() + 12)
        while True:
            count = self._ad_feed_count(self.page())
            if count is not None:
                return count
            remaining = retry_until - time.monotonic()
            if remaining <= 0 or not self.guard():
                return None
            self.wait(min(1.25, remaining))

    def _watch_ad_feed(self, until: float):
        reported = None
        swipe_due = False
        stalled = 0
        while True:
            count = self._wait_for_ad_feed_count(until)
            if count is None:
                if reported is None or time.monotonic() < until:
                    self.worker.note("暂未识别到刷广告视频的计数")
                    self.log.info("暂未识别到刷广告视频的计数")
                return
            if count != reported:
                self.worker.note(f"刷广告视频 {count}/50")
                self.log.info("刷广告视频进度 %s/50", count)
                reported = count
                stalled = 0
            elif swipe_due:
                stalled += 1
                if stalled >= 3:
                    self.worker.note(f"刷广告视频进度停留在 {count}/50，返回任务页")
                    self.log.info("刷广告视频进度连续3次未增长（%s/50），提前返回", count)
                    return
            if count == 50 or self.worker.observe or time.monotonic() >= until:
                return
            if swipe_due:
                if not self.guard():
                    return
                # Start above the download card that can cover the lower part of the video.
                self.ui.swipe_up(start_y=0.64)
                self.worker.count_swipe()
            self.wait(min(25, max(0, until - time.monotonic())))
            swipe_due = True

    def watch(self, seconds: float, ad_feed=False):
        until = time.monotonic() + seconds
        if ad_feed:
            if seconds > 0:
                self._watch_ad_feed(until)
            return
        while time.monotonic() < until:
            nodes = self.page()
            if not nodes or self.is_earnings(nodes):
                return
            remaining = until - time.monotonic()
            self.wait(min(10, max(0, remaining)))
            if time.monotonic() < until and self.guard():
                self.ui.swipe_up()
                self.worker.count_swipe()

    def accept_video_receipt(self, nodes: list[Node]):
        title_text = "恭喜获得看视频奖励" if self.special_video else "任务完成奖励"
        title = next((n for n in nodes if label(n) == title_text), None)
        if title is None:
            return nodes, []
        x, y = title.center
        amount = next(
            (int(m[1]) for n in nodes
             if abs(n.center[0] - x) < self.ui.width * 0.22
             and y < n.center[1] < y + self.ui.height * (0.16 if self.special_video else 0.27)
             and (m := re.fullmatch(r"\D*(\d{1,7})\D*", label(n))) and int(m[1]) > 0),
            None,
        )
        if self.special_video:
            button = next(
                (n for n in nodes if label(n) == "开心收下"
                 and abs(n.center[0] - x) < self.ui.width * 0.18
                 and y < n.center[1] < y + self.ui.height * 0.32),
                None,
            )
            action = "确认抖音看视频奖励"
        else:
            button = next(
                (n for n in nodes if label(n) == "关闭弹窗" and n.clickable
                 and n.center[0] > self.ui.width * 0.75
                 and y - self.ui.height * 0.16 < n.center[1] < y),
                None,
            )
            action = "关闭看视频奖励回执"
        if button and self.tap(button, action):
            self.wait(1.8)
            nodes = self.page()
        if amount is not None:
            self.log.info("看视频奖励回执：+%s 金币", amount)
            return nodes, [Node(f"已领取{amount}金币", "", "", "", self.package, False, title.bounds)]
        return nodes, []

    def claim_video(self, titles: tuple[str, ...], nodes: list[Node], tall: bool | None = None,
                    *, starting_balance: int | None = None):
        if tall is None:
            tall = not self.special_video
        for _ in range(6 if self.special_video else 1):
            if not self.is_earnings(nodes):
                break
            claim = self.row(nodes, titles, CLAIM, tall=tall)
            if not claim:
                break
            before = self.balance(nodes)
            if before is None:
                before = starting_balance
            starting_balance = None
            with self._settling_reward():
                if not self.tap(claim, f"{titles[0]}：领取"):
                    break
                self.wait(1.4)
                after, receipt = self.accept_video_receipt(self.page())
                if not self.is_earnings(after):
                    after = self.open_earnings(returning=True)
                nodes = self._balance_page(after) if before is not None else after
                confirmed = self.verify_reward(before, nodes, titles[0], receipt=receipt)
                if confirmed and self.special_video:
                    nodes = self._read_page()
            if self.is_earnings(nodes):
                self.report_progress(nodes)
            if not confirmed:
                break
        return nodes

    def special_countdown(self, nodes: list[Node]) -> int | None:
        title = next((n for n in nodes if label(n).startswith(DOUYIN_VIDEO)), None)
        if title is None:
            return None
        y = title.center[1]
        edge = min(
            (n.center[1] for n in nodes if label(n) in ("限时任务", "限时专区") and n.center[1] > y),
            default=y + self.ui.height * 0.24,
        )
        return countdown([label(n) for n in nodes if y < n.center[1] < edge])

    def video(self, deadline: float):
        if not self.video_titles and not self.special_video:
            return
        use_special = self.special_video
        titles = DOUYIN_VIDEO if use_special else self.video_titles
        start = self.open_earnings()
        with self._settling_reward():
            start = self._balance_page(start)
            starting_balance = self.balance(start) if self.is_earnings(start) else None
            nodes, _ = self.find_task(titles, CLAIM + START_VIDEO, tall=not use_special, starting_at=start)
        if not nodes and use_special and self.video_titles:
            use_special = False
            titles = self.video_titles
            with self._settling_reward():
                start = self._balance_page(self.open_earnings())
                starting_balance = self.balance(start) if self.is_earnings(start) else None
                nodes, _ = self.find_task(titles, CLAIM + START_VIDEO, tall=True, starting_at=start)
        if not nodes:
            self.log.info("%s：未找到可执行入口", titles[0])
            return
        while self.is_earnings(nodes):
            nodes = self.claim_video(titles, nodes, tall=not use_special, starting_balance=starting_balance)
            starting_balance = None
            remaining = deadline - time.monotonic()
            if remaining <= 0 or self.worker.observe or not self.is_earnings(nodes):
                return
            duration = remaining
            once_only = False
            if use_special:
                needs = self.special_countdown(nodes)
                if needs:
                    duration = min(remaining, max(needs + 10, 20))
                else:
                    duration = min(remaining, 90)
                    once_only = True
                    self.worker.note("抖音专属任务未显示下一档计时，单次观看后复核")
            before_watch = self.balance(nodes)
            with self._settling_reward():
                start = self.row(nodes, titles, START_VIDEO, tall=not use_special)
                if start and self.tap(start, f"{titles[0]}：去看视频"):
                    self.wait(1.5)
                elif use_special and self.guard():
                    self.ui.back()
                    self.wait(1.5)
                else:
                    return
                if self.is_earnings(self.page()):
                    return
                self.watch(duration)
                nodes = self.open_earnings(returning=True)
                if before_watch is not None:
                    nodes = self._balance_page(nodes)
                    current = self.balance(nodes)
                    if current is not None and current > before_watch:
                        if self.verify_reward(before_watch, nodes, f"{titles[0]}（观看）"):
                            nodes = self._read_page()
            if not use_special or once_only:
                self.claim_video(titles, nodes, tall=not use_special)
                return

    def _run_ads(self, deadline: float, total_budget: float, *, daily_plan: bool = True):
        if time.monotonic() >= deadline:
            return
        feed_reserve = min(total_budget * 0.30, 120.0) if self.ad_feed_titles else 0.0
        max_ads = self._cfg_int("budget.max_ads_per_app", 2)
        if not self.ad_feed_titles and not (daily_plan and (self.video_titles or self.special_video)):
            max_ads = max(max_ads, 3)
        ads_remaining = max_ads
        for titles in (self.rewarded_video_titles, self.ad_titles):
            if not titles:
                continue
            while ads_remaining > 0:
                first_ad = ads_remaining == max_ads
                reserve = 0.0 if first_ad else feed_reserve
                ad_left = deadline - time.monotonic() - reserve
                min_needed = 35 if first_ad else 45
                if ad_left < min_needed or not self.ad(titles, ad_left, feed=False):
                    break
                ads_remaining -= 1
        feed_left = deadline - time.monotonic()
        if self.ad_feed_titles and feed_left > 25:
            nodes = self.open_earnings()
            if self.is_earnings(nodes):
                self.scroll_to_top(nodes)
            self.ad(self.ad_feed_titles, deadline - time.monotonic(), feed=True)

    def run(self, seconds: int, *, ads_only: bool = False):
        self.worker.gate()
        wait = self._cfg_int("timing.launch_wait", 12)
        if not self.worker.observe and self.cfg.get("runtime.fresh_launch", True):
            if self.ui.adb.foreground_package() == self.package:
                self.page()
            self.worker.gate()
            self.ui.adb.force_stop(self.package)
        self.worker.gate()
        if not self.ui.launch(self.package, wait=wait):
            self.worker.note(f"{self.name} 未进入前台")
            return
        self.wait(1.5)
        if self.worker.observe:
            nodes = self.page()
            hits = [label(n) for n in nodes if label(n).startswith(AD + AD_FEED + VIDEO + DOUYIN_VIDEO)]
            self.worker.note("观察到：" + "、".join(dict.fromkeys(hits)) if hits else "未识别到当前任务")
            return
        deadline = time.monotonic() + seconds
        if ads_only:
            self._run_ads(deadline, seconds, daily_plan=False)
        else:
            self._run_daily_tasks(deadline)

    def _run_daily_tasks(self, deadline: float):
        total_budget = max(0.0, deadline - time.monotonic())
        self.claim_inline_checkin()
        if time.monotonic() < deadline and (self.video_titles or self.special_video):
            nodes = self.open_earnings()
            if self.is_earnings(nodes):
                self.scroll_to_top(nodes)
            self.video(deadline)
        if time.monotonic() < deadline:
            nodes = self.open_earnings()
            if self.is_earnings(nodes):
                self.scroll_to_top(nodes)
            self._run_ads(deadline, total_budget)
