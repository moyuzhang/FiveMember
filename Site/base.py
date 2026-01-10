import queue
import threading
from abc import ABC, abstractmethod
from concurrent.futures import ThreadPoolExecutor
import requests
from PyQt5.QtCore import QObject, pyqtSignal
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from common import AccountTreeItem, SiteState, ThreadPoolConfig, NetworkConfig
from utils.logger import get_logger
from utils.http_client import ConnectionPoolConfig, RetryConfig

# 日志器
logger = get_logger('site')

# 兼容旧代码的状态常量 (建议使用 SiteState 枚举)
NotLoggedIn = SiteState.NOT_LOGGED_IN
Logging = SiteState.LOGGING
LoginSucceeded = SiteState.LOGIN_SUCCEEDED
Free = SiteState.FREE
SynData = SiteState.SYNC_DATA
UpdateSelfAccount = SiteState.UPDATE_SELF_ACCOUNT
Heartbeat = SiteState.HEARTBEAT
UpdateSelfAccountHoldMoney = SiteState.UPDATE_HOLD_MONEY
GetAccountList = SiteState.GET_ACCOUNT_LIST
LoggingOut = SiteState.LOGGING_OUT


class MultiMeta(type(QObject), type(ABC)):
    pass


class SyncStatus:
    """同步状态常量"""
    PENDING = 'pending'      # 待处理
    CREATING = 'creating'    # 创建中
    UPDATING = 'updating'    # 更新中
    SUCCESS = 'success'      # 成功
    FAILED = 'failed'        # 失败
    SKIPPED = 'skipped'      # 跳过


