import time
from datetime import date
from pathlib import Path
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, call, patch

from PIL import Image, ImageDraw

from coinbot import safety
from coinbot.apps.base import AD, AD_FEED, CLAIM, DOUYIN_VIDEO, VIDEO, BaseApp
from coinbot.apps.specific import DouyinLite, FanqieTing, Kuaishou, KuaishouLite, ToutiaoLite
from coinbot.config import Config
from coinbot.ui import Node, Ui, UiTree
from coinbot.worker import Worker


def node(text, x, y, width=90):
    return Node(text, "", "", "", "", False, (x, y, x + width, y + 24))


class PopupTest(unittest.TestCase):
    def setUp(self):
        self.tree = UiTree([Node("首页", "", "", "", KuaishouLite.package, False, (50, 2450, 160, 2500))])
        self.ui = SimpleNamespace(
            width=1216,
            height=2640,
            adb=Mock(),
            dump=Mock(return_value=self.tree),
            refresh=Mock(return_value=self.tree),
            screen_text=Mock(),
            close_icon=Mock(return_value=None),
            click_node=Mock(),
        )
        self.ui.adb.foreground_package.return_value = KuaishouLite.package
        self.worker = Mock(observe=False)
        self.app = KuaishouLite(self.ui, self.worker, {"safety.stop_keywords": ["安全验证"]})
        self.app.wait = Mock()
        self.button = Node("立即领取", "", "", "", "", False, (514, 1721, 706, 1768))
        self.popup = [
            Node("签到7天领8元", "", "", "", "", False, (388, 801, 829, 866)),
            node("今天", 476, 1260, 60),
            self.button,
        ]
        self.update = [node("发现新版本", 450, 790, 300), node("立即更新", 667, 1535, 148)]
        self.later = node("暂不更新", 420, 1535, 148)
        self.close = node("×", 927, 745, 32)
        self.earnings = node("任务中心", 90, 120, 205)

    def test_claims_the_oneplus_popup_using_screenshot_text(self):
        confirmation = node("签到成功", 512, 1190, 190)
        self.ui.screen_text.side_effect = [self.popup, [confirmation], [confirmation]]
        self.assertIn(confirmation, self.app.page())
        self.app.page()
        self.ui.click_node.assert_called_once_with(self.button)
        self.worker.mark_checkin.assert_called_once()

    def test_claims_the_signin_popup_with_the_decimal_recognized_as_a_middle_dot(self):
        popup = [node("签到7天领8·3元", 388, 820, 441), self.button]
        confirmation = node("签到成功", 512, 1190, 190)
        self.ui.screen_text.side_effect = [popup, [confirmation]]
        self.assertIn(confirmation, self.app.page())
        self.ui.click_node.assert_called_once_with(self.button)
        self.worker.mark_checkin.assert_called_once()

    def test_claims_an_open_signin_popup_before_cold_launch(self):
        self.ui.screen_text.side_effect = [self.popup, [node("签到成功", 512, 1190, 190)]]
        self.ui.adb.force_stop.side_effect = lambda _: self.ui.click_node.assert_called_once_with(self.button)
        self.ui.launch = Mock(return_value=True)
        self.app._run_daily_tasks = Mock()
        self.app.run(1)
        self.worker.mark_checkin.assert_called_once()

    def test_claims_newcomer_calendar_and_verifies_signed_days(self):
        popup = [
            node("新人福利7天领8·3元", 294, 786, 628),
            node("第1天", 245, 1135),
            node("第3天", 650, 1135),
            self.button,
        ]
        confirmation = node("已签到2/7天", 494, 1190, 228)
        self.ui.screen_text.side_effect = [popup, [confirmation]]
        self.assertIn(confirmation, self.app.page())
        self.ui.click_node.assert_called_once_with(self.button)
        self.worker.mark_checkin.assert_called_once()

    def test_leaves_other_claims_and_same_row_buttons_alone(self):
        for unrelated in (
            [node("观看奖励", 490, 801, 220), self.button],
            [node("明日签到可领", 490, 801, 220), self.button],
            [node("新人福利7天领8·3元", 294, 786, 628), self.button],
            [node("请选择宝箱奖励", 290, 878, 634), node("立即领取", 975, 487, 113)],
            [node("新人签到领金币", 72, 1720, 330), node("立即领取", 900, 1720, 190)],
            self.popup + [node("立即领取", 490, 1870, 220)],
        ):
            with self.subTest(unrelated=unrelated):
                self.ui.screen_text.return_value = unrelated
                self.app.page()
        self.ui.click_node.assert_not_called()
        self.worker.mark_checkin.assert_not_called()

    def test_does_not_click_an_unchanged_popup_again(self):
        self.ui.screen_text.return_value = self.popup
        self.assertEqual(self.app.page(), [])
        self.assertEqual(self.app.page(), [])
        self.ui.click_node.assert_called_once_with(self.button)
        self.worker.mark_checkin.assert_not_called()

    def test_does_not_click_in_observe_mode(self):
        self.worker.observe = True
        self.ui.screen_text.return_value = self.popup
        self.app.page()
        self.ui.click_node.assert_not_called()

    def test_does_not_count_an_instruction_as_a_receipt(self):
        instruction = node("签到成功后可解锁奖励", 380, 1100, 450)
        self.ui.screen_text.side_effect = [self.popup, [instruction], [instruction], [instruction]]
        self.app.page()
        self.worker.mark_checkin.assert_not_called()

    def test_screenshot_verification_prompt_stops_signin(self):
        self.ui.screen_text.return_value = self.popup + [node("安全验证", 500, 780)]
        with self.assertRaises(safety.SafetyStop):
            self.app.page()
        self.ui.click_node.assert_not_called()

    def test_prefers_the_defer_button_over_the_update_close_icon(self):
        self.ui.screen_text.side_effect = [self.update + [self.later, self.close], [self.earnings]]
        self.assertIn(self.earnings, self.app.page())
        self.ui.click_node.assert_called_once_with(self.later)
        self.worker.note.assert_called_with("已跳过更新")

    def test_dismisses_update_by_ocr_or_graphic_close_icon(self):
        for words in ([self.close], []):
            with self.subTest(words=words):
                self.ui.click_node.reset_mock()
                self.ui.close_icon.return_value = self.close
                self.ui.screen_text.side_effect = [self.update + words, [self.earnings]]
                self.assertIn(self.earnings, self.app.page())
                self.ui.click_node.assert_called_once_with(self.close)

    def test_does_not_use_update_button_or_close_an_unrelated_page(self):
        self.ui.screen_text.return_value = self.update
        self.assertEqual(self.app.page(), [])
        unrelated = [node("视频更新公告", 450, 790, 300), self.close]
        self.ui.screen_text.return_value = unrelated
        self.assertIn(self.close, self.app.page())
        self.ui.click_node.assert_not_called()

    def test_verification_text_blocks_update_dismissal(self):
        self.ui.screen_text.return_value = self.update + [self.later, node("安全验证", 480, 900)]
        with self.assertRaises(safety.SafetyStop):
            self.app.page()
        self.ui.click_node.assert_not_called()

    def test_claims_signin_reward_revealed_after_dismissing_update(self):
        claim = node("领取奖励", 509, 1721, 198)
        signin = [node("每日签到", 468, 820, 280), claim]
        receipt = node("领取成功", 500, 1110, 216)
        self.ui.screen_text.side_effect = [self.update + [self.later], signin, [receipt]]
        self.assertIn(receipt, self.app.page())
        self.assertEqual(self.ui.click_node.call_args_list, [call(self.later), call(claim)])
        self.worker.mark_checkin.assert_called_once()

    def test_claims_reward_on_signin_success_screen(self):
        claim = node("领取奖励", 509, 1721, 198)
        signin = [node("签到成功", 468, 820, 280), claim]
        receipt = node("奖励已领取", 500, 1110, 216)
        self.ui.screen_text.side_effect = [self.popup, signin, [receipt]]
        self.assertIn(receipt, self.app.page())
        self.assertEqual(self.ui.click_node.call_args_list, [call(self.button), call(claim)])
        self.worker.mark_checkin.assert_called_once()


