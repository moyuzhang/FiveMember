"""
任务调度器

提供:
1. 定时任务调度
2. 延迟任务执行
3. 周期性任务
4. Cron 表达式支持

使用场景:
- 定时同步账户
- 定时心跳保持
- 定时数据备份
- 延迟重试操作
"""
import time
import threading
import heapq
import functools
from typing import Callable, Dict, List, Optional, Any, Union
from dataclasses import dataclass, field
from enum import Enum
from datetime import datetime, timedelta
from concurrent.futures import ThreadPoolExecutor
from utils.logger import get_logger

logger = get_logger('scheduler')


class TaskState(Enum):
    """任务状态"""
    PENDING = "pending"     # 等待执行
    RUNNING = "running"     # 执行中
    COMPLETED = "completed" # 已完成
    FAILED = "failed"       # 失败
    CANCELLED = "cancelled" # 已取消


@dataclass(order=True)
class ScheduledTask:
    """
    调度任务

    使用 dataclass 的 order=True 支持堆排序
    """
    next_run: float  # 下次执行时间戳（用于排序）
    task_id: str = field(compare=False)
    name: str = field(compare=False)
    func: Callable = field(compare=False)
    args: tuple = field(default_factory=tuple, compare=False)
    kwargs: dict = field(default_factory=dict, compare=False)
    interval: float = field(default=0, compare=False)  # 周期（秒），0表示一次性
    state: TaskState = field(default=TaskState.PENDING, compare=False)
    last_run: float = field(default=0, compare=False)
    run_count: int = field(default=0, compare=False)
    max_runs: int = field(default=0, compare=False)  # 0表示无限
    error_count: int = field(default=0, compare=False)
    last_error: str = field(default="", compare=False)
    created_at: float = field(default_factory=time.time, compare=False)

    def should_repeat(self) -> bool:
        """是否应该重复执行"""
        if self.interval <= 0:
            return False
        if self.max_runs > 0 and self.run_count >= self.max_runs:
            return False
        return True


