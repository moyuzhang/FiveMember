"""
HTTP 客户端工具

优化点：
1. 指数退避重试策略
2. 连接池复用
3. 超时配置优化
4. 错误分类处理
"""
import time
import random
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from typing import Optional, Dict, Any, Tuple
from utils.logger import get_logger

logger = get_logger('http_client')


class RetryConfig:
    """重试配置"""
    MAX_RETRIES = 3              # 最大重试次数
    BACKOFF_FACTOR = 1.0         # 退避因子（秒）
    BACKOFF_MAX = 30             # 最大退避时间（秒）
    RETRY_STATUS_CODES = [500, 502, 503, 504]  # 需要重试的状态码
    JITTER = 0.1                 # 抖动因子，防止惊群效应


class ConnectionPoolConfig:
    """连接池配置"""
    POOL_CONNECTIONS = 10        # 连接池大小
    POOL_MAXSIZE = 20            # 每个主机最大连接数
    POOL_BLOCK = False           # 连接池满时是否阻塞


class TimeoutConfig:
    """超时配置"""
    CONNECT_TIMEOUT = 5.0        # 连接超时（秒）
    READ_TIMEOUT = 30.0          # 读取超时（秒）
    DEFAULT_TIMEOUT = (5.0, 30.0)  # (connect, read)


def create_session(
    pool_connections: int = ConnectionPoolConfig.POOL_CONNECTIONS,
    pool_maxsize: int = ConnectionPoolConfig.POOL_MAXSIZE,
    max_retries: int = RetryConfig.MAX_RETRIES
) -> requests.Session:
    """
    创建优化的 requests Session

    特点：
    - 连接池复用
    - 自动重试（仅对特定状态码）
    - Keep-Alive 支持
    """
    session = requests.Session()

    # 配置重试策略
    retry_strategy = Retry(
        total=max_retries,
        backoff_factor=RetryConfig.BACKOFF_FACTOR,
        status_forcelist=RetryConfig.RETRY_STATUS_CODES,
        allowed_methods=["HEAD", "GET", "OPTIONS", "POST"],
        raise_on_status=False
    )

    # 配置适配器（连接池）
    adapter = HTTPAdapter(
        pool_connections=pool_connections,
        pool_maxsize=pool_maxsize,
        pool_block=ConnectionPoolConfig.POOL_BLOCK,
        max_retries=retry_strategy
    )

    session.mount('http://', adapter)
    session.mount('https://', adapter)

    return session


def calculate_backoff(attempt: int, factor: float = RetryConfig.BACKOFF_FACTOR) -> float:
    """
    计算指数退避时间

    公式: min(factor * (2 ** attempt) + jitter, max_backoff)
    """
    base_delay = factor * (2 ** attempt)
    jitter = random.uniform(0, RetryConfig.JITTER * base_delay)
    delay = min(base_delay + jitter, RetryConfig.BACKOFF_MAX)
    return delay


def is_retryable_error(exception: Exception) -> bool:
    """
    判断错误是否可重试

    可重试：
    - 连接错误
    - 超时
    - 临时服务器错误

    不可重试：
    - 认证错误
    - 客户端错误 (4xx)
    - SSL 证书错误
    """
    retryable_exceptions = (
        requests.exceptions.ConnectionError,
        requests.exceptions.Timeout,
        requests.exceptions.ChunkedEncodingError,
    )
    return isinstance(exception, retryable_exceptions)


def is_retryable_status(status_code: int) -> bool:
    """判断状态码是否可重试"""
    return status_code in RetryConfig.RETRY_STATUS_CODES


class HttpClient:
    """
    增强的 HTTP 客户端

    特点：
    - 指数退避重试
    - 连接池复用
    - 详细的错误日志
    - 请求耗时统计
    """

    def __init__(self, session: Optional[requests.Session] = None):
        self.session = session or create_session()
        self.request_count = 0
        self.error_count = 0

    def request_with_retry(
        self,
        method: str,
        url: str,
        max_retries: int = RetryConfig.MAX_RETRIES,
        timeout: Tuple[float, float] = TimeoutConfig.DEFAULT_TIMEOUT,
        **kwargs
    ) -> Optional[requests.Response]:
        """
        带重试的请求方法

        Args:
            method: HTTP 方法 (GET, POST, etc.)
            url: 请求 URL
            max_retries: 最大重试次数
            timeout: 超时配置 (connect_timeout, read_timeout)
            **kwargs: 传递给 requests 的其他参数

        Returns:
            Response 对象，失败返回 None
        """
        last_exception = None

        for attempt in range(max_retries + 1):
            try:
                start_time = time.time()
                self.request_count += 1

                response = self.session.request(
                    method=method,
                    url=url,
                    timeout=timeout,
                    **kwargs
                )

                elapsed = time.time() - start_time

                # 检查是否需要重试
                if is_retryable_status(response.status_code) and attempt < max_retries:
                    backoff = calculate_backoff(attempt)
                    logger.warning(
                        f"请求返回 {response.status_code}，{backoff:.2f}秒后重试 "
                        f"(尝试 {attempt + 1}/{max_retries + 1}): {url}"
                    )
                    time.sleep(backoff)
                    continue

                # 成功或不可重试的状态码
                if response.status_code < 400:
                    logger.debug(f"请求成功 [{response.status_code}] {elapsed:.2f}s: {url}")
                else:
                    logger.warning(f"请求失败 [{response.status_code}] {elapsed:.2f}s: {url}")

                return response

            except requests.exceptions.RequestException as e:
                last_exception = e
                self.error_count += 1

                if is_retryable_error(e) and attempt < max_retries:
                    backoff = calculate_backoff(attempt)
                    logger.warning(
                        f"请求异常，{backoff:.2f}秒后重试 "
                        f"(尝试 {attempt + 1}/{max_retries + 1}): {url} - {e}"
                    )
                    time.sleep(backoff)
                else:
                    logger.error(f"请求失败（不可重试）: {url} - {e}")
                    break

        logger.error(f"请求最终失败，已重试 {max_retries} 次: {url}")
        return None

    def get(self, url: str, **kwargs) -> Optional[requests.Response]:
        """GET 请求"""
        return self.request_with_retry('GET', url, **kwargs)

    def post(self, url: str, **kwargs) -> Optional[requests.Response]:
        """POST 请求"""
        return self.request_with_retry('POST', url, **kwargs)

    def get_stats(self) -> Dict[str, Any]:
        """获取请求统计"""
        return {
            'total_requests': self.request_count,
            'errors': self.error_count,
            'error_rate': f"{(self.error_count / self.request_count * 100):.2f}%" if self.request_count > 0 else "0%"
        }


# 全局客户端实例
_default_client: Optional[HttpClient] = None


def get_http_client() -> HttpClient:
    """获取全局 HTTP 客户端"""
    global _default_client
    if _default_client is None:
        _default_client = HttpClient()
    return _default_client