class CloseIconTest(unittest.TestCase):
    def test_finds_a_single_drawn_cross_without_ocr_text(self):
        adb = Mock()
        adb.screen_size.return_value = (540, 1170)
        ui = Ui(adb, {}, use_u2=False)
        centers = [(440, 380), (260, 820)]
        regions = [(400, 330, 510, 450), (200, 780, 320, 880)]

        for count in (1, 2):
            with self.subTest(crosses=count):
                frame = Image.new("L", (540, 1170), 235)
                draw = ImageDraw.Draw(frame)
                for x, y in centers[:count]:
                    draw.line((x - 12, y - 12, x + 12, y + 12), fill=20, width=4)
                    draw.line((x - 12, y + 12, x + 12, y - 12), fill=20, width=4)
                # The Chinese OCR engine may omit standalone close icons.
                with patch("coinbot.ui.subprocess.run", return_value=SimpleNamespace(stdout="[]")):
                    adb.screenshot.side_effect = lambda path: frame.save(path) or True
                    self.assertEqual(ui.screen_text(), [])
                close = ui.close_icon(regions)
                if count == 1:
                    self.assertIsNotNone(close)
                    self.assertLessEqual(abs(close.center[0] - 440) + abs(close.center[1] - 380), 4)
                else:
                    self.assertIsNone(close)

    def test_a_dim_close_can_be_read_in_a_known_popup_region(self):
        adb = Mock()
        adb.screen_size.return_value = (440, 926)
        ui = Ui(adb, {}, use_u2=False)
        frame = Image.new("L", (440, 926), 27)
        draw = ImageDraw.Draw(frame)
        draw.ellipse((388, 190, 414, 216), fill=157)
        draw.line((395, 197, 407, 209), fill=111, width=2)
        draw.line((395, 209, 407, 197), fill=111, width=2)
        adb.screenshot.side_effect = lambda path: frame.save(path) or True
        with patch("coinbot.ui.subprocess.run", return_value=SimpleNamespace(stdout="[]")):
            ui.screen_text()
        region = [(372, 160, 428, 257)]
        self.assertIsNone(ui.close_icon(region))
        close = ui.close_icon(region, min_contrast=35)
        self.assertIsNotNone(close)
        self.assertLessEqual(abs(close.center[0] - 401) + abs(close.center[1] - 203), 3)


class AdFeedPlaybackTest(unittest.TestCase):
    def setUp(self):
        self.ui = SimpleNamespace(width=500, height=1000, swipe_up=Mock())
        self.worker = Mock(observe=False)
        self.app = KuaishouLite(self.ui, self.worker, {})
        self.app.guard = Mock(return_value=True)
        self.now = 0.0
        self.app.wait = self.advance_clock
        clock = patch("coinbot.apps.base.time.monotonic", side_effect=lambda: self.now)
        clock.start()
        self.addCleanup(clock.stop)

    def advance_clock(self, seconds):
        self.now += seconds

    def counter(self, text):
        return Node(text, "", f"{self.app.package}:id/award_shopping_count_text_view",
                    "", self.app.package, False, (25, 282, 65, 310))

    def test_waits_for_feed_and_reads_progress_after_swiping(self):
        self.app.page = Mock(side_effect=[
            [node("任务中心", 40, 75)],
            [self.counter("0/50")],
            [],
            [self.counter("0／50")],
            [self.counter("1/50")],
        ])
        self.app.watch(45, ad_feed=True)
        self.ui.swipe_up.assert_called_once_with(start_y=0.64)
        self.worker.note.assert_called_with("刷广告视频 1/50")

    def test_does_not_swipe_when_ad_feed_evidence_disappears(self):
        scanned_start = iter([[self.counter("0/50")]])
        self.app.page = Mock(side_effect=lambda: next(scanned_start, []))
        self.app.watch(45, ad_feed=True)
        self.ui.swipe_up.assert_not_called()

    def test_prefers_the_app_counter_and_stops_when_completed(self):
        self.app.page = Mock(return_value=[node("0/50", 50, 400), self.counter("50／50")])
        self.app.watch(45, ad_feed=True)
        self.ui.swipe_up.assert_not_called()
        self.worker.note.assert_called_with("刷广告视频 50/50")


