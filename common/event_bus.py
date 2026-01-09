"""
事件总线模块

提供:
1. 发布/订阅模式
2. 异步事件处理
3. 事件过滤和优先级
4. 弱引用订阅者（自动清理）

使用场景:
- 组件间解耦通信
- UI 事件分发
- 状态变更通知
"""
import threading
import weakref
import queue
import time
from typing import Callable, Any, Dict, List, Optional, Set, TypeVar
from dataclasses import dataclass, field
from enum import Enum
from concurrent.futures import ThreadPoolExecutor
from utils.logger import get_logger

logger = get_logger('event_bus')

T = TypeVar('T')


class EventPriority(Enum):
    """事件优先级"""
    LOW = 0
    NORMAL = 1
    HIGH = 2
    CRITICAL = 3


@dataclass
class Event:
    """
    事件基类

    所有事件都应该继承此类或使用此类

    使用示例:
        # 简单事件
        event = Event("user.login", {"user_id": 123})

        # 自定义事件类
        @dataclass
        class LoginEvent(Event):
            user_id: int
            username: str
    """
    name: str
    data: Any = None
    timestamp: float = field(default_factory=time.time)
    source: str = ""
    priority: EventPriority = EventPriority.NORMAL

    def __post_init__(self):
        if not self.name:
            # 如果没有名称，使用类名
            self.name = self.__class__.__name__


@dataclass
class Subscription:
    """订阅信息"""
    event_name: str
    callback: Callable[[Event], None]
    priority: EventPriority = EventPriority.NORMAL
    filter_func: Callable[[Event], bool] = None
    once: bool = False  # 是否只触发一次
    weak: bool = False  # 是否使用弱引用
    _weak_ref: Any = None  # 弱引用存储

    def __post_init__(self):
        if self.weak and hasattr(self.callback, '__self__'):
            # 对方法使用弱引用
            obj = self.callback.__self__
            method_name = self.callback.__name__
            self._weak_ref = weakref.ref(obj)
            self._method_name = method_name

    def is_alive(self) -> bool:
        """检查订阅是否有效"""
        if not self.weak:
            return True
        if self._weak_ref is None:
            return True
        return self._weak_ref() is not None

    def invoke(self, event: Event) -> bool:
        """
        调用回调

        Returns:
            是否成功调用
        """
        try:
            # 应用过滤器
            if self.filter_func and not self.filter_func(event):
                return False

            # 弱引用处理
            if self.weak and self._weak_ref:
                obj = self._weak_ref()
                if obj is None:
                    return False
                callback = getattr(obj, self._method_name)
                callback(event)
            else:
                self.callback(event)

            return True
        except Exception as e:
            logger.error(f"事件回调执行失败: {e}")
            return False