class FictionalSite(QObject, ABC, metaclass=MultiMeta):
    changedSiteData = pyqtSignal(object)
    changedSiteDataSyncDataCompleted = pyqtSignal(object)
    changedUpdateSelfAccountHoldMoney = pyqtSignal()
    changedAccountData = pyqtSignal(dict)
    changedGetMonthReportData = pyqtSignal(dict)
    changedActiongMsg = pyqtSignal(str)
    changedCreateAccountId = pyqtSignal(str, str, str)

    # 新增: 同步进度信号 (当前索引, 总数, 账户名, 状态, 消息)
    syncProgress = pyqtSignal(int, int, str, str, str)
    # 新增: 同步完成信号 (成功数, 失败数, 跳过数)
    syncCompleted = pyqtSignal(int, int, int)
    # 新增: 同步开始信号 (总数)
    syncStarted = pyqtSignal(int)

    # 递归获取账户信号
    recursiveFetchStarted = pyqtSignal(str)  # (topic) 开始递归获取
    recursiveFetchProgress = pyqtSignal(str, int, float, str)  # (topic, 已采集数量, 已用时间秒, 账户名)
    recursiveFetchAccountData = pyqtSignal(dict)  # 动态添加: 发送完整账户数据用于UI实时更新
    recursiveFetchCompleted = pyqtSignal(str, int, list)  # (topic, 总数, 账户列表)
    requestHeader = {
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
        "Accept-Encoding": "gzip, deflate, br",
        "Accept-Language": "zh-CN,zh;q=0.8,zh-TW;q=0.7,zh-HK;q=0.5,en-US;q=0.3,en;q=0.2",
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:102.0) Gecko/20100101 Firefox/102.0"
    }

    def __init__(self, account, password, url, site_type):
        super().__init__()
        self.account = account
        self.password = password
        self.url = self._remove_last_slash(url)
        self.siteType = site_type
        self.requestType = 'http://'
        if 'https://' in self.url:
            self.requestType = 'https://'
        self.getDomain()
        self.state = NotLoggedIn

        # 优化的 Session 配置 - 连接池复用 + 自动重试
        self.Session = requests.session()
        retry_strategy = Retry(
            total=NetworkConfig.MAX_RETRIES,
            backoff_factor=RetryConfig.BACKOFF_FACTOR,
            status_forcelist=RetryConfig.RETRY_STATUS_CODES,
            allowed_methods=["HEAD", "GET", "OPTIONS", "POST"],
            raise_on_status=False
        )
        adapter = HTTPAdapter(
            pool_connections=ConnectionPoolConfig.POOL_CONNECTIONS,
            pool_maxsize=ConnectionPoolConfig.POOL_MAXSIZE,
            pool_block=ConnectionPoolConfig.POOL_BLOCK,
            max_retries=retry_strategy
        )
        self.Session.mount('http://', adapter)
        self.Session.mount('https://', adapter)
        self.Session.headers = self.requestHeader
        self._LastMessage = ''
        self.Id = -1

        # 线程池配置（保持兼容，后续可迁移到共享线程池）
        self.loginExecutor = ThreadPoolExecutor(max_workers=ThreadPoolConfig.LOGIN_WORKERS)
        self.outLoginExecutor = ThreadPoolExecutor(max_workers=ThreadPoolConfig.LOGIN_WORKERS)
        self.GetAccountListExecutor = ThreadPoolExecutor(max_workers=ThreadPoolConfig.DEFAULT_WORKERS)
        self.SynchronizeAccountsExecutor = ThreadPoolExecutor(max_workers=ThreadPoolConfig.SYNC_WORKERS)
        self.GetMonthReportAutoExecutor = ThreadPoolExecutor(max_workers=ThreadPoolConfig.REPORT_WORKERS)
        self.synchronizationParametersExecutor = ThreadPoolExecutor(max_workers=ThreadPoolConfig.LOGIN_WORKERS)
        self.upadatePasswordExecutor = ThreadPoolExecutor(max_workers=ThreadPoolConfig.LOGIN_WORKERS)
        self.GetAccountListQueue = queue.Queue()
        self.lock = threading.Lock()

        logger.debug(f"站点初始化: {self.getTopic()} (连接池: {ConnectionPoolConfig.POOL_MAXSIZE})")

    def getUrl(self):
        return self.url

    def syncDataCompleted(self):
        self.changedSiteDataSyncDataCompleted.emit(self)

    def _remove_last_slash(self, url):
        if url.endswith('/'):
            return url[:-1]
        else:
            return url

    def getDomain(self):
        if self.url != '':
            tempUrl = self.url.split('.')
            if len(tempUrl) > 2:
                domian = tempUrl[1] + "." + tempUrl[2]
                if ':' in domian:
                    tempDomian = domian.split(':')
                    if len(tempDomian) == 2:
                        self.domain = tempDomian[0]
                        return tempDomian[0]
                self.domain = domian
                return domian
        return ""

    def getTopic(self):
        return self.getDomain() + self.account

    def getSiteType(self):
        return self.siteType

    def getAccount(self):
        return self.account

    def setAccount(self, account: str):
        self.account = account

    def getState(self):
        return self.state

    @abstractmethod
    def login(self):
        pass

    @abstractmethod
    def outLogin(self):
        pass

    @abstractmethod
    def GetAccountList(self, memberIds: list, isAuto: bool = False):
        pass

    @abstractmethod
    def GetAccountListStop(self):
        pass

    '''心跳'''
    @abstractmethod
    def Heartbeat(self):
        pass

    @abstractmethod
    def SynchronizeAccounts(self, accountTreeItem: AccountTreeItem, configData: dict):
        pass

    @abstractmethod
    def UpadateAccountData(self, run_id, data):
        pass

    @abstractmethod
    def CreateAccount(self, member_Id: str, account: str, password: str, company: str = '0', is_cash: str = '0', CaptchaCode: str = ''):
        pass

    @abstractmethod
    def GetCreateAccountIsShowCaptcha(self):
        pass

    @abstractmethod
    def GetCaptcha(self):
        pass

    @abstractmethod
    def GetCaptchaImage(self, appId, token):
        pass

    @abstractmethod
    def GetMonthReport(self, link, member_id, level, account, period_month, is_view_from_account=''):
        pass

    @abstractmethod
    def GetMonthReportAuto(self, accountTreeItem: AccountTreeItem, selected_month):
        pass

    @abstractmethod
    def synchronizationParameters(self, accountTreeItem: AccountTreeItem, targetAccountTreeItem: AccountTreeItem):
        pass

    @abstractmethod
    def UpdatePassword(self, accountTreeItem: AccountTreeItem, password: str):
        pass

    @abstractmethod
    def GetAllAccountsRecursive(self):
        """递归获取所有账户"""
        pass

    @abstractmethod
    def StopRecursiveFetch(self):
        """停止递归获取"""
        pass

    def setState(self, state):
        if self.state != state:
            old_state = self.state
            self.state = state
            logger.debug(f"[{self.getTopic()}] 状态变更: {old_state} -> {state}")
            self.changedSiteData.emit(self)

    def setLastMessage(self, msg: str):
        self._LastMessage = '{0}:{1}'.format(self.getTopic(), msg)
        logger.info(self._LastMessage)
        self.changedSiteData.emit(self)

    def getLastMessage(self):
        return self._LastMessage

    def shutdown(self):
        """关闭所有线程池"""
        logger.info(f"[{self.getTopic()}] 关闭线程池...")
        self.loginExecutor.shutdown(wait=False)
        self.outLoginExecutor.shutdown(wait=False)
        self.GetAccountListExecutor.shutdown(wait=False)
        self.SynchronizeAccountsExecutor.shutdown(wait=False)
        self.GetMonthReportAutoExecutor.shutdown(wait=False)
        self.synchronizationParametersExecutor.shutdown(wait=False)
        self.upadatePasswordExecutor.shutdown(wait=False)