class TaskScheduler:
    """
    任务调度器

    特性:
    1. 精确时间调度
    2. 周期性任务
    3. 延迟执行
    4. 任务取消
    5. 错误处理

    使用示例:
        scheduler = TaskScheduler()
        scheduler.start()

        # 延迟执行
        scheduler.schedule_once(lambda: print("Hello"), delay=5)

        # 周期执行
        task_id = scheduler.schedule_interval(
            lambda: print("Tick"),
            interval=10,
            name="heartbeat"
        )

        # 取消任务
        scheduler.cancel(task_id)

        # 停止调度器
        scheduler.stop()
    """

    def __init__(self, workers: int = 4):
        """
        Args:
            workers: 工作线程数
        """
        self._task_queue: List[ScheduledTask] = []  # 最小堆
        self._tasks: Dict[str, ScheduledTask] = {}  # task_id -> task
        self._lock = threading.RLock()
        self._condition = threading.Condition(self._lock)

        self._running = False
        self._scheduler_thread: Optional[threading.Thread] = None
        self._executor = ThreadPoolExecutor(
            max_workers=workers,
            thread_name_prefix="Scheduler"
        )

        self._task_counter = 0

        logger.info(f"任务调度器已创建，工作线程数: {workers}")

    def _generate_task_id(self) -> str:
        """生成任务ID"""
        self._task_counter += 1
        return f"task_{self._task_counter}_{int(time.time() * 1000)}"

    def _add_task(self, task: ScheduledTask):
        """添加任务到队列"""
        with self._condition:
            heapq.heappush(self._task_queue, task)
            self._tasks[task.task_id] = task
            self._condition.notify()

    def schedule_once(
            self,
            func: Callable,
            delay: float = 0,
            name: str = "",
            args: tuple = (),
            kwargs: dict = None
    ) -> str:
        """
        调度一次性任务

        Args:
            func: 要执行的函数
            delay: 延迟时间（秒）
            name: 任务名称
            args: 函数参数
            kwargs: 函数关键字参数

        Returns:
            任务ID
        """
        task_id = self._generate_task_id()
        task = ScheduledTask(
            next_run=time.time() + delay,
            task_id=task_id,
            name=name or func.__name__,
            func=func,
            args=args,
            kwargs=kwargs or {},
            interval=0
        )
        self._add_task(task)
        logger.debug(f"调度一次性任务: {task.name} (延迟 {delay}秒)")
        return task_id

    def schedule_interval(
            self,
            func: Callable,
            interval: float,
            delay: float = 0,
            name: str = "",
            max_runs: int = 0,
            args: tuple = (),
            kwargs: dict = None
    ) -> str:
        """
        调度周期性任务

        Args:
            func: 要执行的函数
            interval: 执行间隔（秒）
            delay: 首次执行延迟（秒）
            name: 任务名称
            max_runs: 最大执行次数（0表示无限）
            args: 函数参数
            kwargs: 函数关键字参数

        Returns:
            任务ID
        """
        task_id = self._generate_task_id()
        task = ScheduledTask(
            next_run=time.time() + delay,
            task_id=task_id,
            name=name or func.__name__,
            func=func,
            args=args,
            kwargs=kwargs or {},
            interval=interval,
            max_runs=max_runs
        )
        self._add_task(task)
        logger.debug(f"调度周期任务: {task.name} (间隔 {interval}秒)")
        return task_id

    def schedule_at(
            self,
            func: Callable,
            run_time: Union[datetime, float],
            name: str = "",
            args: tuple = (),
            kwargs: dict = None
    ) -> str:
        """
        在指定时间执行任务

        Args:
            func: 要执行的函数
            run_time: 执行时间（datetime 或时间戳）
            name: 任务名称
            args: 函数参数
            kwargs: 函数关键字参数

        Returns:
            任务ID
        """
        if isinstance(run_time, datetime):
            timestamp = run_time.timestamp()
        else:
            timestamp = run_time

        delay = max(0, timestamp - time.time())
        return self.schedule_once(func, delay, name, args, kwargs)

    def cancel(self, task_id: str) -> bool:
        """
        取消任务

        Args:
            task_id: 任务ID

        Returns:
            是否成功取消
        """
        with self._lock:
            if task_id in self._tasks:
                task = self._tasks[task_id]
                task.state = TaskState.CANCELLED
                del self._tasks[task_id]
                logger.debug(f"任务已取消: {task.name}")
                return True
        return False

    def get_task(self, task_id: str) -> Optional[ScheduledTask]:
        """获取任务信息"""
        with self._lock:
            return self._tasks.get(task_id)

    def get_all_tasks(self) -> List[ScheduledTask]:
        """获取所有任务"""
        with self._lock:
            return list(self._tasks.values())

    def _execute_task(self, task: ScheduledTask):
        """执行任务"""
        try:
            task.state = TaskState.RUNNING
            task.func(*task.args, **task.kwargs)
            task.state = TaskState.COMPLETED
            task.run_count += 1
            task.last_run = time.time()
            logger.debug(f"任务执行成功: {task.name} (第 {task.run_count} 次)")

        except Exception as e:
            task.state = TaskState.FAILED
            task.error_count += 1
            task.last_error = str(e)
            logger.error(f"任务执行失败: {task.name} - {e}")

        finally:
            # 检查是否需要重新调度
            if task.should_repeat() and task.state != TaskState.CANCELLED:
                task.next_run = time.time() + task.interval
                task.state = TaskState.PENDING
                self._add_task(task)

    def _scheduler_loop(self):
        """调度器主循环"""
        logger.info("任务调度器已启动")

        while self._running:
            with self._condition:
                # 等待任务或超时
                while self._running:
                    if not self._task_queue:
                        self._condition.wait(timeout=1.0)
                        continue

                    # 获取最近的任务
                    next_task = self._task_queue[0]
                    now = time.time()
                    wait_time = next_task.next_run - now

                    if wait_time <= 0:
                        # 任务到期，取出执行
                        task = heapq.heappop(self._task_queue)

                        # 检查任务是否已取消
                        if task.task_id not in self._tasks:
                            continue
                        if task.state == TaskState.CANCELLED:
                            continue

                        # 提交到线程池执行
                        self._executor.submit(self._execute_task, task)
                    else:
                        # 等待到下一个任务时间
                        self._condition.wait(timeout=min(wait_time, 1.0))

        logger.info("任务调度器已停止")

    def start(self):
        """启动调度器"""
        if self._running:
            return

        self._running = True
        self._scheduler_thread = threading.Thread(
            target=self._scheduler_loop,
            daemon=True,
            name="TaskScheduler"
        )
        self._scheduler_thread.start()

    def stop(self, wait: bool = True):
        """
        停止调度器

        Args:
            wait: 是否等待当前任务完成
        """
        self._running = False

        with self._condition:
            self._condition.notify_all()

        if self._scheduler_thread:
            self._scheduler_thread.join(timeout=5)
            self._scheduler_thread = None

        self._executor.shutdown(wait=wait)

    def get_stats(self) -> dict:
        """获取统计信息"""
        with self._lock:
            pending = sum(1 for t in self._tasks.values()
                          if t.state == TaskState.PENDING)
            running = sum(1 for t in self._tasks.values()
                          if t.state == TaskState.RUNNING)

            return {
                'total_tasks': len(self._tasks),
                'pending_tasks': pending,
                'running_tasks': running,
                'queue_size': len(self._task_queue),
                'is_running': self._running
            }


