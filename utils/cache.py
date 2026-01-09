"""
缓存工具模块

提供:
1. LRU 缓存 - 最近最少使用淘汰
2. TTL 缓存 - 带过期时间
3. 请求缓存装饰器
"""
import time
import threading
from collections import OrderedDict
from functools import wraps
from typing import Any, Optional, Callable, TypeVar, Dict
from utils.logger import get_logger

logger = get_logger('cache')

T = TypeVar('T')


class LRUCache:
    """
    线程安全的 LRU 缓存

    使用示例:
        cache = LRUCache(maxsize=100)
        cache.set('key', 'value')
        value = cache.get('key')
    """

    def __init__(self, maxsize: int = 128):
        """
        Args:
            maxsize: 最大缓存数量
        """
        self.maxsize = maxsize
        self._cache: OrderedDict = OrderedDict()
        self._lock = threading.RLock()
        self._hits = 0
        self._misses = 0

    def get(self, key: str, default: Any = None) -> Any:
        """
        获取缓存值

        Args:
            key: 缓存键
            default: 默认值

        Returns:
            缓存值或默认值
        """
        with self._lock:
            if key in self._cache:
                # 移动到末尾（最近使用）
                self._cache.move_to_end(key)
                self._hits += 1
                return self._cache[key]
            self._misses += 1
            return default

    def set(self, key: str, value: Any) -> None:
        """
        设置缓存值

        Args:
            key: 缓存键
            value: 缓存值
        """
        with self._lock:
            if key in self._cache:
                self._cache.move_to_end(key)
            self._cache[key] = value
            # 超出容量，移除最旧的
            while len(self._cache) > self.maxsize:
                oldest = next(iter(self._cache))
                del self._cache[oldest]

    def delete(self, key: str) -> bool:
        """删除缓存"""
        with self._lock:
            if key in self._cache:
                del self._cache[key]
                return True
            return False

    def clear(self) -> None:
        """清空缓存"""
        with self._lock:
            self._cache.clear()
            self._hits = 0
            self._misses = 0

    def contains(self, key: str) -> bool:
        """检查键是否存在"""
        with self._lock:
            return key in self._cache

    def size(self) -> int:
        """当前缓存大小"""
        return len(self._cache)

    def get_stats(self) -> Dict[str, Any]:
        """获取缓存统计"""
        total = self._hits + self._misses
        hit_rate = (self._hits / total * 100) if total > 0 else 0
        return {
            'size': len(self._cache),
            'maxsize': self.maxsize,
            'hits': self._hits,
            'misses': self._misses,
            'hit_rate': f"{hit_rate:.2f}%"
        }


