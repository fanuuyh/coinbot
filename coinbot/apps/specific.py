from __future__ import annotations

import re

from ..ui import Node
from .base import INLINE_CHECKIN_DONE, OCR_CLOSE_LABELS, BaseApp, _heading, label, popup_control


class _KuaishouBase(BaseApp):
    chest_action = re.compile(r"开宝箱(?:得金币)?|点击领[\d,，]+(?:金币)?")

    def _guafen_popup(self, nodes: list[Node]) -> bool:
        w, h = self.ui.width, self.ui.height
        return any(
            label(n) in {"瓜分百亿金币", "爪分百亿金币"}
            and w * 0.25 < n.center[0] < w * 0.75
            and h * 0.25 < n.center[1] < h * 0.56
            for n in nodes
        )

    def _dismiss_guafen_popup(self, nodes: list[Node]) -> list[Node]:
        w, h = self.ui.width, self.ui.height
        left, top, right, bottom = int(w * 0.84), int(h * 0.16), int(w * 0.98), int(h * 0.31)
        candidates = [
            n for n in nodes if left <= n.center[0] <= right and top <= n.center[1] <= bottom
            and (label(n).casefold() in OCR_CLOSE_LABELS
                 or n.pkg == self.package and label(n) == "关闭弹窗")
        ]
        close = popup_control(candidates)
        if close is None:
            close = self.ui.close_icon([(left, top, right, bottom)], min_contrast=35)
        if close is None or not self._tap_popup(nodes, close, "关闭瓜分百亿金币弹窗"):
            return []
        self.wait(1)
        after = super().page()
        if not after or self._guafen_popup(after):
            return []
        self.log.info("瓜分百亿金币弹窗已关闭")
        return after

    def is_earnings(self, nodes: list[Node]) -> bool:
        return not self._guafen_popup(nodes) and super().is_earnings(nodes)

    def page(self) -> list[Node]:
        nodes = super().page()
        if self.worker.observe:
            return nodes
        if self._guafen_popup(nodes):
            return self._dismiss_guafen_popup(nodes)
        labels = {label(node) for node in nodes}
        chest_labels = {"开宝箱奖励", "看视频领更多"}
        chest = chest_labels <= labels
        if not (chest or "明日签到可领" in labels):
            return nodes
        close = next(
            (node for node in nodes if node.pkg == self.package and label(node) == "关闭弹窗"),
            None,
        )
        if close is None:
            return [] if chest else nodes
        action = "关闭宝箱奖励弹窗" if chest else "关闭任务页弹窗"
        if not self.tap(close, action):
            return []
        self.wait(1)
        after = super().page()
        if chest and chest_labels <= {label(node) for node in after}:
            return []
        return after

    def run(self, seconds: int, *, ads_only: bool = False):
        super().run(seconds, ads_only=ads_only)
        if ads_only and not self.worker.observe:
            nodes = self._read_page()
            if self._guafen_popup(nodes):
                self._dismiss_guafen_popup(nodes)


class KuaishouLite(_KuaishouBase):
    id = "kuaishou_lite"
    name = "快手极速版"
    package = "com.kuaishou.nebula"
    task_button_max_y = 0.80  # The floating treasure chest can cover lower task buttons.


class DouyinLite(BaseApp):
    id = "douyin_lite"
    name = "抖音极速版"
    package = "com.ss.android.ugc.aweme.lite"
    special_video = True
    task_center_texts = ("来赚钱", "赚钱", "领金币")
    ad_feed_titles = ()

    def nav(self, nodes: list[Node]) -> Node | None:
        entry = super().nav(nodes)
        if entry:
            return entry
        # Some versions draw the center tab as an unlabeled image.
        tabs = {
            label(n): n for n in nodes
            if n.center[1] >= self.ui.height * 0.91 and label(n) in ("首页", "朋友", "消息", "我")
        }
        if not {"首页", "朋友", "消息"} <= tabs.keys():
            return None
        friends, messages = tabs["朋友"], tabs["消息"]
        if not (self.ui.width * 0.26 < friends.center[0] < self.ui.width * 0.34
                and self.ui.width * 0.66 < messages.center[0] < self.ui.width * 0.74
                and abs(friends.center[1] - messages.center[1]) < self.ui.height * 0.025):
            return None
        x = (friends.center[0] + messages.center[0]) // 2
        y = (friends.center[1] + messages.center[1]) // 2
        return Node("赚钱", "", "", "", self.package, False, (x - 8, y - 8, x + 8, y + 8))


class Kuaishou(_KuaishouBase):
    id = "kuaishou"
    name = "快手"
    package = "com.smile.gifmaker"

    def _drawer_open(self, nodes: list[Node]) -> bool:
        labels = {label(n) for n in nodes}
        return "sideBarScroller" in labels or ("常用功能" in labels and "工具服务" in labels)

    def is_earnings(self, nodes: list[Node]) -> bool:
        if self._drawer_open(nodes):
            return False
        return super().is_earnings(nodes)

    def nav(self, nodes: list[Node]) -> Node | None:
        if self._drawer_open(nodes):
            return next(
                (n for n in nodes
                 if label(n) == "任务中心" and self.ui.height * 0.08 <= n.center[1] <= self.ui.height * 0.65),
                None,
            )
        entry = super().nav(nodes)
        if entry:
            return entry
        rp = next(
            (n for n in nodes if label(n) == "tk_uge_red_packet" or n.rid.endswith("tk_uge_red_packet")),
            None,
        )
        if rp:
            return rp
        return next(
            (n for n in nodes
             if (label(n) == "侧边栏" or n.rid.endswith("featured_left_hamburger"))
             and n.center[0] < self.ui.width * 0.25 and n.center[1] < self.ui.height * 0.16),
            None,
        )


