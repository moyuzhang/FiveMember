"""
熔断器模式实现

提供:
1. 故障检测与自动熔断
2. 半开状态自动恢复测试
3. 滑动窗口故障统计
4. 装饰器和上下文管理器支持

使用场景:
- 网络请求失败时自动熔断，避免雪崩
- 外部服务不可用时快速失败
- 自动恢复检测
"""
import time
import threading
import functools
from enum import Enum
from typing import Callable, Optional, TypeVar, Any
from dataclasses import dataclass, field
from collections import deque
from utils.logger import get_logger

logger = get_logger('circuit_breaker')

T = TypeVar('T')


class CircuitState(Enum):
    """熔断器状态"""
    CLOSED = "closed"       # 正常状态，请求正常通过
    OPEN = "open"           # 熔断状态，请求直接失败
    HALF_OPEN = "half_open" # 半开状态，允许部分请求通过测试


@dataclass
class CircuitBreakerConfig:
    """熔断器配置"""
    failure_threshold: int = 5          # 失败阈值，超过则熔断
    success_threshold: int = 3          # 半开状态成功阈值，达到则关闭熔断
    timeout: float = 30.0               # 熔断超时时间（秒），超时后进入半开
    window_size: int = 10               # 滑动窗口大小
    failure_rate_threshold: float = 0.5 # 失败率阈值 (0-1)
    half_open_max_calls: int = 3        # 半开状态最大测试请求数


@dataclass
class CircuitStats:
    """熔断器统计"""
    total_calls: int = 0
    successful_calls: int = 0
    failed_calls: int = 0
    rejected_calls: int = 0     # 被熔断拒绝的调用
    last_failure_time: float = 0
    last_success_time: float = 0
    state_changes: int = 0


class CircuitBreakerError(Exception):
    """熔断器异常"""
    pass


class CircuitOpenError(CircuitBreakerError):
    """熔断器开启异常"""
    def __init__(self, breaker_name: str, remaining_time: float):
        self.breaker_name = breaker_name
        self.remaining_time = remaining_time
        super().__init__(
            f"熔断器 '{breaker_name}' 已开启，剩余 {remaining_time:.1f} 秒"
        )


