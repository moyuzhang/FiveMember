"""
状态机模块

提供:
1. 有限状态机实现
2. 状态转换验证
3. 转换钩子
4. 状态历史记录

使用场景:
- 站点登录状态管理
- 任务执行状态跟踪
- 工作流状态控制
"""
import time
import threading
from typing import (
    TypeVar, Generic, Callable, Dict, List, Set,
    Optional, Any, Tuple
)
from dataclasses import dataclass, field
from enum import Enum
from utils.logger import get_logger

logger = get_logger('state_machine')

S = TypeVar('S', bound=Enum)  # 状态类型


@dataclass
class Transition:
    """状态转换定义"""
    from_state: Any
    to_state: Any
    name: str = ""
    guard: Callable[[], bool] = None  # 守卫条件
    action: Callable[[], None] = None  # 转换动作

    def can_execute(self) -> bool:
        """检查是否可以执行转换"""
        if self.guard is None:
            return True
        try:
            return self.guard()
        except Exception:
            return False


@dataclass
class StateChange:
    """状态变更记录"""
    from_state: Any
    to_state: Any
    timestamp: float = field(default_factory=time.time)
    trigger: str = ""  # 触发原因


class StateMachine(Generic[S]):
    """
    有限状态机

    特性:
    1. 状态转换验证
    2. 进入/退出回调
    3. 转换守卫条件
    4. 状态历史记录

    使用示例:
        class SiteState(Enum):
            NOT_LOGGED_IN = "not_logged_in"
            LOGGING = "logging"
            LOGGED_IN = "logged_in"
            ERROR = "error"

        sm = StateMachine(SiteState.NOT_LOGGED_IN)

        # 定义转换
        sm.add_transition(SiteState.NOT_LOGGED_IN, SiteState.LOGGING, "start_login")
        sm.add_transition(SiteState.LOGGING, SiteState.LOGGED_IN, "login_success")
        sm.add_transition(SiteState.LOGGING, SiteState.ERROR, "login_failed")
        sm.add_transition(SiteState.ERROR, SiteState.NOT_LOGGED_IN, "reset")

        # 添加钩子
        sm.on_enter(SiteState.LOGGED_IN, lambda: print("登录成功!"))
        sm.on_exit(SiteState.LOGGED_IN, lambda: print("退出登录"))

        # 执行转换
        sm.trigger("start_login")
        sm.trigger("login_success")

        # 检查状态
        print(sm.state)  # SiteState.LOGGED_IN
    """

    def __init__(
            self,
            initial_state: S,
            name: str = "StateMachine",
            history_size: int = 100
    ):
        """
        Args:
            initial_state: 初始状态
            name: 状态机名称
            history_size: 历史记录大小
        """
        self.name = name
        self._state = initial_state
        self._lock = threading.RLock()

        # 转换定义 {(from_state, trigger): Transition}
        self._transitions: Dict[Tuple[S, str], Transition] = {}

        # 允许的转换 {from_state: set(to_states)}
        self._allowed_transitions: Dict[S, Set[S]] = {}

        # 回调钩子
        self._on_enter: Dict[S, List[Callable]] = {}
        self._on_exit: Dict[S, List[Callable]] = {}
        self._on_change: List[Callable[[S, S], None]] = []

        # 状态历史
        self._history: List[StateChange] = []
        self._history_size = history_size

        logger.debug(f"状态机 '{name}' 已创建，初始状态: {initial_state}")

    @property
    def state(self) -> S:
        """获取当前状态"""
        with self._lock:
            return self._state

    @property
    def history(self) -> List[StateChange]:
        """获取状态历史"""
        with self._lock:
            return list(self._history)

    def add_transition(
            self,
            from_state: S,
            to_state: S,
            trigger: str = "",
            guard: Callable[[], bool] = None,
            action: Callable[[], None] = None
    ):
        """
        添加状态转换

        Args:
            from_state: 源状态
            to_state: 目标状态
            trigger: 触发器名称
            guard: 守卫条件（返回 True 才能转换）
            action: 转换时执行的动作
        """
        with self._lock:
            # 生成触发器名称
            if not trigger:
                trigger = f"{from_state.value}_to_{to_state.value}"

            transition = Transition(
                from_state=from_state,
                to_state=to_state,
                name=trigger,
                guard=guard,
                action=action
            )

            self._transitions[(from_state, trigger)] = transition

            # 记录允许的转换
            if from_state not in self._allowed_transitions:
                self._allowed_transitions[from_state] = set()
            self._allowed_transitions[from_state].add(to_state)

            logger.debug(
                f"添加转换: {from_state.value} --[{trigger}]--> {to_state.value}"
            )

    def add_transitions(self, transitions: List[Tuple]):
        """
        批量添加转换

        Args:
            transitions: [(from_state, to_state, trigger), ...]
        """
        for t in transitions:
            if len(t) == 2:
                self.add_transition(t[0], t[1])
            elif len(t) == 3:
                self.add_transition(t[0], t[1], t[2])
            elif len(t) >= 4:
                self.add_transition(t[0], t[1], t[2], t[3] if len(t) > 3 else None)

    def on_enter(self, state: S, callback: Callable = None):
        """
        添加进入状态回调，支持装饰器模式

        Args:
            state: 目标状态
            callback: 回调函数（可选，用于装饰器模式）

        Usage:
            # 直接调用
            sm.on_enter(State.A, my_callback)

            # 装饰器模式
            @sm.on_enter(State.A)
            def my_callback():
                pass
        """
        def decorator(func: Callable):
            with self._lock:
                if state not in self._on_enter:
                    self._on_enter[state] = []
                self._on_enter[state].append(func)
            return func

        if callback is not None:
            return decorator(callback)
        return decorator

    def on_exit(self, state: S, callback: Callable = None):
        """
        添加退出状态回调，支持装饰器模式

        Args:
            state: 源状态
            callback: 回调函数（可选，用于装饰器模式）
        """
        def decorator(func: Callable):
            with self._lock:
                if state not in self._on_exit:
                    self._on_exit[state] = []
                self._on_exit[state].append(func)
            return func

        if callback is not None:
            return decorator(callback)
        return decorator

    def on_change(self, callback: Callable[[S, S], None]):
        """
        添加状态变更回调

        Args:
            callback: 回调函数 (old_state, new_state)
        """
        with self._lock:
            self._on_change.append(callback)
        return callback

    def can_transition(self, to_state: S) -> bool:
        """
        检查是否可以转换到目标状态

        Args:
            to_state: 目标状态

        Returns:
            是否可以转换
        """
        with self._lock:
            allowed = self._allowed_transitions.get(self._state, set())
            return to_state in allowed

    def trigger(self, trigger_name: str) -> bool:
        """
        触发状态转换

        Args:
            trigger_name: 触发器名称

        Returns:
            是否成功转换
        """
        with self._lock:
            key = (self._state, trigger_name)

            if key not in self._transitions:
                logger.warning(
                    f"状态机 '{self.name}': 无效的触发器 '{trigger_name}' "
                    f"(当前状态: {self._state.value})"
                )
                return False

            transition = self._transitions[key]

            # 检查守卫条件
            if not transition.can_execute():
                logger.debug(
                    f"状态机 '{self.name}': 守卫条件未满足 '{trigger_name}'"
                )
                return False

            # 执行转换
            return self._do_transition(transition, trigger_name)

    def transition_to(self, to_state: S, trigger: str = "") -> bool:
        """
        直接转换到目标状态

        Args:
            to_state: 目标状态
            trigger: 触发原因

        Returns:
            是否成功转换
        """
        with self._lock:
            if not self.can_transition(to_state):
                logger.warning(
                    f"状态机 '{self.name}': 不允许的转换 "
                    f"{self._state.value} -> {to_state.value}"
                )
                return False

            # 查找匹配的转换定义
            for (from_s, t), trans in self._transitions.items():
                if from_s == self._state and trans.to_state == to_state:
                    return self._do_transition(trans, trigger or t)

            # 没有定义转换，直接执行
            transition = Transition(
                from_state=self._state,
                to_state=to_state,
                name=trigger
            )
            return self._do_transition(transition, trigger)

    def _do_transition(self, transition: Transition, trigger: str) -> bool:
        """执行状态转换"""
        old_state = self._state
        new_state = transition.to_state

        try:
            # 执行退出回调
            self._run_callbacks(self._on_exit.get(old_state, []), "on_exit")

            # 执行转换动作
            if transition.action:
                transition.action()

            # 更新状态
            self._state = new_state

            # 记录历史
            self._record_history(old_state, new_state, trigger)

            # 执行进入回调
            self._run_callbacks(self._on_enter.get(new_state, []), "on_enter")

            # 执行变更回调
            for callback in self._on_change:
                try:
                    callback(old_state, new_state)
                except Exception as e:
                    logger.error(f"状态变更回调失败: {e}")

            logger.debug(
                f"状态机 '{self.name}': {old_state.value} -> {new_state.value} "
                f"[{trigger}]"
            )
            return True

        except Exception as e:
            logger.error(f"状态转换失败: {e}")
            return False

    def _run_callbacks(self, callbacks: List[Callable], phase: str):
        """执行回调列表"""
        for callback in callbacks:
            try:
                callback()
            except Exception as e:
                logger.error(f"{phase} 回调执行失败: {e}")

    def _record_history(self, from_state: S, to_state: S, trigger: str):
        """记录状态历史"""
        change = StateChange(
            from_state=from_state,
            to_state=to_state,
            trigger=trigger
        )
        self._history.append(change)

        # 限制历史大小
        while len(self._history) > self._history_size:
            self._history.pop(0)

    def reset(self, state: S = None):
        """
        重置状态机

        Args:
            state: 重置到的状态（默认使用当前状态）
        """
        with self._lock:
            if state is not None:
                self._state = state
            self._history.clear()
            logger.debug(f"状态机 '{self.name}' 已重置到 {self._state.value}")

    def get_available_triggers(self) -> List[str]:
        """获取当前状态可用的触发器"""
        with self._lock:
            triggers = []
            for (from_s, trigger), trans in self._transitions.items():
                if from_s == self._state:
                    triggers.append(trigger)
            return triggers

    def get_available_states(self) -> Set[S]:
        """获取当前状态可以转换到的状态"""
        with self._lock:
            return self._allowed_transitions.get(self._state, set()).copy()

    def get_info(self) -> dict:
        """获取状态机信息"""
        with self._lock:
            return {
                'name': self.name,
                'current_state': self._state.value,
                'available_triggers': self.get_available_triggers(),
                'available_states': [s.value for s in self.get_available_states()],
                'history_count': len(self._history),
                'transition_count': len(self._transitions)
            }


