"""
请求限流器

提供:
1. 令牌桶限流 - 平滑限流
2. 滑动窗口限流 - 精确控制
3. 并发限制器 - 控制同时执行数
"""
import time
import threading
from collections import deque
from typing import Optional
from contextlib import contextmanager
from utils.logger import get_logger

logger = get_logger('rate_limiter')


class TokenBucket:
    """
    令牌桶限流器

    特点:
    - 平滑限流，允许突发流量
    - 令牌按固定速率生成
    - 请求需要消耗令牌

    使用示例:
        limiter = TokenBucket(rate=10, capacity=20)  # 每秒10个，最多存20个

        if limiter.acquire():
            do_request()
        else:
            # 被限流
            pass

        # 或者阻塞等待
        limiter.acquire(blocking=True, timeout=5)
    """

    def __init__(self, rate: float, capacity: int = None):
        """
        Args:
            rate: 令牌生成速率（每秒）
            capacity: 桶容量（最大令牌数），默认等于rate
        """
        self.rate = rate
        self.capacity = capacity or int(rate)
        self._tokens = float(self.capacity)
        self._last_time = time.monotonic()
        self._lock = threading.Lock()

    def _add_tokens(self):
        """添加令牌"""
        now = time.monotonic()
        elapsed = now - self._last_time
        self._tokens = min(self.capacity, self._tokens + elapsed * self.rate)
        self._last_time = now

    def acquire(self, tokens: int = 1, blocking: bool = False, timeout: float = None) -> bool:
        """
        获取令牌

        Args:
            tokens: 需要的令牌数
            blocking: 是否阻塞等待
            timeout: 阻塞超时时间（秒）

        Returns:
            是否成功获取
        """
        deadline = time.monotonic() + timeout if timeout else None

        while True:
            with self._lock:
                self._add_tokens()

                if self._tokens >= tokens:
                    self._tokens -= tokens
                    return True

                if not blocking:
                    return False

                # 计算需要等待的时间
                wait_time = (tokens - self._tokens) / self.rate

            if deadline:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return False
                wait_time = min(wait_time, remaining)

            time.sleep(min(wait_time, 0.1))  # 最多等0.1秒再检查

    def get_tokens(self) -> float:
        """获取当前令牌数"""
        with self._lock:
            self._add_tokens()
            return self._tokens


class SlidingWindowLimiter:
    """
    滑动窗口限流器

    特点:
    - 精确控制时间窗口内的请求数
    - 适合需要严格限制的场景

    使用示例:
        limiter = SlidingWindowLimiter(limit=100, window_seconds=60)  # 每分钟100次

        if limiter.allow():
            do_request()
    """

    def __init__(self, limit: int, window_seconds: float = 1.0):
        """
        Args:
            limit: 窗口内最大请求数
            window_seconds: 时间窗口大小（秒）
        """
        self.limit = limit
        self.window_seconds = window_seconds
        self._requests: deque = deque()
        self._lock = threading.Lock()

    def _cleanup(self):
        """清理过期请求"""
        now = time.monotonic()
        cutoff = now - self.window_seconds
        while self._requests and self._requests[0] < cutoff:
            self._requests.popleft()

    def allow(self) -> bool:
        """
        检查是否允许请求

        Returns:
            是否允许
        """
        with self._lock:
            self._cleanup()
            if len(self._requests) < self.limit:
                self._requests.append(time.monotonic())
                return True
            return False

    def wait(self, timeout: float = None) -> bool:
        """
        等待直到允许

        Args:
            timeout: 超时时间（秒）

        Returns:
            是否成功
        """
        deadline = time.monotonic() + timeout if timeout else None

        while True:
            if self.allow():
                return True

            if deadline and time.monotonic() >= deadline:
                return False

            # 计算下一个令牌可用时间
            with self._lock:
                if self._requests:
                    wait_time = self._requests[0] + self.window_seconds - time.monotonic()
                    wait_time = max(0.01, min(wait_time, 0.1))
                else:
                    wait_time = 0.01

            time.sleep(wait_time)

    def get_current_count(self) -> int:
        """获取当前窗口内请求数"""
        with self._lock:
            self._cleanup()
            return len(self._requests)

    def get_remaining(self) -> int:
        """获取剩余可用请求数"""
        with self._lock:
            self._cleanup()
            return max(0, self.limit - len(self._requests))


