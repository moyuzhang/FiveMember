"""
对象池模块

提供:
1. 通用对象池 - 复用昂贵对象
2. 连接池 - 管理网络连接
3. 线程安全的借用/归还机制
4. 自动过期和健康检查

使用场景:
- 数据库连接复用
- HTTP Session 复用
- 昂贵对象（如加密器）复用
"""
import time
import threading
import queue
from typing import TypeVar, Generic, Callable, Optional, Any
from dataclasses import dataclass, field
from contextlib import contextmanager
from abc import ABC, abstractmethod
from utils.logger import get_logger

logger = get_logger('object_pool')

T = TypeVar('T')


@dataclass
class PoolConfig:
    """对象池配置"""
    min_size: int = 2           # 最小对象数
    max_size: int = 10          # 最大对象数
    max_idle_time: float = 300  # 最大空闲时间（秒）
    max_lifetime: float = 3600  # 对象最大生命周期（秒）
    acquire_timeout: float = 30 # 获取对象超时（秒）
    validation_interval: float = 60  # 验证间隔（秒）
    test_on_borrow: bool = True     # 借用时验证
    test_on_return: bool = False    # 归还时验证


@dataclass
class PooledObject(Generic[T]):
    """池化对象包装"""
    obj: T
    created_at: float = field(default_factory=time.time)
    last_used_at: float = field(default_factory=time.time)
    last_validated_at: float = field(default_factory=time.time)
    use_count: int = 0

    def touch(self):
        """更新最后使用时间"""
        self.last_used_at = time.time()
        self.use_count += 1

    def is_expired(self, max_idle_time: float, max_lifetime: float) -> bool:
        """检查是否过期"""
        now = time.time()
        idle_expired = (now - self.last_used_at) > max_idle_time
        lifetime_expired = (now - self.created_at) > max_lifetime
        return idle_expired or lifetime_expired


class ObjectFactory(ABC, Generic[T]):
    """
    对象工厂抽象类

    子类需要实现:
    - create(): 创建新对象
    - validate(): 验证对象是否可用
    - destroy(): 销毁对象
    """

    @abstractmethod
    def create(self) -> T:
        """创建新对象"""
        pass

    @abstractmethod
    def validate(self, obj: T) -> bool:
        """验证对象是否可用"""
        pass

    @abstractmethod
    def destroy(self, obj: T):
        """销毁对象"""
        pass

    def activate(self, obj: T):
        """激活对象（借出前调用）"""
        pass

    def passivate(self, obj: T):
        """钝化对象（归还后调用）"""
        pass


class SimpleObjectFactory(ObjectFactory[T]):
    """
    简单对象工厂

    使用回调函数创建对象

    使用示例:
        factory = SimpleObjectFactory(
            creator=lambda: requests.Session(),
            validator=lambda s: True,
            destroyer=lambda s: s.close()
        )
    """

    def __init__(
            self,
            creator: Callable[[], T],
            validator: Callable[[T], bool] = None,
            destroyer: Callable[[T], None] = None,
            activator: Callable[[T], None] = None,
            passivator: Callable[[T], None] = None
    ):
        self._creator = creator
        self._validator = validator or (lambda x: True)
        self._destroyer = destroyer or (lambda x: None)
        self._activator = activator or (lambda x: None)
        self._passivator = passivator or (lambda x: None)

    def create(self) -> T:
        return self._creator()

    def validate(self, obj: T) -> bool:
        try:
            return self._validator(obj)
        except Exception:
            return False

    def destroy(self, obj: T):
        try:
            self._destroyer(obj)
        except Exception as e:
            logger.warning(f"销毁对象失败: {e}")

    def activate(self, obj: T):
        self._activator(obj)

    def passivate(self, obj: T):
        self._passivator(obj)


