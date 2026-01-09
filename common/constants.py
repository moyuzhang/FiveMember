"""
全局常量定义
"""
from enum import IntEnum, Enum


class MemberLevel(IntEnum):
    """会员等级"""
    MEMBER = 1          # 普通会员
    AGENT = 2           # 代理
    SENIOR_AGENT = 3    # 高级代理
    GENERAL_AGENT = 4   # 总代理
    COMPANY = 5         # 公司
    DIRECTOR = 6        # 总监


class SiteState(IntEnum):
    """站点状态"""
    NOT_LOGGED_IN = 0           # 未登录
    LOGGING = 1                 # 登录中
    LOGIN_SUCCEEDED = 2         # 登录成功
    FREE = 3                    # 空闲
    SYNC_DATA = 4               # 同步数据中
    UPDATE_SELF_ACCOUNT = 5     # 更新自身账户
    HEARTBEAT = 6               # 心跳
    UPDATE_HOLD_MONEY = 7       # 更新占成金额
    GET_ACCOUNT_LIST = 8        # 获取账户列表
    LOGGING_OUT = 9             # 登出中


class AccountStatus(IntEnum):
    """账户状态"""
    NORMAL = 0          # 正常
    PAUSED = 1          # 暂停
    DISABLED = 2        # 禁用


class BetType(str, Enum):
    """投注类型"""
    FOOTBALL = 'football'       # 足球
    BASKETBALL = 'basketball'   # 篮球
    LOTTERY = 'lottery'         # 彩票


class NetworkConfig:
    """网络配置常量"""
    DEFAULT_TIMEOUT = 30.0          # 默认超时时间（秒）
    LOGIN_TIMEOUT = 10.0            # 登录超时
    FAST_TIMEOUT = 5.0              # 快速请求超时
    MAX_RETRIES = 3                 # 最大重试次数
    RETRY_DELAY = 1.0               # 重试延迟（秒）
    CONNECTION_POOL_SIZE = 10       # 连接池大小


class ThreadPoolConfig:
    """线程池配置"""
    LOGIN_WORKERS = 1               # 登录线程数
    SYNC_WORKERS = 5                # 同步线程数
    REPORT_WORKERS = 3              # 报表线程数
    DEFAULT_WORKERS = 5             # 默认线程数


class CaptchaConfig:
    """验证码配置"""
    MAX_ATTEMPTS = 3                # 最大尝试次数
    RETRY_DELAY = 2.0               # 重试延迟（秒）


class UIConfig:
    """UI 配置常量"""
    # 表格列索引
    COL_ACCOUNT = 0                 # 账号列
    COL_MEMBER_ID = 1               # 会员ID列
    COL_MEMBER_LEVEL = 2            # 会员等级列
    COL_CREDIT_LIMIT = 3            # 信用额度列
    COL_CREDIT_BALANCE = 4          # 信用余额列
    COL_ALLOCATED_CREDIT = 5        # 已分配信用额度列
    COL_NICKNAME = 6                # 昵称列

    # 默认窗口大小
    DEFAULT_WIDTH = 1200
    DEFAULT_HEIGHT = 800


class APIEndpoints:
    """API 端点"""
    LOGIN = '/Member/MemberLogin'
    LOGOUT = '/Member/MemberLogout'
    ACCOUNT_LIST = '/Account/AccountList'
    CREATE_ACCOUNT = '/Account/CreateNewAccount'
    UPDATE_ACCOUNT = '/Account/UpdateSaveAccount'
    SELF_ACCOUNT = '/Account/RetriveSelfAccount'
    SETTING_FIX_DATA = '/Setting/GetSettingFixData'
    CAPTCHA = '/captcha.ashx'
    MONTH_REPORT = '/Report/MonthReport'


class ErrorMessages:
    """错误消息"""
    LOGIN_FAILED = '登录失败'
    NETWORK_ERROR = '网络连接错误'
    TIMEOUT_ERROR = '请求超时'
    CAPTCHA_FAILED = '验证码识别失败'
    ACCOUNT_EXISTS = '账户已存在'
    INVALID_CREDENTIALS = '用户名或密码错误'
    SESSION_EXPIRED = '会话已过期，请重新登录'
    PERMISSION_DENIED = '权限不足'


class SuccessMessages:
    """成功消息"""
    LOGIN_SUCCESS = '登录成功'
    LOGOUT_SUCCESS = '登出成功'
    SYNC_COMPLETE = '同步完成'
    ACCOUNT_CREATED = '账户创建成功'
    ACCOUNT_UPDATED = '账户更新成功'