class TaskScopeTest(unittest.TestCase):
    def setUp(self):
        self.ui = SimpleNamespace(width=500, height=1000, back=Mock())
        self.worker = Mock(observe=False)
        self.app = DouyinLite(self.ui, self.worker, Mock())

    def test_special_card_uses_its_own_claim_and_timer(self):
        claim = node("立即领取", 380, 300)
        nodes = [
            node("新人看视频赚金币", 36, 300, 210),
            node("新人签到领金币", 36, 560, 170),
            node("立即领取", 380, 560),
            node("再看1分钟9秒可领898金币", 50, 490, 200),
            node("限时任务", 28, 540),
            node("再看3秒可领66金币", 50, 600, 180),
            claim,
        ]
        self.assertIs(self.app.row(nodes, DOUYIN_VIDEO, CLAIM), claim)
        self.assertEqual(self.app.special_countdown(nodes), 69)
        self.assertIsNone(self.app.row(nodes[:-1], DOUYIN_VIDEO, CLAIM))

    def test_similar_rows_do_not_use_each_others_buttons(self):
        app = KuaishouLite(self.ui, self.worker, Mock())
        nodes = [
            node("看广告得金币", 75, 450, 130),
            node("看小说领金币", 75, 535, 130),
            node("领福利", 380, 536),
        ]
        self.assertIsNone(app.row(nodes, AD, ("领福利",)))
        promo = [
            node("连续看视频7天", 35, 250, 180),
            node("日常任务", 35, 380),
            node("领取", 380, 390),
        ]
        self.assertIsNone(app.row(promo, VIDEO, CLAIM, tall=True))

    def test_kuaishou_closes_known_popups_while_looking_for_the_ad(self):
        app = KuaishouLite(self.ui, self.worker, {})
        heading = node("任务中心", 40, 70)
        close = Node("关闭弹窗", "", "", "", app.package, False, (450, 180, 475, 205))
        ad_button = node("领福利", 370, 550)
        visible = [heading, node("看广告得金币", 75, 550), ad_button]
        app.tap = Mock(return_value=True)
        app.wait = Mock()
        app.scroll = Mock()

        for title in ("明日签到可领", "瓜分百亿金币"):
            with self.subTest(title=title):
                app.tap.reset_mock()
                covered = [node(title, 190, 360), close]
                with patch.object(BaseApp, "page", side_effect=[[heading], covered, visible]):
                    self.assertEqual(app.find_task(AD, ("领福利",)), (visible, ad_button))
                action = "关闭瓜分百亿金币弹窗" if title == "瓜分百亿金币" else "关闭任务页弹窗"
                app.tap.assert_called_once_with(close, action)

    def test_kuaishou_closes_chest_offer_before_using_ad_feed_button(self):
        app = KuaishouLite(self.ui, self.worker, {})
        close = Node("关闭弹窗", "", "", "", app.package, True, (430, 295, 465, 320))
        ad_button = node("领福利", 374, 712)
        visible = [node("任务中心", 40, 75), node("刷广告视频赚金币", 83, 708, 142), ad_button]
        covered = visible + [
            node("开宝箱奖励", 87, 540),
            node("看视频领更多", 285, 645),
            node("直接领", 87, 645),
            close,
        ]
        app.tap = Mock(return_value=True)
        app.wait = Mock()
        with patch.object(BaseApp, "page", side_effect=[covered, visible]):
            self.assertEqual(app.find_task(AD_FEED, ("领福利",)), (visible, ad_button))
        app.tap.assert_called_once_with(close, "关闭宝箱奖励弹窗")

    def test_kuaishou_scrolls_a_task_button_above_the_bottom_overlay(self):
        app = KuaishouLite(self.ui, self.worker, {})
        header = node("任务中心", 40, 75)
        blocked = [header, node("刷广告视频赚金币", 83, 902, 142), node("领福利", 374, 915)]
        ad_button = node("领福利", 374, 625)
        visible = [header, node("刷广告视频赚金币", 83, 608, 142), ad_button]
        app.scroll = Mock()
        app.page = Mock(side_effect=[blocked, visible])
        self.assertEqual(app.find_task(AD_FEED, ("领福利",)), (visible, ad_button))
        app.scroll.assert_called_once_with(up=True)

    def test_returns_from_player_then_opens_earnings(self):
        feed = [
            node("首页", 20, 950, 52), node("朋友", 124, 950, 50),
            node("消息", 324, 950, 50), node("我", 420, 950, 28)
        ]
        earnings = [node("赚钱任务", 180, 90)]
        self.app.page = Mock(side_effect=[[node("暂停视频", 24, 150)], feed, earnings])
        self.app.guard = Mock(return_value=True)
        self.app.tap = Mock(return_value=True)
        self.app.wait = Mock()
        self.assertEqual(self.app.open_earnings(returning=True), earnings)
        self.ui.back.assert_called_once()
        self.app.tap.assert_called_once()

    def test_receipt_only_never_counts_as_coins_received(self):
        unchanged = [node("金币:9293", 30, 70)]
        receipt = [node("已领取898金币", 30, 400)]
        self.app._read_page = Mock(return_value=unchanged)
        self.app.wait = Mock()
        self.assertFalse(self.app.verify_reward(9293, unchanged, "测试", receipt=receipt))
        self.worker.mark_reward.assert_not_called()
        self.worker.mark_unverified_reward.assert_called_once()

    def test_reward_rechecks_the_balance_before_counting_delayed_credit(self):
        unchanged = [node("金币:9293", 30, 70)]
        updated = [node("金币:10191", 30, 70)]
        self.app._read_page = Mock(side_effect=[unchanged, updated, updated])
        self.app.wait = Mock()
        self.assertTrue(self.app.verify_reward(9293, unchanged, "测试"))
        self.worker.mark_reward.assert_called_once_with(898)
        self.worker.mark_unverified_reward.assert_not_called()

    def test_reward_ignores_a_transient_balance_read(self):
        unchanged = [node("金币:9293", 30, 70)]
        self.app._read_page = Mock(return_value=unchanged)
        self.app.wait = Mock()
        self.assertFalse(self.app.verify_reward(9293, [node("金币:19293", 30, 70)], "测试"))
        self.worker.mark_reward.assert_not_called()
        self.worker.mark_unverified_reward.assert_called_once()

    def test_reward_does_not_treat_receipt_or_promotion_as_a_balance(self):
        promotion = [node("下载可领598886金币", 150, 300)]
        self.app._read_page = Mock(return_value=promotion)
        self.app.wait = Mock()
        self.assertFalse(self.app.verify_reward(9293, promotion, "测试"))
        self.assertFalse(self.app.verify_reward(None, [node("金币:10191", 30, 70)], "测试"))
        self.worker.mark_reward.assert_not_called()

    def test_verified_total_is_independent_of_in_app_progress(self):
        worker = Worker({"serial": "test"}, SimpleNamespace(app_order=[]))
        worker.set_progress(12, 50)
        worker.mark_reward(17)
        worker.set_progress(0, 0)
        worker.mark_unverified_reward()
        worker.mark_reward(52)
        state = worker.snapshot()
        self.assertEqual(state["coins_credited"], 69)
        self.assertEqual(state["rewards"], 2)
        self.assertEqual(state["rewards_unverified"], 1)
        self.assertEqual(state["activity_progress"], "0")
        self.assertEqual(state["coins_progress"], "69")

    def test_douyin_receipt_is_scoped_to_video_reward_dialog(self):
        view = [node("赚钱任务", 170, 80)]
        dialog = [node("恭喜获得看视频奖励", 110, 340, 280),
                  node("+898金币", 170, 460, 150),
                  node("开心收下", 195, 580, 110)]
        self.app.tap = Mock(return_value=True)
        self.app.wait = Mock()
        self.app.page = Mock(return_value=view)
        after, receipt = self.app.accept_video_receipt(dialog)
        self.assertEqual(after, view)
        self.assertEqual(receipt[0].label, "已领取898金币")
        self.app.tap.assert_called_once_with(dialog[-1], "确认抖音看视频奖励")

    def test_dismisses_unexpected_native_popup_close_icon(self):
        ui = SimpleNamespace(
            width=1176,
            height=2400,
            adb=Mock(),
            dump=Mock(),
            refresh=Mock(),
            screen_text=Mock(return_value=[]),
            close_icon=Mock(return_value=None),
            click_node=Mock(),
        )
        ui.adb.foreground_package.return_value = KuaishouLite.package
        worker = Mock(observe=False)
        app = KuaishouLite(ui, worker, {"safety.stop_keywords": ["安全验证"]})
        app.wait = Mock()
        close_btn = Node("close_view", "", "", "", KuaishouLite.package, True, (876, 901, 972, 997))
        popup_tree = UiTree([
            close_btn,
            Node("再看8秒可得1284金币", "", "", "", KuaishouLite.package, False, (266, 1099, 910, 1173)),
            Node("继续观看", "", "", "", KuaishouLite.package, False, (336, 1305, 840, 1370)),
        ])
        earnings_tree = UiTree([Node("任务中心", "", "", "", KuaishouLite.package, False, (113, 133, 317, 201))])
        ui.dump.side_effect = [popup_tree, earnings_tree]
        ui.refresh.return_value = popup_tree
        result = app.page()
        ui.click_node.assert_called_once_with(close_btn)
        self.assertEqual([n.label for n in result], ["任务中心"])

    def test_dismisses_unexpected_ocr_popup_while_opening_earnings(self):
        ui = SimpleNamespace(
            width=1176,
            height=2400,
            adb=Mock(),
            dump=Mock(return_value=UiTree([])),
            refresh=Mock(return_value=UiTree([])),
            screen_text=Mock(),
            close_icon=Mock(return_value=None),
            click_node=Mock(),
            back=Mock(),
        )
        ui.adb.foreground_package.return_value = KuaishouLite.package
        worker = Mock(observe=False)
        app = KuaishouLite(ui, worker, {"safety.stop_keywords": ["安全验证"]})
        app.wait = Mock()
        ocr_x = Node("×", "", "", "", "", False, (900, 420, 960, 480))
        invite = [Node("邀请好友立赚", "", "", "", "", False, (320, 600, 850, 680)), ocr_x]
        earnings = [Node("任务中心", "", "", "", "", False, (113, 133, 317, 201))]
        ui.screen_text.side_effect = [invite, earnings, earnings]
        result = app.open_earnings()
        ui.click_node.assert_called_once_with(ocr_x)
        ui.back.assert_not_called()
        self.assertEqual(result, earnings)

    def test_unexpected_popup_with_safety_keyword_raises_and_does_not_click(self):
        ui = SimpleNamespace(
            width=1176,
            height=2400,
            adb=Mock(),
            dump=Mock(),
            refresh=Mock(),
            screen_text=Mock(return_value=[]),
            close_icon=Mock(return_value=None),
            click_node=Mock(),
        )
        ui.adb.foreground_package.return_value = KuaishouLite.package
        worker = Mock(observe=False)
        app = KuaishouLite(ui, worker, {"safety.stop_keywords": ["安全验证"]})
        app.wait = Mock()
        close_btn = Node("close_view", "", "", "", KuaishouLite.package, True, (876, 901, 972, 997))
        risk_tree = UiTree([
            close_btn,
            Node("请完成安全验证", "", "", "", KuaishouLite.package, False, (300, 800, 800, 900)),
        ])
        ui.dump.return_value = risk_tree
        ui.refresh.return_value = risk_tree
        with self.assertRaises(safety.SafetyStop):
            app.page()
        ui.click_node.assert_not_called()

    def test_claims_oneplus_kuaishou_signin_popup_with_immediate_signin_button(self):
        from coinbot.apps.specific import Kuaishou
        ui = SimpleNamespace(
            width=1216,
            height=2640,
            adb=Mock(),
            dump=Mock(),
            refresh=Mock(),
            screen_text=Mock(),
            close_icon=Mock(return_value=None),
            click_node=Mock(),
        )
        ui.adb.foreground_package.return_value = Kuaishou.package
        worker = Mock(observe=False)
        app = Kuaishou(ui, worker, {"safety.stop_keywords": ["安全验证"]})
        app.wait = Mock()
        btn_outer = Node("立即签到", "", "", "", Kuaishou.package, True, (169, 1674, 1048, 2016))
        btn_inner = Node("立即签到", "", "", "", Kuaishou.package, False, (302, 1770, 915, 1945))
        close_popup = Node("关闭弹窗", "", "", "", Kuaishou.package, True, (1076, 469, 1158, 551))
        popup_tree = UiTree([
            close_popup,
            Node("新人7天签到得8.5元", "", "", "", Kuaishou.package, False, (248, 689, 968, 792)),
            Node("已签到1/7天", "", "", "", Kuaishou.package, False, (515, 809, 702, 856)),
            btn_outer,
            btn_inner,
            Node("立即签到", "", "", "", Kuaishou.package, True, (959, 787, 1170, 892)),
        ])
        after_tree = UiTree([Node("任务中心", "", "", "", Kuaishou.package, False, (117, 170, 325, 240))])
        ui.dump.side_effect = [popup_tree, after_tree]
        ui.refresh.return_value = popup_tree
        ui.screen_text.side_effect = [
            [
                Node("新人7头益到得8．5", "", "", "", "", False, (250, 700, 888, 771)),
                Node("今日签到可领", "", "", "", "", False, (488, 931, 730, 969)),
                Node("立即签到", "", "", "", "", False, (510, 1839, 705, 1886)),
            ],
            [Node("已签到2/7天", "", "", "", "", False, (515, 809, 702, 856))],
        ]
        result = app.page()
        self.assertEqual(ui.click_node.call_count, 1)
        clicked = ui.click_node.call_args[0][0]
        self.assertEqual(clicked.label, "立即签到")
        self.assertEqual(clicked.center, (607, 1862))
        worker.mark_checkin.assert_called_once()
        self.assertTrue(any(n.label == "已签到2/7天" for n in result))

        # Also verify native fallback when OCR misses the popup text
        ui.click_node.reset_mock()
        worker.mark_checkin.reset_mock()
        app._checkin_attempted.clear()
        ui.dump.side_effect = [popup_tree, after_tree]
        ui.screen_text.side_effect = [[], [Node("已签到2/7天", "", "", "", "", False, (515, 809, 702, 856))]]
        result2 = app.page()
        self.assertEqual(ui.click_node.call_count, 1)
        self.assertEqual(ui.click_node.call_args[0][0].center, (608, 1845))
        worker.mark_checkin.assert_called_once()
        self.assertTrue(any(n.label == "已签到2/7天" for n in result2))

    def test_unexpected_popup_does_not_close_ad_timer_or_video_receipt(self):
        ui = SimpleNamespace(
            width=1176,
            height=2400,
            adb=Mock(),
            dump=Mock(),
            refresh=Mock(),
            screen_text=Mock(return_value=[]),
            close_icon=Mock(return_value=None),
            click_node=Mock(),
        )
        ui.adb.foreground_package.return_value = KuaishouLite.package
        worker = Mock(observe=False)
        app = KuaishouLite(ui, worker, {"safety.stop_keywords": ["安全验证"]})
        app.wait = Mock()
        for protected in (
            [Node("15秒后可领取500金币", "", "", "", KuaishouLite.package, False, (60, 80, 420, 140)),
             Node("close_view", "", "", "", KuaishouLite.package, True, (960, 80, 1040, 160))],
            [Node("任务完成奖励", "", "", "", KuaishouLite.package, False, (360, 720, 720, 800)),
             Node("关闭弹窗", "", "", "", KuaishouLite.package, True, (910, 620, 990, 700))],
        ):
            with self.subTest(protected=protected):
                ui.click_node.reset_mock()
                tree = UiTree(protected)
                ui.dump.return_value = tree
                ui.refresh.return_value = tree
                app.page()
                ui.click_node.assert_not_called()


    def test_claims_toutiao_dual_button_signin_popup_with_direct_claim(self):
        ui = SimpleNamespace(
            width=1216,
            height=2640,
            adb=Mock(),
            dump=Mock(return_value=UiTree([])),
            refresh=Mock(return_value=UiTree([])),
            screen_text=Mock(),
            close_icon=Mock(return_value=None),
            click_node=Mock(),
        )
        ui.adb.foreground_package.return_value = ToutiaoLite.package
        worker = Mock(observe=False)
        app = ToutiaoLite(ui, worker, {"safety.stop_keywords": ["安全验证"]})
        app.wait = Mock()
        direct = Node("直接领取", "", "", "", "", False, (263, 1767, 463, 1815))
        popup = [
            Node("7天签到最高得5·6元", "", "", "", "", False, (132, 668, 705, 728)),
            Node("今日可领", "", "", "", "", False, (546, 865, 671, 895)),
            Node("翻倍领取", "", "", "", "", False, (752, 1753, 956, 1831)),
            direct,
        ]
        receipt = Node("领取成功", "", "", "", "", False, (500, 1100, 700, 1160))
        ui.screen_text.side_effect = [popup, [receipt]]
        result = app.page()
        ui.click_node.assert_called_once_with(direct)
        worker.mark_checkin.assert_called_once()
        self.assertIn(receipt, result)

    def test_kuaishou_also_closes_guafen_popup(self):
        ui = SimpleNamespace(
            width=1216,
            height=2640,
            adb=Mock(),
            dump=Mock(),
            refresh=Mock(),
            screen_text=Mock(return_value=[]),
            close_icon=Mock(return_value=None),
            click_node=Mock(),
        )
        ui.adb.foreground_package.return_value = Kuaishou.package
        worker = Mock(observe=False)
        app = Kuaishou(ui, worker, {"safety.stop_keywords": ["安全验证"]})
        app.wait = Mock()
        close = Node("关闭弹窗", "", "", "", Kuaishou.package, False, (1044, 488, 1154, 599))
        covered = UiTree([Node("瓜分百亿金币", "", "", "", Kuaishou.package, False, (406, 986, 810, 1087)), close])
        visible = UiTree([Node("任务中心", "", "", "", Kuaishou.package, False, (117, 170, 325, 240))])
        ui.dump.side_effect = [covered, visible]
        ui.refresh.return_value = covered
        result = app.page()
        ui.click_node.assert_called_once_with(close)
        self.assertEqual([n.label for n in result], ["任务中心"])

    def test_kuaishou_and_toutiao_nav_fallbacks(self):
        ks_ui = SimpleNamespace(width=1216, height=2640)
        ks = Kuaishou(ks_ui, Mock(observe=False), {})
        red_packet = Node("tk_uge_red_packet", "", "", "", Kuaishou.package, False, (62, 528, 220, 686))
        self.assertIs(ks.nav([node("首页", 70, 2540), red_packet]), red_packet)

        tt_ui = SimpleNamespace(width=1440, height=3168)
        tt = ToutiaoLite(tt_ui, Mock(observe=False), {})
        box_tab = Node("开宝箱", "", "", "", ToutiaoLite.package, False, (736, 3000, 864, 3062))
        self.assertIs(tt.nav([box_tab]), box_tab)
        self.assertTrue(tt.is_earnings([node("现金收益>", 110, 446, 200)]))



