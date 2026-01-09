"""
应用初始化模块

提供:
1. 统一的应用启动流程
2. 服务注册和初始化
3. 优雅关闭处理
4. 启动检查

使用场景:
- 应用启动时初始化所有服务
- 确保依赖顺序正确
- 统一的关闭清理
"""
import sys
import signal
import atexit
import threading
from typing import Callable, List, Dict, Any, Optional
from dataclasses import dataclass, field
from enum import Enum
from utils.logger import get_logger

logger = get_logger('bootstrap')


class StartupPhase(Enum):
    """启动阶段"""
    INIT = "init"           # 初始化
    CONFIGURE = "configure" # 配置
    SERVICES = "services"   # 服务启动
    READY = "ready"         # 就绪
    RUNNING = "running"     # 运行中
    STOPPING = "stopping"   # 停止中
    STOPPED = "stopped"     # 已停止


@dataclass
class ServiceDescriptor:
    """服务描述符"""
    name: str
    init_func: Callable[[], Any]
    shutdown_func: Optional[Callable[[], None]] = None
    priority: int = 100  # 数字越小优先级越高
    required: bool = True  # 是否必需
    instance: Any = None
    initialized: bool = False
    error: str = ""


class ApplicationContext:
    """
    应用上下文

    存储应用级别的共享数据和服务实例
    """

    def __init__(self):
        self._data: Dict[str, Any] = {}
        self._lock = threading.RLock()

    def set(self, key: str, value: Any):
        """设置数据"""
        with self._lock:
            self._data[key] = value

    def get(self, key: str, default: Any = None) -> Any:
        """获取数据"""
        with self._lock:
            return self._data.get(key, default)

    def remove(self, key: str):
        """移除数据"""
        with self._lock:
            if key in self._data:
                del self._data[key]

    def clear(self):
        """清空数据"""
        with self._lock:
            self._data.clear()


