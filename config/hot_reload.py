"""
配置热更新模块

提供:
1. 文件变更监控
2. 自动重载配置
3. 观察者模式通知
4. 线程安全访问
"""
import os
import json
import time
import threading
import hashlib
from typing import Dict, Any, Callable, Optional, List, Set
from dataclasses import dataclass, field
from pathlib import Path
from enum import Enum
from utils.logger import get_logger

logger = get_logger('config.hot_reload')


class ConfigFormat(Enum):
    """配置文件格式"""
    JSON = 'json'
    INI = 'ini'
    AUTO = 'auto'  # 根据扩展名自动检测


@dataclass
class ConfigChangeEvent:
    """配置变更事件"""
    config_name: str
    old_value: Any
    new_value: Any
    changed_keys: List[str]
    timestamp: float = field(default_factory=time.time)


class ConfigObserver:
    """
    配置观察者基类

    实现此接口以接收配置变更通知
    """

    def on_config_changed(self, event: ConfigChangeEvent):
        """配置变更回调"""
        raise NotImplementedError


class HotReloadConfig:
    """
    热更新配置管理器

    特性:
    1. 支持 JSON 配置文件
    2. 文件变更自动检测
    3. 观察者模式通知
    4. 线程安全

    使用示例:
        config = HotReloadConfig('app_config.json')

        # 注册观察者
        config.add_observer(lambda e: print(f"配置变更: {e.changed_keys}"))

        # 获取配置
        value = config.get('database.host', 'localhost')

        # 设置配置（可选，也会保存到文件）
        config.set('database.port', 5432)

        # 启动热更新监控
        config.start_watching()
    """

    def __init__(
            self,
            config_path: str,
            auto_reload: bool = True,
            check_interval: float = 2.0,
            config_format: ConfigFormat = ConfigFormat.AUTO
    ):
        """
        Args:
            config_path: 配置文件路径
            auto_reload: 是否自动重载
            check_interval: 检查间隔（秒）
            config_format: 配置格式
        """
        self.config_path = Path(config_path)
        self.auto_reload = auto_reload
        self.check_interval = check_interval
        self.config_format = self._detect_format(config_format)

        # 配置数据
        self._data: Dict[str, Any] = {}
        self._lock = threading.RLock()
        self._file_hash: Optional[str] = None

        # 观察者
        self._observers: List[ConfigObserver] = []
        self._callbacks: List[Callable[[ConfigChangeEvent], None]] = []

        # 监控线程
        self._watching = False
        self._watch_thread: Optional[threading.Thread] = None

        # 初始加载
        self._load_config()

        logger.info(f"配置管理器初始化: {config_path}")

    def _detect_format(self, fmt: ConfigFormat) -> ConfigFormat:
        """检测配置格式"""
        if fmt != ConfigFormat.AUTO:
            return fmt

        suffix = self.config_path.suffix.lower()
        if suffix == '.json':
            return ConfigFormat.JSON
        elif suffix in ['.ini', '.cfg']:
            return ConfigFormat.INI
        else:
            return ConfigFormat.JSON  # 默认 JSON

    def _calculate_hash(self) -> Optional[str]:
        """计算文件哈希"""
        if not self.config_path.exists():
            return None
        try:
            with open(self.config_path, 'rb') as f:
                return hashlib.md5(f.read()).hexdigest()
        except Exception as e:
            logger.error(f"计算文件哈希失败: {e}")
            return None

    def _load_config(self) -> bool:
        """加载配置文件"""
        if not self.config_path.exists():
            logger.warning(f"配置文件不存在: {self.config_path}")
            self._data = {}
            return False

        try:
            with self._lock:
                if self.config_format == ConfigFormat.JSON:
                    with open(self.config_path, 'r', encoding='utf-8') as f:
                        self._data = json.load(f)
                elif self.config_format == ConfigFormat.INI:
                    self._data = self._load_ini()
                else:
                    raise ValueError(f"不支持的配置格式: {self.config_format}")

                self._file_hash = self._calculate_hash()
                logger.debug(f"配置已加载: {len(self._data)} 项")
                return True

        except json.JSONDecodeError as e:
            logger.error(f"JSON 解析失败: {e}")
            return False
        except Exception as e:
            logger.error(f"加载配置失败: {e}")
            return False

    def _load_ini(self) -> Dict[str, Any]:
        """加载 INI 格式配置"""
        import configparser
        parser = configparser.ConfigParser()
        parser.read(self.config_path, encoding='utf-8')

        result = {}
        for section in parser.sections():
            result[section] = dict(parser.items(section))
        return result

    def _save_config(self) -> bool:
        """保存配置到文件"""
        try:
            with self._lock:
                if self.config_format == ConfigFormat.JSON:
                    with open(self.config_path, 'w', encoding='utf-8') as f:
                        json.dump(self._data, f, indent=2, ensure_ascii=False)
                elif self.config_format == ConfigFormat.INI:
                    self._save_ini()
                else:
                    raise ValueError(f"不支持的配置格式: {self.config_format}")

                self._file_hash = self._calculate_hash()
                logger.debug("配置已保存")
                return True

        except Exception as e:
            logger.error(f"保存配置失败: {e}")
            return False

    def _save_ini(self):
        """保存 INI 格式配置"""
        import configparser
        parser = configparser.ConfigParser()

        for section, values in self._data.items():
            if isinstance(values, dict):
                parser.add_section(section)
                for key, value in values.items():
                    parser.set(section, key, str(value))

        with open(self.config_path, 'w', encoding='utf-8') as f:
            parser.write(f)

    def _check_for_changes(self) -> bool:
        """检查文件是否变更"""
        current_hash = self._calculate_hash()
        if current_hash and current_hash != self._file_hash:
            return True
        return False

    def _get_nested_value(self, keys: List[str], data: Dict) -> Any:
        """获取嵌套值"""
        for key in keys:
            if isinstance(data, dict) and key in data:
                data = data[key]
            else:
                return None
        return data

    def _set_nested_value(self, keys: List[str], value: Any, data: Dict):
        """设置嵌套值"""
        for key in keys[:-1]:
            if key not in data:
                data[key] = {}
            data = data[key]
        data[keys[-1]] = value

    def _find_changed_keys(self, old_data: Dict, new_data: Dict, prefix: str = "") -> List[str]:
        """查找变更的键"""
        changed = []
        all_keys = set(old_data.keys()) | set(new_data.keys())

        for key in all_keys:
            full_key = f"{prefix}.{key}" if prefix else key
            old_val = old_data.get(key)
            new_val = new_data.get(key)

            if old_val != new_val:
                if isinstance(old_val, dict) and isinstance(new_val, dict):
                    changed.extend(self._find_changed_keys(old_val, new_val, full_key))
                else:
                    changed.append(full_key)

        return changed

    def _notify_observers(self, event: ConfigChangeEvent):
        """通知观察者"""
        for observer in self._observers:
            try:
                observer.on_config_changed(event)
            except Exception as e:
                logger.error(f"观察者回调失败: {e}")

        for callback in self._callbacks:
            try:
                callback(event)
            except Exception as e:
                logger.error(f"回调函数执行失败: {e}")

    def _watch_loop(self):
        """监控循环"""
        logger.info("配置监控已启动")
        while self._watching:
            try:
                if self._check_for_changes():
                    logger.info("检测到配置文件变更，正在重载...")
                    old_data = self._data.copy()
                    if self._load_config():
                        changed_keys = self._find_changed_keys(old_data, self._data)
                        if changed_keys:
                            event = ConfigChangeEvent(
                                config_name=str(self.config_path),
                                old_value=old_data,
                                new_value=self._data.copy(),
                                changed_keys=changed_keys
                            )
                            self._notify_observers(event)
                            logger.info(f"配置已更新，变更项: {changed_keys}")

            except Exception as e:
                logger.error(f"配置监控异常: {e}")

            time.sleep(self.check_interval)

        logger.info("配置监控已停止")

    # ==================== 公开 API ====================

    def get(self, key: str, default: Any = None) -> Any:
        """
        获取配置值

        支持点分隔的嵌套键，如 'database.host'

        Args:
            key: 配置键
            default: 默认值

        Returns:
            配置值或默认值
        """
        with self._lock:
            if '.' in key:
                keys = key.split('.')
                value = self._get_nested_value(keys, self._data)
                return value if value is not None else default
            return self._data.get(key, default)

    def set(self, key: str, value: Any, save: bool = True) -> bool:
        """
        设置配置值

        Args:
            key: 配置键
            value: 配置值
            save: 是否立即保存到文件

        Returns:
            是否成功
        """
        with self._lock:
            old_value = self.get(key)
            if '.' in key:
                keys = key.split('.')
                self._set_nested_value(keys, value, self._data)
            else:
                self._data[key] = value

            if save:
                if not self._save_config():
                    return False

            # 通知变更
            event = ConfigChangeEvent(
                config_name=str(self.config_path),
                old_value=old_value,
                new_value=value,
                changed_keys=[key]
            )
            self._notify_observers(event)
            return True

    def get_all(self) -> Dict[str, Any]:
        """获取所有配置"""
        with self._lock:
            return self._data.copy()

    def reload(self) -> bool:
        """手动重载配置"""
        old_data = self._data.copy()
        if self._load_config():
            changed_keys = self._find_changed_keys(old_data, self._data)
            if changed_keys:
                event = ConfigChangeEvent(
                    config_name=str(self.config_path),
                    old_value=old_data,
                    new_value=self._data.copy(),
                    changed_keys=changed_keys
                )
                self._notify_observers(event)
            return True
        return False

    def add_observer(self, observer_or_callback):
        """
        添加观察者

        Args:
            observer_or_callback: ConfigObserver 实例或回调函数
        """
        if isinstance(observer_or_callback, ConfigObserver):
            self._observers.append(observer_or_callback)
        elif callable(observer_or_callback):
            self._callbacks.append(observer_or_callback)
        else:
            raise TypeError("必须是 ConfigObserver 实例或可调用对象")

    def remove_observer(self, observer_or_callback):
        """移除观察者"""
        if isinstance(observer_or_callback, ConfigObserver):
            self._observers.remove(observer_or_callback)
        elif callable(observer_or_callback):
            self._callbacks.remove(observer_or_callback)

    def start_watching(self):
        """启动文件监控"""
        if self._watching:
            return

        self._watching = True
        self._watch_thread = threading.Thread(
            target=self._watch_loop,
            daemon=True,
            name="ConfigWatcher"
        )
        self._watch_thread.start()

    def stop_watching(self):
        """停止文件监控"""
        self._watching = False
        if self._watch_thread:
            self._watch_thread.join(timeout=self.check_interval + 1)
            self._watch_thread = None

    def is_watching(self) -> bool:
        """是否正在监控"""
        return self._watching


