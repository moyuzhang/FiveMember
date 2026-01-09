"""
统一异常处理模块

提供:
1. 应用自定义异常层次
2. 异常处理装饰器
3. 错误日志和报告
4. 用户友好的错误消息
"""
import functools
import traceback
from typing import Callable, TypeVar, Optional, Type, Tuple, Any
from enum import Enum
from dataclasses import dataclass
from utils.logger import get_logger

logger = get_logger('exceptions')

T = TypeVar('T')


# ==================== 异常类型枚举 ====================

class ErrorCode(Enum):
    """错误代码枚举"""
    # 通用错误 1000-1999
    UNKNOWN = 1000
    INVALID_PARAMETER = 1001
    OPERATION_TIMEOUT = 1002
    PERMISSION_DENIED = 1003

    # 网络错误 2000-2999
    NETWORK_ERROR = 2000
    CONNECTION_FAILED = 2001
    REQUEST_TIMEOUT = 2002
    RESPONSE_INVALID = 2003
    SSL_ERROR = 2004

    # 认证错误 3000-3999
    AUTH_ERROR = 3000
    NOT_LOGGED_IN = 3001
    SESSION_EXPIRED = 3002
    INVALID_CREDENTIALS = 3003
    CAPTCHA_FAILED = 3004

    # 业务错误 4000-4999
    BUSINESS_ERROR = 4000
    ACCOUNT_EXISTS = 4001
    ACCOUNT_NOT_FOUND = 4002
    CREATE_ACCOUNT_FAILED = 4003
    UPDATE_ACCOUNT_FAILED = 4004
    SYNC_FAILED = 4005
    LOCKED_FUNCTION = 4006

    # 配置错误 5000-5999
    CONFIG_ERROR = 5000
    CONFIG_NOT_FOUND = 5001
    CONFIG_INVALID = 5002

    # 数据错误 6000-6999
    DATA_ERROR = 6000
    DATA_PARSE_ERROR = 6001
    DATA_VALIDATION_ERROR = 6002


# ==================== 基础异常类 ====================

class AppException(Exception):
    """
    应用基础异常类

    所有自定义异常的基类，提供:
    - 错误代码
    - 用户友好消息
    - 详细错误信息
    - 原始异常链
    """

    def __init__(
            self,
            message: str,
            code: ErrorCode = ErrorCode.UNKNOWN,
            details: str = None,
            cause: Exception = None
    ):
        """
        Args:
            message: 用户友好的错误消息
            code: 错误代码
            details: 详细技术信息（用于日志）
            cause: 原始异常
        """
        super().__init__(message)
        self.message = message
        self.code = code
        self.details = details or message
        self.cause = cause

    def __str__(self):
        return f"[{self.code.name}] {self.message}"

    def get_user_message(self) -> str:
        """获取用户友好的消息"""
        return self.message

    def get_log_message(self) -> str:
        """获取日志消息（包含详细信息）"""
        msg = f"[{self.code.name}({self.code.value})] {self.details}"
        if self.cause:
            msg += f" | 原因: {type(self.cause).__name__}: {self.cause}"
        return msg


# ==================== 具体异常类 ====================

class NetworkException(AppException):
    """网络相关异常"""

    def __init__(self, message: str, code: ErrorCode = ErrorCode.NETWORK_ERROR, **kwargs):
        super().__init__(message, code, **kwargs)


class ConnectionException(NetworkException):
    """连接异常"""

    def __init__(self, message: str = "连接失败", **kwargs):
        super().__init__(message, ErrorCode.CONNECTION_FAILED, **kwargs)


class TimeoutException(NetworkException):
    """超时异常"""

    def __init__(self, message: str = "请求超时", **kwargs):
        super().__init__(message, ErrorCode.REQUEST_TIMEOUT, **kwargs)


class AuthException(AppException):
    """认证相关异常"""

    def __init__(self, message: str, code: ErrorCode = ErrorCode.AUTH_ERROR, **kwargs):
        super().__init__(message, code, **kwargs)


class NotLoggedInException(AuthException):
    """未登录异常"""

    def __init__(self, message: str = "未登录，请先登录", **kwargs):
        super().__init__(message, ErrorCode.NOT_LOGGED_IN, **kwargs)


class SessionExpiredException(AuthException):
    """会话过期异常"""

    def __init__(self, message: str = "会话已过期，请重新登录", **kwargs):
        super().__init__(message, ErrorCode.SESSION_EXPIRED, **kwargs)


class InvalidCredentialsException(AuthException):
    """凭证无效异常"""

    def __init__(self, message: str = "账号或密码错误", **kwargs):
        super().__init__(message, ErrorCode.INVALID_CREDENTIALS, **kwargs)


class CaptchaException(AuthException):
    """验证码异常"""

    def __init__(self, message: str = "验证码错误", **kwargs):
        super().__init__(message, ErrorCode.CAPTCHA_FAILED, **kwargs)


class BusinessException(AppException):
    """业务逻辑异常"""

    def __init__(self, message: str, code: ErrorCode = ErrorCode.BUSINESS_ERROR, **kwargs):
        super().__init__(message, code, **kwargs)