class OptimizationTests(unittest.TestCase):
    def _make_ui(self, w=1216, h=2640):
        return SimpleNamespace(
            width=w,
            height=h,
            adb=Mock(),
            dump=Mock(return_value=UiTree([])),
            refresh=Mock(return_value=UiTree([])),
            screen_text=Mock(return_value=[]),
            close_icon=Mock(return_value=None),
            click_node=Mock(),
            swipe_up=Mock(),
            back=Mock(),
        )

    def test_screen_text_uses_timeout_15_and_ocr_lock(self):
        adb = Mock()
        adb.screen_size.return_value = (1176, 2400)
        ui = Ui(adb, {}, use_u2=False)
        adb.screenshot.side_effect = lambda path: Path(path).write_bytes(b"png") or True
        with patch("coinbot.ui._OCR_LOCK") as lock, \
             patch("coinbot.ui.subprocess.run", return_value=SimpleNamespace(stdout="[]")) as run_mock:
            ui.screen_text()
        lock.__enter__.assert_called_once()
        lock.__exit__.assert_called_once()
        self.assertGreaterEqual(run_mock.call_args.kwargs["timeout"], 15)

    def test_balances_and_earnings_across_huawei_douyin_and_fanqie(self):
        ui_ks = self._make_ui(1176, 2400)
        ks = Kuaishou(ui_ks, Mock(observe=False), {})
        ks_nodes = [
            Node("金币 1288", "", "", "", Kuaishou.package, True, (147, 128, 355, 182)),
            Node("任务中心", "", "", "", Kuaishou.package, False, (113, 133, 317, 201)),
        ]
        self.assertTrue(ks.is_earnings(ks_nodes))
        self.assertEqual(ks.balance(ks_nodes), 1288)
        self.assertEqual(ks.balance([ks_nodes[0]]), 1288)

        ui_dy = self._make_ui(1216, 2640)
        dy = DouyinLite(ui_dy, Mock(observe=False), {})
        dy_sticky = [Node("金币收益46341", "", "", "", "", False, (171, 187, 473, 227))]
        self.assertTrue(dy.is_earnings(dy_sticky))
        self.assertEqual(dy.balance(dy_sticky), 46341)

        ui_fq = self._make_ui(1440, 3168)
        fq = FanqieTing(ui_fq, Mock(observe=False), {})
        fq_top = [
            Node("金币收益（0点自动兑现金）", "", "", "", "", False, (105, 268, 640, 318)),
            Node("0金币〉", "", "", "", "", False, (109, 388, 350, 477)),
        ]
        self.assertTrue(fq.is_earnings(fq_top))
        self.assertEqual(fq.balance(fq_top), 0)

        fq_scrolled = [
            Node("200金币", "", "", "", "", False, (134, 190, 277, 241)),
            Node("去提现>", "", "", "", "", False, (1221, 197, 1385, 236)),
        ]
        self.assertTrue(fq.is_earnings(fq_scrolled))
        self.assertEqual(fq.balance(fq_scrolled), 200)

    def test_claims_inline_checkin_and_skips_completed_or_unrelated_rows(self):
        ui = self._make_ui(1440, 3168)
        ui.adb.foreground_package.return_value = FanqieTing.package
        worker = Mock(observe=False)
        app = FanqieTing(ui, worker, {"safety.stop_keywords": ["安全验证"]})
        app.wait = Mock()
        app.scroll = Mock()

        top = [
            Node("金币收益（0点自动兑现金）", "", "", "", "", False, (105, 268, 640, 318)),
            Node("100金币〉", "", "", "", "", False, (109, 388, 350, 477)),
            Node("今日预约，明日一键领金币", "", "", "", "", False, (93, 2869, 709, 2920)),
            Node("去预约", "", "", "", "", False, (1128, 2869, 1274, 2916)),
        ]
        checkin_btn = Node("立即签到", "", "", "", "", False, (1103, 1856, 1300, 1904))
        row_page = [
            Node("金币收益（0点自动兑现金）", "", "", "", "", False, (105, 268, 640, 318)),
            Node("100金币〉", "", "", "", "", False, (109, 388, 350, 477)),
            Node("连续签到14天最高可获得107000金币", "", "", "", "", False, (93, 1903, 946, 1950)),
            checkin_btn,
        ]
        done_page = [
            Node("金币收益（0点自动兑现金）", "", "", "", "", False, (105, 268, 640, 318)),
            Node("10100金币〉", "", "", "", "", False, (109, 388, 380, 477)),
            Node("连续签到14天最高可获得107000金币", "", "", "", "", False, (93, 1903, 946, 1950)),
            Node("已签到", "", "", "", "", False, (1103, 1856, 1300, 1904)),
        ]
        app.page = Mock(side_effect=[top, row_page, done_page, done_page, done_page, done_page])
        claimed = app.claim_inline_checkin()
        self.assertEqual(claimed, 1)
        ui.click_node.assert_called_once_with(checkin_btn)
        worker.mark_checkin.assert_called_once()

    def test_douyin_rewarded_ad_close_and_offer_quit_and_timer_protection(self):
        ui = self._make_ui(1176, 2400)
        ui.adb.foreground_package.return_value = DouyinLite.package
        worker = Mock(observe=False)
        app = DouyinLite(ui, worker, {"safety.stop_keywords": ["安全验证"]})
        app.wait = Mock()

        # Timer + close X must NOT be closed prematurely by _unexpected_popup_close
        protected = [
            Node("42秒后可领奖励", "", "", "", "", False, (911, 193, 1242, 237)),
            Node("×", "", "", "", "", False, (1294, 200, 1326, 232)),
        ]
        self.assertIsNone(app._unexpected_popup_close(protected, allow_ocr=True))

        # Native "领取成功，关闭，按钮"
        close_btn = Node("领取成功，关闭，按钮", "", "", "", DouyinLite.package, True, (800, 150, 1100, 230))
        self.assertTrue(app.close_rewarded_ad([close_btn]))
        ui.click_node.assert_called_once_with(close_btn)

        # OCR "《领取成功×"
        ui.click_node.reset_mock()
        ocr_done = Node("《领取成功×", "", "", "", "", False, (780, 160, 1080, 220))
        self.assertTrue(app.close_rewarded_ad([ocr_done]))
        self.assertEqual(ui.click_node.call_count, 1)
        self.assertGreater(ui.click_node.call_args[0][0].center[0], 1020)

        # Offer dialog "再看一个视频额外获得" -> "坚持退出"
        ui.click_node.reset_mock()
        quit_btn = Node("坚持退出", "", "", "", DouyinLite.package, True, (360, 1400, 820, 1500))
        offer = [Node("再看一个视频额外获得800金币", "", "", "", "", False, (220, 1100, 960, 1200)), quit_btn]
        self.assertTrue(app.close_ad_offer(offer))
        ui.click_node.assert_called_once_with(quit_btn)

    def test_douyin_runs_ads_handles_zhuanqu_timer_and_30day_video_fallback(self):
        ui = self._make_ui(1216, 2640)
        ui.adb.foreground_package.return_value = DouyinLite.package
        worker = Mock(observe=False)
        app = DouyinLite(ui, worker, {})
        app.wait = Mock()
        app.scroll = Mock()
        app.claim_inline_checkin = Mock(return_value=0)
        app.ad = Mock(return_value=False)
        app.video = Mock()
        app.open_earnings = Mock(return_value=[])
        app._run_daily_tasks(time.monotonic() + 300)
        app.claim_inline_checkin.assert_called_once()
        self.assertEqual([c.kwargs["feed"] for c in app.ad.call_args_list], [False])
        app.video.assert_called_once()

        # special_countdown recognizes 限时专区 delimiter
        nodes = [
            node("新人看视频赚金币", 50, 300, 220),
            node("限时专区", 50, 500, 150),
            node("再看5秒可领60金币", 60, 560, 200),
            node("再看30秒可领200金币", 60, 420, 200),
        ]
        self.assertEqual(app.special_countdown(nodes), 30)

        # Fallback to 连续看视频30天 when DOUYIN_VIDEO is absent
        btn_30 = Node("去看视频", "", "", "", "", False, (960, 400, 1140, 460))
        hw_page = [
            Node("赚钱任务", "", "", "", "", False, (480, 120, 720, 180)),
            Node("连续看视频30天赚现金", "", "", "", "", False, (100, 390, 520, 450)),
            btn_30,
        ]
        app2 = DouyinLite(self._make_ui(1176, 2400), Mock(observe=False), {})
        app2.wait = Mock()
        app2.watch = Mock()
        app2.open_earnings = Mock(return_value=hw_page)
        app2._balance_page = Mock(side_effect=lambda nodes: nodes)
        app2.find_task = Mock(side_effect=[([], None), (hw_page, btn_30)])
        app2.tap = Mock(return_value=True)
        app2.page = Mock(return_value=[])
        app2.video(time.monotonic() + 120)
        app2.tap.assert_called_once_with(btn_30, "看视频赚金币：去看视频")
        app2.watch.assert_called_once()

    def test_ad_feed_stops_after_3_stalled_swipes_and_kuaishou_uses_drawer(self):
        ui = self._make_ui(500, 1000)
        worker = Mock(observe=False)
        ks_lite = KuaishouLite(ui, worker, {})
        ks_lite.guard = Mock(return_value=True)
        now = [0.0]
        ks_lite.wait = lambda s: now.__setitem__(0, now[0] + s)
        counter = Node("3/50", "", f"{KuaishouLite.package}:id/award_shopping_count_text_view",
                       "", KuaishouLite.package, False, (25, 282, 65, 310))
        ks_lite.page = Mock(return_value=[counter])
        with patch("coinbot.apps.base.time.monotonic", side_effect=lambda: now[0]):
            ks_lite.watch(300, ad_feed=True)
        self.assertEqual(ui.swipe_up.call_count, 2)

        # Kuaishou Huawei drawer flow
        ui2 = self._make_ui(1176, 2400)
        ks = Kuaishou(ui2, Mock(observe=False), {})
        ks.wait = Mock()
        sidebar = Node("侧边栏", "", "com.smile.gifmaker:id/featured_left_hamburger", "",
                       Kuaishou.package, True, (27, 105, 147, 225))
        drawer_task = Node("任务中心", "", "", "", Kuaishou.package, True, (611, 267, 895, 492))
        drawer_page = [
            Node("sideBarScroller", "", "", "", Kuaishou.package, False, (0, 0, 940, 2400)),
            drawer_task,
        ]
        earnings_page = [
            Node("任务中心", "", "", "", Kuaishou.package, False, (113, 133, 317, 201)),
            Node("金币 1288", "", "", "", Kuaishou.package, True, (147, 128, 355, 182)),
        ]
        self.assertFalse(ks.is_earnings(drawer_page))
        self.assertIs(ks.nav([sidebar]), sidebar)
        self.assertIs(ks.nav(drawer_page), drawer_task)
        ks.page = Mock(side_effect=[[sidebar], drawer_page, earnings_page])
        ks.tap = Mock(return_value=True)
        self.assertEqual(ks.open_earnings(), earnings_page)
        self.assertEqual(ks.tap.call_args_list, [call(sidebar, "打开赚钱页"), call(drawer_task, "打开赚钱页")])

        # FanqieTing's video card uses the rewarded-ad player.
        fq = FanqieTing(self._make_ui(), Mock(observe=False), {})
        self.assertIn("看视频赚金币", fq.rewarded_video_titles)
        self.assertEqual(fq.video_titles, ())
        self.assertEqual(fq.ad_feed_titles, ())



