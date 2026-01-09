"""
健康检查系统

提供:
1. 组件健康状态监控
2. 定时健康检查
3. 健康状态聚合
4. 告警通知

使用场景:
- 监控网络连接状态
- 监控服务可用性
- 系统资源监控
- 自动恢复触发
"""
import time
import threading
import psutil
from typing import Dict, List, Callable, Optional, Any
from dataclasses import dataclass, field
from enum import Enum
from abc import ABC, abstractmethod
from utils.logger import get_logger

logger = get_logger('health_check')


class HealthStatus(Enum):
    """健康状态"""
    HEALTHY = "healthy"       # 健康
    DEGRADED = "degraded"     # 降级（部分功能可用）
    UNHEALTHY = "unhealthy"   # 不健康
    UNKNOWN = "unknown"       # 未知


@dataclass
class HealthCheckResult:
    """健康检查结果"""
    name: str
    status: HealthStatus
    message: str = ""
    details: Dict[str, Any] = field(default_factory=dict)
    timestamp: float = field(default_factory=time.time)
    duration_ms: float = 0  # 检查耗时（毫秒）

    def to_dict(self) -> dict:
        return {
            'name': self.name,
            'status': self.status.value,
            'message': self.message,
            'details': self.details,
            'timestamp': self.timestamp,
            'duration_ms': self.duration_ms
        }


class HealthCheck(ABC):
    """
    健康检查抽象基类

    子类需要实现 check() 方法
    """

    def __init__(self, name: str, timeout: float = 5.0):
        self.name = name
        self.timeout = timeout
        self.last_result: Optional[HealthCheckResult] = None

    @abstractmethod
    def check(self) -> HealthCheckResult:
        """执行健康检查"""
        pass

    def execute(self) -> HealthCheckResult:
        """执行检查并记录结果"""
        start = time.perf_counter()
        try:
            result = self.check()
            result.duration_ms = (time.perf_counter() - start) * 1000
            self.last_result = result
            return result
        except Exception as e:
            result = HealthCheckResult(
                name=self.name,
                status=HealthStatus.UNHEALTHY,
                message=f"检查异常: {e}",
                duration_ms=(time.perf_counter() - start) * 1000
            )
            self.last_result = result
            return result


class LambdaHealthCheck(HealthCheck):
    """
    Lambda 健康检查

    使用回调函数进行检查

    使用示例:
        check = LambdaHealthCheck(
            "database",
            lambda: db.ping()  # 返回 True/False 或 HealthCheckResult
        )
    """

    def __init__(
            self,
            name: str,
            check_func: Callable[[], Any],
            timeout: float = 5.0
    ):
        super().__init__(name, timeout)
        self._check_func = check_func

    def check(self) -> HealthCheckResult:
        result = self._check_func()

        if isinstance(result, HealthCheckResult):
            return result
        elif isinstance(result, bool):
            return HealthCheckResult(
                name=self.name,
                status=HealthStatus.HEALTHY if result else HealthStatus.UNHEALTHY,
                message="检查通过" if result else "检查失败"
            )
        else:
            return HealthCheckResult(
                name=self.name,
                status=HealthStatus.HEALTHY,
                message=str(result)
            )


class SystemHealthCheck(HealthCheck):
    """
    系统资源健康检查

    检查 CPU、内存、磁盘使用率
    """

    def __init__(
            self,
            name: str = "system",
            cpu_threshold: float = 90.0,
            memory_threshold: float = 90.0,
            disk_threshold: float = 90.0
    ):
        super().__init__(name)
        self.cpu_threshold = cpu_threshold
        self.memory_threshold = memory_threshold
        self.disk_threshold = disk_threshold

    def check(self) -> HealthCheckResult:
        issues = []
        details = {}

        # CPU 使用率
        cpu_percent = psutil.cpu_percent(interval=0.1)
        details['cpu_percent'] = cpu_percent
        if cpu_percent > self.cpu_threshold:
            issues.append(f"CPU 使用率过高: {cpu_percent:.1f}%")

        # 内存使用率
        memory = psutil.virtual_memory()
        details['memory_percent'] = memory.percent
        details['memory_available_gb'] = memory.available / (1024 ** 3)
        if memory.percent > self.memory_threshold:
            issues.append(f"内存使用率过高: {memory.percent:.1f}%")

        # 磁盘使用率
        disk = psutil.disk_usage('/')
        details['disk_percent'] = disk.percent
        details['disk_free_gb'] = disk.free / (1024 ** 3)
        if disk.percent > self.disk_threshold:
            issues.append(f"磁盘使用率过高: {disk.percent:.1f}%")

        if issues:
            return HealthCheckResult(
                name=self.name,
                status=HealthStatus.DEGRADED if len(issues) < 3 else HealthStatus.UNHEALTHY,
                message="; ".join(issues),
                details=details
            )

        return HealthCheckResult(
            name=self.name,
            status=HealthStatus.HEALTHY,
            message="系统资源正常",
            details=details
        )


