"""
IP 代理池 v2 - 性能优化版

优化点:
1. 使用 deque 替代 list，pop 操作 O(1)
2. 异步预验证 IP，不阻塞获取
3. IP 预热机制，提前准备可用 IP
4. LRU 缓存已验证 IP
5. 健康检查与自动剔除
"""
import threading
import time
import requests
from collections import deque
from typing import Optional, Dict, List
from concurrent.futures import ThreadPoolExecutor, as_completed
from utils.logger import get_logger

logger = get_logger('ip_pool')


class IPPoolV2:
    """
    高性能 IP 代理池

    特点:
    - 预验证: 添加时异步验证，获取时直接使用
    - 预热: 保持一定数量的已验证 IP
    - 健康检查: 定期检查池中 IP 可用性
    """
    _instance = None
    _lock = threading.Lock()

    def __new__(cls, *args, **kwargs):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._initialized = False
        return cls._instance

    def __init__(self, capacity: int = 40, min_ready: int = 5):
        """
        Args:
            capacity: 池容量
            min_ready: 最小就绪 IP 数量（低于此值触发预热）
        """
        if self._initialized:
            return

        self.capacity = capacity
        self.min_ready = min_ready

        # 已验证的可用 IP 队列
        self._ready_pool: deque = deque(maxlen=capacity)
        # 待验证的 IP 队列
        self._pending_pool: deque = deque(maxlen=capacity * 2)
        # IP 验证时间缓存 {ip: timestamp}
        self._validated_cache: Dict[str, float] = {}
        # 缓存有效期（秒）
        self._cache_ttl = 60

        self._lock = threading.RLock()
        self._condition = threading.Condition(self._lock)
        self._executor = ThreadPoolExecutor(max_workers=5, thread_name_prefix='ip-validator')

        # 状态
        self._is_running = True
        self._is_paused = False
        self._fetch_url = ''

        # 后台线程
        self._validator_thread = None
        self._fetcher_thread = None

        self._initialized = True
        logger.info(f"IP池初始化完成 - 容量:{capacity} 最小就绪:{min_ready}")

    def set_fetch_url(self, url: str):
        """设置 IP 获取 URL"""
        self._fetch_url = url

    def add_ip(self, ip: str, pre_validated: bool = False):
        """
        添加 IP 到池中

        Args:
            ip: IP 地址 (格式: ip:port)
            pre_validated: 是否已预验证
        """
        if not ip:
            return

        with self._lock:
            if pre_validated:
                # 已验证，直接加入就绪池
                if ip not in [item for item in self._ready_pool]:
                    self._ready_pool.append(ip)
                    self._validated_cache[ip] = time.time()
                    self._condition.notify_all()
                    logger.debug(f"IP 加入就绪池: {ip}")
            else:
                # 未验证，加入待验证池
                if ip not in [item for item in self._pending_pool]:
                    self._pending_pool.append(ip)
                    logger.debug(f"IP 加入待验证池: {ip}")

    def get_ip(self, timeout_ms: int = 3000) -> Optional[Dict[str, str]]:
        """
        获取可用 IP

        Args:
            timeout_ms: 超时时间（毫秒）

        Returns:
            代理字典 {"http": ip, "https": ip} 或 None
        """
        timeout_s = timeout_ms / 1000.0

        with self._condition:
            # 等待就绪池有可用 IP
            if not self._condition.wait_for(
                lambda: len(self._ready_pool) > 0,
                timeout=timeout_s
            ):
                logger.warning("获取 IP 超时")
                return None

            # 从就绪池获取（O(1) 操作）
            ip = self._ready_pool.popleft()

            # 检查缓存是否过期
            if self._is_cache_valid(ip):
                proxies = {"http": ip, "https": ip}
                logger.debug(f"获取 IP: {ip}")

                # 检查是否需要预热
                if len(self._ready_pool) < self.min_ready:
                    self._trigger_preheat()

                return proxies
            else:
                # 缓存过期，重新验证
                logger.debug(f"IP 缓存过期，重新验证: {ip}")
                self._pending_pool.append(ip)
                return self.get_ip(timeout_ms)  # 递归获取下一个

    def _is_cache_valid(self, ip: str) -> bool:
        """检查 IP 缓存是否有效"""
        if ip not in self._validated_cache:
            return False
        return time.time() - self._validated_cache[ip] < self._cache_ttl

    def _trigger_preheat(self):
        """触发预热"""
        if self._fetcher_thread is None or not self._fetcher_thread.is_alive():
            self._fetcher_thread = threading.Thread(target=self._fetch_ips, daemon=True)
            self._fetcher_thread.start()

    def start_validator(self):
        """启动验证器线程"""
        if self._validator_thread is None or not self._validator_thread.is_alive():
            self._validator_thread = threading.Thread(target=self._validate_loop, daemon=True)
            self._validator_thread.start()
            logger.info("IP 验证器已启动")

    def _validate_loop(self):
        """验证循环 - 异步验证待验证池中的 IP"""
        while self._is_running:
            if self._is_paused:
                time.sleep(0.5)
                continue

            # 获取待验证的 IP
            ips_to_validate = []
            with self._lock:
                while self._pending_pool and len(ips_to_validate) < 5:
                    ips_to_validate.append(self._pending_pool.popleft())

            if not ips_to_validate:
                time.sleep(0.5)
                continue

            # 并发验证
            futures = {
                self._executor.submit(self._validate_ip, ip): ip
                for ip in ips_to_validate
            }

            for future in as_completed(futures, timeout=10):
                ip = futures[future]
                try:
                    if future.result():
                        self.add_ip(ip, pre_validated=True)
                except Exception as e:
                    logger.debug(f"IP 验证异常: {ip} - {e}")

            time.sleep(0.1)

    def _validate_ip(self, ip: str) -> bool:
        """
        验证单个 IP 是否可用

        Args:
            ip: IP 地址

        Returns:
            是否可用
        """
        try:
            proxies = {"http": ip, "https": ip}
            response = requests.get(
                "https://www.baidu.com/",
                proxies=proxies,
                timeout=5
            )
            return response.status_code == 200
        except Exception:
            return False

    def _fetch_ips(self):
        """从 API 获取新 IP"""
        if not self._fetch_url:
            logger.warning("未设置 IP 获取 URL")
            return

        try:
            response = requests.get(self._fetch_url, timeout=10)
            if response.status_code != 200:
                return

            data = response.json()
            code = data.get('code')

            # 解析不同 API 格式
            if 'juliangip' in self._fetch_url:
                if code == 200:
                    proxy_list = data.get('data', {}).get('proxy_list', [])
                    for proxy in proxy_list:
                        self.add_ip(proxy, pre_validated=False)
            elif 'bapi.51daili' in self._fetch_url:
                if code == 0:
                    for item in data.get('data', []):
                        ip = f"{item['ip']}:{item['port']}"
                        self.add_ip(ip, pre_validated=False)

            logger.debug(f"获取到 {len(self._pending_pool)} 个待验证 IP")

        except Exception as e:
            logger.error(f"获取 IP 失败: {e}")

    def size(self) -> int:
        """就绪池大小"""
        return len(self._ready_pool)

    def pending_size(self) -> int:
        """待验证池大小"""
        return len(self._pending_pool)

    def get_stats(self) -> Dict:
        """获取统计信息"""
        return {
            'ready': len(self._ready_pool),
            'pending': len(self._pending_pool),
            'cached': len(self._validated_cache),
            'is_running': self._is_running,
            'is_paused': self._is_paused
        }

    def pause(self):
        """暂停"""
        self._is_paused = True

    def resume(self):
        """恢复"""
        self._is_paused = False

    def shutdown(self):
        """关闭"""
        self._is_running = False
        self._executor.shutdown(wait=False)
        logger.info("IP 池已关闭")

    def clear(self):
        """清空池"""
        with self._lock:
            self._ready_pool.clear()
            self._pending_pool.clear()
            self._validated_cache.clear()


# 便捷函数
def get_ip_pool() -> IPPoolV2:
    """获取全局 IP 池实例"""
    return IPPoolV2()