class Step4RegressionTests(unittest.TestCase):
    def _make_ui(self, w=1216, h=2640):
        return SimpleNamespace(
            width=w,
            height=h,
            adb=Mock(),
            dump=Mock(return_value=UiTree([])),
            refresh=Mock(return_value=UiTree([])),
            screen_text=Mock(return_value=[]),
            close_icon=Mock(return_value=None),
            click_node=Mock(),
            swipe_up=Mock(),
            back=Mock(),
        )

    def test_balance_ignores_33digit_rolling_spinner_and_reads_actual_coins(self):
        ui = self._make_ui(1216, 2640)
        ks = Kuaishou(ui, Mock(observe=False), {})
        nodes = [
            Node("金币601234567899012345678960123456789", "", "", "", Kuaishou.package, False, (105, 360, 400, 440)),
            Node("我的金币", "", "", "", Kuaishou.package, False, (105, 358, 211, 363)),
            Node("696", "", "", "", Kuaishou.package, False, (108, 410, 190, 440)),
        ]
        self.assertEqual(ks.balance(nodes), 696)

    def test_fanqie_is_earnings_accepts_split_ocr_coins_and_cash_bar(self):
        ui = self._make_ui(1216, 2640)
        fq = FanqieTing(ui, Mock(observe=False), {})
        split_bar = [
            Node("028", "", "", "", "", False, (70, 190, 140, 222)),
            Node("金币", "", "", "", "", False, (240, 190, 305, 222)),
            Node("去提现>", "", "", "", "", False, (1020, 192, 1180, 224)),
        ]
        self.assertTrue(fq.is_earnings(split_bar))

    def test_scroll_to_top_clicks_back_to_top_button_when_visible(self):
        ui = self._make_ui(1216, 2640)
        ui.adb.foreground_package.return_value = DouyinLite.package
        dy = DouyinLite(ui, Mock(observe=False), {"safety.stop_keywords": []})
        dy.wait = Mock()
        top_btn = Node("返回顶部", "", "", "", "", False, (992, 189, 1155, 227))
        dy.scroll_to_top([top_btn])
        ui.click_node.assert_called_once_with(top_btn)

    def test_find_task_recovers_from_mid_scroll_overlay_via_close_or_back(self):
        ui = self._make_ui(1176, 2400)
        ui.adb.foreground_package.return_value = FanqieTing.package
        fq = FanqieTing(ui, Mock(observe=False), {"safety.stop_keywords": []})
        fq.wait = Mock()
        fq.scroll = Mock()
        top = [
            Node("金币收益（0点自动兑现金）", "", "", "", "", False, (105, 220, 600, 270)),
            Node("0金币〉", "", "", "", "", False, (105, 330, 300, 380)),
        ]
        overlay = [Node("恭喜获得预约礼包", "", "", "", "", False, (320, 580, 860, 640))]
        watch_btn = Node("立即观看", "", "", "", "", False, (950, 1600, 1120, 1650))
        target = [
            Node("200金币", "", "", "", "", False, (90, 170, 220, 200)),
            Node("去提现>", "", "", "", "", False, (1000, 170, 1140, 200)),
            Node("看视频赚金币", "", "", "", "", False, (100, 1590, 420, 1640)),
            watch_btn,
        ]
        fq.open_earnings = Mock(return_value=top)
        fq.page = Mock(side_effect=[overlay, target])
        nodes, btn = fq.find_task(fq.rewarded_video_titles, fq.ad_actions)
        ui.back.assert_called_once()
        self.assertIs(btn, watch_btn)

    def test_ad_tolerates_slow_transition_and_run_ads_preserves_ad_feed_budget(self):
        ui = self._make_ui(1216, 2640)
        ui.adb.foreground_package.return_value = Kuaishou.package
        worker = Mock(observe=False, stopped_ad_apps=set())
        ks = Kuaishou(ui, worker, {"safety.stop_keywords": []})
        ks.wait = Mock()
        ad_btn = Node("领福利", "", "", "", Kuaishou.package, True, (960, 790, 1170, 890))
        earnings = [Node("任务中心", "", "", "", Kuaishou.package, False, (117, 170, 325, 240))]
        before = earnings + [node("金币:1000", 140, 275)]
        after = earnings + [node("金币:1600", 140, 275)]
        ks.open_earnings = Mock(side_effect=[before, after])
        ks._read_page = Mock(return_value=after)
        done_ad = [
            Node("已领取600金币", "", "", "", Kuaishou.package, False, (100, 200, 400, 250)),
            Node("关闭", "", "", "", Kuaishou.package, True, (1000, 180, 1120, 250)),
        ]
        ks.find_task = Mock(return_value=(earnings, ad_btn))
        ks.page = Mock(side_effect=[earnings, done_ad, done_ad, earnings])
        self.assertTrue(ks.ad(ks.ad_titles, 75, feed=False))
        worker.mark_reward.assert_called_once_with(600)

        # Check _run_ads reserves feed_reserve before launching Ad#2
        ks2 = Kuaishou(ui, Mock(observe=False), {})
        ks2.scroll_to_top = Mock()
        ks2.open_earnings = Mock(return_value=earnings)
        ks2.ad = Mock(return_value=True)
        now = [0.0]

        def fake_ad(titles, budget, feed=False):
            now[0] += 110.0 if not feed else 60.0
            return True

        ks2.ad.side_effect = fake_ad
        with patch("coinbot.apps.base.time.monotonic", side_effect=lambda: now[0]):
            ks2._run_ads(deadline=200.0, total_budget=200.0)
        # Ad #2 would leave only 30 seconds after the feed reserve, so the feed runs next.
        calls = [(c.args[0], c.kwargs["feed"]) for c in ks2.ad.call_args_list]
        self.assertEqual(calls, [(ks2.ad_titles, False), (ks2.ad_feed_titles, True)])


    def test_douyin_overlay_checkin_not_treated_as_earnings_and_skips_tomorrow(self):
        ui = self._make_ui(1216, 2640)
        dy = DouyinLite(ui, Mock(observe=False), {})
        overlay = [
            Node("赚钱任务", "", "", "", "", False, (500, 182, 715, 234)),
            Node("明日签到+11800金币", "", "", "", "", False, (380, 760, 840, 820)),
            Node("明天再来", "", "", "", "", False, (520, 1680, 700, 1730)),
            Node("签到提醒", "", "", "", "", False, (480, 1830, 640, 1880)),
        ]
        self.assertFalse(dy.is_earnings(overlay))

        signed_card = [
            Node("新人签到领金币", "", "", "", "", False, (197, 1642, 553, 1690)),
            Node("明日领", "", "", "", "", False, (547, 1824, 639, 1854)),
            Node("去查看", "", "", "", "", False, (980, 1680, 1109, 1722)),
        ]
        self.assertIsNone(dy._inline_checkin_target(signed_card))