class CircuitBreaker:
    """
    熔断器实现

    状态转换:
    CLOSED -> OPEN: 失败次数/失败率超过阈值
    OPEN -> HALF_OPEN: 超时后自动转换
    HALF_OPEN -> CLOSED: 连续成功达到阈值
    HALF_OPEN -> OPEN: 出现失败

    使用示例:
        breaker = CircuitBreaker("api_service")

        # 方式1: 装饰器
        @breaker
        def call_api():
            return requests.get(url)

        # 方式2: 上下文管理器
        with breaker:
            response = requests.get(url)

        # 方式3: 手动调用
        if breaker.allow_request():
            try:
                result = call_api()
                breaker.record_success()
            except Exception as e:
                breaker.record_failure()
                raise
    """

    def __init__(
            self,
            name: str,
            config: CircuitBreakerConfig = None,
            fallback: Callable[[], T] = None,
            on_state_change: Callable[[CircuitState, CircuitState], None] = None
    ):
        """
        Args:
            name: 熔断器名称
            config: 配置
            fallback: 熔断时的降级函数
            on_state_change: 状态变更回调
        """
        self.name = name
        self.config = config or CircuitBreakerConfig()
        self.fallback = fallback
        self.on_state_change = on_state_change

        self._state = CircuitState.CLOSED
        self._lock = threading.RLock()

        # 滑动窗口记录 (timestamp, is_success)
        self._window: deque = deque(maxlen=self.config.window_size)

        # 熔断时间
        self._open_time: float = 0

        # 半开状态计数
        self._half_open_successes: int = 0
        self._half_open_calls: int = 0

        # 统计
        self.stats = CircuitStats()

        logger.info(f"熔断器 '{name}' 已创建")

    @property
    def state(self) -> CircuitState:
        """获取当前状态"""
        with self._lock:
            self._check_state_transition()
            return self._state

    def _check_state_transition(self):
        """检查状态转换"""
        if self._state == CircuitState.OPEN:
            # 检查是否超时，转为半开
            if time.time() - self._open_time >= self.config.timeout:
                self._transition_to(CircuitState.HALF_OPEN)

    def _transition_to(self, new_state: CircuitState):
        """状态转换"""
        if self._state == new_state:
            return

        old_state = self._state
        self._state = new_state
        self.stats.state_changes += 1

        if new_state == CircuitState.OPEN:
            self._open_time = time.time()
            logger.warning(f"熔断器 '{self.name}' 已开启")
        elif new_state == CircuitState.HALF_OPEN:
            self._half_open_successes = 0
            self._half_open_calls = 0
            logger.info(f"熔断器 '{self.name}' 进入半开状态")
        elif new_state == CircuitState.CLOSED:
            self._window.clear()
            logger.info(f"熔断器 '{self.name}' 已关闭")

        if self.on_state_change:
            try:
                self.on_state_change(old_state, new_state)
            except Exception as e:
                logger.error(f"状态变更回调失败: {e}")

    def _get_failure_rate(self) -> float:
        """计算滑动窗口内的失败率"""
        if not self._window:
            return 0.0
        failures = sum(1 for _, success in self._window if not success)
        return failures / len(self._window)

    def _get_failure_count(self) -> int:
        """获取滑动窗口内的失败次数"""
        return sum(1 for _, success in self._window if not success)

    def allow_request(self) -> bool:
        """
        检查是否允许请求通过

        Returns:
            是否允许
        """
        with self._lock:
            self._check_state_transition()

            if self._state == CircuitState.CLOSED:
                return True

            if self._state == CircuitState.OPEN:
                self.stats.rejected_calls += 1
                return False

            if self._state == CircuitState.HALF_OPEN:
                # 限制半开状态的请求数
                if self._half_open_calls >= self.config.half_open_max_calls:
                    return False
                self._half_open_calls += 1
                return True

            return False

    def record_success(self):
        """记录成功"""
        with self._lock:
            self.stats.total_calls += 1
            self.stats.successful_calls += 1
            self.stats.last_success_time = time.time()

            if self._state == CircuitState.CLOSED:
                self._window.append((time.time(), True))

            elif self._state == CircuitState.HALF_OPEN:
                self._half_open_successes += 1
                if self._half_open_successes >= self.config.success_threshold:
                    self._transition_to(CircuitState.CLOSED)

    def record_failure(self):
        """记录失败"""
        with self._lock:
            self.stats.total_calls += 1
            self.stats.failed_calls += 1
            self.stats.last_failure_time = time.time()

            if self._state == CircuitState.CLOSED:
                self._window.append((time.time(), False))

                # 检查是否需要熔断
                failure_count = self._get_failure_count()
                failure_rate = self._get_failure_rate()

                if (failure_count >= self.config.failure_threshold or
                        (len(self._window) >= self.config.window_size and
                         failure_rate >= self.config.failure_rate_threshold)):
                    self._transition_to(CircuitState.OPEN)

            elif self._state == CircuitState.HALF_OPEN:
                # 半开状态失败，重新熔断
                self._transition_to(CircuitState.OPEN)

    def get_remaining_timeout(self) -> float:
        """获取熔断剩余时间"""
        if self._state != CircuitState.OPEN:
            return 0.0
        elapsed = time.time() - self._open_time
        return max(0, self.config.timeout - elapsed)

    def reset(self):
        """重置熔断器"""
        with self._lock:
            self._transition_to(CircuitState.CLOSED)
            self._window.clear()
            self._open_time = 0
            self._half_open_successes = 0
            self._half_open_calls = 0
            logger.info(f"熔断器 '{self.name}' 已重置")

    def force_open(self):
        """强制开启熔断"""
        with self._lock:
            self._transition_to(CircuitState.OPEN)

    def force_close(self):
        """强制关闭熔断"""
        with self._lock:
            self._transition_to(CircuitState.CLOSED)

    def get_stats(self) -> dict:
        """获取统计信息"""
        with self._lock:
            return {
                'name': self.name,
                'state': self._state.value,
                'total_calls': self.stats.total_calls,
                'successful_calls': self.stats.successful_calls,
                'failed_calls': self.stats.failed_calls,
                'rejected_calls': self.stats.rejected_calls,
                'failure_rate': self._get_failure_rate(),
                'state_changes': self.stats.state_changes
            }

    # ==================== 装饰器和上下文管理器 ====================

    def __call__(self, func: Callable[..., T]) -> Callable[..., T]:
        """作为装饰器使用"""
        @functools.wraps(func)
        def wrapper(*args, **kwargs) -> T:
            return self.call(func, *args, **kwargs)
        return wrapper

    def __enter__(self):
        """上下文管理器入口"""
        if not self.allow_request():
            raise CircuitOpenError(self.name, self.get_remaining_timeout())
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """上下文管理器出口"""
        if exc_type is None:
            self.record_success()
        else:
            self.record_failure()
        return False  # 不抑制异常

    def call(self, func: Callable[..., T], *args, **kwargs) -> T:
        """
        通过熔断器调用函数

        Args:
            func: 要调用的函数
            *args, **kwargs: 函数参数

        Returns:
            函数返回值或降级返回值

        Raises:
            CircuitOpenError: 熔断器开启时抛出
        """
        if not self.allow_request():
            if self.fallback:
                logger.debug(f"熔断器 '{self.name}' 执行降级函数")
                return self.fallback()
            raise CircuitOpenError(self.name, self.get_remaining_timeout())

        try:
            result = func(*args, **kwargs)
            self.record_success()
            return result
        except Exception as e:
            self.record_failure()
            raise