class EventBus:
    """
    事件总线

    特性:
    1. 同步/异步事件发布
    2. 事件优先级
    3. 事件过滤
    4. 通配符订阅
    5. 一次性订阅
    6. 弱引用订阅

    使用示例:
        bus = EventBus()

        # 订阅事件
        @bus.on("user.login")
        def on_login(event):
            print(f"用户登录: {event.data}")

        # 发布事件
        bus.emit("user.login", {"user_id": 123})

        # 异步发布
        bus.emit_async("user.login", {"user_id": 456})

        # 通配符订阅
        @bus.on("user.*")
        def on_user_event(event):
            print(f"用户事件: {event.name}")
    """

    def __init__(
            self,
            async_workers: int = 4,
            max_queue_size: int = 1000
    ):
        """
        Args:
            async_workers: 异步处理线程数
            max_queue_size: 异步队列最大长度
        """
        self._subscriptions: Dict[str, List[Subscription]] = {}
        self._wildcard_subscriptions: List[Subscription] = []
        self._lock = threading.RLock()

        # 异步处理
        self._async_enabled = async_workers > 0
        if self._async_enabled:
            self._async_queue: queue.Queue = queue.Queue(maxsize=max_queue_size)
            self._executor = ThreadPoolExecutor(
                max_workers=async_workers,
                thread_name_prefix="EventBus"
            )
            self._async_running = True
            self._async_thread = threading.Thread(
                target=self._async_loop,
                daemon=True,
                name="EventBusAsync"
            )
            self._async_thread.start()

        # 统计
        self._total_events = 0
        self._total_deliveries = 0

        logger.info("事件总线已启动")

    def _async_loop(self):
        """异步事件处理循环"""
        while self._async_running:
            try:
                event = self._async_queue.get(timeout=1.0)
                if event is None:
                    continue
                self._dispatch(event)
            except queue.Empty:
                continue
            except Exception as e:
                logger.error(f"异步事件处理异常: {e}")

    def _match_wildcard(self, pattern: str, event_name: str) -> bool:
        """通配符匹配"""
        if pattern == "*":
            return True

        if pattern.endswith(".*"):
            prefix = pattern[:-2]
            return event_name.startswith(prefix + ".")

        if pattern.endswith("*"):
            prefix = pattern[:-1]
            return event_name.startswith(prefix)

        return pattern == event_name

    def _get_subscriptions(self, event_name: str) -> List[Subscription]:
        """获取事件的所有订阅"""
        subscriptions = []

        with self._lock:
            # 精确匹配
            if event_name in self._subscriptions:
                subscriptions.extend(self._subscriptions[event_name])

            # 通配符匹配
            for sub in self._wildcard_subscriptions:
                if self._match_wildcard(sub.event_name, event_name):
                    subscriptions.append(sub)

        # 按优先级排序（高优先级在前）
        subscriptions.sort(key=lambda s: s.priority.value, reverse=True)

        return subscriptions

    def _dispatch(self, event: Event):
        """分发事件"""
        subscriptions = self._get_subscriptions(event.name)

        if not subscriptions:
            logger.debug(f"事件 '{event.name}' 没有订阅者")
            return

        to_remove = []

        for sub in subscriptions:
            # 检查订阅是否有效
            if not sub.is_alive():
                to_remove.append(sub)
                continue

            # 调用回调
            success = sub.invoke(event)

            if success:
                self._total_deliveries += 1

                # 一次性订阅
                if sub.once:
                    to_remove.append(sub)

        # 清理无效订阅
        if to_remove:
            with self._lock:
                for sub in to_remove:
                    self._remove_subscription(sub)

    def _remove_subscription(self, sub: Subscription):
        """移除订阅"""
        if "*" in sub.event_name:
            if sub in self._wildcard_subscriptions:
                self._wildcard_subscriptions.remove(sub)
        else:
            if sub.event_name in self._subscriptions:
                subs = self._subscriptions[sub.event_name]
                if sub in subs:
                    subs.remove(sub)

    def subscribe(
            self,
            event_name: str,
            callback: Callable[[Event], None],
            priority: EventPriority = EventPriority.NORMAL,
            filter_func: Callable[[Event], bool] = None,
            once: bool = False,
            weak: bool = False
    ) -> Subscription:
        """
        订阅事件

        Args:
            event_name: 事件名称（支持通配符 *）
            callback: 回调函数
            priority: 优先级
            filter_func: 过滤函数
            once: 是否只触发一次
            weak: 是否使用弱引用

        Returns:
            Subscription 对象（可用于取消订阅）
        """
        sub = Subscription(
            event_name=event_name,
            callback=callback,
            priority=priority,
            filter_func=filter_func,
            once=once,
            weak=weak
        )

        with self._lock:
            if "*" in event_name:
                self._wildcard_subscriptions.append(sub)
            else:
                if event_name not in self._subscriptions:
                    self._subscriptions[event_name] = []
                self._subscriptions[event_name].append(sub)

        logger.debug(f"订阅事件: {event_name}")
        return sub

    def unsubscribe(self, subscription: Subscription):
        """取消订阅"""
        with self._lock:
            self._remove_subscription(subscription)
        logger.debug(f"取消订阅: {subscription.event_name}")

    def on(
            self,
            event_name: str,
            priority: EventPriority = EventPriority.NORMAL,
            filter_func: Callable[[Event], bool] = None,
            once: bool = False,
            weak: bool = False
    ):
        """
        装饰器方式订阅

        使用示例:
            @bus.on("user.login")
            def on_login(event):
                print(event.data)
        """
        def decorator(func: Callable[[Event], None]):
            self.subscribe(event_name, func, priority, filter_func, once, weak)
            return func
        return decorator

    def once(self, event_name: str, **kwargs):
        """
        一次性订阅装饰器

        使用示例:
            @bus.once("app.ready")
            def on_ready(event):
                print("应用已就绪")
        """
        return self.on(event_name, once=True, **kwargs)

    def emit(self, event_or_name, data: Any = None, **kwargs) -> int:
        """
        同步发布事件

        Args:
            event_or_name: Event 对象或事件名称
            data: 事件数据（当 event_or_name 是字符串时）
            **kwargs: 传递给 Event 的其他参数

        Returns:
            订阅者数量
        """
        if isinstance(event_or_name, Event):
            event = event_or_name
        else:
            event = Event(name=event_or_name, data=data, **kwargs)

        self._total_events += 1

        subscriptions = self._get_subscriptions(event.name)
        self._dispatch(event)

        return len(subscriptions)

    def emit_async(self, event_or_name, data: Any = None, **kwargs) -> bool:
        """
        异步发布事件

        Args:
            event_or_name: Event 对象或事件名称
            data: 事件数据

        Returns:
            是否成功加入队列
        """
        if not self._async_enabled:
            logger.warning("异步事件未启用，使用同步发布")
            self.emit(event_or_name, data, **kwargs)
            return True

        if isinstance(event_or_name, Event):
            event = event_or_name
        else:
            event = Event(name=event_or_name, data=data, **kwargs)

        try:
            self._async_queue.put_nowait(event)
            self._total_events += 1
            return True
        except queue.Full:
            logger.warning("异步事件队列已满")
            return False

    def clear(self, event_name: str = None):
        """
        清除订阅

        Args:
            event_name: 事件名称，None 表示清除所有
        """
        with self._lock:
            if event_name is None:
                self._subscriptions.clear()
                self._wildcard_subscriptions.clear()
            else:
                if event_name in self._subscriptions:
                    del self._subscriptions[event_name]
                self._wildcard_subscriptions = [
                    s for s in self._wildcard_subscriptions
                    if s.event_name != event_name
                ]

    def get_stats(self) -> dict:
        """获取统计信息"""
        with self._lock:
            total_subs = sum(len(s) for s in self._subscriptions.values())
            total_subs += len(self._wildcard_subscriptions)

            return {
                'total_subscriptions': total_subs,
                'event_types': len(self._subscriptions),
                'wildcard_subscriptions': len(self._wildcard_subscriptions),
                'total_events': self._total_events,
                'total_deliveries': self._total_deliveries,
                'async_enabled': self._async_enabled,
                'async_queue_size': self._async_queue.qsize() if self._async_enabled else 0
            }

    def shutdown(self):
        """关闭事件总线"""
        if self._async_enabled:
            self._async_running = False
            self._async_queue.put(None)  # 唤醒线程
            self._executor.shutdown(wait=True)
        logger.info("事件总线已关闭")


