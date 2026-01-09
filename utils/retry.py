"""
重试机制模块

提供:
1. 指数退避重试
2. 可配置重试策略
3. 重试装饰器
4. 异步重试支持

使用场景:
- 网络请求重试
- 不稳定操作重试
- 数据库连接重试
- API调用重试
"""
import time
import random
import functools
import threading
from typing import (
    Callable, TypeVar, Optional, Any, Tuple, List,
    Union, Type, Set
)
from dataclasses import dataclass, field
from enum import Enum
from utils.logger import get_logger

logger = get_logger('retry')

T = TypeVar('T')


class BackoffStrategy(Enum):
    """退避策略"""
    CONSTANT = "constant"           # 固定间隔
    LINEAR = "linear"               # 线性增长
    EXPONENTIAL = "exponential"     # 指数增长
    FIBONACCI = "fibonacci"         # 斐波那契
    DECORRELATED = "decorrelated"   # 去相关抖动


@dataclass
class RetryConfig:
    """
    重试配置

    Attributes:
        max_attempts: 最大尝试次数
        base_delay: 基础延迟（秒）
        max_delay: 最大延迟（秒）
        backoff_strategy: 退避策略
        backoff_multiplier: 退避乘数
        jitter: 是否添加随机抖动
        jitter_range: 抖动范围 (0-1)
        retryable_exceptions: 可重试的异常类型
        non_retryable_exceptions: 不可重试的异常类型
        retry_on_result: 根据结果判断是否重试
        on_retry: 重试时的回调
    """
    max_attempts: int = 3
    base_delay: float = 1.0
    max_delay: float = 60.0
    backoff_strategy: BackoffStrategy = BackoffStrategy.EXPONENTIAL
    backoff_multiplier: float = 2.0
    jitter: bool = True
    jitter_range: float = 0.25
    retryable_exceptions: Tuple[Type[Exception], ...] = (Exception,)
    non_retryable_exceptions: Tuple[Type[Exception], ...] = ()
    retry_on_result: Callable[[Any], bool] = None
    on_retry: Callable[[int, Exception, float], None] = None


@dataclass
class RetryState:
    """重试状态"""
    attempt: int = 0
    total_delay: float = 0
    last_exception: Optional[Exception] = None
    start_time: float = field(default_factory=time.time)

    @property
    def elapsed_time(self) -> float:
        return time.time() - self.start_time


class RetryError(Exception):
    """重试失败异常"""

    def __init__(
            self,
            message: str,
            attempts: int,
            last_exception: Exception = None
    ):
        super().__init__(message)
        self.attempts = attempts
        self.last_exception = last_exception


class DelayCalculator:
    """延迟计算器"""

    _fib_cache = {0: 0, 1: 1}

    @classmethod
    def calculate(
            cls,
            attempt: int,
            config: RetryConfig
    ) -> float:
        """计算延迟时间"""
        strategy = config.backoff_strategy
        base = config.base_delay
        multiplier = config.backoff_multiplier

        if strategy == BackoffStrategy.CONSTANT:
            delay = base
        elif strategy == BackoffStrategy.LINEAR:
            delay = base * attempt
        elif strategy == BackoffStrategy.EXPONENTIAL:
            delay = base * (multiplier ** (attempt - 1))
        elif strategy == BackoffStrategy.FIBONACCI:
            delay = base * cls._fibonacci(attempt)
        elif strategy == BackoffStrategy.DECORRELATED:
            # AWS风格的去相关抖动
            delay = min(config.max_delay, random.uniform(base, base * 3))
        else:
            delay = base

        # 添加抖动
        if config.jitter and strategy != BackoffStrategy.DECORRELATED:
            jitter_amount = delay * config.jitter_range
            delay = delay + random.uniform(-jitter_amount, jitter_amount)

        # 限制最大延迟
        return min(max(0, delay), config.max_delay)

    @classmethod
    def _fibonacci(cls, n: int) -> int:
        """计算斐波那契数"""
        if n in cls._fib_cache:
            return cls._fib_cache[n]

        cls._fib_cache[n] = cls._fibonacci(n - 1) + cls._fibonacci(n - 2)
        return cls._fib_cache[n]


