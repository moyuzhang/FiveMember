"""
懒加载工具

提供:
1. 懒加载属性装饰器
2. 延迟初始化类
3. 模块懒加载
"""
import threading
import functools
from typing import TypeVar, Generic, Callable, Optional, Any

T = TypeVar('T')


class LazyProperty:
    """
    懒加载属性描述符

    使用示例:
        class MyClass:
            @LazyProperty
            def expensive_data(self):
                # 只在第一次访问时计算
                return load_expensive_data()
    """

    def __init__(self, func: Callable[[Any], T]):
        self.func = func
        self.attr_name = None
        self.__doc__ = func.__doc__

    def __set_name__(self, owner, name):
        self.attr_name = f'_lazy_{name}'

    def __get__(self, obj, objtype=None) -> T:
        if obj is None:
            return self

        if not hasattr(obj, self.attr_name):
            setattr(obj, self.attr_name, self.func(obj))

        return getattr(obj, self.attr_name)


class ThreadSafeLazyProperty:
    """
    线程安全的懒加载属性

    使用示例:
        class MyClass:
            @ThreadSafeLazyProperty
            def shared_resource(self):
                return create_shared_resource()
    """

    def __init__(self, func: Callable[[Any], T]):
        self.func = func
        self.attr_name = None
        self.lock_name = None
        self.__doc__ = func.__doc__

    def __set_name__(self, owner, name):
        self.attr_name = f'_lazy_{name}'
        self.lock_name = f'_lazy_lock_{name}'

    def __get__(self, obj, objtype=None) -> T:
        if obj is None:
            return self

        # 双重检查锁定
        if not hasattr(obj, self.attr_name):
            if not hasattr(obj, self.lock_name):
                setattr(obj, self.lock_name, threading.Lock())

            lock = getattr(obj, self.lock_name)
            with lock:
                if not hasattr(obj, self.attr_name):
                    setattr(obj, self.attr_name, self.func(obj))

        return getattr(obj, self.attr_name)


class Lazy(Generic[T]):
    """
    懒加载容器

    使用示例:
        expensive_data = Lazy(lambda: load_expensive_data())
        # 访问时才初始化
        data = expensive_data.value
    """

    def __init__(self, factory: Callable[[], T]):
        self._factory = factory
        self._value: Optional[T] = None
        self._initialized = False
        self._lock = threading.Lock()

    @property
    def value(self) -> T:
        """获取值（首次访问时初始化）"""
        if not self._initialized:
            with self._lock:
                if not self._initialized:
                    self._value = self._factory()
                    self._initialized = True
        return self._value

    @property
    def is_initialized(self) -> bool:
        """是否已初始化"""
        return self._initialized

    def reset(self):
        """重置，下次访问重新初始化"""
        with self._lock:
            self._value = None
            self._initialized = False


def lazy_property(func: Callable[[Any], T]) -> LazyProperty:
    """懒加载属性装饰器"""
    return LazyProperty(func)


def thread_safe_lazy(func: Callable[[Any], T]) -> ThreadSafeLazyProperty:
    """线程安全懒加载属性装饰器"""
    return ThreadSafeLazyProperty(func)


class LazyModule:
    """
    模块懒加载代理

    用于延迟导入重量级模块，加速启动

    使用示例:
        # 代替 import pandas as pd
        pd = LazyModule('pandas')

        # 首次使用时才真正导入
        df = pd.DataFrame(...)
    """

    def __init__(self, module_name: str):
        self._module_name = module_name
        self._module = None
        self._lock = threading.Lock()

    def _load(self):
        """加载模块"""
        if self._module is None:
            with self._lock:
                if self._module is None:
                    import importlib
                    self._module = importlib.import_module(self._module_name)
        return self._module

    def __getattr__(self, name):
        return getattr(self._load(), name)

    def __repr__(self):
        if self._module is None:
            return f"<LazyModule '{self._module_name}' (not loaded)>"
        return f"<LazyModule '{self._module_name}' (loaded)>"


class LazyInit:
    """
    延迟初始化混入类

    子类可以定义 _lazy_init 方法，在首次访问特定属性时调用

    使用示例:
        class MyClass(LazyInit):
            _lazy_attrs = ['data', 'config']

            def _lazy_init(self):
                self.data = load_data()
                self.config = load_config()
    """
    _lazy_attrs: list = []
    _lazy_initialized: bool = False
    _lazy_lock: threading.Lock = None

    def __getattribute__(self, name):
        # 避免递归
        if name.startswith('_lazy') or name == '_lazy_init':
            return super().__getattribute__(name)

        lazy_attrs = super().__getattribute__('_lazy_attrs')
        if name in lazy_attrs:
            initialized = super().__getattribute__('_lazy_initialized')
            if not initialized:
                lock = super().__getattribute__('_lazy_lock')
                if lock is None:
                    lock = threading.Lock()
                    super().__setattr__('_lazy_lock', lock)

                with lock:
                    if not super().__getattribute__('_lazy_initialized'):
                        self._lazy_init()
                        super().__setattr__('_lazy_initialized', True)

        return super().__getattribute__(name)

    def _lazy_init(self):
        """子类重写此方法进行延迟初始化"""
        pass


def once(func: Callable[..., T]) -> Callable[..., T]:
    """
    只执行一次装饰器

    使用示例:
        @once
        def initialize():
            # 只会执行一次
            setup_everything()
    """
    result = None
    executed = False
    lock = threading.Lock()

    @functools.wraps(func)
    def wrapper(*args, **kwargs) -> T:
        nonlocal result, executed
        if not executed:
            with lock:
                if not executed:
                    result = func(*args, **kwargs)
                    executed = True
        return result

    wrapper.reset = lambda: (setattr(wrapper, 'executed', False), setattr(wrapper, 'result', None))
    return wrapper


# 使用示例
if __name__ == '__main__':
    import time

    class Demo:
        @lazy_property
        def expensive_data(self):
            print("Loading expensive data...")
            time.sleep(0.5)
            return [1, 2, 3, 4, 5]

        @thread_safe_lazy
        def shared_resource(self):
            print("Creating shared resource...")
            return {"key": "value"}

    demo = Demo()
    print("Demo created, data not loaded yet")

    print(f"First access: {demo.expensive_data}")
    print(f"Second access: {demo.expensive_data}")  # 不会重新加载

    # Lazy 容器
    lazy_list = Lazy(lambda: list(range(1000000)))
    print(f"Lazy list initialized: {lazy_list.is_initialized}")
    _ = lazy_list.value
    print(f"After access: {lazy_list.is_initialized}")
