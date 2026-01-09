"""
增强版控制台应用

集成所有新模块:
- 应用初始化 (bootstrap)
- 状态机管理 (state_machine)
- 健康检查 (health_check)
- 任务调度 (scheduler)
- 性能监控 (profiler)
- 熔断器 (circuit_breaker)
- 重试机制 (retry)
- 数据导出 (data_export)
- 指标报告 (metrics_report)
"""
import sys
import time
import signal
import argparse
from datetime import datetime

from common import (
    Application, get_application, StartupPhase,
    StateMachine, SiteStateMachine,
    get_event_bus, emit, on, AppEvents,
    get_thread_pool
)
from services import (
    get_health_manager, get_scheduler,
    SystemHealthCheck, NetworkHealthCheck, LambdaHealthCheck,
    HealthStatus, schedule_interval
)
from utils import (
    get_logger, get_monitor, get_counter,
    get_metrics_collector, MetricsAggregator, MetricsReporter,
    DataExporter, ExportFormat,
    retry, NETWORK_RETRY_CONFIG
)
from config import get_config_manager

logger = get_logger('main_enhanced')


class EnhancedApplication:
    """
    增强版应用

    提供完整的应用生命周期管理和监控功能
    """

    def __init__(self, name: str = "FiveMember"):
        self.name = name
        self.app = get_application(name)
        self.event_bus = get_event_bus()
        self.monitor = get_monitor()
        self.counter = get_counter()
        self.metrics_collector = get_metrics_collector()

        # 站点状态机
        self.site_state = SiteStateMachine("MainSite")

        # 设置
        self._setup_services()
        self._setup_event_handlers()
        self._setup_state_machine()

        logger.info(f"增强版应用 '{name}' 已初始化")

    def _setup_services(self):
        """设置服务"""
        # 配置服务
        self.app.register_service(
            "config",
            lambda: get_config_manager(),
            priority=10
        )

        # 线程池服务
        self.app.register_service(
            "thread_pool",
            lambda: get_thread_pool(),
            lambda: get_thread_pool().shutdown(),
            priority=20
        )

        # 事件总线服务
        self.app.register_service(
            "event_bus",
            lambda: self.event_bus,
            lambda: self.event_bus.shutdown(),
            priority=30
        )

        # 健康检查服务
        self.app.register_service(
            "health_manager",
            lambda: self._init_health_manager(),
            lambda: get_health_manager().stop(),
            priority=40
        )

        # 任务调度服务
        self.app.register_service(
            "scheduler",
            lambda: self._init_scheduler(),
            lambda: get_scheduler().stop(),
            priority=50
        )

        # 添加启动检查
        self.app.add_startup_check("config_valid", self._check_config)

        # 添加生命周期钩子
        @self.app.on_ready
        def on_ready():
            emit(AppEvents.APP_STARTED, {'name': self.name})
            self._record_metric('app_started', 1)
            logger.info("应用已就绪")

        @self.app.on_shutdown
        def on_shutdown():
            emit(AppEvents.APP_SHUTDOWN, {'name': self.name})
            self._export_metrics()
            logger.info("应用已关闭")

    def _init_health_manager(self):
        """初始化健康检查管理器"""
        manager = get_health_manager()

        # 添加系统检查
        manager.add_check(SystemHealthCheck())

        # 添加网络检查
        manager.add_check(NetworkHealthCheck(timeout=5.0))

        # 添加自定义检查
        manager.add_check(LambdaHealthCheck(
            "application",
            lambda: self.app.phase == StartupPhase.RUNNING
        ))

        # 添加告警回调
        def on_unhealthy(results):
            for name, result in results.items():
                logger.warning(f"健康检查告警: {name} - {result.message}")
                emit(AppEvents.HEALTH_ALERT, {
                    'check': name,
                    'status': result.status.value,
                    'message': result.message
                })

        manager.on_unhealthy(on_unhealthy)

        # 启动定时检查
        manager.start(interval=60)

        return manager

    def _init_scheduler(self):
        """初始化任务调度器"""
        scheduler = get_scheduler()

        # 添加定时任务: 收集指标
        scheduler.schedule_interval(
            self._collect_metrics,
            interval=30,
            name="collect_metrics"
        )

        # 添加定时任务: 清理过期数据
        scheduler.schedule_interval(
            self._cleanup_old_data,
            interval=300,
            name="cleanup_old_data"
        )

        scheduler.start()
        return scheduler

    def _setup_event_handlers(self):
        """设置事件处理器"""

        @on(AppEvents.SITE_LOGIN_SUCCESS)
        def handle_login_success(event):
            self.counter.success('login')
            self._record_metric('login_success', 1)
            logger.info(f"登录成功事件: {event.data}")

        @on(AppEvents.SITE_LOGIN_FAILED)
        def handle_login_failed(event):
            self.counter.failure('login')
            self._record_metric('login_failed', 1)
            logger.warning(f"登录失败事件: {event.data}")

        @on(AppEvents.SYNC_COMPLETED)
        def handle_sync_completed(event):
            data = event.data
            self._record_metric('sync_success', data.get('success', 0))
            self._record_metric('sync_failed', data.get('failed', 0))
            logger.info(f"同步完成: 成功 {data.get('success')}, 失败 {data.get('failed')}")

        @on(AppEvents.ERROR_OCCURRED)
        def handle_error(event):
            self._record_metric('errors', 1)
            logger.error(f"错误事件: {event.data}")

    def _setup_state_machine(self):
        """设置状态机回调"""
        State = SiteStateMachine.State

        @self.site_state.on_enter(State.LOGGED_IN)
        def on_logged_in():
            logger.info("状态机: 进入已登录状态")

        @self.site_state.on_exit(State.LOGGED_IN)
        def on_exit_logged_in():
            logger.info("状态机: 退出已登录状态")

        @self.site_state.on_change
        def on_state_change(old, new):
            logger.debug(f"状态机: {old.value} -> {new.value}")
            self._record_metric('state_changes', 1)

    def _check_config(self) -> bool:
        """检查配置有效性"""
        try:
            config = get_config_manager()
            # 可以添加更多配置检查
            return True
        except Exception as e:
            logger.error(f"配置检查失败: {e}")
            return False

    def _collect_metrics(self):
        """收集指标"""
        # 收集计数器指标
        stats = self.counter.get_stats()
        for name, data in stats.items():
            self.metrics_collector.record(f"counter_{name}_success", data['success'])
            self.metrics_collector.record(f"counter_{name}_failure", data['failure'])

        # 收集性能指标
        perf_stats = self.monitor.get_stats()
        for name, data in perf_stats.items():
            if 'avg' in data:
                self.metrics_collector.record(f"perf_{name}_avg", data['avg'])
            if 'count' in data:
                self.metrics_collector.record(f"perf_{name}_count", data['count'])

    def _cleanup_old_data(self):
        """清理过期数据"""
        # 清理指标数据
        self.metrics_collector.cleanup()
        logger.debug("已清理过期数据")

    def _record_metric(self, name: str, value: float):
        """记录指标"""
        self.metrics_collector.record(name, value)

    def _export_metrics(self):
        """导出指标"""
        try:
            aggregator = MetricsAggregator(self.metrics_collector)
            reporter = MetricsReporter(aggregator)

            # 导出报告
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            filepath = f"data/metrics_report_{timestamp}.json"

            reporter.export_json(filepath, title=f"{self.name} 指标报告")
            logger.info(f"指标报告已导出: {filepath}")

        except Exception as e:
            logger.error(f"导出指标失败: {e}")

    def start(self) -> bool:
        """启动应用"""
        return self.app.start()

    def shutdown(self):
        """关闭应用"""
        self.app.shutdown()

    def run(self):
        """运行应用"""
        self.app.run(block=True)

    def get_status(self) -> dict:
        """获取应用状态"""
        health = get_health_manager().get_status()
        scheduler_stats = get_scheduler().get_stats()

        return {
            'app': self.app.get_status(),
            'site_state': self.site_state.get_info(),
            'health': health,
            'scheduler': scheduler_stats,
            'metrics': self.metrics_collector.get_stats()
        }

    def print_status(self):
        """打印状态信息"""
        status = self.get_status()

        print("\n" + "=" * 60)
        print(f"  {self.name} 状态报告")
        print("=" * 60)

        # 应用状态
        app_status = status['app']
        print(f"\n[应用状态]")
        print(f"  阶段: {app_status['phase']}")
        print(f"  运行中: {app_status['is_running']}")

        # 站点状态
        site_status = status['site_state']
        print(f"\n[站点状态机]")
        print(f"  当前状态: {site_status['current_state']}")
        print(f"  可用触发器: {site_status['available_triggers']}")

        # 健康状态
        health = status['health']
        print(f"\n[健康检查]")
        print(f"  总体状态: {health['status']}")
        for name, check in health.get('checks', {}).items():
            icon = "✓" if check['status'] == 'healthy' else "✗"
            print(f"  {icon} {name}: {check['status']}")

        # 调度器状态
        sched = status['scheduler']
        print(f"\n[任务调度]")
        print(f"  运行中: {sched['is_running']}")
        print(f"  总任务数: {sched['total_tasks']}")
        print(f"  等待中: {sched['pending_tasks']}")

        # 指标状态
        metrics = status['metrics']
        print(f"\n[指标收集]")
        print(f"  指标数: {metrics['total_metrics']}")
        print(f"  数据点: {metrics['total_points']}")

        print("\n" + "=" * 60)