class DailyRewardTests(unittest.TestCase):
    def make_app(self, adapter):
        ui = SimpleNamespace(
            width=1000, height=2200, adb=Mock(), dump=Mock(return_value=UiTree([])),
            refresh=Mock(return_value=UiTree([])), screen_text=Mock(),
            close_icon=Mock(return_value=None), click_node=Mock(), back=Mock(),
        )
        ui.adb.foreground_package.return_value = adapter.package
        worker = Mock(observe=False)
        app = adapter(ui, worker, {"safety.stop_keywords": ["安全验证"]})
        app.wait = Mock()
        app.scroll = Mock()
        return app, ui, worker

    def screens(self, ui, *frames):
        ui.screen_text.side_effect = lambda: frames[min(ui.click_node.call_count, len(frames) - 1)]

    def test_douyin_signs_from_the_ocr_misread_calendar(self):
        app, ui, worker = self.make_app(DouyinLite)
        go = node("去签到", 801, 927, 120)
        claim = node("立即签到领0160000", 230, 1947, 540)
        header = node("赚钱任务", 400, 122, 200)
        self.screens(
            ui, [header, node("金币:7256", 90, 180), node("签到30天，", 110, 891, 250), go],
            [header, node("釜到30头，", 100, 932, 435),
             node("每天都能领金币", 321, 1018, 358),
             node("签满30天额外得80000", 55, 1762, 540), claim],
            [header, node("金币:167256", 90, 180), node("签到成功", 340, 1110, 320)],
        )
        self.assertEqual(app.claim_inline_checkin(), 1)
        self.assertEqual(ui.click_node.call_args_list, [call(go), call(claim)])
        worker.mark_checkin.assert_called_once()
        worker.mark_reward.assert_called_once_with(160000)

    def test_fanqie_signs_without_bonus_and_declines_widget_offer(self):
        app, ui, worker = self.make_app(FanqieTing)
        header = node("金币收益", 90, 110)
        go = node("立即签到", 780, 858, 120)
        claim = node("立即签到", 202, 1398, 156)
        close = node("×", 487, 1744, 26)
        decline = node("暂不添加", 213, 1514, 175)
        self.screens(
            ui, [header, node("连续签到14天最高可获得107000金币", 55, 906, 610), go],
            [header, node("今日签到领10000金币", 80, 494, 480),
             node("今日签到可领", 104, 729, 208), claim,
             node("额外领11750金币", 568, 1398, 234)],
            [header, node("今日签到成功", 80, 494, 360),
             node("看视频再领1750金币", 230, 1398, 540), close],
            [header, node("添加「福利组件」到桌面", 170, 1273, 660),
             decline, node("立即添加", 602, 1514, 185)],
            [header, node("11038金币", 90, 223, 190)],
        )
        self.assertEqual(app.claim_inline_checkin(), 1)
        self.assertEqual(ui.click_node.call_args_list, [call(go), call(claim), call(close), call(decline)])
        worker.mark_checkin.assert_called_once()

    def test_toutiao_verifies_that_the_calendar_gained_a_day(self):
        app, ui, worker = self.make_app(ToutiaoLite)
        header = node("现金收益", 90, 110)
        go = node("去领取", 790, 1140, 120)
        claim = node("签到最高领5·4元", 250, 1420, 500)
        title = node("7天签到最高得36·3元", 175, 618, 475)
        close = node("×", 486, 1792, 29)
        self.screens(
            ui, [header, node("今日签到最高领5·4元", 87, 1135, 480), go],
            [header, title, node("已连签1/7天，签到获提现特权", 174, 676, 543), claim],
            [header, title, node("已连签2/7天，签到获提现特权", 174, 676, 543),
             node("去赚更多", 310, 1420, 370), close],
            [header, node("7天签到最高得36·3元", 82, 730, 350), node("今日已完成", 790, 730, 134)],
        )
        self.assertEqual(app.claim_inline_checkin(), 1)
        self.assertEqual(ui.click_node.call_args_list, [call(go), call(claim), call(close)])
        worker.mark_checkin.assert_called_once()

    def test_douyin_checks_the_split_floating_chest_before_ads(self):
        app, ui, worker = self.make_app(DouyinLite)
        header = node("赚钱任务", 380, 122, 240)
        chest = node("箱得金币", 812, 2059, 138)
        close = node("开心收下", 373, 1367, 255)
        self.screens(
            ui, [header, node("金币:1305", 90, 180), node("开", 744, 2059, 22), chest],
            [header, node("获得开宝箱奖励", 280, 805, 435),
             node("看指定视频再赚", 290, 1223, 420), close],
            [header, node("金币:1350", 90, 180), node("15分59秒后领", 764, 2059, 200)],
        )
        app._run_ads = Mock(side_effect=lambda *args: worker.mark_reward.assert_called_once_with(45))
        app.video = Mock()
        app._run_daily_tasks(time.monotonic() + 60)
        self.assertEqual(ui.click_node.call_args_list, [call(chest), call(close)])

    def test_chest_does_not_count_cooldowns_or_unchanged_receipts_as_paid(self):
        for adapter, text in ((KuaishouLite, "点击领140"), (FanqieTing, "领1000金币")):
            with self.subTest(adapter=adapter):
                app, ui, worker = self.make_app(adapter)
                header = node("金币收益", 45, 123)
                balance = node("1000金币", 46, 239)
                unrelated = node("已领取200金币", 95, 736, 260)
                chest = node(text, 787, 1820, 140)
                self.screens(ui, [header, balance, unrelated, chest],
                             [header, balance, unrelated, node("9分50秒", 787, 1820, 140)])
                with self.assertLogs(app.log, level="INFO") as logs:
                    app.claim_inline_checkin()
                ui.click_node.assert_called_once_with(chest)
                worker.mark_reward.assert_not_called()
                worker.mark_unverified_reward.assert_called_once()
                self.assertIn("入账待核实", "\n".join(logs.output))

    def test_unrelated_sidebar_reward_and_cooling_chest_are_untouched(self):
        app, ui, worker = self.make_app(FanqieTing)
        self.screens(
            ui, [node("金币收益", 45, 123), node("随时点击，随时领", 50, 500, 280),
                 node("立即领取", 795, 580, 130), node("领1000金币", 795, 841, 130),
                 node("9分50秒", 787, 1820, 140)],
        )
        self.assertEqual(app.claim_inline_checkin(), 0)
        ui.click_node.assert_not_called()
        worker.mark_reward.assert_not_called()

    def test_toutiao_records_chest_opened_by_the_navigation_tab(self):
        app, ui, worker = self.make_app(ToutiaoLite)
        tab = node("开宝箱", 385, 2087, 110)
        close = node("×", 487, 1790, 26)
        earnings = [node("现金收益", 72, 184), node("6分59秒", 789, 2050, 144)]
        self.screens(
            ui, [tab],
            earnings + [node("恭喜获得新人大额奖励", 195, 711, 610),
                        node("前三天首开宝箱得超大额奖励", 170, 1004, 670), close],
            earnings,
        )
        self.assertEqual(app.open_earnings(), earnings)
        self.assertEqual(ui.click_node.call_args_list, [call(tab), call(close)])
        worker.mark_reward.assert_not_called()
        worker.mark_unverified_reward.assert_called_once()

    def test_fanqie_mall_signin_reports_no_receipt_and_returns_to_earnings(self):
        app, ui, worker = self.make_app(FanqieTing)
        mall = node("商城", 277, 2110, 65)
        cash = node("领现金", 661, 2110, 105)
        button = node("立即领取", 790, 710, 140)
        earnings = [node("金币收益", 55, 105), node("4100金币", 56, 214), mall, cash]
        mall_page = [node("每日签到领金币50", 70, 710, 440), button, mall, cash]
        self.screens(ui, earnings, mall_page, mall_page, earnings)
        with self.assertLogs(app.log, level="WARNING") as logs:
            self.assertEqual(app.claim_inline_checkin(), 0)
        self.assertEqual(ui.click_node.call_args_list, [call(mall), call(button), call(cash)])
        worker.mark_checkin.assert_not_called()
        self.assertIn("商城签到", "\n".join(logs.output))
        self.assertIn("未确认", "\n".join(logs.output))

    def test_real_douyin_scrolled_header_and_signin_overlay_are_distinguished(self):
        app, _, _ = self.make_app(DouyinLite)
        heading = node("<金币收益71786", 74, 145, 272)
        go = node("去签到", 800, 927, 120)
        scrolled = [heading, node("签到30天，", 110, 891, 250), go]
        self.assertTrue(app.is_earnings(scrolled))
        self.assertEqual(app.balance(scrolled), 71786)
        overlay = scrolled + [
            node("每天都能领金币", 321, 1018, 358),
            node("签满30天额外得80000", 55, 1762, 540),
            node("立即签到领0160000", 230, 1947, 540),
        ]
        self.assertFalse(app.is_earnings(overlay))

    def test_mall_signin_retries_once_if_the_first_click_was_covered_by_the_coupon(self):
        app, ui, worker = self.make_app(FanqieTing)
        mall = node("商城", 277, 2110, 65)
        cash = node("领现金", 661, 2110, 105)
        button = node("立即领取", 790, 710, 140)
        close = node("×", 488, 1506, 24)
        earnings = [node("金币收益", 55, 105), node("4100金币", 56, 214), mall, cash]
        title = node("每日签到领金币50", 70, 710, 440)
        mall_page = [title, button, mall, cash]
        self.screens(
            ui, earnings, mall_page,
            mall_page + [node("平台畅听新人券", 283, 701, 436),
                         node("立即领取", 310, 1240, 380), close],
            mall_page, [title, node("今日已签到", 790, 710, 140), mall, cash],
            earnings,
        )
        self.assertEqual(app.claim_inline_checkin(), 1)
        self.assertEqual(ui.click_node.call_args_list, [call(mall), call(button), call(close), call(button), call(cash)])
        worker.mark_checkin.assert_called_once()

    def test_toutiao_notification_offer_does_not_interrupt_signin_after_the_chest(self):
        app, ui, worker = self.make_app(ToutiaoLite)
        heading = node("现金收益", 75, 270, 170)
        chest = node("开宝箱得金币", 766, 2055, 164)
        close = node("×", 484, 1740, 32)
        skip = node("×", 485, 1580, 30)
        checkin = node("去领取", 790, 1020, 130)
        self.screens(
            ui, [heading, chest],
            [heading, node("恭喜获得开宝箱奖励", 270, 690, 460), close],
            [heading, node("打开系统通知得奖励", 210, 803, 580),
             node("去打开系统通知", 300, 1256, 400), skip],
            [heading, node("今日签到最高领5·4元", 90, 1020, 440), checkin],
            [heading, node("签到成功", 390, 980, 220)],
        )
        self.assertEqual(app.claim_inline_checkin(), 1)
        self.assertEqual(ui.click_node.call_args_list, [call(chest), call(close), call(skip), call(checkin)])
        worker.mark_reward.assert_not_called()
        self.assertEqual(worker.mark_unverified_reward.call_count, 2)
        worker.mark_checkin.assert_called_once()

    def test_chest_with_missing_receipt_requires_a_new_cooldown_and_balance(self):
        app, ui, worker = self.make_app(FanqieTing)
        chest = node("领1000金币", 786, 1828, 140)
        header = node("金币收益", 75, 115, 170)
        self.screens(ui, [header, node("3022金币", 76, 212, 140), chest],
                     [header, node("4022金币", 76, 212, 140), node("9分51秒", 786, 1828, 140)])
        app.claim_inline_checkin()
        ui.click_node.assert_called_once_with(chest)
        worker.mark_reward.assert_called_once_with(1000)

    def test_guafen_uses_the_gray_cross_when_ocr_reads_the_title_as_claw(self):
        app, ui, _ = self.make_app(Kuaishou)
        header = node("任务中心", 100, 120, 170)
        visible = [header, node("看广告得金币", 83, 1145, 305), node("领福利", 786, 1145, 140)]
        title = node("爪分百亿金币", 350, 835, 300)
        close = node("×", 900, 470, 24)
        ui.close_icon.return_value = close
        self.screens(ui, visible + [title, node("立即参与", 374, 1335, 252)], visible)
        self.assertEqual(app.find_task(AD, ("领福利",)), (visible, visible[-1]))
        ui.click_node.assert_called_once_with(close)
        regions = ui.close_icon.call_args.args[0]
        self.assertEqual(ui.close_icon.call_args.kwargs["min_contrast"], 35)
        x, y = close.center
        self.assertTrue(any(left < x < right and top < y < bottom for left, top, right, bottom in regions))

    def test_guafen_blocks_task_buttons_behind_it_without_clicking_participate(self):
        app, ui, _ = self.make_app(KuaishouLite)
        header = node("任务中心", 100, 120, 170)
        self.assertTrue(app.is_earnings([header, node("瓜分百亿金币", 370, 283, 260)]))
        covered = [header, node("瓜分百亿金币", 350, 835, 300), node("立即参与", 374, 1335, 252)]
        self.screens(ui, covered)
        self.assertFalse(app.is_earnings(covered))
        self.assertEqual(app.page(), [])
        ui.click_node.assert_not_called()

    def test_guafen_does_not_click_while_a_verification_is_visible(self):
        app, ui, _ = self.make_app(Kuaishou)
        self.screens(ui, [node("爪分百亿金币", 350, 835, 300), node("×", 900, 470, 24),
                          node("安全验证", 384, 1040, 230)])
        with self.assertRaises(safety.SafetyStop):
            app.page()
        ui.click_node.assert_not_called()

    def test_guafen_is_cleared_before_the_app_yields_to_the_round_wait(self):
        app, ui, _ = self.make_app(Kuaishou)
        close = node("×", 900, 470, 24)
        self.screens(ui, [node("瓜分百亿金币", 350, 835, 300), close],
                     [node("任务中心", 100, 120, 170)])
        with patch.object(BaseApp, "run"):
            app.run(220, ads_only=True)
        ui.click_node.assert_called_once_with(close)