class ObjectPool(Generic[T]):
    """
    通用对象池

    特性:
    1. 线程安全
    2. 自动扩缩容
    3. 对象过期检测
    4. 健康检查
    5. 上下文管理器支持

    使用示例:
        # 创建 Session 池
        pool = ObjectPool(
            factory=SimpleObjectFactory(
                creator=lambda: requests.Session(),
                destroyer=lambda s: s.close()
            ),
            config=PoolConfig(min_size=2, max_size=10)
        )

        # 方式1: 上下文管理器
        with pool.acquire() as session:
            response = session.get(url)

        # 方式2: 手动借还
        session = pool.borrow()
        try:
            response = session.get(url)
        finally:
            pool.return_obj(session)

        # 关闭池
        pool.close()
    """

    def __init__(
            self,
            factory: ObjectFactory[T],
            config: PoolConfig = None
    ):
        self.factory = factory
        self.config = config or PoolConfig()

        # 空闲对象队列
        self._idle: queue.Queue[PooledObject[T]] = queue.Queue()
        # 活跃对象集合
        self._active: set[int] = set()
        # 对象映射 (id -> PooledObject)
        self._objects: dict[int, PooledObject[T]] = {}

        self._lock = threading.RLock()
        self._closed = False

        # 统计
        self._total_created = 0
        self._total_destroyed = 0
        self._total_borrows = 0
        self._total_returns = 0

        # 初始化最小对象数
        self._initialize_pool()

        # 启动清理线程
        self._cleaner_running = True
        self._cleaner_thread = threading.Thread(
            target=self._cleaner_loop,
            daemon=True,
            name="PoolCleaner"
        )
        self._cleaner_thread.start()

        logger.info(f"对象池已创建，初始大小: {self._idle.qsize()}")

    def _initialize_pool(self):
        """初始化池"""
        for _ in range(self.config.min_size):
            try:
                pooled = self._create_pooled_object()
                self._idle.put(pooled)
            except Exception as e:
                logger.error(f"初始化对象失败: {e}")

    def _create_pooled_object(self) -> PooledObject[T]:
        """创建池化对象"""
        obj = self.factory.create()
        pooled = PooledObject(obj=obj)
        self._objects[id(obj)] = pooled
        self._total_created += 1
        logger.debug(f"创建新对象，总数: {self._total_created}")
        return pooled

    def _destroy_pooled_object(self, pooled: PooledObject[T]):
        """销毁池化对象"""
        try:
            self.factory.destroy(pooled.obj)
            obj_id = id(pooled.obj)
            if obj_id in self._objects:
                del self._objects[obj_id]
            self._total_destroyed += 1
            logger.debug(f"销毁对象，剩余: {len(self._objects)}")
        except Exception as e:
            logger.error(f"销毁对象异常: {e}")

    def _validate_object(self, pooled: PooledObject[T]) -> bool:
        """验证对象"""
        try:
            # 检查过期
            if pooled.is_expired(
                    self.config.max_idle_time,
                    self.config.max_lifetime
            ):
                return False

            # 工厂验证
            return self.factory.validate(pooled.obj)
        except Exception:
            return False

    def _cleaner_loop(self):
        """清理线程循环"""
        while self._cleaner_running:
            try:
                self._cleanup_expired()
            except Exception as e:
                logger.error(f"清理异常: {e}")
            time.sleep(self.config.validation_interval)

    def _cleanup_expired(self):
        """清理过期对象"""
        with self._lock:
            if self._closed:
                return

            # 临时存储有效对象
            valid_objects = []
            expired_count = 0

            while not self._idle.empty():
                try:
                    pooled = self._idle.get_nowait()
                    if self._validate_object(pooled):
                        valid_objects.append(pooled)
                    else:
                        self._destroy_pooled_object(pooled)
                        expired_count += 1
                except queue.Empty:
                    break

            # 放回有效对象
            for pooled in valid_objects:
                self._idle.put(pooled)

            # 补充到最小数量
            current_total = self._idle.qsize() + len(self._active)
            while current_total < self.config.min_size:
                try:
                    pooled = self._create_pooled_object()
                    self._idle.put(pooled)
                    current_total += 1
                except Exception as e:
                    logger.error(f"补充对象失败: {e}")
                    break

            if expired_count > 0:
                logger.debug(f"清理了 {expired_count} 个过期对象")

    def borrow(self) -> T:
        """
        借用对象

        Returns:
            对象实例

        Raises:
            RuntimeError: 池已关闭
            TimeoutError: 获取超时
        """
        if self._closed:
            raise RuntimeError("对象池已关闭")

        deadline = time.time() + self.config.acquire_timeout

        while time.time() < deadline:
            with self._lock:
                # 尝试从空闲队列获取
                try:
                    pooled = self._idle.get_nowait()

                    # 验证对象
                    if self.config.test_on_borrow and not self._validate_object(pooled):
                        self._destroy_pooled_object(pooled)
                        continue

                    # 激活并标记为活跃
                    self.factory.activate(pooled.obj)
                    pooled.touch()
                    self._active.add(id(pooled.obj))
                    self._total_borrows += 1
                    return pooled.obj

                except queue.Empty:
                    pass

                # 检查是否可以创建新对象
                current_total = self._idle.qsize() + len(self._active)
                if current_total < self.config.max_size:
                    try:
                        pooled = self._create_pooled_object()
                        self.factory.activate(pooled.obj)
                        pooled.touch()
                        self._active.add(id(pooled.obj))
                        self._total_borrows += 1
                        return pooled.obj
                    except Exception as e:
                        logger.error(f"创建对象失败: {e}")

            # 等待一小段时间再试
            time.sleep(0.1)

        raise TimeoutError(f"获取对象超时 ({self.config.acquire_timeout}秒)")

    def return_obj(self, obj: T):
        """
        归还对象

        Args:
            obj: 要归还的对象
        """
        if self._closed:
            # 池已关闭，直接销毁
            self.factory.destroy(obj)
            return

        with self._lock:
            obj_id = id(obj)
            if obj_id not in self._active:
                logger.warning("归还了不属于此池的对象")
                return

            self._active.discard(obj_id)
            pooled = self._objects.get(obj_id)

            if pooled is None:
                return

            # 验证对象
            if self.config.test_on_return and not self._validate_object(pooled):
                self._destroy_pooled_object(pooled)
                return

            # 钝化并放回空闲队列
            try:
                self.factory.passivate(obj)
                self._idle.put(pooled)
                self._total_returns += 1
            except Exception as e:
                logger.error(f"钝化对象失败: {e}")
                self._destroy_pooled_object(pooled)

    @contextmanager
    def acquire(self):
        """
        上下文管理器方式获取对象

        使用示例:
            with pool.acquire() as obj:
                obj.do_something()
        """
        obj = self.borrow()
        try:
            yield obj
        finally:
            self.return_obj(obj)

    def close(self):
        """关闭对象池"""
        with self._lock:
            if self._closed:
                return

            self._closed = True
            self._cleaner_running = False

            # 销毁所有空闲对象
            while not self._idle.empty():
                try:
                    pooled = self._idle.get_nowait()
                    self._destroy_pooled_object(pooled)
                except queue.Empty:
                    break

            logger.info("对象池已关闭")

    def get_stats(self) -> dict:
        """获取统计信息"""
        with self._lock:
            return {
                'idle_count': self._idle.qsize(),
                'active_count': len(self._active),
                'total_objects': len(self._objects),
                'total_created': self._total_created,
                'total_destroyed': self._total_destroyed,
                'total_borrows': self._total_borrows,
                'total_returns': self._total_returns,
                'closed': self._closed
            }

    @property
    def size(self) -> int:
        """当前对象总数"""
        return len(self._objects)

    @property
    def idle_count(self) -> int:
        """空闲对象数"""
        return self._idle.qsize()

    @property
    def active_count(self) -> int:
        """活跃对象数"""
        return len(self._active)