def create_cli_parser() -> argparse.ArgumentParser:
    """创建命令行解析器"""
    parser = argparse.ArgumentParser(
        description="FiveMember 增强版控制台应用",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python main_enhanced.py                 # 启动应用
  python main_enhanced.py --status        # 查看状态
  python main_enhanced.py --health        # 健康检查
  python main_enhanced.py --export json   # 导出指标
        """
    )

    parser.add_argument(
        '--status', '-s',
        action='store_true',
        help='显示应用状态'
    )

    parser.add_argument(
        '--health', '-H',
        action='store_true',
        help='执行健康检查'
    )

    parser.add_argument(
        '--export', '-e',
        choices=['json', 'csv', 'txt', 'html'],
        help='导出指标报告'
    )

    parser.add_argument(
        '--daemon', '-d',
        action='store_true',
        help='以守护模式运行'
    )

    parser.add_argument(
        '--verbose', '-v',
        action='store_true',
        help='详细输出'
    )

    return parser


def main():
    """主入口"""
    parser = create_cli_parser()
    args = parser.parse_args()

    # 创建应用
    app = EnhancedApplication("FiveMember")

    try:
        # 启动应用
        if not app.start():
            logger.error("应用启动失败")
            sys.exit(1)

        # 处理命令行参数
        if args.status:
            app.print_status()
            return

        if args.health:
            print("\n执行健康检查...")
            results = get_health_manager().check_all()
            for name, result in results.items():
                icon = "✓" if result.status == HealthStatus.HEALTHY else "✗"
                print(f"  {icon} {name}: {result.status.value} - {result.message}")
            return

        if args.export:
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            filepath = f"data/report_{timestamp}.{args.export}"

            aggregator = MetricsAggregator(get_metrics_collector())
            reporter = MetricsReporter(aggregator)

            if args.export == 'json':
                reporter.export_json(filepath)
            elif args.export == 'csv':
                reporter.export_csv(filepath)
            else:
                reporter.export_text(filepath)

            print(f"报告已导出: {filepath}")
            return

        # 交互模式
        if not args.daemon:
            print("\n" + "=" * 50)
            print("  FiveMember 增强版控制台")
            print("=" * 50)
            print("\n命令:")
            print("  status  - 查看状态")
            print("  health  - 健康检查")
            print("  export  - 导出报告")
            print("  quit    - 退出")
            print("")

            while app.app.is_running:
                try:
                    cmd = input("> ").strip().lower()

                    if cmd == 'status':
                        app.print_status()
                    elif cmd == 'health':
                        results = get_health_manager().check_all()
                        for name, result in results.items():
                            icon = "✓" if result.status == HealthStatus.HEALTHY else "✗"
                            print(f"  {icon} {name}: {result.message}")
                    elif cmd == 'export':
                        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
                        filepath = f"data/report_{timestamp}.txt"
                        aggregator = MetricsAggregator(get_metrics_collector())
                        reporter = MetricsReporter(aggregator)
                        reporter.export_text(filepath)
                        print(f"报告已导出: {filepath}")
                    elif cmd in ['quit', 'exit', 'q']:
                        break
                    elif cmd:
                        print(f"未知命令: {cmd}")

                except (EOFError, KeyboardInterrupt):
                    break

        else:
            # 守护模式
            logger.info("以守护模式运行...")
            app.run()

    except KeyboardInterrupt:
        logger.info("收到中断信号")
    except Exception as e:
        logger.error(f"应用错误: {e}")
        raise
    finally:
        app.shutdown()
        logger.info("应用已退出")


if __name__ == '__main__':
    main()