class TTLCache:
    """
    带过期时间的缓存

    使用示例:
        cache = TTLCache(maxsize=100, ttl=60)  # 60秒过期
        cache.set('key', 'value')
        value = cache.get('key')
    """

    def __init__(self, maxsize: int = 128, ttl: float = 300):
        """
        Args:
            maxsize: 最大缓存数量
            ttl: 过期时间（秒）
        """
        self.maxsize = maxsize
        self.ttl = ttl
        self._cache: OrderedDict = OrderedDict()  # {key: (value, expire_time)}
        self._lock = threading.RLock()
        self._hits = 0
        self._misses = 0

    def get(self, key: str, default: Any = None) -> Any:
        """获取缓存值（自动检查过期）"""
        with self._lock:
            if key in self._cache:
                value, expire_time = self._cache[key]
                if time.time() < expire_time:
                    self._cache.move_to_end(key)
                    self._hits += 1
                    return value
                else:
                    # 已过期，删除
                    del self._cache[key]
            self._misses += 1
            return default

    def set(self, key: str, value: Any, ttl: float = None) -> None:
        """
        设置缓存值

        Args:
            key: 缓存键
            value: 缓存值
            ttl: 可选的自定义过期时间
        """
        expire_time = time.time() + (ttl or self.ttl)
        with self._lock:
            if key in self._cache:
                self._cache.move_to_end(key)
            self._cache[key] = (value, expire_time)
            # 清理过期和超容量
            self._cleanup()

    def _cleanup(self) -> None:
        """清理过期和超容量的缓存"""
        now = time.time()
        # 清理过期
        expired_keys = [k for k, (_, exp) in self._cache.items() if now >= exp]
        for k in expired_keys:
            del self._cache[k]
        # 清理超容量
        while len(self._cache) > self.maxsize:
            oldest = next(iter(self._cache))
            del self._cache[oldest]

    def delete(self, key: str) -> bool:
        """删除缓存"""
        with self._lock:
            if key in self._cache:
                del self._cache[key]
                return True
            return False

    def clear(self) -> None:
        """清空缓存"""
        with self._lock:
            self._cache.clear()
            self._hits = 0
            self._misses = 0

    def size(self) -> int:
        """当前缓存大小"""
        return len(self._cache)

    def get_stats(self) -> Dict[str, Any]:
        """获取缓存统计"""
        total = self._hits + self._misses
        hit_rate = (self._hits / total * 100) if total > 0 else 0
        return {
            'size': len(self._cache),
            'maxsize': self.maxsize,
            'ttl': self.ttl,
            'hits': self._hits,
            'misses': self._misses,
            'hit_rate': f"{hit_rate:.2f}%"
        }


def cached(cache: Optional[LRUCache] = None, key_func: Callable = None):
    """
    缓存装饰器

    使用示例:
        @cached()
        def expensive_function(arg1, arg2):
            ...

        @cached(key_func=lambda a, b: f"{a}-{b}")
        def another_function(a, b):
            ...
    """
    _cache = cache or LRUCache(maxsize=128)

    def decorator(func: Callable[..., T]) -> Callable[..., T]:
        @wraps(func)
        def wrapper(*args, **kwargs) -> T:
            # 生成缓存键
            if key_func:
                cache_key = key_func(*args, **kwargs)
            else:
                cache_key = f"{func.__name__}:{args}:{kwargs}"

            # 尝试从缓存获取
            result = _cache.get(cache_key)
            if result is not None:
                return result

            # 执行函数并缓存结果
            result = func(*args, **kwargs)
            if result is not None:
                _cache.set(cache_key, result)
            return result

        # 添加缓存管理方法
        wrapper.cache = _cache
        wrapper.cache_clear = _cache.clear
        wrapper.cache_stats = _cache.get_stats
        return wrapper

    return decorator


def ttl_cached(ttl: float = 300, maxsize: int = 128):
    """
    带 TTL 的缓存装饰器

    使用示例:
        @ttl_cached(ttl=60)  # 60秒过期
        def get_user_data(user_id):
            ...
    """
    _cache = TTLCache(maxsize=maxsize, ttl=ttl)

    def decorator(func: Callable[..., T]) -> Callable[..., T]:
        @wraps(func)
        def wrapper(*args, **kwargs) -> T:
            cache_key = f"{func.__name__}:{args}:{kwargs}"

            result = _cache.get(cache_key)
            if result is not None:
                return result

            result = func(*args, **kwargs)
            if result is not None:
                _cache.set(cache_key, result)
            return result

        wrapper.cache = _cache
        wrapper.cache_clear = _cache.clear
        wrapper.cache_stats = _cache.get_stats
        return wrapper

    return decorator


# 全局缓存实例
_account_cache: Optional[LRUCache] = None
_request_cache: Optional[TTLCache] = None


def get_account_cache() -> LRUCache:
    """获取账户数据缓存"""
    global _account_cache
    if _account_cache is None:
        _account_cache = LRUCache(maxsize=1000)
    return _account_cache


def get_request_cache() -> TTLCache:
    """获取请求缓存（60秒过期）"""
    global _request_cache
    if _request_cache is None:
        _request_cache = TTLCache(maxsize=500, ttl=60)
    return _request_cache