class SiteStateMachine(StateMachine):
    """
    站点状态机

    预定义的站点状态和转换
    """

    class State(Enum):
        """站点状态"""
        NOT_LOGGED_IN = "not_logged_in"  # 未登录
        LOGGING = "logging"              # 登录中
        LOGGED_IN = "logged_in"          # 已登录
        SYNCING = "syncing"              # 同步中
        ERROR = "error"                  # 错误
        LOGGING_OUT = "logging_out"      # 登出中

    def __init__(self, name: str = "SiteStateMachine"):
        super().__init__(self.State.NOT_LOGGED_IN, name)
        self._setup_transitions()

    def _setup_transitions(self):
        """设置站点状态转换"""
        State = self.State

        # 定义转换
        transitions = [
            # 登录流程
            (State.NOT_LOGGED_IN, State.LOGGING, "start_login"),
            (State.LOGGING, State.LOGGED_IN, "login_success"),
            (State.LOGGING, State.NOT_LOGGED_IN, "login_failed"),
            (State.LOGGING, State.ERROR, "login_error"),

            # 已登录状态
            (State.LOGGED_IN, State.SYNCING, "start_sync"),
            (State.LOGGED_IN, State.LOGGING_OUT, "start_logout"),
            (State.LOGGED_IN, State.NOT_LOGGED_IN, "session_expired"),
            (State.LOGGED_IN, State.ERROR, "connection_error"),

            # 同步流程
            (State.SYNCING, State.LOGGED_IN, "sync_complete"),
            (State.SYNCING, State.ERROR, "sync_error"),

            # 登出流程
            (State.LOGGING_OUT, State.NOT_LOGGED_IN, "logout_complete"),

            # 错误恢复
            (State.ERROR, State.NOT_LOGGED_IN, "reset"),
            (State.ERROR, State.LOGGING, "retry_login"),
        ]

        self.add_transitions(transitions)