class Retrier:
    """
    重试器

    执行带重试逻辑的操作

    使用示例:
        retrier = Retrier(RetryConfig(max_attempts=5))

        # 执行重试
        result = retrier.execute(
            lambda: risky_operation(),
            "dangerous_operation"
        )

        # 或使用call方式
        result = retrier(risky_operation, "op_name")
    """

    def __init__(self, config: RetryConfig = None):
        self.config = config or RetryConfig()
        self._lock = threading.Lock()

    def execute(
            self,
            func: Callable[[], T],
            operation_name: str = "",
            config: RetryConfig = None
    ) -> T:
        """
        执行带重试的操作

        Args:
            func: 要执行的函数
            operation_name: 操作名称（用于日志）
            config: 可选的配置覆盖

        Returns:
            函数返回值

        Raises:
            RetryError: 重试耗尽后仍失败
        """
        cfg = config or self.config
        state = RetryState()

        while state.attempt < cfg.max_attempts:
            state.attempt += 1

            try:
                result = func()

                # 检查结果是否需要重试
                if cfg.retry_on_result and cfg.retry_on_result(result):
                    if state.attempt < cfg.max_attempts:
                        delay = self._handle_retry(
                            state, cfg, None, operation_name,
                            f"结果不符合预期: {result}"
                        )
                        time.sleep(delay)
                        continue
                    else:
                        raise RetryError(
                            f"操作 '{operation_name}' 结果持续不符合预期",
                            state.attempt
                        )

                # 成功
                if state.attempt > 1:
                    logger.info(
                        f"操作 '{operation_name}' 在第 {state.attempt} 次尝试后成功"
                    )

                return result

            except cfg.non_retryable_exceptions as e:
                # 不可重试的异常，直接抛出
                logger.warning(f"操作 '{operation_name}' 遇到不可重试异常: {e}")
                raise

            except cfg.retryable_exceptions as e:
                state.last_exception = e

                if state.attempt >= cfg.max_attempts:
                    # 重试耗尽
                    logger.error(
                        f"操作 '{operation_name}' 重试 {state.attempt} 次后失败: {e}"
                    )
                    raise RetryError(
                        f"操作 '{operation_name}' 在 {state.attempt} 次尝试后失败",
                        state.attempt,
                        e
                    )

                # 执行重试
                delay = self._handle_retry(
                    state, cfg, e, operation_name, str(e)
                )
                time.sleep(delay)

    def _handle_retry(
            self,
            state: RetryState,
            config: RetryConfig,
            exception: Optional[Exception],
            operation_name: str,
            reason: str
    ) -> float:
        """处理重试"""
        delay = DelayCalculator.calculate(state.attempt, config)
        state.total_delay += delay

        logger.warning(
            f"操作 '{operation_name}' 第 {state.attempt} 次失败 ({reason}), "
            f"{delay:.2f}秒后重试..."
        )

        # 调用重试回调
        if config.on_retry:
            try:
                config.on_retry(state.attempt, exception, delay)
            except Exception as cb_error:
                logger.error(f"重试回调执行失败: {cb_error}")

        return delay

    def __call__(
            self,
            func: Callable[[], T],
            operation_name: str = ""
    ) -> T:
        """调用方式执行"""
        return self.execute(func, operation_name)


def retry(
        max_attempts: int = 3,
        base_delay: float = 1.0,
        max_delay: float = 60.0,
        backoff: BackoffStrategy = BackoffStrategy.EXPONENTIAL,
        exceptions: Tuple[Type[Exception], ...] = (Exception,),
        exclude: Tuple[Type[Exception], ...] = (),
        jitter: bool = True,
        on_retry: Callable[[int, Exception, float], None] = None,
        retry_on_result: Callable[[Any], bool] = None
):
    """
    重试装饰器

    使用示例:
        @retry(max_attempts=5, base_delay=2.0)
        def fetch_data():
            return requests.get(url)

        @retry(
            max_attempts=3,
            exceptions=(ConnectionError, TimeoutError),
            backoff=BackoffStrategy.EXPONENTIAL
        )
        def connect_database():
            return db.connect()

        # 根据结果重试
        @retry(retry_on_result=lambda r: r is None)
        def get_value():
            return cache.get("key")
    """
    config = RetryConfig(
        max_attempts=max_attempts,
        base_delay=base_delay,
        max_delay=max_delay,
        backoff_strategy=backoff,
        retryable_exceptions=exceptions,
        non_retryable_exceptions=exclude,
        jitter=jitter,
        on_retry=on_retry,
        retry_on_result=retry_on_result
    )

    retrier = Retrier(config)

    def decorator(func: Callable[..., T]) -> Callable[..., T]:
        @functools.wraps(func)
        def wrapper(*args, **kwargs) -> T:
            return retrier.execute(
                lambda: func(*args, **kwargs),
                func.__name__
            )

        # 附加配置和retrier供外部访问
        wrapper.retry_config = config
        wrapper.retrier = retrier
        return wrapper

    return decorator