class ContinuousAdsTests(unittest.TestCase):
    def record_rounds(self, *, resume=None, rounds=0, visits=4, midnight_after=None):
        cfg = Config({
            "apps": [{"id": "kuaishou_lite"}, {"id": "douyin_lite"}],
            "schedule": {
                "rounds": rounds, "repeat_ads_only": True,
                "resume_at": {"example": resume} if resume else {},
            },
        })
        device = {"serial": "example", "alias": "test"}
        worker = Worker(device, cfg)
        records = []
        clock = Mock()
        clock.today.return_value = date(2026, 11, 28)

        def fake_app(app_id, *, ads_only=False):
            state = worker.snapshot()
            records.append((app_id, ads_only, state["round"], state.get("phase")))
            if len(records) == midnight_after:
                clock.today.return_value = date(2026, 11, 29)
            if len(records) == visits:
                worker.stop()
            return True

        worker.run_app = fake_app
        worker._sleep = Mock()
        with (patch("coinbot.worker.Adb") as adb, patch("coinbot.worker.Ui"),
              patch("coinbot.worker.date", clock, create=True)):
            adb.return_value.installed_packages.return_value = [KuaishouLite.package, DouyinLite.package]
            worker.run()
        return records, worker

    def test_full_first_round_then_repeated_ad_rounds_until_stop(self):
        records, worker = self.record_rounds(visits=5)
        self.assertEqual(records, [
            ("kuaishou_lite", False, 1, "initial"),
            ("douyin_lite", False, 1, "initial"),
            ("kuaishou_lite", True, 2, "ads"),
            ("douyin_lite", True, 2, "ads"),
            ("kuaishou_lite", True, 3, "ads"),
        ])
        worker._sleep.assert_called_once()
        self.assertEqual(worker.snapshot()["state"], "stopped")

    def test_new_day_interrupts_ad_rotation_for_the_daily_plan(self):
        records, _ = self.record_rounds(visits=6, midnight_after=3)
        self.assertEqual(records, [
            ("kuaishou_lite", False, 1, "initial"),
            ("douyin_lite", False, 1, "initial"),
            ("kuaishou_lite", True, 2, "ads"),
            ("kuaishou_lite", False, 3, "initial"),
            ("douyin_lite", False, 3, "initial"),
            ("kuaishou_lite", True, 4, "ads"),
        ])

    def test_new_day_rechecks_apps_visited_before_midnight_in_the_first_round(self):
        records, _ = self.record_rounds(visits=4, midnight_after=1)
        self.assertEqual(records, [
            ("kuaishou_lite", False, 1, "initial"),
            ("kuaishou_lite", False, 2, "initial"),
            ("douyin_lite", False, 2, "initial"),
            ("kuaishou_lite", True, 3, "ads"),
        ])

    def test_resume_an_unfinished_first_round_from_the_active_app(self):
        records, _ = self.record_rounds(resume="douyin_lite", visits=3)
        self.assertEqual(records, [
            ("douyin_lite", False, 1, "initial"),
            ("kuaishou_lite", True, 2, "ads"),
            ("douyin_lite", True, 2, "ads"),
        ])

    def test_resume_a_completed_first_round_directly_in_ads(self):
        records, _ = self.record_rounds(resume="ads", visits=2)
        self.assertEqual(records, [
            ("kuaishou_lite", True, 2, "ads"),
            ("douyin_lite", True, 2, "ads"),
        ])

    def test_explicit_finite_rounds_run_the_full_plan_each_time(self):
        records, worker = self.record_rounds(rounds=2, visits=99)
        self.assertEqual([(app, ads_only, number) for app, ads_only, number, _ in records], [
            ("kuaishou_lite", False, 1), ("douyin_lite", False, 1),
            ("kuaishou_lite", False, 2), ("douyin_lite", False, 2),
        ])
        self.assertEqual(worker.snapshot()["state"], "finished")

    def test_ad_round_uses_both_ad_paths_without_running_the_initial_plan(self):
        ui = SimpleNamespace(adb=Mock(), launch=Mock(return_value=True), width=1000, height=2200)
        worker = Mock(observe=False)
        app = KuaishouLite(ui, worker, {"runtime.fresh_launch": False})
        app.wait = Mock()
        app._read_page = Mock(return_value=[])
        app.open_earnings = Mock(return_value=[])
        app._run_daily_tasks = Mock()
        app.ad = Mock(side_effect=[True, False, True])
        app.run(220, ads_only=True)
        app._run_daily_tasks.assert_not_called()
        self.assertEqual([(c.args[0], c.kwargs["feed"]) for c in app.ad.call_args_list], [
            (AD, False), (AD, False), (AD_FEED, True),
        ])
        self.assertGreater(app.ad.call_args_list[0].args[1], 210)

    def test_desktop_stop_uses_the_configured_workbench_port(self):
        import stop
        example = Path(__file__).resolve().parents[1] / "config.example.yaml"
        with (patch.dict("os.environ", {"COINBOT_CONFIG": str(example)}),
              patch("stop.listening_pids", return_value=set()) as listening, patch("builtins.print")):
            self.assertEqual(stop.main(), 0)
        listening.assert_called_once_with(Config.load(example).get("runtime.dashboard_port"))

    def test_manual_stop_is_checked_before_starting_an_app(self):
        ui = SimpleNamespace(adb=Mock(), launch=Mock())
        worker = Mock(observe=False)
        worker.gate.side_effect = safety.StopRun
        app = KuaishouLite(ui, worker, {})
        app.wait = Mock()
        with self.assertRaises(safety.StopRun):
            app.run(220, ads_only=True)
        ui.launch.assert_not_called()
        ui.adb.force_stop.assert_not_called()