class NetworkHealthCheck(HealthCheck):
    """
    网络健康检查

    检查网络连通性
    """

    def __init__(
            self,
            name: str = "network",
            target_url: str = "https://www.baidu.com",
            timeout: float = 5.0
    ):
        super().__init__(name, timeout)
        self.target_url = target_url

    def check(self) -> HealthCheckResult:
        import requests

        try:
            start = time.perf_counter()
            response = requests.get(self.target_url, timeout=self.timeout)
            latency_ms = (time.perf_counter() - start) * 1000

            if response.status_code == 200:
                return HealthCheckResult(
                    name=self.name,
                    status=HealthStatus.HEALTHY,
                    message=f"网络正常，延迟 {latency_ms:.1f}ms",
                    details={
                        'target': self.target_url,
                        'latency_ms': latency_ms,
                        'status_code': response.status_code
                    }
                )
            else:
                return HealthCheckResult(
                    name=self.name,
                    status=HealthStatus.DEGRADED,
                    message=f"HTTP 状态码异常: {response.status_code}",
                    details={'status_code': response.status_code}
                )

        except requests.exceptions.Timeout:
            return HealthCheckResult(
                name=self.name,
                status=HealthStatus.UNHEALTHY,
                message=f"连接超时 ({self.timeout}秒)"
            )
        except requests.exceptions.ConnectionError as e:
            return HealthCheckResult(
                name=self.name,
                status=HealthStatus.UNHEALTHY,
                message=f"连接失败: {e}"
            )
        except Exception as e:
            return HealthCheckResult(
                name=self.name,
                status=HealthStatus.UNHEALTHY,
                message=f"检查异常: {e}"
            )


class HealthCheckManager:
    """
    健康检查管理器

    管理多个健康检查，提供定时检查和聚合状态

    使用示例:
        manager = HealthCheckManager()

        # 添加检查项
        manager.add_check(SystemHealthCheck())
        manager.add_check(NetworkHealthCheck())
        manager.add_check(LambdaHealthCheck("database", lambda: db.ping()))

        # 添加告警回调
        manager.on_unhealthy(lambda results: send_alert(results))

        # 启动定时检查
        manager.start(interval=60)

        # 获取当前状态
        status = manager.get_status()
    """

    def __init__(self):
        self._checks: Dict[str, HealthCheck] = {}
        self._results: Dict[str, HealthCheckResult] = {}
        self._lock = threading.RLock()

        # 回调
        self._on_unhealthy_callbacks: List[Callable[[Dict[str, HealthCheckResult]], None]] = []
        self._on_recovered_callbacks: List[Callable[[str], None]] = []

        # 定时检查
        self._running = False
        self._check_thread: Optional[threading.Thread] = None
        self._check_interval = 60

        # 状态追踪
        self._last_overall_status = HealthStatus.UNKNOWN
        self._unhealthy_counts: Dict[str, int] = {}

        logger.info("健康检查管理器已创建")

    def add_check(self, check: HealthCheck):
        """添加健康检查"""
        with self._lock:
            self._checks[check.name] = check
            self._unhealthy_counts[check.name] = 0
        logger.debug(f"添加健康检查: {check.name}")

    def remove_check(self, name: str):
        """移除健康检查"""
        with self._lock:
            if name in self._checks:
                del self._checks[name]
                if name in self._results:
                    del self._results[name]

    def on_unhealthy(self, callback: Callable[[Dict[str, HealthCheckResult]], None]):
        """添加不健康状态回调"""
        self._on_unhealthy_callbacks.append(callback)

    def on_recovered(self, callback: Callable[[str], None]):
        """添加恢复状态回调"""
        self._on_recovered_callbacks.append(callback)

    def check_all(self) -> Dict[str, HealthCheckResult]:
        """执行所有健康检查"""
        results = {}

        with self._lock:
            checks = list(self._checks.values())

        for check in checks:
            try:
                result = check.execute()
                results[check.name] = result

                with self._lock:
                    old_result = self._results.get(check.name)
                    self._results[check.name] = result

                    # 检测状态变化
                    if result.status == HealthStatus.UNHEALTHY:
                        self._unhealthy_counts[check.name] = \
                            self._unhealthy_counts.get(check.name, 0) + 1
                    else:
                        # 从不健康恢复
                        if old_result and old_result.status == HealthStatus.UNHEALTHY:
                            self._unhealthy_counts[check.name] = 0
                            self._notify_recovered(check.name)

            except Exception as e:
                logger.error(f"健康检查 '{check.name}' 执行失败: {e}")
                results[check.name] = HealthCheckResult(
                    name=check.name,
                    status=HealthStatus.UNKNOWN,
                    message=f"执行异常: {e}"
                )

        # 检查是否有不健康的组件
        unhealthy = {k: v for k, v in results.items()
                     if v.status == HealthStatus.UNHEALTHY}
        if unhealthy:
            self._notify_unhealthy(unhealthy)

        return results

    def _notify_unhealthy(self, unhealthy_results: Dict[str, HealthCheckResult]):
        """通知不健康状态"""
        for callback in self._on_unhealthy_callbacks:
            try:
                callback(unhealthy_results)
            except Exception as e:
                logger.error(f"不健康状态回调失败: {e}")

    def _notify_recovered(self, name: str):
        """通知恢复状态"""
        logger.info(f"健康检查 '{name}' 已恢复")
        for callback in self._on_recovered_callbacks:
            try:
                callback(name)
            except Exception as e:
                logger.error(f"恢复状态回调失败: {e}")

    def get_overall_status(self) -> HealthStatus:
        """获取总体健康状态"""
        with self._lock:
            if not self._results:
                return HealthStatus.UNKNOWN

            statuses = [r.status for r in self._results.values()]

            if all(s == HealthStatus.HEALTHY for s in statuses):
                return HealthStatus.HEALTHY
            elif any(s == HealthStatus.UNHEALTHY for s in statuses):
                return HealthStatus.UNHEALTHY
            elif any(s == HealthStatus.DEGRADED for s in statuses):
                return HealthStatus.DEGRADED
            else:
                return HealthStatus.UNKNOWN

    def get_status(self) -> dict:
        """获取完整健康状态"""
        with self._lock:
            overall = self.get_overall_status()
            return {
                'status': overall.value,
                'timestamp': time.time(),
                'checks': {name: result.to_dict()
                           for name, result in self._results.items()},
                'unhealthy_counts': dict(self._unhealthy_counts)
            }

    def get_result(self, name: str) -> Optional[HealthCheckResult]:
        """获取指定检查的结果"""
        with self._lock:
            return self._results.get(name)

    def _check_loop(self):
        """定时检查循环"""
        logger.info(f"健康检查定时任务已启动，间隔 {self._check_interval}秒")
        while self._running:
            try:
                self.check_all()
            except Exception as e:
                logger.error(f"定时健康检查失败: {e}")

            # 等待下次检查
            for _ in range(int(self._check_interval)):
                if not self._running:
                    break
                time.sleep(1)

        logger.info("健康检查定时任务已停止")

    def start(self, interval: float = 60):
        """启动定时健康检查"""
        if self._running:
            return

        self._check_interval = interval
        self._running = True
        self._check_thread = threading.Thread(
            target=self._check_loop,
            daemon=True,
            name="HealthChecker"
        )
        self._check_thread.start()

    def stop(self):
        """停止定时健康检查"""
        self._running = False
        if self._check_thread:
            self._check_thread.join(timeout=self._check_interval + 1)
            self._check_thread = None

    def is_healthy(self) -> bool:
        """快速检查是否健康"""
        return self.get_overall_status() == HealthStatus.HEALTHY


