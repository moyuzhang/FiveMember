"""
公共模块单元测试

测试覆盖:
- 事件总线 (event_bus)
- 状态机 (state_machine)
- 应用初始化 (bootstrap)
"""
import os
import sys
import time
import unittest
from unittest.mock import Mock, patch
from enum import Enum

# 添加项目根目录到路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from common.event_bus import (
    EventPriority, Event, EventBus, get_event_bus
)
from common.state_machine import (
    Transition, StateChange, StateMachine, SiteStateMachine
)
from common.bootstrap import (
    StartupPhase, ServiceDescriptor, ApplicationContext, Application
)


class TestEventBus(unittest.TestCase):
    """事件总线测试"""

    def setUp(self):
        """每个测试前创建新的事件总线"""
        self.bus = EventBus()

    def tearDown(self):
        """每个测试后关闭事件总线"""
        self.bus.shutdown()

    def test_subscribe_and_emit(self):
        """测试订阅和发送"""
        callback = Mock()
        self.bus.subscribe("test_event", callback)

        self.bus.emit("test_event", {"data": "value"})

        callback.assert_called_once()
        event = callback.call_args[0][0]
        self.assertEqual(event.name, "test_event")
        self.assertEqual(event.data["data"], "value")

    def test_multiple_subscribers(self):
        """测试多个订阅者"""
        callback1 = Mock()
        callback2 = Mock()

        self.bus.subscribe("test_event", callback1)
        self.bus.subscribe("test_event", callback2)

        self.bus.emit("test_event")

        callback1.assert_called_once()
        callback2.assert_called_once()

    def test_priority_order(self):
        """测试优先级顺序"""
        order = []

        def callback_low(event):
            order.append("low")

        def callback_high(event):
            order.append("high")

        def callback_normal(event):
            order.append("normal")

        self.bus.subscribe("test_event", callback_low, priority=EventPriority.LOW)
        self.bus.subscribe("test_event", callback_high, priority=EventPriority.HIGH)
        self.bus.subscribe("test_event", callback_normal, priority=EventPriority.NORMAL)

        self.bus.emit("test_event")

        # 高优先级应该先执行
        self.assertEqual(order[0], "high")
        self.assertEqual(order[1], "normal")
        self.assertEqual(order[2], "low")

    def test_unsubscribe(self):
        """测试取消订阅"""
        callback = Mock()
        sub_id = self.bus.subscribe("test_event", callback)

        # 取消订阅
        self.bus.unsubscribe(sub_id)

        # 发送事件
        self.bus.emit("test_event")

        # 回调不应该被调用
        callback.assert_not_called()

    def test_wildcard_subscription(self):
        """测试通配符订阅"""
        callback = Mock()
        self.bus.subscribe("user.*", callback)

        self.bus.emit("user.login")
        self.bus.emit("user.logout")
        self.bus.emit("order.created")  # 不应该触发

        self.assertEqual(callback.call_count, 2)

    def test_event_filter(self):
        """测试事件过滤器"""
        callback = Mock()

        # 只处理 level > 5 的事件
        self.bus.subscribe(
            "level_event",
            callback,
            filter_func=lambda e: e.data.get("level", 0) > 5
        )

        self.bus.emit("level_event", {"level": 3})  # 不触发
        self.bus.emit("level_event", {"level": 10})  # 触发

        callback.assert_called_once()

    def test_decorator(self):
        """测试装饰器"""
        callback = Mock()

        @self.bus.on("decorated_event")
        def handler(event):
            callback(event)

        self.bus.emit("decorated_event")

        callback.assert_called_once()