class AccountExistsException(BusinessException):
    """账户已存在异常"""

    def __init__(self, account: str = "", **kwargs):
        message = f"账户 {account} 已存在" if account else "账户已存在"
        super().__init__(message, ErrorCode.ACCOUNT_EXISTS, **kwargs)


class AccountNotFoundException(BusinessException):
    """账户不存在异常"""

    def __init__(self, account: str = "", **kwargs):
        message = f"账户 {account} 不存在" if account else "账户不存在"
        super().__init__(message, ErrorCode.ACCOUNT_NOT_FOUND, **kwargs)


class CreateAccountException(BusinessException):
    """创建账户异常"""

    def __init__(self, message: str = "创建账户失败", **kwargs):
        super().__init__(message, ErrorCode.CREATE_ACCOUNT_FAILED, **kwargs)


class LockedFunctionException(BusinessException):
    """功能被锁定异常"""

    def __init__(self, message: str = "功能已锁定，请稍后再试", **kwargs):
        super().__init__(message, ErrorCode.LOCKED_FUNCTION, **kwargs)


class ConfigException(AppException):
    """配置相关异常"""

    def __init__(self, message: str, code: ErrorCode = ErrorCode.CONFIG_ERROR, **kwargs):
        super().__init__(message, code, **kwargs)


class DataException(AppException):
    """数据相关异常"""

    def __init__(self, message: str, code: ErrorCode = ErrorCode.DATA_ERROR, **kwargs):
        super().__init__(message, code, **kwargs)


class DataParseException(DataException):
    """数据解析异常"""

    def __init__(self, message: str = "数据解析失败", **kwargs):
        super().__init__(message, ErrorCode.DATA_PARSE_ERROR, **kwargs)


# ==================== 异常结果类 ====================

@dataclass
class Result:
    """
    操作结果封装

    用于统一方法返回格式，避免使用异常进行流程控制

    使用示例:
        def create_account(name: str) -> Result:
            if not name:
                return Result.fail("账户名不能为空")
            # ... 创建逻辑
            return Result.ok(account_id)

        result = create_account("test")
        if result.success:
            print(f"创建成功: {result.data}")
        else:
            print(f"创建失败: {result.message}")
    """
    success: bool
    data: Any = None
    message: str = ""
    code: ErrorCode = ErrorCode.UNKNOWN

    @classmethod
    def ok(cls, data: Any = None, message: str = "操作成功") -> 'Result':
        """创建成功结果"""
        return cls(success=True, data=data, message=message)

    @classmethod
    def fail(cls, message: str, code: ErrorCode = ErrorCode.UNKNOWN, data: Any = None) -> 'Result':
        """创建失败结果"""
        return cls(success=False, message=message, code=code, data=data)

    @classmethod
    def from_exception(cls, e: Exception) -> 'Result':
        """从异常创建结果"""
        if isinstance(e, AppException):
            return cls(success=False, message=e.message, code=e.code)
        return cls(success=False, message=str(e), code=ErrorCode.UNKNOWN)


# ==================== 异常处理装饰器 ====================

def handle_exceptions(
        default_return: Any = None,
        log_error: bool = True,
        reraise: bool = False,
        catch: Tuple[Type[Exception], ...] = (Exception,),
        on_error: Callable[[Exception], Any] = None
):
    """
    异常处理装饰器

    自动捕获异常，记录日志，返回默认值

    Args:
        default_return: 异常时的默认返回值
        log_error: 是否记录错误日志
        reraise: 是否重新抛出异常
        catch: 要捕获的异常类型
        on_error: 异常回调函数

    使用示例:
        @handle_exceptions(default_return=None, log_error=True)
        def risky_operation():
            # 可能抛出异常的代码
            pass
    """
    def decorator(func: Callable[..., T]) -> Callable[..., T]:
        @functools.wraps(func)
        def wrapper(*args, **kwargs) -> T:
            try:
                return func(*args, **kwargs)
            except catch as e:
                if log_error:
                    if isinstance(e, AppException):
                        logger.error(f"[{func.__name__}] {e.get_log_message()}")
                    else:
                        logger.error(
                            f"[{func.__name__}] 未处理异常: {type(e).__name__}: {e}\n"
                            f"{traceback.format_exc()}"
                        )

                if on_error:
                    try:
                        on_error(e)
                    except Exception as callback_error:
                        logger.error(f"异常回调执行失败: {callback_error}")

                if reraise:
                    raise

                return default_return

        return wrapper
    return decorator


def safe_call(
        func: Callable[..., T],
        *args,
        default: T = None,
        log_error: bool = True,
        **kwargs
) -> T:
    """
    安全调用函数

    捕获异常并返回默认值

    使用示例:
        result = safe_call(risky_function, arg1, arg2, default=0)
    """
    try:
        return func(*args, **kwargs)
    except Exception as e:
        if log_error:
            logger.error(f"[{func.__name__}] 调用失败: {e}")
        return default