# 全局事件总线
_global_bus: Optional[EventBus] = None
_bus_lock = threading.Lock()


def get_event_bus() -> EventBus:
    """获取全局事件总线"""
    global _global_bus
    if _global_bus is None:
        with _bus_lock:
            if _global_bus is None:
                _global_bus = EventBus()
    return _global_bus


def emit(event_name: str, data: Any = None, **kwargs) -> int:
    """便捷函数：发布事件"""
    return get_event_bus().emit(event_name, data, **kwargs)


def emit_async(event_name: str, data: Any = None, **kwargs) -> bool:
    """便捷函数：异步发布事件"""
    return get_event_bus().emit_async(event_name, data, **kwargs)


def on(event_name: str, **kwargs):
    """便捷函数：订阅事件装饰器"""
    return get_event_bus().on(event_name, **kwargs)


# ==================== 预定义事件类型 ====================

class AppEvents:
    """应用事件名称常量"""
    APP_STARTED = "app.started"
    APP_SHUTDOWN = "app.shutdown"

    LOGIN_SUCCESS = "auth.login.success"
    LOGIN_FAILED = "auth.login.failed"
    LOGOUT = "auth.logout"
    SESSION_EXPIRED = "auth.session.expired"

    # 站点相关事件
    SITE_LOGIN_SUCCESS = "site.login.success"
    SITE_LOGIN_FAILED = "site.login.failed"
    SITE_STATE_CHANGED = "site.state.changed"

    ACCOUNT_CREATED = "account.created"
    ACCOUNT_UPDATED = "account.updated"
    ACCOUNT_DELETED = "account.deleted"
    ACCOUNT_SYNC_STARTED = "account.sync.started"
    ACCOUNT_SYNC_PROGRESS = "account.sync.progress"
    ACCOUNT_SYNC_COMPLETED = "account.sync.completed"
    SYNC_COMPLETED = "sync.completed"

    CONFIG_CHANGED = "config.changed"

    ERROR_OCCURRED = "error.occurred"
    NETWORK_ERROR = "error.network"

    # 健康检查事件
    HEALTH_ALERT = "health.alert"
    HEALTH_CHECK_COMPLETED = "health.check.completed"


# 导出
__all__ = [
    'EventPriority', 'Event', 'Subscription', 'EventBus',
    'get_event_bus', 'emit', 'emit_async', 'on',
    'AppEvents'
]


# 使用示例
if __name__ == '__main__':
    bus = EventBus()

    # 订阅
    @bus.on("user.login")
    def on_login(event: Event):
        print(f"用户登录: {event.data}")

    @bus.on("user.*")
    def on_user_event(event: Event):
        print(f"用户事件: {event.name} - {event.data}")

    @bus.once("app.ready")
    def on_ready(event: Event):
        print("应用就绪（只执行一次）")

    # 带过滤器的订阅
    bus.subscribe(
        "message",
        lambda e: print(f"重要消息: {e.data}"),
        filter_func=lambda e: e.data.get('important', False) if isinstance(e.data, dict) else False
    )

    # 发布事件
    print("\n--- 发布事件 ---")
    bus.emit("user.login", {"user_id": 123})
    bus.emit("user.logout", {"user_id": 123})
    bus.emit("app.ready")
    bus.emit("app.ready")  # 第二次不会触发

    # 带过滤器的事件
    bus.emit("message", {"text": "普通消息"})
    bus.emit("message", {"text": "重要消息", "important": True})

    # 异步事件
    print("\n--- 异步事件 ---")
    bus.emit_async("user.login", {"user_id": 456})

    time.sleep(0.5)

    print(f"\n统计: {bus.get_stats()}")
    bus.shutdown()