class TestStateMachine(unittest.TestCase):
    """状态机测试"""

    class TestState(Enum):
        """测试状态"""
        A = "a"
        B = "b"
        C = "c"
        D = "d"

    def setUp(self):
        """创建测试状态机"""
        self.sm = StateMachine(self.TestState.A, "TestMachine")

        # 定义转换
        self.sm.add_transition(self.TestState.A, self.TestState.B, "a_to_b")
        self.sm.add_transition(self.TestState.B, self.TestState.C, "b_to_c")
        self.sm.add_transition(self.TestState.C, self.TestState.A, "c_to_a")
        self.sm.add_transition(self.TestState.A, self.TestState.D, "a_to_d")

    def test_initial_state(self):
        """测试初始状态"""
        self.assertEqual(self.sm.state, self.TestState.A)

    def test_trigger_transition(self):
        """测试触发转换"""
        result = self.sm.trigger("a_to_b")

        self.assertTrue(result)
        self.assertEqual(self.sm.state, self.TestState.B)

    def test_invalid_trigger(self):
        """测试无效触发器"""
        result = self.sm.trigger("invalid")

        self.assertFalse(result)
        self.assertEqual(self.sm.state, self.TestState.A)

    def test_transition_chain(self):
        """测试转换链"""
        self.sm.trigger("a_to_b")
        self.sm.trigger("b_to_c")
        self.sm.trigger("c_to_a")

        self.assertEqual(self.sm.state, self.TestState.A)

    def test_can_transition(self):
        """测试转换检查"""
        self.assertTrue(self.sm.can_transition(self.TestState.B))
        self.assertFalse(self.sm.can_transition(self.TestState.C))

    def test_on_enter_callback(self):
        """测试进入回调"""
        callback = Mock()
        self.sm.on_enter(self.TestState.B, callback)

        self.sm.trigger("a_to_b")

        callback.assert_called_once()

    def test_on_exit_callback(self):
        """测试退出回调"""
        callback = Mock()
        self.sm.on_exit(self.TestState.A, callback)

        self.sm.trigger("a_to_b")

        callback.assert_called_once()

    def test_on_change_callback(self):
        """测试状态变更回调"""
        callback = Mock()
        self.sm.on_change(callback)

        self.sm.trigger("a_to_b")

        callback.assert_called_once()
        args = callback.call_args[0]
        self.assertEqual(args[0], self.TestState.A)
        self.assertEqual(args[1], self.TestState.B)

    def test_guard_condition(self):
        """测试守卫条件"""
        sm = StateMachine(self.TestState.A)

        # 添加带守卫条件的转换
        guard_value = {"allow": False}
        sm.add_transition(
            self.TestState.A,
            self.TestState.B,
            "guarded",
            guard=lambda: guard_value["allow"]
        )

        # 守卫条件为False，转换失败
        result = sm.trigger("guarded")
        self.assertFalse(result)
        self.assertEqual(sm.state, self.TestState.A)

        # 守卫条件为True，转换成功
        guard_value["allow"] = True
        result = sm.trigger("guarded")
        self.assertTrue(result)
        self.assertEqual(sm.state, self.TestState.B)

    def test_history(self):
        """测试历史记录"""
        self.sm.trigger("a_to_b")
        self.sm.trigger("b_to_c")

        history = self.sm.history

        self.assertEqual(len(history), 2)
        self.assertEqual(history[0].from_state, self.TestState.A)
        self.assertEqual(history[0].to_state, self.TestState.B)

    def test_available_triggers(self):
        """测试可用触发器"""
        triggers = self.sm.get_available_triggers()

        self.assertIn("a_to_b", triggers)
        self.assertIn("a_to_d", triggers)

    def test_available_states(self):
        """测试可用状态"""
        states = self.sm.get_available_states()

        self.assertIn(self.TestState.B, states)
        self.assertIn(self.TestState.D, states)
        self.assertNotIn(self.TestState.C, states)


class TestSiteStateMachine(unittest.TestCase):
    """站点状态机测试"""

    def test_predefined_transitions(self):
        """测试预定义转换"""
        sm = SiteStateMachine("TestSite")

        # 初始状态
        self.assertEqual(sm.state, SiteStateMachine.State.NOT_LOGGED_IN)

        # 登录流程
        self.assertTrue(sm.trigger("start_login"))
        self.assertEqual(sm.state, SiteStateMachine.State.LOGGING)

        self.assertTrue(sm.trigger("login_success"))
        self.assertEqual(sm.state, SiteStateMachine.State.LOGGED_IN)

        # 同步流程
        self.assertTrue(sm.trigger("start_sync"))
        self.assertEqual(sm.state, SiteStateMachine.State.SYNCING)

        self.assertTrue(sm.trigger("sync_complete"))
        self.assertEqual(sm.state, SiteStateMachine.State.LOGGED_IN)

        # 登出流程
        self.assertTrue(sm.trigger("start_logout"))
        self.assertEqual(sm.state, SiteStateMachine.State.LOGGING_OUT)

        self.assertTrue(sm.trigger("logout_complete"))
        self.assertEqual(sm.state, SiteStateMachine.State.NOT_LOGGED_IN)

    def test_error_recovery(self):
        """测试错误恢复"""
        sm = SiteStateMachine("TestSite")

        # 登录失败
        sm.trigger("start_login")
        sm.trigger("login_error")
        self.assertEqual(sm.state, SiteStateMachine.State.ERROR)

        # 重置
        sm.trigger("reset")
        self.assertEqual(sm.state, SiteStateMachine.State.NOT_LOGGED_IN)