class ConcurrencyLimiter:
    """
    并发限制器

    控制同时执行的任务数量

    使用示例:
        limiter = ConcurrencyLimiter(max_concurrent=10)

        with limiter.acquire():
            do_concurrent_task()

        # 或者非阻塞
        if limiter.try_acquire():
            try:
                do_task()
            finally:
                limiter.release()
    """

    def __init__(self, max_concurrent: int):
        """
        Args:
            max_concurrent: 最大并发数
        """
        self.max_concurrent = max_concurrent
        self._semaphore = threading.Semaphore(max_concurrent)
        self._current = 0
        self._lock = threading.Lock()

    @contextmanager
    def acquire(self, timeout: float = None):
        """
        获取并发槽位（上下文管理器）

        Args:
            timeout: 超时时间

        Raises:
            TimeoutError: 超时未获取到
        """
        acquired = self._semaphore.acquire(blocking=True, timeout=timeout)
        if not acquired:
            raise TimeoutError("获取并发槽位超时")

        with self._lock:
            self._current += 1

        try:
            yield
        finally:
            with self._lock:
                self._current -= 1
            self._semaphore.release()

    def try_acquire(self) -> bool:
        """尝试获取（非阻塞）"""
        acquired = self._semaphore.acquire(blocking=False)
        if acquired:
            with self._lock:
                self._current += 1
        return acquired

    def release(self):
        """释放槽位"""
        with self._lock:
            self._current -= 1
        self._semaphore.release()

    def get_current(self) -> int:
        """获取当前并发数"""
        with self._lock:
            return self._current

    def get_available(self) -> int:
        """获取可用槽位数"""
        with self._lock:
            return self.max_concurrent - self._current


class RateLimiterGroup:
    """
    限流器组

    管理多个限流器，支持按域名/类型分组限流

    使用示例:
        group = RateLimiterGroup(default_rate=10)
        group.add_limiter('api.example.com', rate=5)

        if group.allow('api.example.com'):
            do_request()
    """

    def __init__(self, default_rate: float = 10.0, default_capacity: int = None):
        """
        Args:
            default_rate: 默认速率
            default_capacity: 默认容量
        """
        self.default_rate = default_rate
        self.default_capacity = default_capacity
        self._limiters: dict[str, TokenBucket] = {}
        self._lock = threading.Lock()

    def add_limiter(self, name: str, rate: float = None, capacity: int = None):
        """添加限流器"""
        with self._lock:
            self._limiters[name] = TokenBucket(
                rate=rate or self.default_rate,
                capacity=capacity or self.default_capacity
            )

    def get_limiter(self, name: str) -> TokenBucket:
        """获取或创建限流器"""
        with self._lock:
            if name not in self._limiters:
                self._limiters[name] = TokenBucket(
                    rate=self.default_rate,
                    capacity=self.default_capacity
                )
            return self._limiters[name]

    def allow(self, name: str, tokens: int = 1) -> bool:
        """检查是否允许"""
        return self.get_limiter(name).acquire(tokens)

    def wait(self, name: str, tokens: int = 1, timeout: float = None) -> bool:
        """等待获取"""
        return self.get_limiter(name).acquire(tokens, blocking=True, timeout=timeout)


# 全局限流器
_global_limiter: Optional[RateLimiterGroup] = None


def get_rate_limiter() -> RateLimiterGroup:
    """获取全局限流器组"""
    global _global_limiter
    if _global_limiter is None:
        _global_limiter = RateLimiterGroup(default_rate=20.0, default_capacity=50)
    return _global_limiter


def rate_limited(name: str = None, rate: float = None):
    """
    限流装饰器

    使用示例:
        @rate_limited('api_calls', rate=10)
        def call_api():
            ...
    """
    def decorator(func):
        limiter_name = name or func.__name__
        limiter = get_rate_limiter()

        if rate:
            limiter.add_limiter(limiter_name, rate=rate)

        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            if not limiter.wait(limiter_name, timeout=30):
                raise RuntimeError(f"请求被限流: {limiter_name}")
            return func(*args, **kwargs)

        return wrapper
    return decorator


import functools


# 使用示例
if __name__ == '__main__':
    # 令牌桶测试
    bucket = TokenBucket(rate=5, capacity=10)
    print(f"初始令牌: {bucket.get_tokens()}")

    for i in range(15):
        result = bucket.acquire()
        print(f"请求 {i+1}: {'成功' if result else '被限流'}, 剩余令牌: {bucket.get_tokens():.2f}")
        time.sleep(0.1)

    print("\n滑动窗口测试:")
    window = SlidingWindowLimiter(limit=5, window_seconds=1.0)
    for i in range(10):
        result = window.allow()
        print(f"请求 {i+1}: {'成功' if result else '被限流'}, 窗口内: {window.get_current_count()}")
        time.sleep(0.15)