class CircuitBreakerRegistry:
    """
    熔断器注册表

    管理多个熔断器实例

    使用示例:
        registry = CircuitBreakerRegistry()

        # 获取或创建熔断器
        breaker = registry.get_or_create("api_service")

        @breaker
        def call_api():
            ...
    """
    _instance = None
    _lock = threading.Lock()

    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._initialize()
        return cls._instance

    def _initialize(self):
        self._breakers: dict[str, CircuitBreaker] = {}
        self._lock = threading.RLock()

    def get_or_create(
            self,
            name: str,
            config: CircuitBreakerConfig = None,
            **kwargs
    ) -> CircuitBreaker:
        """获取或创建熔断器"""
        with self._lock:
            if name not in self._breakers:
                self._breakers[name] = CircuitBreaker(name, config, **kwargs)
            return self._breakers[name]

    def get(self, name: str) -> Optional[CircuitBreaker]:
        """获取熔断器"""
        return self._breakers.get(name)

    def remove(self, name: str):
        """移除熔断器"""
        with self._lock:
            if name in self._breakers:
                del self._breakers[name]

    def reset_all(self):
        """重置所有熔断器"""
        with self._lock:
            for breaker in self._breakers.values():
                breaker.reset()

    def get_all_stats(self) -> dict:
        """获取所有熔断器统计"""
        with self._lock:
            return {name: breaker.get_stats()
                    for name, breaker in self._breakers.items()}


# 全局注册表
_registry: Optional[CircuitBreakerRegistry] = None


def get_circuit_breaker_registry() -> CircuitBreakerRegistry:
    """获取全局熔断器注册表"""
    global _registry
    if _registry is None:
        _registry = CircuitBreakerRegistry()
    return _registry


def circuit_breaker(
        name: str,
        config: CircuitBreakerConfig = None,
        fallback: Callable = None
):
    """
    熔断器装饰器工厂

    使用示例:
        @circuit_breaker("api_service", fallback=lambda: {"error": "service unavailable"})
        def call_api():
            return requests.get(url).json()
    """
    registry = get_circuit_breaker_registry()
    breaker = registry.get_or_create(name, config, fallback=fallback)
    return breaker


# 导出
__all__ = [
    'CircuitState', 'CircuitBreakerConfig', 'CircuitStats',
    'CircuitBreakerError', 'CircuitOpenError',
    'CircuitBreaker', 'CircuitBreakerRegistry',
    'get_circuit_breaker_registry', 'circuit_breaker'
]


# 使用示例
if __name__ == '__main__':
    import random

    # 创建熔断器
    config = CircuitBreakerConfig(
        failure_threshold=3,
        timeout=5.0,
        window_size=5
    )
    breaker = CircuitBreaker("test_service", config)

    # 模拟服务调用
    def unreliable_service():
        if random.random() < 0.7:  # 70% 失败率
            raise Exception("服务暂时不可用")
        return "成功"

    # 测试
    for i in range(20):
        try:
            result = breaker.call(unreliable_service)
            print(f"调用 {i+1}: {result}")
        except CircuitOpenError as e:
            print(f"调用 {i+1}: 熔断 - {e}")
        except Exception as e:
            print(f"调用 {i+1}: 失败 - {e}")

        time.sleep(0.5)

    print("\n统计:", breaker.get_stats())