def retry_with_fallback(
        fallback: Callable[[], T],
        max_attempts: int = 3,
        **retry_kwargs
):
    """
    带降级的重试装饰器

    使用示例:
        @retry_with_fallback(
            fallback=lambda: default_value,
            max_attempts=3
        )
        def get_from_remote():
            return api.fetch()
    """
    def decorator(func: Callable[..., T]) -> Callable[..., T]:
        @functools.wraps(func)
        def wrapper(*args, **kwargs) -> T:
            config = RetryConfig(max_attempts=max_attempts, **retry_kwargs)
            retrier = Retrier(config)

            try:
                return retrier.execute(
                    lambda: func(*args, **kwargs),
                    func.__name__
                )
            except RetryError:
                logger.warning(f"操作 '{func.__name__}' 失败，使用降级方案")
                return fallback()

        return wrapper

    return decorator


class RetryContext:
    """
    重试上下文管理器

    使用示例:
        with RetryContext(max_attempts=3) as ctx:
            for attempt in ctx:
                try:
                    result = risky_operation()
                    ctx.success(result)
                except Exception as e:
                    ctx.fail(e)

        print(ctx.result)
    """

    def __init__(self, config: RetryConfig = None, **kwargs):
        if config:
            self.config = config
        else:
            self.config = RetryConfig(**kwargs) if kwargs else RetryConfig()

        self._state = RetryState()
        self._result = None
        self._succeeded = False
        self._current_exception = None

    @property
    def attempt(self) -> int:
        """当前尝试次数"""
        return self._state.attempt

    @property
    def result(self) -> Any:
        """操作结果"""
        return self._result

    @property
    def succeeded(self) -> bool:
        """是否成功"""
        return self._succeeded

    @property
    def last_exception(self) -> Optional[Exception]:
        """最后的异常"""
        return self._state.last_exception

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        if not self._succeeded and self._state.last_exception:
            raise RetryError(
                f"重试 {self._state.attempt} 次后失败",
                self._state.attempt,
                self._state.last_exception
            )
        return False

    def __iter__(self):
        return self

    def __next__(self):
        # 如果已成功，停止迭代
        if self._succeeded:
            raise StopIteration

        # 如果已达最大次数，停止迭代
        if self._state.attempt >= self.config.max_attempts:
            raise StopIteration

        # 如果不是第一次尝试，需要等待
        if self._state.attempt > 0 and self._current_exception:
            delay = DelayCalculator.calculate(self._state.attempt, self.config)
            self._state.total_delay += delay
            logger.info(f"等待 {delay:.2f}秒后重试...")
            time.sleep(delay)

        self._state.attempt += 1
        self._current_exception = None
        return self._state.attempt

    def success(self, result: Any = None):
        """标记成功"""
        self._succeeded = True
        self._result = result

    def fail(self, exception: Exception):
        """标记失败"""
        self._current_exception = exception
        self._state.last_exception = exception

        # 检查是否是不可重试的异常
        if isinstance(exception, self.config.non_retryable_exceptions):
            self._state.attempt = self.config.max_attempts  # 强制停止


class BatchRetrier:
    """
    批量重试器

    对一批操作进行重试，收集结果

    使用示例:
        retrier = BatchRetrier(RetryConfig(max_attempts=3))

        operations = [
            ("fetch_user_1", lambda: api.get_user(1)),
            ("fetch_user_2", lambda: api.get_user(2)),
            ("fetch_user_3", lambda: api.get_user(3)),
        ]

        results = retrier.execute_all(operations)

        for name, result in results.items():
            if result.success:
                print(f"{name}: {result.value}")
            else:
                print(f"{name}: FAILED - {result.error}")
    """

    @dataclass
    class Result:
        """批量操作结果"""
        name: str
        success: bool
        value: Any = None
        error: str = ""
        attempts: int = 0

    def __init__(self, config: RetryConfig = None):
        self.config = config or RetryConfig()
        self._retrier = Retrier(self.config)

    def execute_all(
            self,
            operations: List[Tuple[str, Callable[[], Any]]],
            stop_on_failure: bool = False
    ) -> dict:
        """
        执行所有操作

        Args:
            operations: [(name, func), ...]
            stop_on_failure: 是否在失败时停止

        Returns:
            {name: Result}
        """
        results = {}

        for name, func in operations:
            try:
                value = self._retrier.execute(func, name)
                results[name] = self.Result(
                    name=name,
                    success=True,
                    value=value,
                    attempts=1  # TODO: 获取实际尝试次数
                )
            except RetryError as e:
                results[name] = self.Result(
                    name=name,
                    success=False,
                    error=str(e.last_exception) if e.last_exception else str(e),
                    attempts=e.attempts
                )

                if stop_on_failure:
                    break
            except Exception as e:
                results[name] = self.Result(
                    name=name,
                    success=False,
                    error=str(e),
                    attempts=1
                )

                if stop_on_failure:
                    break

        return results