class SessionPool(ObjectPool):
    """
    HTTP Session 对象池

    专门用于管理 requests.Session 对象

    使用示例:
        pool = SessionPool(max_size=20)

        with pool.acquire() as session:
            response = session.get(url)
    """

    def __init__(
            self,
            max_size: int = 10,
            min_size: int = 2,
            **kwargs
    ):
        import requests

        factory = SimpleObjectFactory(
            creator=lambda: requests.Session(),
            validator=lambda s: True,
            destroyer=lambda s: s.close(),
            passivator=lambda s: s.cookies.clear()  # 归还时清理 cookies
        )

        config = PoolConfig(
            min_size=min_size,
            max_size=max_size,
            **kwargs
        )

        super().__init__(factory, config)


# 导出
__all__ = [
    'PoolConfig', 'PooledObject', 'ObjectFactory', 'SimpleObjectFactory',
    'ObjectPool', 'SessionPool'
]


# 使用示例
if __name__ == '__main__':
    # 创建简单对象池
    counter = {'value': 0}

    def create_obj():
        counter['value'] += 1
        return {'id': counter['value'], 'data': 'test'}

    pool = ObjectPool(
        factory=SimpleObjectFactory(
            creator=create_obj,
            validator=lambda x: True,
            destroyer=lambda x: print(f"销毁: {x}")
        ),
        config=PoolConfig(min_size=2, max_size=5)
    )

    print(f"初始状态: {pool.get_stats()}")

    # 测试借用和归还
    objects = []
    for i in range(3):
        obj = pool.borrow()
        print(f"借用: {obj}")
        objects.append(obj)

    print(f"借用后: {pool.get_stats()}")

    for obj in objects:
        pool.return_obj(obj)

    print(f"归还后: {pool.get_stats()}")

    # 上下文管理器
    with pool.acquire() as obj:
        print(f"上下文管理器借用: {obj}")

    print(f"最终状态: {pool.get_stats()}")

    pool.close()