class RewardPriorityTests(unittest.TestCase):
    def make_app(self, adapter=KuaishouLite, worker=None):
        if worker is None:
            worker = Worker({"serial": "test"}, SimpleNamespace(app_order=[]))
        ui = SimpleNamespace(adb=Mock(), launch=Mock(return_value=True), width=500, height=1000)
        app = adapter(ui, worker, {"runtime.fresh_launch": False})
        app.wait = Mock()
        return app

    def prepare_ad(self, payout, *, adapter=KuaishouLite, worker=None, receipt_amount=None):
        app = self.make_app(adapter, worker)
        heading = node("任务中心", 30, 40)
        before = [heading, node("金币:1000", 30, 80)]
        after = [heading, node(f"金币:{1000 + payout}", 30, 80)]
        done = [node("领取成功" if receipt_amount is None else f"已领取{receipt_amount}金币", 50, 350),
                node("关闭广告", 400, 130)]
        app.open_earnings = Mock(side_effect=[before, after])
        app.find_task = Mock(return_value=(before, node("领福利", 360, 500)))
        app.page = Mock(side_effect=[done, done, after])
        app._read_page = Mock(return_value=after)
        app.guard = Mock(return_value=True)
        app.tap = Mock(return_value=True)
        app.watch = Mock()
        return app

    def test_daily_video_is_attempted_before_ads(self):
        app = self.make_app()
        app.open_earnings = Mock(return_value=[])
        calls = Mock()
        app.claim_inline_checkin = calls.signin
        app.video = calls.video
        app._run_ads = calls.ads

        app.run(220)

        self.assertEqual([item[0] for item in calls.mock_calls], ["signin", "video", "ads"])

    def test_fanqie_prioritizes_the_rewarded_video_card_over_the_ad_card(self):
        app = self.make_app(FanqieTing)
        app.ad = Mock(return_value=False)

        app.run(220, ads_only=True)

        titles = [request.args[0] for request in app.ad.call_args_list]
        self.assertEqual(len(titles), 2)
        self.assertIn("看视频赚金币", titles[0])
        self.assertEqual(titles[1], AD)

    def test_verified_nine_stops_only_the_same_app_on_the_same_device(self):
        first = self.prepare_ad(9)
        self.assertTrue(first.ad(AD, 75))
        self.assertEqual(first.worker.snapshot()["coins_credited"], 9)

        next_visit = self.prepare_ad(40, worker=first.worker)
        self.assertFalse(next_visit.ad(AD, 75))
        next_visit.open_earnings.assert_not_called()
        self.assertTrue(next_visit.ad(AD_FEED, 75, feed=True))
        self.assertTrue(self.prepare_ad(40, adapter=Kuaishou, worker=first.worker).ad(AD, 75))
        self.assertTrue(self.prepare_ad(40).ad(AD, 75))

    def test_exactly_ten_and_unverified_unchanged_balance_allow_future_ads(self):
        unknown = self.prepare_ad(0)
        self.assertFalse(unknown.ad(AD, 75))
        self.assertEqual(unknown.worker.snapshot()["rewards_unverified"], 1)
        ten = self.prepare_ad(10, worker=unknown.worker)
        self.assertTrue(ten.ad(AD, 75))
        self.assertTrue(self.prepare_ad(11, worker=unknown.worker).ad(AD, 75))

    def test_explicit_zero_receipt_with_stable_balance_also_stops_ads(self):
        zero = self.prepare_ad(0, receipt_amount=0)
        zero.ad(AD, 75)

        next_visit = self.prepare_ad(40, worker=zero.worker)
        self.assertFalse(next_visit.ad(AD, 75))
        next_visit.open_earnings.assert_not_called()
        self.assertEqual(zero.worker.snapshot()["coins_credited"], 0)


if __name__ == "__main__":
    unittest.main()