# 装饰器支持

def scheduled(
        scheduler: TaskScheduler,
        interval: float = 0,
        delay: float = 0,
        name: str = ""
):
    """
    调度装饰器

    使用示例:
        scheduler = TaskScheduler()

        @scheduled(scheduler, interval=60)
        def sync_data():
            print("同步数据...")

        scheduler.start()
    """
    def decorator(func: Callable):
        task_id = None

        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            return func(*args, **kwargs)

        def register():
            nonlocal task_id
            if interval > 0:
                task_id = scheduler.schedule_interval(
                    func, interval, delay, name or func.__name__
                )
            else:
                task_id = scheduler.schedule_once(
                    func, delay, name or func.__name__
                )
            return task_id

        wrapper.register = register
        wrapper.task_id = lambda: task_id
        return wrapper

    return decorator


# 全局调度器
_scheduler: Optional[TaskScheduler] = None
_scheduler_lock = threading.Lock()


def get_scheduler() -> TaskScheduler:
    """获取全局任务调度器"""
    global _scheduler
    if _scheduler is None:
        with _scheduler_lock:
            if _scheduler is None:
                _scheduler = TaskScheduler()
    return _scheduler


def schedule_once(func: Callable, delay: float = 0, **kwargs) -> str:
    """调度一次性任务"""
    return get_scheduler().schedule_once(func, delay, **kwargs)


def schedule_interval(func: Callable, interval: float, **kwargs) -> str:
    """调度周期性任务"""
    return get_scheduler().schedule_interval(func, interval, **kwargs)


# 导出
__all__ = [
    'TaskState', 'ScheduledTask', 'TaskScheduler',
    'scheduled', 'get_scheduler', 'schedule_once', 'schedule_interval'
]


# 使用示例
if __name__ == '__main__':
    scheduler = TaskScheduler()
    scheduler.start()

    # 一次性任务
    scheduler.schedule_once(
        lambda: print(f"[{time.strftime('%H:%M:%S')}] 延迟任务执行"),
        delay=2,
        name="delayed_task"
    )

    # 周期性任务
    counter = {'value': 0}

    def heartbeat():
        counter['value'] += 1
        print(f"[{time.strftime('%H:%M:%S')}] 心跳 #{counter['value']}")

    task_id = scheduler.schedule_interval(
        heartbeat,
        interval=1,
        delay=0,
        name="heartbeat",
        max_runs=5
    )

    # 使用装饰器
    @scheduled(scheduler, interval=2, delay=1)
    def periodic_task():
        print(f"[{time.strftime('%H:%M:%S')}] 周期任务")

    periodic_task.register()

    try:
        print("调度器运行中... (按 Ctrl+C 停止)")
        time.sleep(10)
    except KeyboardInterrupt:
        pass
    finally:
        scheduler.stop()
        print(f"\n统计: {scheduler.get_stats()}")