# 导出
__all__ = [
    'Transition', 'StateChange', 'StateMachine', 'SiteStateMachine'
]


# 使用示例
if __name__ == '__main__':
    # 使用预定义的站点状态机
    sm = SiteStateMachine("TestSite")

    # 添加回调
    @sm.on_enter(SiteStateMachine.State.LOGGED_IN)
    def on_logged_in():
        print("  -> 登录成功!")

    @sm.on_exit(SiteStateMachine.State.LOGGED_IN)
    def on_exit_logged_in():
        print("  -> 退出登录状态")

    @sm.on_change
    def on_state_change(old, new):
        print(f"  状态变更: {old.value} -> {new.value}")

    # 模拟登录流程
    print(f"初始状态: {sm.state.value}")
    print(f"可用触发器: {sm.get_available_triggers()}")

    print("\n执行登录流程:")
    sm.trigger("start_login")
    print(f"当前状态: {sm.state.value}")

    sm.trigger("login_success")
    print(f"当前状态: {sm.state.value}")

    print("\n执行同步:")
    sm.trigger("start_sync")
    print(f"当前状态: {sm.state.value}")

    sm.trigger("sync_complete")
    print(f"当前状态: {sm.state.value}")

    print("\n执行登出:")
    sm.trigger("start_logout")
    sm.trigger("logout_complete")
    print(f"当前状态: {sm.state.value}")

    print(f"\n状态机信息: {sm.get_info()}")
    print(f"历史记录: {len(sm.history)} 条")
