import queue
import threading
from abc import ABC, abstractmethod
from concurrent.futures import ThreadPoolExecutor
import requests
from PyQt5.QtCore import QObject, pyqtSignal
from requests.adapters import HTTPAdapter
from common import AccountTreeItem

# 状态常量
NotLoggedIn = 0
Logging = 1
LoginSucceeded = 2
Free = 3
SynData = 4
UpdateSelfAccount = 5
Heartbeat = 6
UpdateSelfAccountHoldMoney = 7
GetAccountList = 8
LoggingOut = 9


class MultiMeta(type(QObject), type(ABC)):
    pass


class FictionalSite(QObject, ABC, metaclass=MultiMeta):
    changedSiteData = pyqtSignal(object)
    changedSiteDataSyncDataCompleted = pyqtSignal(object)
    changedUpdateSelfAccountHoldMoney = pyqtSignal()
    changedAccountData = pyqtSignal(dict)
    changedGetMonthReportData = pyqtSignal(dict)
    changedActiongMsg = pyqtSignal(str)
    changedCreateAccountId = pyqtSignal(str, str, str)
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
        self.Session = requests.session()
        self.Session.mount('http://', HTTPAdapter(max_retries=3))
        self.Session.mount('https://', HTTPAdapter(max_retries=3))
        self.Session.headers = self.requestHeader
        self._LastMessage = ''
        self.Id = -1
        self.loginExecutor = ThreadPoolExecutor(max_workers=1)
        self.outLoginExecutor = ThreadPoolExecutor(max_workers=1)
        self.GetAccountListExecutor = ThreadPoolExecutor(max_workers=5)
        self.SynchronizeAccountsExecutor = ThreadPoolExecutor(max_workers=5)
        self.GetMonthReportAutoExecutor = ThreadPoolExecutor(max_workers=5)
        self.synchronizationParametersExecutor = ThreadPoolExecutor(max_workers=1)
        self.upadatePasswordExecutor = ThreadPoolExecutor(max_workers=1)
        self.GetAccountListQueue = queue.Queue()
        self.lock = threading.Lock()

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

    def setState(self, state):
        if self.state != state:
            self.state = state
            self.changedSiteData.emit(self)

    def setLastMessage(self, msg: str):
        self._LastMessage = '{0}:{1}'.format(self.getTopic(), msg)
        self.changedSiteData.emit(self)

    def getLastMessage(self):
        return self._LastMessage