class ConfigManager:
    """
    配置管理器单例

    管理多个配置文件的热更新

    使用示例:
        manager = ConfigManager.get_instance()

        # 注册配置
        manager.register('app', 'config/app.json')
        manager.register('db', 'config/database.json')

        # 获取配置
        db_host = manager.get('db', 'host', 'localhost')

        # 启动所有监控
        manager.start_all()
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
    def get_instance(cls) -> 'ConfigManager':
        """获取单例实例"""
        return cls()

    def _initialize(self):
        """初始化"""
        self._configs: Dict[str, HotReloadConfig] = {}
        self._lock = threading.RLock()
        logger.info("配置管理器已初始化")

    def register(
            self,
            name: str,
            config_path: str,
            auto_reload: bool = True,
            **kwargs
    ) -> HotReloadConfig:
        """
        注册配置文件

        Args:
            name: 配置名称
            config_path: 配置文件路径
            auto_reload: 是否自动重载
            **kwargs: 传递给 HotReloadConfig 的其他参数

        Returns:
            HotReloadConfig 实例
        """
        with self._lock:
            if name in self._configs:
                logger.warning(f"配置 '{name}' 已存在，将被覆盖")

            config = HotReloadConfig(config_path, auto_reload=auto_reload, **kwargs)
            self._configs[name] = config
            logger.info(f"配置 '{name}' 已注册: {config_path}")
            return config

    def get_config(self, name: str) -> Optional[HotReloadConfig]:
        """获取配置实例"""
        return self._configs.get(name)

    def get(self, config_name: str, key: str, default: Any = None) -> Any:
        """
        获取配置值

        Args:
            config_name: 配置名称
            key: 配置键
            default: 默认值
        """
        config = self._configs.get(config_name)
        if config:
            return config.get(key, default)
        logger.warning(f"配置 '{config_name}' 不存在")
        return default

    def set(self, config_name: str, key: str, value: Any, save: bool = True) -> bool:
        """设置配置值"""
        config = self._configs.get(config_name)
        if config:
            return config.set(key, value, save)
        logger.warning(f"配置 '{config_name}' 不存在")
        return False

    def start_all(self):
        """启动所有配置的监控"""
        for name, config in self._configs.items():
            if config.auto_reload and not config.is_watching():
                config.start_watching()
                logger.info(f"配置 '{name}' 监控已启动")

    def stop_all(self):
        """停止所有配置的监控"""
        for name, config in self._configs.items():
            if config.is_watching():
                config.stop_watching()
                logger.info(f"配置 '{name}' 监控已停止")

    def reload_all(self):
        """重载所有配置"""
        for name, config in self._configs.items():
            config.reload()
            logger.info(f"配置 '{name}' 已重载")

    def get_all_configs(self) -> Dict[str, HotReloadConfig]:
        """获取所有配置"""
        return self._configs.copy()


# 便捷函数
def get_config_manager() -> ConfigManager:
    """获取全局配置管理器"""
    return ConfigManager.get_instance()


# 导出
__all__ = [
    'ConfigFormat', 'ConfigChangeEvent', 'ConfigObserver',
    'HotReloadConfig', 'ConfigManager', 'get_config_manager'
]


# 使用示例
if __name__ == '__main__':
    import tempfile

    # 创建临时配置文件
    with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
        json.dump({
            'database': {
                'host': 'localhost',
                'port': 5432
            },
            'app': {
                'debug': True
            }
        }, f)
        config_path = f.name

    print(f"配置文件: {config_path}")

    # 创建配置实例
    config = HotReloadConfig(config_path, check_interval=1.0)

    # 添加变更回调
    def on_change(event: ConfigChangeEvent):
        print(f"配置变更: {event.changed_keys}")

    config.add_observer(on_change)

    # 获取配置
    print(f"database.host = {config.get('database.host')}")
    print(f"database.port = {config.get('database.port')}")
    print(f"app.debug = {config.get('app.debug')}")

    # 设置配置
    config.set('database.port', 5433)
    print(f"更新后 database.port = {config.get('database.port')}")

    # 启动监控
    config.start_watching()
    print("监控已启动，请修改配置文件测试热更新...")

    try:
        # 模拟运行
        time.sleep(3)
    except KeyboardInterrupt:
        pass
    finally:
        config.stop_watching()
        os.unlink(config_path)
        print("测试完成")