class Application:
    """
    应用启动器

    管理应用的完整生命周期

    使用示例:
        app = Application("MyApp")

        # 注册服务
        app.register_service("config", init_config, shutdown_config, priority=10)
        app.register_service("database", init_db, shutdown_db, priority=20)
        app.register_service("scheduler", init_scheduler, shutdown_scheduler)

        # 添加启动检查
        app.add_startup_check("network", check_network)

        # 添加生命周期钩子
        app.on_ready(lambda: print("应用已就绪"))
        app.on_shutdown(lambda: print("应用正在关闭"))

        # 启动应用
        app.start()

        # 运行（阻塞直到收到停止信号）
        app.run()
    """

    def __init__(self, name: str = "Application"):
        self.name = name
        self.context = ApplicationContext()
        self._phase = StartupPhase.INIT

        # 服务注册
        self._services: Dict[str, ServiceDescriptor] = {}

        # 启动检查
        self._startup_checks: List[tuple] = []  # [(name, check_func)]

        # 生命周期钩子
        self._on_configure_hooks: List[Callable] = []
        self._on_ready_hooks: List[Callable] = []
        self._on_shutdown_hooks: List[Callable] = []

        # 状态
        self._lock = threading.RLock()
        self._shutdown_event = threading.Event()
        self._started = False

        # 注册信号处理
        self._setup_signal_handlers()

        logger.info(f"应用 '{name}' 已创建")

    def _setup_signal_handlers(self):
        """设置信号处理器"""
        def signal_handler(signum, frame):
            logger.info(f"收到信号 {signum}，准备关闭...")
            self.shutdown()

        # Windows 只支持 SIGINT 和 SIGTERM
        signal.signal(signal.SIGINT, signal_handler)
        signal.signal(signal.SIGTERM, signal_handler)

        # 注册退出处理
        atexit.register(self._cleanup)

    def _cleanup(self):
        """清理函数"""
        if self._phase not in [StartupPhase.STOPPED, StartupPhase.STOPPING]:
            self.shutdown()

    @property
    def phase(self) -> StartupPhase:
        """获取当前启动阶段"""
        return self._phase

    @property
    def is_running(self) -> bool:
        """是否正在运行"""
        return self._phase == StartupPhase.RUNNING

    def register_service(
            self,
            name: str,
            init_func: Callable[[], Any],
            shutdown_func: Callable[[], None] = None,
            priority: int = 100,
            required: bool = True
    ):
        """
        注册服务

        Args:
            name: 服务名称
            init_func: 初始化函数（返回服务实例）
            shutdown_func: 关闭函数
            priority: 优先级（数字越小越先启动）
            required: 是否必需（必需服务失败会阻止启动）
        """
        self._services[name] = ServiceDescriptor(
            name=name,
            init_func=init_func,
            shutdown_func=shutdown_func,
            priority=priority,
            required=required
        )
        logger.debug(f"注册服务: {name} (优先级: {priority})")

    def get_service(self, name: str) -> Any:
        """获取服务实例"""
        service = self._services.get(name)
        if service and service.initialized:
            return service.instance
        return None

    def add_startup_check(self, name: str, check_func: Callable[[], bool]):
        """
        添加启动检查

        Args:
            name: 检查名称
            check_func: 检查函数（返回 True 表示通过）
        """
        self._startup_checks.append((name, check_func))

    def on_configure(self, callback: Callable):
        """添加配置阶段钩子"""
        self._on_configure_hooks.append(callback)
        return callback

    def on_ready(self, callback: Callable):
        """添加就绪钩子"""
        self._on_ready_hooks.append(callback)
        return callback

    def on_shutdown(self, callback: Callable):
        """添加关闭钩子"""
        self._on_shutdown_hooks.append(callback)
        return callback

    def _run_startup_checks(self) -> bool:
        """执行启动检查"""
        logger.info("执行启动检查...")
        all_passed = True

        for name, check_func in self._startup_checks:
            try:
                result = check_func()
                if result:
                    logger.info(f"  [OK] {name}")
                else:
                    logger.error(f"  [FAIL] {name}")
                    all_passed = False
            except Exception as e:
                logger.error(f"  [ERROR] {name}: {e}")
                all_passed = False

        return all_passed

    def _init_services(self) -> bool:
        """初始化所有服务"""
        logger.info("初始化服务...")

        # 按优先级排序
        sorted_services = sorted(
            self._services.values(),
            key=lambda s: s.priority
        )

        for service in sorted_services:
            try:
                logger.info(f"  启动服务: {service.name}")
                service.instance = service.init_func()
                service.initialized = True

                # 存储到上下文
                self.context.set(f"service.{service.name}", service.instance)

            except Exception as e:
                service.error = str(e)
                logger.error(f"  服务 '{service.name}' 启动失败: {e}")

                if service.required:
                    return False

        return True

    def _shutdown_services(self):
        """关闭所有服务"""
        logger.info("关闭服务...")

        # 按优先级逆序关闭
        sorted_services = sorted(
            self._services.values(),
            key=lambda s: s.priority,
            reverse=True
        )

        for service in sorted_services:
            if service.initialized and service.shutdown_func:
                try:
                    logger.info(f"  停止服务: {service.name}")
                    service.shutdown_func()
                    service.initialized = False
                except Exception as e:
                    logger.error(f"  服务 '{service.name}' 关闭失败: {e}")

    def _run_hooks(self, hooks: List[Callable], phase_name: str):
        """执行钩子函数"""
        for hook in hooks:
            try:
                hook()
            except Exception as e:
                logger.error(f"{phase_name} 钩子执行失败: {e}")

    def start(self) -> bool:
        """
        启动应用

        Returns:
            是否成功启动
        """
        with self._lock:
            if self._started:
                logger.warning("应用已经启动")
                return True

            logger.info(f"========== 启动应用: {self.name} ==========")

            # 配置阶段
            self._phase = StartupPhase.CONFIGURE
            self._run_hooks(self._on_configure_hooks, "配置")

            # 启动检查
            if self._startup_checks:
                if not self._run_startup_checks():
                    logger.error("启动检查未通过，终止启动")
                    self._phase = StartupPhase.STOPPED
                    return False

            # 服务启动
            self._phase = StartupPhase.SERVICES
            if not self._init_services():
                logger.error("服务初始化失败，终止启动")
                self._shutdown_services()
                self._phase = StartupPhase.STOPPED
                return False

            # 就绪
            self._phase = StartupPhase.READY
            self._run_hooks(self._on_ready_hooks, "就绪")

            # 运行
            self._phase = StartupPhase.RUNNING
            self._started = True

            logger.info(f"========== 应用 {self.name} 已启动 ==========")
            return True

    def shutdown(self):
        """关闭应用"""
        with self._lock:
            if self._phase in [StartupPhase.STOPPING, StartupPhase.STOPPED]:
                return

            logger.info(f"========== 关闭应用: {self.name} ==========")
            self._phase = StartupPhase.STOPPING

            # 执行关闭钩子
            self._run_hooks(self._on_shutdown_hooks, "关闭")

            # 关闭服务
            self._shutdown_services()

            # 清理上下文
            self.context.clear()

            self._phase = StartupPhase.STOPPED
            self._shutdown_event.set()

            logger.info(f"========== 应用 {self.name} 已关闭 ==========")

    def run(self, block: bool = True):
        """
        运行应用

        Args:
            block: 是否阻塞直到关闭
        """
        if not self._started:
            if not self.start():
                return

        if block:
            try:
                self._shutdown_event.wait()
            except KeyboardInterrupt:
                self.shutdown()

    def get_status(self) -> dict:
        """获取应用状态"""
        services_status = {}
        for name, service in self._services.items():
            services_status[name] = {
                'initialized': service.initialized,
                'error': service.error,
                'priority': service.priority,
                'required': service.required
            }

        return {
            'name': self.name,
            'phase': self._phase.value,
            'is_running': self.is_running,
            'services': services_status
        }