class TestApplicationContext(unittest.TestCase):
    """应用上下文测试"""

    def test_set_and_get(self):
        """测试设置和获取"""
        ctx = ApplicationContext()

        ctx.set("key1", "value1")
        ctx.set("key2", 123)

        self.assertEqual(ctx.get("key1"), "value1")
        self.assertEqual(ctx.get("key2"), 123)
        self.assertIsNone(ctx.get("nonexistent"))
        self.assertEqual(ctx.get("nonexistent", "default"), "default")

    def test_remove(self):
        """测试移除"""
        ctx = ApplicationContext()

        ctx.set("key", "value")
        ctx.remove("key")

        self.assertIsNone(ctx.get("key"))

    def test_clear(self):
        """测试清空"""
        ctx = ApplicationContext()

        ctx.set("key1", "value1")
        ctx.set("key2", "value2")
        ctx.clear()

        self.assertIsNone(ctx.get("key1"))
        self.assertIsNone(ctx.get("key2"))


class TestApplication(unittest.TestCase):
    """应用启动器测试"""

    def test_register_service(self):
        """测试注册服务"""
        app = Application("TestApp")

        init_mock = Mock(return_value={"initialized": True})
        app.register_service("test_service", init_mock, priority=10)

        # 启动应用
        result = app.start()

        self.assertTrue(result)
        init_mock.assert_called_once()

        # 获取服务
        service = app.get_service("test_service")
        self.assertEqual(service, {"initialized": True})

        app.shutdown()

    def test_service_priority(self):
        """测试服务优先级"""
        app = Application("TestApp")
        order = []

        app.register_service(
            "service_c",
            lambda: order.append("c"),
            priority=30
        )
        app.register_service(
            "service_a",
            lambda: order.append("a"),
            priority=10
        )
        app.register_service(
            "service_b",
            lambda: order.append("b"),
            priority=20
        )

        app.start()

        # 按优先级顺序启动
        self.assertEqual(order, ["a", "b", "c"])

        app.shutdown()

    def test_startup_check(self):
        """测试启动检查"""
        app = Application("TestApp")

        # 添加失败的检查
        app.add_startup_check("failing_check", lambda: False)

        result = app.start()

        self.assertFalse(result)
        self.assertEqual(app.phase, StartupPhase.STOPPED)

    def test_lifecycle_hooks(self):
        """测试生命周期钩子"""
        app = Application("TestApp")

        configure_mock = Mock()
        ready_mock = Mock()
        shutdown_mock = Mock()

        app.on_configure(configure_mock)
        app.on_ready(ready_mock)
        app.on_shutdown(shutdown_mock)

        app.start()
        app.shutdown()

        configure_mock.assert_called_once()
        ready_mock.assert_called_once()
        shutdown_mock.assert_called_once()

    def test_shutdown_service_order(self):
        """测试服务关闭顺序"""
        app = Application("TestApp")
        order = []

        app.register_service(
            "service_a",
            lambda: {"name": "a"},
            lambda: order.append("a"),
            priority=10
        )
        app.register_service(
            "service_b",
            lambda: {"name": "b"},
            lambda: order.append("b"),
            priority=20
        )

        app.start()
        app.shutdown()

        # 按优先级逆序关闭
        self.assertEqual(order, ["b", "a"])

    def test_get_status(self):
        """测试获取状态"""
        app = Application("TestApp")
        app.register_service("test_service", lambda: {"ready": True})

        app.start()
        status = app.get_status()

        self.assertEqual(status['name'], "TestApp")
        self.assertEqual(status['phase'], "running")
        self.assertTrue(status['is_running'])
        self.assertIn("test_service", status['services'])

        app.shutdown()


if __name__ == '__main__':
    # 创建测试套件
    loader = unittest.TestLoader()
    suite = unittest.TestSuite()

    # 添加所有测试类
    suite.addTests(loader.loadTestsFromTestCase(TestEventBus))
    suite.addTests(loader.loadTestsFromTestCase(TestStateMachine))
    suite.addTests(loader.loadTestsFromTestCase(TestSiteStateMachine))
    suite.addTests(loader.loadTestsFromTestCase(TestApplicationContext))
    suite.addTests(loader.loadTestsFromTestCase(TestApplication))

    # 运行测试
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)

    # 输出汇总
    print("\n" + "=" * 60)
    print(f"测试完成: {result.testsRun} 个测试")
    print(f"成功: {result.testsRun - len(result.failures) - len(result.errors)}")
    print(f"失败: {len(result.failures)}")
    print(f"错误: {len(result.errors)}")
    print("=" * 60)