# 预定义的重试配置

# 网络请求重试配置
NETWORK_RETRY_CONFIG = RetryConfig(
    max_attempts=3,
    base_delay=1.0,
    max_delay=30.0,
    backoff_strategy=BackoffStrategy.EXPONENTIAL,
    backoff_multiplier=2.0,
    jitter=True
)

# 数据库操作重试配置
DATABASE_RETRY_CONFIG = RetryConfig(
    max_attempts=5,
    base_delay=0.5,
    max_delay=10.0,
    backoff_strategy=BackoffStrategy.EXPONENTIAL,
    backoff_multiplier=1.5,
    jitter=True
)

# 快速重试配置（轻量级操作）
QUICK_RETRY_CONFIG = RetryConfig(
    max_attempts=3,
    base_delay=0.1,
    max_delay=1.0,
    backoff_strategy=BackoffStrategy.LINEAR,
    jitter=False
)

# 长时间操作重试配置
LONG_RETRY_CONFIG = RetryConfig(
    max_attempts=10,
    base_delay=5.0,
    max_delay=300.0,
    backoff_strategy=BackoffStrategy.EXPONENTIAL,
    backoff_multiplier=2.0,
    jitter=True
)


# 导出
__all__ = [
    'BackoffStrategy', 'RetryConfig', 'RetryState', 'RetryError',
    'DelayCalculator', 'Retrier', 'RetryContext', 'BatchRetrier',
    'retry', 'retry_with_fallback',
    'NETWORK_RETRY_CONFIG', 'DATABASE_RETRY_CONFIG',
    'QUICK_RETRY_CONFIG', 'LONG_RETRY_CONFIG'
]


# 使用示例
if __name__ == '__main__':
    # 示例1: 基本重试
    print("=" * 50)
    print("示例1: 基本重试")
    print("=" * 50)

    fail_count = {'value': 0}

    @retry(max_attempts=4, base_delay=0.5)
    def flaky_operation():
        fail_count['value'] += 1
        if fail_count['value'] < 3:
            raise ConnectionError(f"模拟失败 #{fail_count['value']}")
        return "成功!"

    result = flaky_operation()
    print(f"结果: {result}")

    # 示例2: 带降级的重试
    print("\n" + "=" * 50)
    print("示例2: 带降级的重试")
    print("=" * 50)

    @retry_with_fallback(
        fallback=lambda: "降级默认值",
        max_attempts=2,
        base_delay=0.2
    )
    def always_fail():
        raise RuntimeError("总是失败")

    result = always_fail()
    print(f"结果: {result}")

    # 示例3: 使用上下文管理器
    print("\n" + "=" * 50)
    print("示例3: 使用上下文管理器")
    print("=" * 50)

    attempt_tracker = {'count': 0}

    with RetryContext(max_attempts=5, base_delay=0.3) as ctx:
        for attempt in ctx:
            attempt_tracker['count'] += 1
            print(f"  尝试 #{attempt}")

            if attempt_tracker['count'] < 3:
                ctx.fail(ValueError("还没准备好"))
            else:
                ctx.success("终于成功了!")

    print(f"最终结果: {ctx.result}")
    print(f"总尝试次数: {ctx.attempt}")

    # 示例4: 批量重试
    print("\n" + "=" * 50)
    print("示例4: 批量重试")
    print("=" * 50)

    batch_counter = {'op1': 0, 'op2': 0, 'op3': 0}

    def make_op(name, fail_times):
        def op():
            batch_counter[name] += 1
            if batch_counter[name] <= fail_times:
                raise RuntimeError(f"{name} 失败 #{batch_counter[name]}")
            return f"{name} 结果"
        return op

    operations = [
        ("op1", make_op("op1", 1)),  # 失败1次后成功
        ("op2", make_op("op2", 0)),  # 立即成功
        ("op3", make_op("op3", 5)),  # 失败5次（超过重试次数）
    ]

    batch_retrier = BatchRetrier(RetryConfig(max_attempts=3, base_delay=0.2))
    results = batch_retrier.execute_all(operations)

    for name, res in results.items():
        status = "✓" if res.success else "✗"
        value = res.value if res.success else res.error
        print(f"  {status} {name}: {value} (尝试 {res.attempts} 次)")
