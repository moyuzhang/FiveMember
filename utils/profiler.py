"""
性能监控工具

提供:
1. 函数执行时间统计
2. 内存使用监控
3. 请求计数器
4. 性能报告生成
"""
import time
import threading
import functools
from collections import defaultdict
from typing import Callable, Dict, Any, Optional, TypeVar
from contextlib import contextmanager
from dataclasses import dataclass, field
from utils.logger import get_logger

logger = get_logger('profiler')

T = TypeVar('T')


@dataclass
class PerformanceMetrics:
    """性能指标"""
    call_count: int = 0
    total_time: float = 0.0
    min_time: float = float('inf')
    max_time: float = 0.0
    last_time: float = 0.0
    errors: int = 0

    @property
    def avg_time(self) -> float:
        """平均执行时间"""
        return self.total_time / self.call_count if self.call_count > 0 else 0.0

    def record(self, elapsed: float, error: bool = False):
        """记录一次执行"""
        self.call_count += 1
        self.total_time += elapsed
        self.last_time = elapsed
        self.min_time = min(self.min_time, elapsed)
        self.max_time = max(self.max_time, elapsed)
        if error:
            self.errors += 1

    def to_dict(self) -> Dict[str, Any]:
        """转为字典"""
        return {
            'call_count': self.call_count,
            'total_time': round(self.total_time, 4),
            'avg_time': round(self.avg_time, 4),
            'min_time': round(self.min_time, 4) if self.min_time != float('inf') else 0,
            'max_time': round(self.max_time, 4),
            'last_time': round(self.last_time, 4),
            'errors': self.errors,
            'error_rate': f"{(self.errors / self.call_count * 100):.2f}%" if self.call_count > 0 else "0%"
        }


class PerformanceMonitor:
    """
    性能监控器 - 单例模式

    使用示例:
        monitor = PerformanceMonitor.get_instance()

        # 装饰器方式
        @monitor.track('my_function')
        def my_function():
            ...

        # 上下文管理器方式
        with monitor.measure('operation_name'):
            do_something()

        # 获取报告
        report = monitor.get_report()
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

    @classmethod
    def get_instance(cls) -> 'PerformanceMonitor':
        """获取单例实例"""
        return cls()

    def _initialize(self):
        """初始化"""
        self._metrics: Dict[str, PerformanceMetrics] = defaultdict(PerformanceMetrics)
        self._lock = threading.RLock()
        self._enabled = True
        self._start_time = time.time()
        logger.info("性能监控器已启动")

    def enable(self):
        """启用监控"""
        self._enabled = True

    def disable(self):
        """禁用监控"""
        self._enabled = False

    def track(self, name: str = None):
        """
        性能追踪装饰器

        Args:
            name: 指标名称，默认使用函数名

        使用示例:
            @monitor.track('login')
            def login():
                ...
        """
        def decorator(func: Callable[..., T]) -> Callable[..., T]:
            metric_name = name or func.__name__

            @functools.wraps(func)
            def wrapper(*args, **kwargs) -> T:
                if not self._enabled:
                    return func(*args, **kwargs)

                start = time.perf_counter()
                error = False
                try:
                    return func(*args, **kwargs)
                except Exception as e:
                    error = True
                    raise
                finally:
                    elapsed = time.perf_counter() - start
                    with self._lock:
                        self._metrics[metric_name].record(elapsed, error)

            return wrapper
        return decorator

    @contextmanager
    def measure(self, name: str):
        """
        性能测量上下文管理器

        使用示例:
            with monitor.measure('database_query'):
                execute_query()
        """
        if not self._enabled:
            yield
            return

        start = time.perf_counter()
        error = False
        try:
            yield
        except Exception:
            error = True
            raise
        finally:
            elapsed = time.perf_counter() - start
            with self._lock:
                self._metrics[name].record(elapsed, error)

    def record(self, name: str, elapsed: float, error: bool = False):
        """手动记录指标"""
        if not self._enabled:
            return
        with self._lock:
            self._metrics[name].record(elapsed, error)

    def get_metrics(self, name: str) -> Optional[PerformanceMetrics]:
        """获取指定指标"""
        return self._metrics.get(name)

    def get_report(self) -> Dict[str, Any]:
        """获取性能报告"""
        with self._lock:
            uptime = time.time() - self._start_time
            report = {
                'uptime_seconds': round(uptime, 2),
                'enabled': self._enabled,
                'metrics': {}
            }
            for name, metrics in sorted(self._metrics.items()):
                report['metrics'][name] = metrics.to_dict()
            return report

    def print_report(self):
        """打印性能报告"""
        report = self.get_report()
        print("\n" + "=" * 60)
        print("性能监控报告")
        print("=" * 60)
        print(f"运行时间: {report['uptime_seconds']}秒")
        print("-" * 60)
        print(f"{'指标名称':<30} {'调用次数':>8} {'平均耗时':>10} {'最大耗时':>10}")
        print("-" * 60)
        for name, data in report['metrics'].items():
            print(f"{name:<30} {data['call_count']:>8} {data['avg_time']:>10.4f}s {data['max_time']:>10.4f}s")
        print("=" * 60)

    def reset(self):
        """重置所有指标"""
        with self._lock:
            self._metrics.clear()
            self._start_time = time.time()

    def reset_metric(self, name: str):
        """重置指定指标"""
        with self._lock:
            if name in self._metrics:
                self._metrics[name] = PerformanceMetrics()


class RequestCounter:
    """
    请求计数器

    用于统计各类请求的数量和状态
    """
    def __init__(self):
        self._counters: Dict[str, Dict[str, int]] = defaultdict(lambda: defaultdict(int))
        self._lock = threading.Lock()

    def increment(self, category: str, status: str = 'total'):
        """增加计数"""
        with self._lock:
            self._counters[category][status] += 1
            self._counters[category]['total'] += 1

    def success(self, category: str):
        """记录成功"""
        self.increment(category, 'success')

    def failure(self, category: str):
        """记录失败"""
        self.increment(category, 'failure')

    def get_count(self, category: str, status: str = 'total') -> int:
        """获取计数"""
        return self._counters.get(category, {}).get(status, 0)

    def get_stats(self) -> Dict[str, Dict[str, int]]:
        """获取所有统计"""
        with self._lock:
            return dict(self._counters)

    def reset(self):
        """重置计数"""
        with self._lock:
            self._counters.clear()


# 便捷函数
_monitor: Optional[PerformanceMonitor] = None
_counter: Optional[RequestCounter] = None


def get_monitor() -> PerformanceMonitor:
    """获取全局性能监控器"""
    global _monitor
    if _monitor is None:
        _monitor = PerformanceMonitor.get_instance()
    return _monitor


def get_counter() -> RequestCounter:
    """获取全局请求计数器"""
    global _counter
    if _counter is None:
        _counter = RequestCounter()
    return _counter


def track(name: str = None):
    """性能追踪装饰器的快捷方式"""
    return get_monitor().track(name)


def measure(name: str):
    """性能测量上下文管理器的快捷方式"""
    return get_monitor().measure(name)


# 使用示例
if __name__ == '__main__':
    import random

    monitor = get_monitor()

    @track('test_function')
    def test_function():
        time.sleep(random.uniform(0.01, 0.1))

    # 测试
    for i in range(10):
        test_function()

    with measure('manual_operation'):
        time.sleep(0.05)

    monitor.print_report()
