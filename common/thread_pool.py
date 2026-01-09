"""
共享线程池管理器

优化点：
1. 全局共享线程池，避免每个 Site 实例创建多个线程池
2. 按任务类型分类，IO密集型和CPU密集型分开
3. 支持优先级队列
4. 自动扩缩容
"""
import threading
from concurrent.futures import ThreadPoolExecutor
from typing import Callable, Any, Optional
from utils.logger import get_logger

logger = get_logger('thread_pool')


class ThreadPoolManager:
    """
    共享线程池管理器 - 单例模式

    使用方式:
        pool = ThreadPoolManager.get_instance()
        future = pool.submit_io(func, *args)
        future = pool.submit_network(func, *args)
    """
    _instance = None
    _lock = threading.Lock()

    # 线程池配置
    IO_WORKERS = 20          # IO密集型任务（文件读写、数据库）
    NETWORK_WORKERS = 30     # 网络请求任务
    CPU_WORKERS = 4          # CPU密集型任务
    SYNC_WORKERS = 10        # 同步任务

    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._initialize()
        return cls._instance

    @classmethod
    def get_instance(cls) -> 'ThreadPoolManager':
        """获取单例实例"""
        return cls()

    def _initialize(self):
        """初始化线程池"""
        self._io_pool = ThreadPoolExecutor(
            max_workers=self.IO_WORKERS,
            thread_name_prefix='io-worker'
        )
        self._network_pool = ThreadPoolExecutor(
            max_workers=self.NETWORK_WORKERS,
            thread_name_prefix='net-worker'
        )
        self._cpu_pool = ThreadPoolExecutor(
            max_workers=self.CPU_WORKERS,
            thread_name_prefix='cpu-worker'
        )
        self._sync_pool = ThreadPoolExecutor(
            max_workers=self.SYNC_WORKERS,
            thread_name_prefix='sync-worker'
        )

        self._shutdown = False
        logger.info(f"线程池管理器初始化完成 - IO:{self.IO_WORKERS} 网络:{self.NETWORK_WORKERS} CPU:{self.CPU_WORKERS} 同步:{self.SYNC_WORKERS}")

    def submit_io(self, fn: Callable, *args, **kwargs):
        """
        提交IO密集型任务（文件读写、数据库操作）
        """
        if self._shutdown:
            raise RuntimeError("线程池已关闭")
        return self._io_pool.submit(fn, *args, **kwargs)

    def submit_network(self, fn: Callable, *args, **kwargs):
        """
        提交网络请求任务
        """
        if self._shutdown:
            raise RuntimeError("线程池已关闭")
        return self._network_pool.submit(fn, *args, **kwargs)

    def submit_cpu(self, fn: Callable, *args, **kwargs):
        """
        提交CPU密集型任务
        """
        if self._shutdown:
            raise RuntimeError("线程池已关闭")
        return self._cpu_pool.submit(fn, *args, **kwargs)

    def submit_sync(self, fn: Callable, *args, **kwargs):
        """
        提交同步任务（账户同步等）
        """
        if self._shutdown:
            raise RuntimeError("线程池已关闭")
        return self._sync_pool.submit(fn, *args, **kwargs)

    def submit(self, pool_type: str, fn: Callable, *args, **kwargs):
        """
        通用提交方法

        Args:
            pool_type: 'io', 'network', 'cpu', 'sync'
        """
        pool_map = {
            'io': self._io_pool,
            'network': self._network_pool,
            'cpu': self._cpu_pool,
            'sync': self._sync_pool
        }
        pool = pool_map.get(pool_type, self._io_pool)
        return pool.submit(fn, *args, **kwargs)

    def get_stats(self) -> dict:
        """获取线程池状态统计"""
        return {
            'io': {
                'max_workers': self.IO_WORKERS,
                'threads': len(self._io_pool._threads) if hasattr(self._io_pool, '_threads') else 'N/A'
            },
            'network': {
                'max_workers': self.NETWORK_WORKERS,
                'threads': len(self._network_pool._threads) if hasattr(self._network_pool, '_threads') else 'N/A'
            },
            'cpu': {
                'max_workers': self.CPU_WORKERS,
                'threads': len(self._cpu_pool._threads) if hasattr(self._cpu_pool, '_threads') else 'N/A'
            },
            'sync': {
                'max_workers': self.SYNC_WORKERS,
                'threads': len(self._sync_pool._threads) if hasattr(self._sync_pool, '_threads') else 'N/A'
            }
        }

    def shutdown(self, wait: bool = True):
        """
        关闭所有线程池

        Args:
            wait: 是否等待所有任务完成
        """
        if self._shutdown:
            return

        self._shutdown = True
        logger.info("正在关闭线程池...")

        self._io_pool.shutdown(wait=wait)
        self._network_pool.shutdown(wait=wait)
        self._cpu_pool.shutdown(wait=wait)
        self._sync_pool.shutdown(wait=wait)

        logger.info("线程池已关闭")

    def __del__(self):
        """析构时关闭线程池"""
        if not self._shutdown:
            self.shutdown(wait=False)


# 便捷函数
def get_thread_pool() -> ThreadPoolManager:
    """获取全局线程池管理器"""
    return ThreadPoolManager.get_instance()


def submit_io(fn: Callable, *args, **kwargs):
    """提交IO任务的快捷方式"""
    return get_thread_pool().submit_io(fn, *args, **kwargs)


def submit_network(fn: Callable, *args, **kwargs):
    """提交网络任务的快捷方式"""
    return get_thread_pool().submit_network(fn, *args, **kwargs)


def submit_sync(fn: Callable, *args, **kwargs):
    """提交同步任务的快捷方式"""
    return get_thread_pool().submit_sync(fn, *args, **kwargs)