class ToutiaoLite(BaseApp):
    id = "toutiao_lite"
    name = "今日头条极速版"
    package = "com.ss.android.article.lite"
    task_center_texts = ("去赚钱", "任务中心", "赚金币", "任务", "开宝箱")
    task_center_headings = BaseApp.task_center_headings + ("现金收益",)

    def balance(self, nodes: list[Node]) -> int | None:
        amount = super().balance(nodes)
        if amount is not None:
            return amount
        for n in nodes:
            text = label(n)
            if n.center[1] < self.ui.height * 0.28:
                match = re.fullmatch(r"金币([\d,，]+)(?:[|丨]?活动收益[〉>›]?)?", text)
                if match:
                    return int(match[1].replace(",", "").replace("，", ""))
        return None


class FanqieTing(BaseApp):
    id = "fanqie_ting"
    name = "番茄畅听"
    package = "com.xs.fm"
    task_center_texts = ("领现金", "福利", "去赚钱")
    task_center_headings = BaseApp.task_center_headings + ("现金收益", "福利中心")
    rewarded_video_titles = ("看视频赚金币", "看视频领金币", "看视频得金币")
    ad_feed_titles = ()
    video_titles = ()
    inline_checkin_titles = ("新人7天见面礼",) + BaseApp.inline_checkin_titles
    inline_checkin_aliases = {"连续签到": ("签到",)}
    chest_action = re.compile(r"开宝箱(?:得金币)?|领[\d,，]+金币")
    chest_y_range = (0.77, 0.89)

    def _claim_additional_checkins(self, nodes: list[Node]) -> int:
        key = "商城签到"
        if not self.is_earnings(nodes) or key in self._inline_checkin_attempted:
            return 0
        mall = popup_control([
            n for n in nodes if label(n) in {"商城", "商城签到"}
            and self.ui.width * 0.20 <= n.center[0] <= self.ui.width * 0.42
            and n.center[1] >= self.ui.height * 0.90
        ])
        if mall is None or not self._tap_popup(nodes, mall, "打开番茄畅听商城签到"):
            return 0
        self._inline_checkin_attempted.add(key)
        before = self.balance(nodes)
        titles = ("每日签到领金币",)
        actions = ("立即领取", "立即签到")
        button = None
        for _ in range(3):
            self.wait(1.0)
            page = self.page()
            if self._mall_coupon_open(page):
                page = self._close_reward_dialog(page, "关闭商城优惠券弹窗")
                if self._mall_coupon_open(page):
                    break
            button = self.row(page, titles, actions)
            if button or self.row(page, titles, tuple(INLINE_CHECKIN_DONE)):
                break
        confirmed = False
        receipt = []
        tapped = button is not None and self._tap_popup(page, button, "点击番茄畅听商城签到")
        if tapped:
            retried = False
            for _ in range(4):
                self.wait(1.0)
                after = self.page()
                covered = self._mall_coupon_open(after)
                if covered:
                    after = self._close_reward_dialog(after, "关闭商城优惠券弹窗")
                    if not after or self._mall_coupon_open(after):
                        break
                confirmed = self._checkin_confirmed(page, after, generic_receipt=False) or (
                    self.row(after, titles, tuple(INLINE_CHECKIN_DONE)) is not None
                )
                if confirmed:
                    receipt = after
                    break
                if covered and not retried:
                    retry = self.row(after, titles, actions)
                    if retry is not None:
                        retried = self._tap_popup(after, retry, "优惠券已关闭，重新点击商城签到")
        with self._settling_reward():
            earnings = self.open_earnings(returning=True)
        if tapped:
            expected = next(
                (int(m[1]) for n in page if (m := re.fullmatch(r"每日签到领金币[¥￥]?(\d+)", label(n)))),
                None,
            )
            if before is not None:
                earnings = self._balance_page(earnings)
            paid = self.verify_reward(before, earnings, "番茄畅听商城签到", receipt=receipt, expected=expected)
            confirmed = confirmed or paid
        if confirmed:
            self._record_checkin("番茄畅听商城签到已确认")
            return 1
        if tapped:
            self.worker.note("番茄畅听商城签到：奖励未确认")
            self.log.warning("番茄畅听商城签到：奖励未确认")
        return 0

    @staticmethod
    def _mall_coupon_open(nodes: list[Node]) -> bool:
        return any(label(n) == "平台畅听新人券" for n in nodes)

    def _has_sticky_cash(self, nodes: list[Node]) -> bool:
        return any(
            _heading(label(n)) == "去提现" and n.center[1] < self.ui.height * 0.15
            for n in nodes
        )

    def _has_earnings_header(self, nodes: list[Node]) -> bool:
        if super()._has_earnings_header(nodes):
            return True
        return self._has_sticky_cash(nodes) and any(
            "金币" in label(n) and n.center[1] < self.ui.height * 0.15
            for n in nodes
        )

    def balance(self, nodes: list[Node]) -> int | None:
        val = super().balance(nodes)
        if val is not None:
            return val
        if not self._has_sticky_cash(nodes):
            return None
        for n in nodes:
            if n.center[1] < self.ui.height * 0.15:
                m = re.fullmatch(r"([\d,，]+)金币", _heading(label(n)))
                if m:
                    return int(m[1].replace(",", "").replace("，", ""))
        return None