def wrap_exception(
        exception_type: Type[AppException],
        message: str = None,
        code: ErrorCode = None
):
    """
    异常包装装饰器

    将标准异常转换为应用自定义异常

    Args:
        exception_type: 目标异常类型
        message: 自定义消息
        code: 错误代码

    使用示例:
        @wrap_exception(NetworkException, "网络请求失败")
        def fetch_data():
            # requests 可能抛出各种异常
            return requests.get(url)
    """
    def decorator(func: Callable[..., T]) -> Callable[..., T]:
        @functools.wraps(func)
        def wrapper(*args, **kwargs) -> T:
            try:
                return func(*args, **kwargs)
            except exception_type:
                raise  # 已经是目标类型，直接抛出
            except Exception as e:
                raise exception_type(
                    message=message or str(e),
                    code=code,
                    cause=e,
                    details=f"{type(e).__name__}: {e}"
                ) from e

        return wrapper
    return decorator


# ==================== 异常转换工具 ====================

def convert_requests_exception(e: Exception) -> AppException:
    """
    将 requests 库异常转换为应用异常

    Args:
        e: requests 异常

    Returns:
        对应的应用异常
    """
    import requests

    exception_map = {
        requests.exceptions.ConnectionError: (ConnectionException, "网络连接失败"),
        requests.exceptions.Timeout: (TimeoutException, "请求超时"),
        requests.exceptions.SSLError: (NetworkException, "SSL 证书错误"),
        requests.exceptions.HTTPError: (NetworkException, "HTTP 错误"),
        requests.exceptions.RequestException: (NetworkException, "网络请求失败"),
    }

    for exc_type, (app_exc, default_msg) in exception_map.items():
        if isinstance(e, exc_type):
            return app_exc(message=default_msg, cause=e, details=str(e))

    return NetworkException(message="未知网络错误", cause=e, details=str(e))


def convert_json_exception(e: Exception, response_text: str = "") -> AppException:
    """
    将 JSON 解析异常转换为应用异常

    Args:
        e: JSON 异常
        response_text: 原始响应文本

    Returns:
        数据解析异常
    """
    import json

    if isinstance(e, json.JSONDecodeError):
        details = f"JSON 解析失败: {e}"
        if response_text:
            # 截取前100字符用于调试
            preview = response_text[:100] + "..." if len(response_text) > 100 else response_text
            details += f" | 原始数据: {preview}"
        return DataParseException(message="数据格式错误", cause=e, details=details)

    return DataException(message="数据处理错误", cause=e, details=str(e))


# ==================== 错误处理上下文管理器 ====================

class ErrorContext:
    """
    错误处理上下文管理器

    使用示例:
        with ErrorContext("创建账户", log_error=True) as ctx:
            result = create_account()
            if not result:
                ctx.set_error("创建失败")

        if ctx.has_error:
            print(ctx.error_message)
    """

    def __init__(self, operation: str, log_error: bool = True):
        self.operation = operation
        self.log_error = log_error
        self.error: Optional[Exception] = None
        self.error_message: str = ""

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        if exc_val:
            self.error = exc_val
            if isinstance(exc_val, AppException):
                self.error_message = exc_val.message
            else:
                self.error_message = str(exc_val)

            if self.log_error:
                logger.error(f"[{self.operation}] 失败: {self.error_message}")

            # 返回 True 表示异常已处理，不再传播
            return True

        return False

    @property
    def has_error(self) -> bool:
        return self.error is not None

    def set_error(self, message: str, exception: Exception = None):
        """手动设置错误"""
        self.error_message = message
        self.error = exception or BusinessException(message)


# ==================== 导出 ====================

__all__ = [
    # 错误代码
    'ErrorCode',
    # 异常类
    'AppException',
    'NetworkException', 'ConnectionException', 'TimeoutException',
    'AuthException', 'NotLoggedInException', 'SessionExpiredException',
    'InvalidCredentialsException', 'CaptchaException',
    'BusinessException', 'AccountExistsException', 'AccountNotFoundException',
    'CreateAccountException', 'LockedFunctionException',
    'ConfigException', 'DataException', 'DataParseException',
    # 结果类
    'Result',
    # 装饰器和工具
    'handle_exceptions', 'safe_call', 'wrap_exception',
    'convert_requests_exception', 'convert_json_exception',
    # 上下文管理器
    'ErrorContext',
]


# 使用示例
if __name__ == '__main__':
    # 测试异常
    try:
        raise CreateAccountException("账户名已被占用", details="account=test123")
    except AppException as e:
        print(f"用户消息: {e.get_user_message()}")
        print(f"日志消息: {e.get_log_message()}")

    # 测试装饰器
    @handle_exceptions(default_return=None, log_error=True)
    def test_func():
        raise ValueError("测试错误")

    result = test_func()
    print(f"函数返回: {result}")

    # 测试 Result
    def create_test() -> Result:
        return Result.fail("创建失败", ErrorCode.CREATE_ACCOUNT_FAILED)

    res = create_test()
    print(f"结果: success={res.success}, message={res.message}")

    # 测试上下文管理器
    with ErrorContext("测试操作") as ctx:
        raise ValueError("测试上下文错误")

    print(f"上下文错误: {ctx.has_error}, {ctx.error_message}")