# 全局健康检查管理器
_manager: Optional[HealthCheckManager] = None
_manager_lock = threading.Lock()


def get_health_manager() -> HealthCheckManager:
    """获取全局健康检查管理器"""
    global _manager
    if _manager is None:
        with _manager_lock:
            if _manager is None:
                _manager = HealthCheckManager()
    return _manager


def register_check(check: HealthCheck):
    """注册健康检查"""
    get_health_manager().add_check(check)


def check_health() -> Dict[str, HealthCheckResult]:
    """执行健康检查"""
    return get_health_manager().check_all()


def is_healthy() -> bool:
    """检查系统是否健康"""
    return get_health_manager().is_healthy()


# 导出
__all__ = [
    'HealthStatus', 'HealthCheckResult', 'HealthCheck',
    'LambdaHealthCheck', 'SystemHealthCheck', 'NetworkHealthCheck',
    'HealthCheckManager', 'get_health_manager',
    'register_check', 'check_health', 'is_healthy'
]


# 使用示例
if __name__ == '__main__':
    # 创建管理器
    manager = HealthCheckManager()

    # 添加检查项
    manager.add_check(SystemHealthCheck())
    manager.add_check(NetworkHealthCheck())
    manager.add_check(LambdaHealthCheck(
        "custom",
        lambda: HealthCheckResult(
            name="custom",
            status=HealthStatus.HEALTHY,
            message="自定义检查通过"
        )
    ))

    # 添加告警回调
    def on_unhealthy(results):
        print(f"警告! 不健康的组件: {list(results.keys())}")

    manager.on_unhealthy(on_unhealthy)

    # 执行检查
    print("执行健康检查...")
    results = manager.check_all()

    for name, result in results.items():
        print(f"  {name}: {result.status.value} - {result.message}")

    print(f"\n总体状态: {manager.get_overall_status().value}")
    print(f"是否健康: {manager.is_healthy()}")

    # 启动定时检查
    print("\n启动定时检查（5秒间隔）...")
    manager.start(interval=5)

    try:
        time.sleep(12)
    except KeyboardInterrupt:
        pass
    finally:
        manager.stop()
        print("已停止")