# 全局应用实例
_app: Optional[Application] = None
_app_lock = threading.Lock()


def get_application(name: str = "FiveMember") -> Application:
    """获取全局应用实例"""
    global _app
    if _app is None:
        with _app_lock:
            if _app is None:
                _app = Application(name)
    return _app


def create_default_application() -> Application:
    """
    创建默认应用配置

    注册常用服务和检查
    """
    from services import get_health_manager, get_scheduler
    from config import get_config_manager
    from utils import get_monitor
    from common import get_event_bus

    app = get_application()

    # 注册核心服务
    app.register_service(
        "config",
        lambda: get_config_manager(),
        priority=10
    )

    app.register_service(
        "monitor",
        lambda: get_monitor(),
        priority=20
    )

    app.register_service(
        "event_bus",
        lambda: get_event_bus(),
        lambda: get_event_bus().shutdown(),
        priority=30
    )

    app.register_service(
        "health_manager",
        lambda: _init_health_manager(),
        lambda: get_health_manager().stop(),
        priority=40
    )

    app.register_service(
        "scheduler",
        lambda: _init_scheduler(),
        lambda: get_scheduler().stop(),
        priority=50
    )

    # 添加就绪钩子
    @app.on_ready
    def on_ready():
        from common import emit, AppEvents
        emit(AppEvents.APP_STARTED, {'name': app.name})
        logger.info("应用已就绪，所有服务已启动")

    # 添加关闭钩子
    @app.on_shutdown
    def on_shutdown():
        from common import emit, AppEvents
        emit(AppEvents.APP_SHUTDOWN, {'name': app.name})
        logger.info("应用正在关闭...")

    return app


def _init_health_manager():
    """初始化健康检查管理器"""
    from services import get_health_manager, SystemHealthCheck, NetworkHealthCheck

    manager = get_health_manager()
    manager.add_check(SystemHealthCheck())
    manager.add_check(NetworkHealthCheck(timeout=3.0))
    manager.start(interval=60)
    return manager


def _init_scheduler():
    """初始化任务调度器"""
    from services import get_scheduler

    scheduler = get_scheduler()
    scheduler.start()
    return scheduler


# 导出
__all__ = [
    'StartupPhase', 'ServiceDescriptor', 'ApplicationContext',
    'Application', 'get_application', 'create_default_application'
]


# 使用示例
if __name__ == '__main__':
    import time

    # 创建应用
    app = Application("TestApp")

    # 注册服务
    app.register_service(
        "database",
        lambda: {"connected": True},
        lambda: print("数据库已关闭"),
        priority=10
    )

    app.register_service(
        "cache",
        lambda: {"ready": True},
        lambda: print("缓存已关闭"),
        priority=20
    )

    # 添加启动检查
    app.add_startup_check("network", lambda: True)

    # 添加钩子
    @app.on_ready
    def ready_hook():
        print("应用已就绪!")

    @app.on_shutdown
    def shutdown_hook():
        print("应用正在关闭!")

    # 启动
    if app.start():
        print(f"\n状态: {app.get_status()}")

        # 获取服务
        db = app.get_service("database")
        print(f"数据库服务: {db}")

        # 模拟运行
        print("\n运行中... (3秒后自动关闭)")
        time.sleep(3)

        # 关闭
        app.shutdown()
