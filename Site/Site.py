import base64
import json
import queue
import threading
import urllib.parse
from abc import ABC, abstractmethod
from concurrent.futures import ThreadPoolExecutor, as_completed, wait, FIRST_COMPLETED
import re
from datetime import time
import requests
from PyQt5.QtCore import QObject, pyqtSignal
from requests.adapters import HTTPAdapter
from CaptchaSolver import CaptchaSolver
from common import AccountTreeItem, Member, MemberOdd
from Util import Util
import time as time1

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
    def GetMonthReport(self, link, member_id, level, account, period_month,is_view_from_account = ''):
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

class FengHuang(FictionalSite):

    def __init__(self, account, password, url):
        super().__init__(account, password, url, 'JiangWang')
        self.period_no: str = ''
        self.fastest_url = None
        self.lock = threading.Lock()  # 锁，用于线程间同步
    def get(self, url, timeout=(10.05, 10), max_retries=5, isSetSate=True, **kwargs):
        retries = 0
        while retries < max_retries:
            try:
                response = self.Session.get(url, timeout=timeout, **kwargs)
                return self.checkResponse(response)
            except requests.exceptions.RequestException as e:
                retries += 1
                print("请求错误:", e)
        if isSetSate:
            self.setState(NotLoggedIn)
        return None
    def post(self, url, data=None, json=None, timeout=(30.05, 30), **kwargs):
        try:
            response = self.Session.post(url, data=data, json=json, timeout=timeout,
                                         **kwargs)  # verify=False
            response = self.checkResponse(response)
            if response.status_code == 302:
                pass
            return response
        except requests.exceptions.RequestException as e:
            print("post 错误:", e)
            if self.state == Free:
                self.setState(NotLoggedIn)
            return None
    def checkResponse(self, response):

        if response and response.status_code == 200 and "document.cookie='robot7=" in response.text:
            findall = re.findall("document.cookie='robot7=(.+?);", response.text)
            if findall:
                self.Session.cookies.set("robot7", findall[0])
                return self.checkResponse(self.Session.get(response.url, allow_redirects=False))
        elif response and response.status_code == 200:
            try:
                data = response.json()
                Status = data['Status']
                if Status == 5:
                    self.setState(NotLoggedIn)
                    self.setLastMessage('在别的地方登录')
                    return None
            except (json.JSONDecodeError, ValueError):
                return response
        elif response and response.status_code == 502:
            print("documentcookie:", self.getTopic(), response.url, response.text)
        elif response and response.status_code == 301:
            location = response.headers['Location']
            url = urllib.parse.urlparse(location).netloc
            self.url = 'https://' + url
            self.setLastMessage('选定路线：{0}'.format(self.url))
            return self.get(location)
        elif response and response.status_code == 302:
            if "/App/ClearSession?errMsg" in response.text:
                self.setState(NotLoggedIn)
                self.setLastMessage("在别的地方登陆")
                return None
            location = response.headers['Location']
            if '/Member/Agreement' in location or '/member/agreement' in location:
                url = self.url + location
                return self.get(url)
            else:
                url = urllib.parse.urlparse(location).netloc
                self.url = 'https://' + url
                self.setLastMessage('选定路线：{0}'.format(self.url))
                return self.get(location)
        return response
    def _testDomain(self, url):
        try:
            #请求头
            headers = {
                'User-Agent': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/png,image/svg+xml,*/*;q=0.8',
                'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.9',
                'Accept-Encoding' : 'gzip, deflate, br, zstd',
                'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8,zh-TW;q=0.7',
                'Connection': 'keep-alive',
                'Priority': 'u=0, i',
                'Sec-Fetch-Dest': 'document',
                'Sec-Fetch-Mode': 'navigate',
                'Sec-Fetch-Site': 'none',
                'Sec-Fetch-User': '?1',
                'Upgrade-Insecure-Requests': '1'
            }

            first_number = Util.get_first_digit(url)
            callback = f'callback{first_number}'
            tagUrl = f'{url}/Member/GetNetSpeed?jsonp={callback}&_={Util.getTimeMs()}'
            response = self.get(tagUrl, timeout=3)  # verify=False
            if response and response.status_code == 200:
                match = re.search(r'callback\d*\((.*)\);', response.text)
                if match:
                    # 获取括号中的 JSON 字符串
                    json_str = match.group(1)
                    # 将 JSON 字符串解析为 Python 字典
                    json_data = json.loads(json_str)
                    return {'url': url, 'elapsed': response.elapsed.total_seconds()}
                else:
                    raise ValueError("无法提取 JSON 数据")
        except Exception as e:
            pass
        return None
    def _testUrl(self):
        """
        并发测试多个 URL，找到最快线路后立即返回。
        """
        tempUrl = self.url
        if ':8443' in tempUrl:
            tempUrl = tempUrl.replace(':8443', '')

        # 构造测试的 URL 列表
        urls = []
        templist = [1, 2, 3, 4, 5, 6, 7, 8, 9]
        for item in templist:
            tempString = re.sub('\\d', str(item), tempUrl, 1)
            if item == 9:
                urls.append(tempString + ':8443')
            else:
                urls.append(tempString)
        print("测试的 URL 列表:", urls)
        threads = []
        start_time = time1.time()
        def worker(url):
            """
            单线程任务逻辑，测试 URL。
            """
            result = self._testDomain(url)
            if result:
                with self.lock:  # 确保线程安全
                    if self.fastest_url is None:  # 如果还没有最快线路，设置它
                        self.fastest_url = result
                        print(f"找到最快线路: {result['url']}，响应时间: {result['elapsed']} 秒")
        # 创建线程并启动
        for url in urls:
            thread = threading.Thread(target=worker, args=(url,))
            threads.append(thread)
            thread.start()
        # 等待最快线路返回
        while self.fastest_url is None:
            time1.sleep(0.01)  # 等待线程设置最快线路

        # 立即返回最快线路，无需等待其他线程完成
        print(f"测试用时: {time1.time() - start_time:.2f} 秒")
        return self.fastest_url['url'] if self.fastest_url else ''
    def _getNetSpeed(self, urls):
        ex = ThreadPoolExecutor(max_workers=10)
        taskList = []
        for item in urls:
            item = self.requestType + item
            task = ex.submit(self._testDomain, item)
            taskList.append(task)

        testingList = []
        for future in as_completed(taskList):
            testing = future.result()
            if testing:
                testingList.append(testing)

        tempUrl = {}
        for item in testingList:
            if tempUrl:
                if tempUrl['elapsed'] > item['elapsed']:
                    tempUrl = item
            else:
                tempUrl = item

        if tempUrl:
            self.url = tempUrl['url']
            return True
        return False
    def checkPublickey(self, response):
        if response and response.status_code == 200:
            self.sessionId = Util.midStr("var SESSIONID = \"", "\";", response.text)
            self.exponent = Util.midStr("id=\"_exponentValue\" value=\"", "\" />", response.text)
            self.publickey = Util.midStr("id=\"_publickeyValue\" value=\"", "\" />", response.text)
            if self.publickey != '':
                self.Session.cookies.set("first_visit", '1')
                self.Session.cookies.set("NOTICE_LOGIN_IN", '1')
                if self._memberDoLogin():
                    if self._sysNotice():
                        self.setState(LoginSucceeded)
                        self.setLastMessage('登录成功')
                        self._GetAccountList()
                        return True
        elif response and response.status_code == 302:
            response = self.Session.get(response.headers['Location'])
            if response.status_code == 200:
                domain = response.url.replace(response.request.path_url, '')
                print(domain)
                self.url = domain
            return self.checkPublickey(self.checkResponse(response))
        return False
    def _GetCurrentPeriodStatus(self):
        url = '{0}{1}/drawno/GetCurrentPeriodStatus?period_no={2}&_={3}'.format(self.url, self.sessionId,
                                                                                self.period_no, Util.getTimeMs())
        try:
            url = '{0}/{1}/NetTest/NetTestNew?_={2}'.format(url, self.sessionId, Util.getTimeMs())
            response = self.get(url, allow_redirects=False)
            if response and response.status_code == 200:
                data = response.json()
                if data['Status'] == 1:
                    return True
        except Exception as e:
            pass
        return False
    def _Online(self):
        url = ' {0}/{1}/Member/Online?_={2}'.format(self.url, self.sessionId, Util.getTimeMs())
        try:
            url = '{0}/{1}/NetTest/NetTestNew?_={2}'.format(url, self.sessionId, Util.getTimeMs())
            response = self.get(url, allow_redirects=False)
            if response and response.status_code == 200:
                data = response.json()
                if data['Status'] == 1:
                    return self._GetCurrentPeriodStatus()
        except Exception as e:
            pass
        return False
    def _NetTestNew(self):
        try:
            url = '{0}/{1}/NetTest/NetTestNew?_={2}'.format(self.url, self.sessionId, Util.getTimeMs())
            response = self.get(url, allow_redirects=False)
            if response and response.status_code == 200:
                data = response.json()
                if data['Status'] == 1:
                    return self._Online()
        except Exception as e:
            pass
        return False
    def _AppIndex(self):
        url = '{0}/{1}//App/Index?_={2}'.format(self.url, self.sessionId, Util.getTimeMs())
        response = self.get(url, allow_redirects=False)
        if response and response.status_code == 200:
            self.rvf = Util.midStr('rvf="', '"><', response.text)
            self.period_no = Util.midStr('class="main" {0}="'.format(self.rvf), '" >', response.text)
            print('period_no', self.period_no)
            return self._NetTestNew()
        return False
    def _Agreement(self):
        url = '{0}/{1}/Member/Agreement'.format(self.url, self.sessionId)
        response = self.get(url, allow_redirects=False)
        if response and response.status_code == 200:
            return True
        return False
    def _sysNotice(self):
        url = '{0}/{1}/Member/SysNotice?_={2}'.format(self.url, self.sessionId, Util.getTimeMs())
        response = self.get(url, allow_redirects=False)
        if response and (response.status_code == 302 or response.status_code == 200):
            if self._Agreement():
                if self._AcceptAgreement():
                    if self._GetFrontendSysNotice():
                        self.Session.cookies.set("NOTICE_LOGIN_IN", '1')
                        return self._AppIndex()
        return False
    def _AcceptAgreement(self):
        url = '{0}/{1}/Member/AcceptAgreement?_={2}'.format(self.url, self.sessionId, Util.getTimeMs())
        response = self.get(url, allow_redirects=False)
        if response and response.status_code == 200:
            print(response.text, response.text == '{"Status":1,"Data":"0"}')
            Status = response.json()['Status']
            if Status == 1:
                return True
            return response.text == '{"Status":1,"Data":"0"}' or response.text == '{"Status":1,"Data":0}'
        return False
    def _GetFrontendSysNotice(self):
        try:
            url = '{0}/{1}/Setting/GetBackendSysNotice?g=&_={2}'.format(self.url, self.sessionId, Util.getTimeMs())
            response = self.get(url)
            if response and response.status_code == 200:
                data = response.json()
                return data['Status'] == 1
        except Exception as e:
            pass
        return False
    def _memberDoLogin(self):
        url = "{0}/Member/DoLogin?_={1}".format(self.url, Util.getTimeMs())

        # data = {
        #     'Account': Util.rsa_encrypt(self.account, self.publickey, self.exponent),
        #     'Password': Util.rsa_encrypt(self.password, self.publickey, self.exponent),
        #     'publickey': self.publickey,
        #     'captchacode': ''
        # }
        data = {
            'Account': self.account,
            'Password': self.password,
            'publickey': self.publickey,
            'captchacode': ''
        }

        # b'{"Status":1,"Data":{"member_id":16865,"member_level":4,"sms_status":-1,"ga_status":-1,"sms_err_msg":null,"ga_err_msg":null}}'
        response = self.post(url, data=data, headers={'Accept': 'application/json, text/javascript, */*; q=0.01'})
        if response and response.status_code == 200:
            try:
                responseData = response.json()
                if responseData:
                    Status = responseData['Status']
                    if Status == 1:
                        self.setLastMessage("校验账户成功")
                        return True
            except json.JSONDecodeError as e:
                print('__memberDoLogin:', response.text)
                self.setState(NotLoggedIn)
                self.setLastMessage("登录失败")
            except Exception as e:
                print('__memberDoLogin:', e, response.text)
                self.setLastMessage(response.text)
        return False
    def _memberLogin(self):
        url = "{0}/Member/Login?_={1}".format(self.url, Util.getTimeMs())
        response = self.get(url, allow_redirects=False)
        return self.checkPublickey(response)
    def _getCompanyUrl(self):
        try:
            self.setState(Logging)
            self.Session.cookies.clear()
            typeDomain = self._testUrl()
            if typeDomain == '':
                self.setLastMessage('测试线路失败')
                self.setState(NotLoggedIn)
                return False
            self.url = typeDomain
            self.setLastMessage('选定线路：{0}'.format(self.url))
            if self._memberLogin():
                return True

            #url = '{0}/Member/GetCompanyUrl?is_mobile=0&is_all=1'.format(self.url)
            # response = self.get(url, allow_redirects=False)
            # if response and response.status_code == 200:
            #     try:
            #         if 'SESSIONID' in response.text:
            #             return self.checkPublickey(response)
            #         else:
            #             data = response.json()
            #             if data:
            #                 if 'Status' in data and data['Status'] == 1:
            #                     urls = data['Data']
            #                     if self._getNetSpeed(urls):
            #                         if self._memberLogin():
            #                             return True
            #
            #     except json.JSONDecodeError as e:
            #         print(response.text)
            #         if '用户名或密码不正确' in response.text:
            #             self.setLastMessage('用户名或密码不正确')
            #             self.setState(NotLoggedIn)
            #             return False
            #         print('_getCompanyUrl:', response.text)
            #         self.setLastMessage('登录失败')
            #         self.setState(NotLoggedIn)
            #         return False
            # elif response and response.status_code == 302:
            #     location = response.headers['Location']
            #     url = urllib.parse.urlparse(location).netloc
            #     self.url = 'https://' + url
            #     self.setLastMessage('选定路线：{0}'.format(self.url))
        except Exception as e:
            #print(response.text)
            pass
        return False
    def _login(self):
        if self._getCompanyUrl() == False:
            self.setState(NotLoggedIn)
    def login(self):
        if self.state == NotLoggedIn:
            self.loginExecutor.submit(self._login)
    def _logout(self):
        pass
    def outLogin(self):
        pass
    def _RetriveAccount(self, Member_Id: str = ''):
        for i in range(0,5):
            if Member_Id == '':
                temp = {}
                temp['Member'] = []
                temp['Odds'] = []
                temp['Company'] = []
                return temp
            url = '{0}/{1}/Account/RetriveAccount?Member_Id={2}&m=memberadmin&_={3}'.format(self.url, self.sessionId,
                                                                                            Member_Id, Util.getTimeMs())
            response = self.get(url, allow_redirects=False)
            try:
                data = response.json()
                Status = data['Status']
                if Status == 1:
                    return data['Data']
                print(f'_RetriveAccount{Status}')
            except Exception as e:
                self.setLastMessage(response.text)
                print(f'_RetriveAccount:{response.text}')
                print(f'_RetriveAccount:{e}')
        print(f'_RetriveAccount{Member_Id} 失败')
        return None
    def _GetAccountList(self, m: str = 'memberadmin', Member_Id: str = '', isAouto: bool = False):
        self.changedActiongMsg.emit(f'{self.getTopic()}读取账户信息{Member_Id}')
        Data = self._RetriveAccount(Member_Id)
        if Data:
            param = ''
            if Member_Id != '':
                param = '&Member_Id={0}'.format(Member_Id)
            url = '{0}/{1}/Account/GetAccountList?m={2}{3}&_={4}'.format(self.url, self.sessionId, m, param,
                                                                         Util.getTimeMs())
            response = self.get(url, allow_redirects=False)
            try:
                data = response.json()
                Status = data['Status']
                if Status == 1:
                    temp = data['Data']
                    temp['Member'] = Data['Member']
                    temp['Odds'] = Data['Odds']
                    temp['Company'] = Data['Company']
                    temp['isAouto'] = isAouto
                    self.changedAccountData.emit(temp)
                    return temp
                print(f'同步数据失败{Status}')
            except Exception as e:
                print(f'同步账户信息失败{e}')
                print(f'同步账户信息失败{response.text}')
        print(f'{self.getTopic()}读取账户信息{Member_Id}')
        return None
    def GetAccountList(self, memberIds: list, isAouto: bool = False):
        if memberIds:
            if self.state != NotLoggedIn and self.state != Logging and self.state != LoggingOut:
                m: str = 'memberadmin'
                for memberId in memberIds:
                    self.GetAccountListExecutor.submit(self._GetAccountList, m, memberId, isAouto)
    def GetAccountListStop(self):
        self.GetAccountListExecutor.shutdown(False)
    def Heartbeat(self):
        pass

    def CreateAccount(self, member_Id: str, account: str, password: str, company: str = '0', is_cash: str = '0', CaptchaCode: str = ''):
        result = False
        remarks = ''
        memberId = ''
        url = '{0}/{1}/Account/CreateAccount'.format(self.url, self.sessionId)
        data = {}
        data['Member_Id'] = member_Id
        data['account'] = Util.rsa_encrypt(account, self.publickey, self.exponent)
        data['password'] = Util.rsa_encrypt(password, self.publickey, self.exponent)
        data['CaptchaCode'] = CaptchaCode
        data['submitUrlParam'] = 'memberadmin'
        if company == '1':
            data['company'] = company
            data['is_cash'] = is_cash
        response = self.post(url, data=data, allow_redirects=False)
        if response and response.status_code == 200:
            try:
                data = response.json()
                if data:
                    if 'Status' in data and data['Status'] == 1:
                        memberId = data['Data']['member_id']
                        result = True
                        remarks = '创建账户成功'
                    else:
                        print(f'创建账户失败{data}')
                        remarks = json.dumps(data)
            except json.JSONDecodeError as e:
                remarks = response.text
        return result, remarks, memberId

    def _CreateAccountToDo(self, member_Id, account, password, company: str = '0', is_cash: str = '0', max_retries=10):
        result = False
        remarks = ''
        member_id = ''
        while max_retries > 0:
            max_retries -= 1
            res, code = self.CreateAccountFront()
            if res:
                url = '{0}/{1}/Account/CreateAccount'.format(self.url, self.sessionId)
                data = {}
                data['Member_Id'] = member_Id
                data['account'] = Util.rsa_encrypt(account, self.publickey, self.exponent)
                data['password'] = Util.rsa_encrypt(password, self.publickey, self.exponent)
                if company == '1':
                    data['Company_Id'] = company
                    data['is_cash'] = is_cash
                data['CaptchaCode'] = code
                data['submitUrlParam'] = 'memberadmin'
                response = self.post(url, data=data, allow_redirects=False)
                if response and response.status_code == 200:
                    try:
                        data = response.json()
                        if data:
                            if 'Status' in data and data['Status'] == 1:
                                member_id = data['Data']['member_id']
                                result = True
                                remarks = '创建账户成功'
                                break
                            else:
                                print(f'创建账户失败{data}')
                    except json.JSONDecodeError as e:
                        text = response.text
                        if '此帐号已被占用，请更换帐号！' in text:
                            remarks = '此帐号已被占用，请更换帐号！'
                            break
                        elif '验证码错误' in text:
                            continue
                        print(f'1创建账户失败{response.text}')
                    except requests.exceptions.JSONDecodeError as e:
                        print(account, response.text)
                        if '新增下级功能已锁定，请在稍后再试' in response.text:
                            remarks = '新增下级功能已锁定，请在稍后再试'
                            self.changedActiongMsg.emit(f'{self.getTopic()}->{remarks}')
                            break
                        elif '此帐号已被占用，请更换帐号！' in response.text:
                            remarks = '此帐号已被占用，请更换帐号！'
                            self.changedActiongMsg.emit(f'{self.getTopic()}->{remarks}')
                            break
                        elif '验证码错误' in response.text:
                            remarks = f'{self.getTopic()}创建账号{account},验证码错误'
                            self.changedActiongMsg.emit(f'{self.getTopic()}->{remarks}')
            else:
                remarks = '验证码识别失败'

        return result, remarks, member_id

    def searchAccount(self, searchaccount):
        url = '{0}/{1}/Account/GetAccountList?is_disable=0&m=memberadmin&is_cash=-1&company_id=0&member_id=&' \
              'account={2}&nick_name=&sel_is_cash=-1&_={3}'.format(self.url, self.sessionId, searchaccount,
                                                                   Util.getTimeString())

        try:

            response = self.get(url)
            if response and response.status_code == 200:
                data = response.json()
                if data:
                    if 'Status' in data and data['Status'] == 1:
                        ListMember = data['Data']['List']
                        if ListMember:
                            for memberInfo in ListMember:
                                # {
                                #     "member_id": "566",
                                #     "account": "zzzz10007",
                                #     "company_id": "1",
                                #     "nick_name": "",
                                #     "member_level": "1",
                                #     "parent_id": "477",
                                #     "parent_member_level": "2",
                                #     "self_hold_rate": "0",
                                #     "parent_hold_rate": "0",
                                #     "total_hold_rate": "0",
                                #     "credit": "0",
                                #     "credit_balance": "0",
                                #     "updated_on": "",
                                #     "ip_address": "",
                                #     "ip_address_extension": "",
                                #     "update_by": "",
                                #     "is_disable": "0",
                                #     "is_pause": "0",
                                #     "is_cash": "0",
                                #     "sms_status": "",
                                #     "ga_status": "",
                                #     "is_bind": "0"
                                # }
                                account = memberInfo['account']
                                if account == searchaccount:
                                    return True
                        else:
                            return False
                    else:
                        print(f'搜索账户失败{searchaccount}')
                        return True
        except requests.exceptions.JSONDecodeError as e:
            print(f'搜索账户失败{searchaccount}')
        return False

    def CreateAccountAuto(self, member_Id, account, config: dict, company: str = '0', is_cash: str = '0'):
        result = False
        remarks = ''
        member_id = ''
        newaccount = account
        DefaultPassword = config.get('DefaultPassword', '')
        if DefaultPassword == '':
            remarks = '请设置默认密码'
            return result, remarks, member_id
        accounts = config.get('Accounts', [])
        new_accounts = []
        bulidAccount = account
        # last_char = bulidAccount[-1]
        # if last_char == 'x':
        #     #bulidAccount = bulidAccount[:-1] + 'i'
        #     bulidAccount = bulidAccount
        # elif last_char == 'i':
        #     bulidAccount = bulidAccount
        # else:
        #     bulidAccount = bulidAccount + 'i'
        #搜索账户是否已存在
        new_accounts1 = []
        new_accounts1.append(f'{bulidAccount}')
        index = 0
        for item in accounts:
            if index == 0:
                new_accounts1.append(item + account)
            elif index == 1:
                new_accounts1.append(account + item)
            else:
                new_accounts1.append(item + account)
            index += 1
        #是否是总监
        is_director = True

        if is_director:
            for accounItem in new_accounts1:
                if self.searchAccount(accounItem):
                    continue
                else:
                    new_accounts.append(accounItem)
                    break
        else:
            new_accounts = new_accounts1

        newaccount = ''
        for accounItem in new_accounts:
            result, remarks, member_id = self._CreateAccountToDo(member_Id, accounItem, DefaultPassword, company, is_cash)
            if result:
                if account != accounItem:
                    remarks = f'原{account}'
                newaccount = accounItem
                break
            else:
                if '新增下级功能已锁定，请在稍后再试' in remarks:
                    break
                elif '此帐号已被占用，请更换帐号！' not in remarks:
                    break

        return result, remarks, member_id, newaccount

    def CreateAccountFront(self, max_retries=3):
        res = False
        code = ''
        if self.GetCreateAccountIsShowCaptcha():
            AppId, Token = self.GetCaptcha()
            if AppId and Token:
                for _ in range(max_retries):
                    content = self.GetCaptchaImage(AppId, Token)
                    image = base64.b64encode(content)
                    solver = CaptchaSolver()
                    vcode = solver.tjvCode(image)
                    if len(vcode) == 4:
                        code = vcode
                        res = True
                        break
        else:
            res = True
        return res, code
    def UpadateAccountData(self, run_id, data):
        remarks = ''
        result = False
        url = '{0}/{1}/Account/UpdateAccount'.format(self.url, self.sessionId)
        response = self.post(url, data=data, allow_redirects=False)
        if response and response.status_code == 200:
            try:
                responseData = response.json()
                if data:
                    if 'Status' in responseData and responseData['Status'] == 1:
                        result = True
                        remarks = '更新账户成功'
                    else:
                        remarks = responseData
                        print(f'更新账户失败{responseData}')
            except requests.exceptions.JSONDecodeError as e:
                print(f'{run_id}更新账户失败{response.text}')
                if response:
                    print(f'{self.getTopic()}更新用户信息失败：{response.text}')
                remarks = response.text
        return remarks, result
    def UpdateAccount(self, accountTreeItem: AccountTreeItem):
        try:
            if accountTreeItem and accountTreeItem.member and accountTreeItem.getOdds():
                data = {}
                member = {}
                member['member_id'] = accountTreeItem.member_id
                member['account'] = Util.rsa_encrypt(accountTreeItem.account, self.publickey, self.exponent)
                disable = 0
                is_disable = int(accountTreeItem.member.is_disable)
                is_pause = int(accountTreeItem.member.is_pause)
                if is_disable > 0 and is_pause > 0:
                    disable = 1
                elif is_disable > 0 or is_pause > 0:
                    disable = 2
                member['is_disable'] = str(disable)
                member['login_pwd'] = ''
                member['email'] = accountTreeItem.member.email
                # 取前面10个字符
                # member['nick_name'] = accountTreeItem.member.nick_name[:10]
                member['nick_name'] = accountTreeItem.member.nick_name
                member['contact_phone'] = accountTreeItem.member.contact_phone
                member['parent_hold_rate'] = str(int(accountTreeItem.member.parent_hold_rate))
                member['credit'] = str(accountTreeItem.member.credit)
                member['self_hold_rate'] = str(int(accountTreeItem.member.self_hold_rate))
                member['company_id'] = accountTreeItem.member.company_id

                password = ''
                odds = []
                for odd in accountTreeItem.getOdds():
                    oddsItem = {}
                    oddsItem['dict_no_type_id'] = odd.dict_no_type_id
                    one_bet_limit, one_item_limit = Util.buildeLimit(odd.dict_no_type_id)
                    oddsItem['return_water'] = odd.parent_return_water_rate
                    oddsItem['one_bet_limit'] = one_bet_limit
                    oddsItem['one_item_limit'] = one_item_limit
                    # oddsItem['one_bet_limit'] = str(int(odd.one_bet_limit))

                    dict_no_type_id = odd.dict_no_type_id
                    # if dict_no_type_id == '3' or dict_no_type_id == 3:
                    #     oddsItem['one_item_limit'] = '90000'
                    # else:
                    #     oddsItem['one_item_limit'] = str(int(odd.one_item_limit))
                    bet_limit_ = f'bet_limit_{dict_no_type_id - 1}'
                    item_limit_ = f'item_limit_{dict_no_type_id - 1}'
                    member[bet_limit_] = one_bet_limit
                    member[item_limit_] = one_item_limit
                    # member[bet_limit_] = str(int(odd.one_bet_limit))
                    # member[bet_limit_] = '1000'
                    # member[item_limit_] = str(int(odd.one_item_limit))
                    odds.append(oddsItem)
                data['member'] = member
                data['password'] = password
                data['odds'] = odds
                remarks, result = self.UpadateAccountData(accountTreeItem.member_id, {'data': json.dumps(data)})
                return result, remarks
        except Exception as e:
            print(f'{self.getTopic()} 更新账户失败{e}')
            if accountTreeItem:
                accountTreeItem.Remarks = f'{self.domain} 更新账户失败{e}'
                print(f'{self.getTopic()} 更新账户{accountTreeItem.account}失败{e}')

    def process_non_sys_accounts(self, member_Id, accountTreeItem: AccountTreeItem, config: dict):
        #是否跳过系统账户
        isSkip = False
        for child in accountTreeItem.childItems:
            if child.getIsSys() is False:
                print(f'{self.getTopic()} 同步账户{child.account}  唯一id:{child.actionId}')
                if isSkip is False:
                    company = '0'
                    if child.member_level == 5 or child.member_level == '5':
                        company = '1'
                    is_Pause = config.get('is_Pause', False)
                    is_Balance = config.get('is_Pause', False)

                    if is_Balance:
                        credit = child.member.credit
                        if credit < 1:
                            child.Remarks = f'{self.domain} 创建{child.account} 额度为0跳过'
                            continue

                    if is_Pause:
                        is_Pause = int(child.member.is_pause)
                        is_disable = int(child.member.is_disable)
                        if is_disable > 0 or is_Pause > 0:
                            child.Remarks = f'{self.domain} 创建{child.account} 状态为禁用或暂停跳过'
                            continue

                    result, remarks, Id, account = self.CreateAccountAuto(member_Id, child.account, config, company, '0')
                    child.Remarks = remarks
                    if result:
                        old_member_id = child.member_id
                        child.member_id = Id
                        accountTreeItem.updateMemberId(f'{self.domain}-{old_member_id}', f'{self.domain}-{Id}')
                        self.changedCreateAccountId.emit(f'{self.domain}-{old_member_id}', f'{self.domain}-{Id}', f'{self.domain}-{child.member_id}')
                        # if account != child.account:
                        #     child.member.nick_name = f'原{accountTreeItem.member.nick_name}'
                        #     child.nick_name = child.member.nick_name
                        child.account = account
                        child.setIsSys(True)
                        result, remarks = self.UpdateAccount(child)
                        child.Remarks = child.Remarks + ' ' + remarks
                        self.process_non_sys_accounts(Id, child, config)  # Recursively process child nodes
                    else:
                        child.Remarks = f'{self.domain} 创建{accountTreeItem.account} 失败'
                        if '新增下级功能已锁定，请在稍后再试' in remarks:
                            isSkip = True
                else:
                    child.Remarks = f'{self.domain} 创建{accountTreeItem.account} 失败,新增下级功能已锁定，请在稍后再试'

    def find_last_sys_account(self, accountTreeItem: AccountTreeItem):
        """
        递归向上查找，找到系统账户的最后一级
        """
        if accountTreeItem.parentItem is None or accountTreeItem.getIsSys() or \
                accountTreeItem.account == self.getAccount():
            return accountTreeItem
        return self.find_last_sys_account(accountTreeItem.parentItem)

    def _SynchronizeAccounts(self, accountTreeItem: AccountTreeItem, config: dict):
        if self.getState() not in [NotLoggedIn, LoggingOut, Logging]:
            print(f'同步账户{accountTreeItem.account}')
            ''''
            现在需要的参数 Member_Id 
            1 
            '''
            parentMemberId = ''
            parentAccountTreeItem = self.find_last_sys_account(accountTreeItem)
            if parentAccountTreeItem:
                print(f'{self.getAccount()} {parentAccountTreeItem.account} {(self.getAccount() == parentAccountTreeItem.account)}')
                if parentAccountTreeItem.account == self.getAccount():
                    parentMemberId = ''
                else:
                    parentMemberId = parentAccountTreeItem.member_id
                self.changedActiongMsg.emit(f"{self.getTopic()}同步{accountTreeItem.account}同步账户")
                self.process_non_sys_accounts(parentMemberId, parentAccountTreeItem, config)
                self.changedActiongMsg.emit(f"{self.getTopic()}同步{accountTreeItem.account}同步账户结束")

    def SynchronizeAccounts(self, accountTreeItem: AccountTreeItem, config: dict):
        self.SynchronizeAccountsExecutor.submit(self._SynchronizeAccounts, accountTreeItem, config)

    def GetCreateAccountIsShowCaptcha(self):
        url = f'{self.getUrl()}/account/GetCreateAccountIsShowCaptcha?_={Util.getTimeMs()}'
        response = self.get(url, allow_redirects=False)
        if response and response.status_code == 200:
            try:
                data = response.json()
                if data:
                    if 'Status' in data and data['Status'] == 1:
                        return data['Data'] == 1
                    else:
                        print(f'获取创建账户是否显示验证码失败{data}')
            except json.JSONDecodeError as e:
                print(e)
                print(f'获取创建账户是否显示验证码失败{response.text}')
        return False

    def GetCaptcha(self):
        AppId = ''
        Token = ''
        url = f'{self.getUrl()}/Member/GetCaptcha?_={Util.getTimeMs()}'
        response = self.get(url, allow_redirects=False)
        if response and response.status_code == 200:
            try:
                data = response.json()
                if data:
                    if 'Status' in data and data['Status'] == 1:
                        responseData = data['Data']
                        if 'AppId' in responseData and 'Token' in responseData:
                            AppId = responseData['AppId']
                            Token = responseData['Token']
                    else:
                        print(f'获取验证码失败{data}')
            except json.JSONDecodeError as e:
                print(e)
                print(f'获取验证码失败{response.text}')
        return AppId, Token
    def GetCaptchaImage(self, appId, token):
        url = f'https://f1.safelogin.cc/Captcha/GetCaptcha?AppId={appId}&Token={token}'
        response = requests.get(url)
        if response and response.status_code == 200:
            headers = response.headers
            contentType = headers.get('Content-Type')
            if contentType == 'image/jpeg':
                # name = f'{Util.generate_custom_unique_id()}captcha.jpg'
                # with open(name, 'wb') as f:
                #     f.write(response.content)
                #     print('图片保存成功')
                #     return name
                return response.content
            else:
                print('不是图片')
        return ''
    def GetMonthReport(self, link, member_id, level, account, period_month, is_view_from_account=''):
        url = f'{self.getUrl()}/{self.sessionId}/Report/GetMonthReport?level={level}&link={link}&' \
              f'period_month={period_month}&member_id={member_id}&account={account}&is_view_from_account={is_view_from_account}&_={Util.getTimeMs()}'
        response = self.get(url, allow_redirects=False)
        if response and response.status_code == 200:
            try:
                data = response.json()
                if data:
                    if 'Status' in data and data['Status'] == 1:
                        return data['Data']
                    else:
                        print(f'获取月报失败{data}')
            except json.JSONDecodeError as e:
                print(e)
                print(f'获取月报失败{response.text}')
            except requests.exceptions.JSONDecodeError as e:
                print(e)
                print(f'获取月报失败{response.text}')
        return None
    def accountTreeItemGetMonthReportAuto(self, accountTreeItem: AccountTreeItem, selected_month):
        if accountTreeItem:
            if accountTreeItem.getIsSys():
                data = self.GetMonthReport('month', accountTreeItem.member_id, accountTreeItem.member_level,
                                                    accountTreeItem.account, selected_month)
                if data:
                    Total = data['Total']
                    accountTreeItem.MemberMonthReport.update_from_json(Total)
                self.changedActiongMsg.emit(f"{self.getTopic()}读取{accountTreeItem.account}月报表")
    def process_GetMonthReportAuto(self, accountTreeItem: AccountTreeItem, selected_month):
        #是否跳过系统账户
        for child in accountTreeItem.childItems:
            if child.getIsSys():
                self.accountTreeItemGetMonthReportAuto(child,selected_month)
                print(f'{child.MemberMonthReport.getHigherLevelContributionMoney()} {type(child.MemberMonthReport.getHigherLevelContributionMoney())}')
                if child.MemberMonthReport.getHigherLevelContributionMoney() > 0:
                    self.process_GetMonthReportAuto(child, selected_month)
    def _GetMonthReportAuto(self, accountTreeItem: AccountTreeItem, selected_month):
        if accountTreeItem:
            if accountTreeItem.getIsSys():
                self.accountTreeItemGetMonthReportAuto(accountTreeItem, selected_month)
                self.process_GetMonthReportAuto(accountTreeItem, selected_month)
                self.changedActiongMsg.emit(f"{self.getTopic()}读取月报表完成")
    def GetMonthReportAuto(self, accountTreeItem: AccountTreeItem, selected_month):
        if accountTreeItem:
            self.GetMonthReportAutoExecutor.submit(self._GetMonthReportAuto, accountTreeItem, selected_month)
    def sss(self,accountTreeItem: AccountTreeItem, accountTreeItemData: dict):
        try:
            print(f'更新{accountTreeItem.account}')
            if accountTreeItem and accountTreeItemData:
                for child in accountTreeItem.childItems:
                    #tempAccount = child.account.replace('Za', '')
                    #tempAccount = child.account[:-1]
                    tempAccount = child.account
                    if tempAccount in accountTreeItemData:
                        targetAccountTreeItem: AccountTreeItem = accountTreeItemData[tempAccount]
                        data = {}
                        member = {}
                        member['member_id'] = child.member_id
                        member['account'] = Util.rsa_encrypt(child.account, self.publickey, self.exponent)
                        if targetAccountTreeItem.member is None:
                            m = Member()
                            m.account = targetAccountTreeItem.account
                            m.is_disable = targetAccountTreeItem.is_disable
                            m.is_pause = targetAccountTreeItem.is_pause
                            m.email = targetAccountTreeItem.email
                            m.nick_name = targetAccountTreeItem.nick_name
                            m.contact_phone = targetAccountTreeItem.contact_phone
                            m.parent_hold_rate = targetAccountTreeItem.parent_hold_rate
                            m.credit = targetAccountTreeItem.credit
                            m.self_hold_rate = targetAccountTreeItem.self_hold_rate
                            m.company_id = targetAccountTreeItem.company_id
                            targetAccountTreeItem.member = m
                        disable = 0
                        is_disable = int(targetAccountTreeItem.member.is_disable)
                        is_pause = int(targetAccountTreeItem.member.is_pause)
                        if is_disable > 0 and is_pause > 0:
                            disable = 1
                        elif is_disable > 0 or is_pause > 0:
                            disable = 2
                        member['is_disable'] = str(disable)
                        member['login_pwd'] = ''
                        member['email'] = targetAccountTreeItem.member.email
                        member['nick_name'] = targetAccountTreeItem.member.nick_name
                        member['contact_phone'] = targetAccountTreeItem.member.contact_phone
                        member['parent_hold_rate'] = str(int(targetAccountTreeItem.member.parent_hold_rate))
                        member['credit'] = str(targetAccountTreeItem.member.credit)
                        member['self_hold_rate'] = str(int(targetAccountTreeItem.member.self_hold_rate))
                        member['company_id'] = targetAccountTreeItem.member.company_id

                        password = ''
                        odds = []
                        for odd in targetAccountTreeItem.getOdds():
                            oddsItem = {}
                            oddsItem['dict_no_type_id'] = odd.dict_no_type_id
                            one_bet_limit, one_item_limit = Util.buildeLimit(odd.dict_no_type_id)
                            oddsItem['return_water'] = odd.parent_return_water_rate
                            oddsItem['one_bet_limit'] = one_bet_limit
                            oddsItem['one_item_limit'] = one_item_limit
                            # oddsItem['one_bet_limit'] = str(int(odd.one_bet_limit))

                            dict_no_type_id = odd.dict_no_type_id
                            # if dict_no_type_id == '3' or dict_no_type_id == 3:
                            #     oddsItem['one_item_limit'] = '90000'
                            # else:
                            #     oddsItem['one_item_limit'] = str(int(odd.one_item_limit))
                            bet_limit_ = f'bet_limit_{dict_no_type_id - 1}'
                            item_limit_ = f'item_limit_{dict_no_type_id - 1}'
                            member[bet_limit_] = one_bet_limit
                            member[item_limit_] = one_item_limit
                            # member[bet_limit_] = str(int(odd.one_bet_limit))
                            # member[bet_limit_] = '1000'
                            # member[item_limit_] = str(int(odd.one_item_limit))
                            odds.append(oddsItem)
                        data['member'] = member
                        data['password'] = password
                        data['odds'] = odds
                        self.UpadateAccountData(child.member_id, {'data': json.dumps(data)})
                    self.sss(child, accountTreeItemData)
            print(f'更新{accountTreeItem.account}结束')
        except Exception as e:
            print(e)
    def _synchronizationParameters(self, accountTreeItem: AccountTreeItem,targetAccountTreeItem: AccountTreeItem):
        if accountTreeItem and targetAccountTreeItem:
            accountTreeItemData = targetAccountTreeItem.gather_all_items()
            self.sss(accountTreeItem, accountTreeItemData)
            print('更新账户信息结束')
    def synchronizationParameters(self, accountTreeItem: AccountTreeItem,targetAccountTreeItem: AccountTreeItem):
        if accountTreeItem and targetAccountTreeItem:
            self.synchronizationParametersExecutor.submit(self._synchronizationParameters, accountTreeItem,targetAccountTreeItem)
    def _updatePasswordAction(self, accountTreeItem: AccountTreeItem, password: str):
        if accountTreeItem:
            for child in accountTreeItem.childItems:
                targetAccountTreeItem: AccountTreeItem = child
                if targetAccountTreeItem.member.account == 'we44':
                    print(targetAccountTreeItem.account)
                data = {}
                member = {}
                member['member_id'] = child.member_id
                member['account'] = Util.rsa_encrypt(child.account, self.publickey, self.exponent)
                disable = 0
                is_disable = int(targetAccountTreeItem.member.is_disable)
                is_pause = int(targetAccountTreeItem.member.is_pause)
                if is_disable > 0 and is_pause > 0:
                    disable = 1
                elif is_disable > 0 or is_pause > 0:
                    disable = 2
                member['is_disable'] = str(disable)
                member['login_pwd'] = Util.rsa_encrypt(password, self.publickey, self.exponent)
                member['email'] = targetAccountTreeItem.member.email
                member['nick_name'] = targetAccountTreeItem.member.nick_name
                member['contact_phone'] = targetAccountTreeItem.member.contact_phone
                member['parent_hold_rate'] = str(int(targetAccountTreeItem.member.parent_hold_rate))
                member['credit'] = str(targetAccountTreeItem.member.credit)
                member['self_hold_rate'] = str(int(targetAccountTreeItem.member.self_hold_rate))
                member['company_id'] = targetAccountTreeItem.member.company_id
                odds = []
                for odd in targetAccountTreeItem.getOdds():
                    oddsItem = {}
                    oddsItem['dict_no_type_id'] = odd.dict_no_type_id
                    #one_bet_limit, one_item_limit = Util.buildeLimit(odd.dict_no_type_id)
                    one_bet_limit = odd.one_bet_limit
                    one_item_limit = odd.one_item_limit
                    if odd.dict_no_type_id == '12' or odd.dict_no_type_id == 12:
                        one_bet_limit = '2000'
                        one_item_limit = '10000'
                    oddsItem['return_water'] = odd.parent_return_water_rate
                    oddsItem['one_bet_limit'] = one_bet_limit
                    oddsItem['one_item_limit'] = one_item_limit
                    # oddsItem['one_bet_limit'] = str(int(odd.one_bet_limit))

                    dict_no_type_id = odd.dict_no_type_id
                    # if dict_no_type_id == '3' or dict_no_type_id == 3:
                    #     oddsItem['one_item_limit'] = '90000'
                    # else:
                    #     oddsItem['one_item_limit'] = str(int(odd.one_item_limit))
                    bet_limit_ = f'bet_limit_{dict_no_type_id - 1}'
                    item_limit_ = f'item_limit_{dict_no_type_id - 1}'
                    member[bet_limit_] = one_bet_limit
                    member[item_limit_] = one_item_limit
                    # member[bet_limit_] = str(int(odd.one_bet_limit))
                    # member[bet_limit_] = '1000'
                    # member[item_limit_] = str(int(odd.one_item_limit))
                    odds.append(oddsItem)
                data['member'] = member
                data['password'] = ''
                data['odds'] = odds
                self.UpadateAccountData(child.member_id, {'data': json.dumps(data)})
                self._updatePasswordAction(child, password)
    def _UpdatePassword(self, accountTreeItem: AccountTreeItem, password: str):
        if accountTreeItem:
            self._updatePasswordAction(accountTreeItem, password)
            self.setLastMessage('更新密码结束')
            print('更新密码结束')
    def UpdatePassword(self,accountTreeItem: AccountTreeItem,password: str):
        if accountTreeItem:
            self.upadatePasswordExecutor.submit(self._UpdatePassword, accountTreeItem, password)

class FengHuang1(FictionalSite):

    def __init__(self, account, password, url):
        super().__init__(account, password, url, 'JiangWang1')
        self.period_no: str = ''
        self.fastest_url = None
        self.lock = threading.Lock()  # 锁，用于线程间同步
        #使用代理
        self.proxies = None

    def get(self, url, timeout=(30.05, 30), max_retries=5, isSetSate=True, **kwargs):
        retries = 0
        while retries < max_retries:
            try:
                response = self.Session.get(url, timeout=timeout, verify=False, **kwargs)
                return self.checkResponse(response)
            except requests.exceptions.RequestException as e:
                retries += 1
                print("请求错误:", e)
        if isSetSate:
            self.setState(NotLoggedIn)
        return None
    def post(self, url, data=None, json=None, timeout=(30.05, 30), **kwargs):
        try:
            response = self.Session.post(url, data=data, json=json, timeout=timeout, verify=False,
                                         **kwargs)  # verify=False
            response = self.checkResponse(response)
            if response.status_code == 302:
                pass
            return response
        except requests.exceptions.RequestException as e:
            print("post 错误:", e)
            if self.state == Free:
                self.setState(NotLoggedIn)
            return None
    def checkResponse(self, response):

        if response and response.status_code == 200 and "document.cookie='robot7=" in response.text:
            findall = re.findall("document.cookie='robot7=(.+?);", response.text)
            if findall:
                self.Session.cookies.set("robot7", findall[0])
                return self.checkResponse(self.Session.get(response.url, allow_redirects=False))
        elif response and response.status_code == 200:
            try:
                data = response.json()
                Status = data['Status']
                if Status == 5:
                    self.setState(NotLoggedIn)
                    self.setLastMessage('在别的地方登录')
                    return None
            except (json.JSONDecodeError, ValueError):
                return response
        elif response and response.status_code == 502:
            print("documentcookie:", self.getTopic(), response.url, response.text)
        elif response and response.status_code == 301:
            location = response.headers['Location']
            url = urllib.parse.urlparse(location).netloc
            self.url = 'https://' + url
            self.setLastMessage('选定路线：{0}'.format(self.url))
            return self.get(location)
        elif response and response.status_code == 302:
            if "/App/ClearSession?errMsg" in response.text:
                self.setState(NotLoggedIn)
                self.setLastMessage("在别的地方登陆")
                return None
            location = response.headers['Location']
            if '/Member/Agreement' in location or '/member/agreement' in location:
                url = self.url + location
                return self.get(url)
            else:
                if '/GE/CC/VALIDATOR?key' in location:
                    return response
                url = urllib.parse.urlparse(location).netloc
                self.url = 'https://' + url
                self.setLastMessage('选定路线：{0}'.format(self.url))
                return self.get(location)
        return response

    def _testDomain(self, url):
        try:
            first_number = Util.get_first_digit(url)
            callback = f'callback{first_number}'
            tagUrl = f'{url}/Member/GetNetSpeed?jsonp={callback}&_={Util.getTimeMs()}'
            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/114.0.0.0 Safari/537.36',
                'Referer': f'{url}/Member/Agreement',
                'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
                'Accept-Encoding': 'gzip, deflate, br'
            }
            response = self.get(tagUrl, timeout=(3, 3), max_retries=2, headers=headers, isSetSate=False)  # verify=False
            if response and response.status_code == 200:
                match = re.search(r'callback\d*\((.*)\);', response.text)
                if match:
                    # 获取括号中的 JSON 字符串
                    json_str = match.group(1)
                    # 将 JSON 字符串解析为 Python 字典
                    json_data = json.loads(json_str)
                    return {'url': url, 'elapsed': response.elapsed.total_seconds()}
                else:
                    raise ValueError("无法提取 JSON 数据")
        except Exception as e:
            pass
        return None

    def _testUrl(self):
        """
        并发测试多个 URL，找到最快线路后立即返回。
        """
        tempUrl = self.url
        if ':8443' in tempUrl:
            tempUrl = tempUrl.replace(':8443', '')

        # 构造测试的 URL 列表
        urls = []
        templist = [1, 2, 3, 4, 5, 6, 7, 8, 9]
        for item in templist:
            tempString = re.sub('\\d', str(item), tempUrl, 1)
            if item == 9:
                urls.append(tempString + ':8443')
            else:
                urls.append(tempString)
        print("测试的 URL 列表:", urls)
        threads = []
        start_time = time1.time()

        def worker(url):
            """
            单线程任务逻辑，测试 URL。
            """
            result = self._testDomain(url)
            if result:
                with self.lock:  # 确保线程安全
                    if self.fastest_url is None:  # 如果还没有最快线路，设置它
                        self.fastest_url = result
                        print(f"找到最快线路: {result['url']}，响应时间: {result['elapsed']} 秒")

        # 创建线程并启动
        for url in urls:
            thread = threading.Thread(target=worker, args=(url,))
            threads.append(thread)
            thread.start()

        # 等待最快线路返回
        while self.fastest_url is None:
            time1.sleep(0.01)  # 等待线程设置最快线路

        # 立即返回最快线路，无需等待其他线程完成
        print(f"测试用时: {time1.time() - start_time:.2f} 秒")
        return self.fastest_url['url'] if self.fastest_url else ''
    def _getNetSpeed(self, urls):
        ex = ThreadPoolExecutor(max_workers=10)
        taskList = []
        for item in urls:
            item = self.requestType + item
            task = ex.submit(self._testDomain, item)
            taskList.append(task)

        testingList = []
        for future in as_completed(taskList):
            testing = future.result()
            if testing:
                testingList.append(testing)

        tempUrl = {}
        for item in testingList:
            if tempUrl:
                if tempUrl['elapsed'] > item['elapsed']:
                    tempUrl = item
            else:
                tempUrl = item

        if tempUrl:
            self.url = tempUrl['url']
            return True
        return False
    def checkPublickey(self, response):
        if response and response.status_code == 200:
            self.sessionId = Util.midStr("var SESSIONID = \"", "\";", response.text)
            self.exponent = Util.midStr("id=\"_exponentValue\" value=\"", "\" />", response.text)
            self.publickey = Util.midStr("id=\"_publickeyValue\" value=\"", "\" />", response.text)
            if self.publickey != '':
                self.Session.cookies.set("first_visit", '1')
                self.Session.cookies.set("NOTICE_LOGIN_IN", '1')
                if self._memberDoLogin():
                    if self._sysNotice():
                        self.setState(LoginSucceeded)
                        self.setLastMessage('登录成功')
                        self._GetAccountList()
                        return True
        elif response and response.status_code == 302:
            response = self.Session.get(response.headers['Location'])
            if response.status_code == 200:
                domain = response.url.replace(response.request.path_url, '')
                print(domain)
                self.url = domain
            return self.checkPublickey(self.checkResponse(response))
        return False
    def _GetCurrentPeriodStatus(self):
        url = '{0}{1}/drawno/GetCurrentPeriodStatus?period_no={2}&_={3}'.format(self.url, self.sessionId,
                                                                                self.period_no, Util.getTimeMs())
        try:
            url = '{0}/{1}/NetTest/NetTestNew?_={2}'.format(url, self.sessionId, Util.getTimeMs())
            response = self.get(url, allow_redirects=False)
            if response and response.status_code == 200:
                data = response.json()
                if data['Status'] == 1:
                    return True
        except Exception as e:
            pass
        return False
    def _Online(self):
        url = ' {0}/{1}/Member/Online?_={2}'.format(self.url, self.sessionId, Util.getTimeMs())
        try:
            url = '{0}/{1}/NetTest/NetTestNew?_={2}'.format(url, self.sessionId, Util.getTimeMs())
            response = self.get(url, allow_redirects=False)
            if response and response.status_code == 200:
                data = response.json()
                if data['Status'] == 1:
                    return self._GetCurrentPeriodStatus()
        except Exception as e:
            pass
        return False
    def _NetTestNew(self):
        try:
            url = '{0}/{1}/NetTest/NetTestNew?_={2}'.format(self.url, self.sessionId, Util.getTimeMs())
            response = self.get(url, allow_redirects=False)
            if response and response.status_code == 200:
                data = response.json()
                if data['Status'] == 1:
                    return self._Online()
        except Exception as e:
            pass
        return False
    def _AppIndex(self):
        url = '{0}/{1}//App/Index?_={2}'.format(self.url, self.sessionId, Util.getTimeMs())
        response = self.get(url, allow_redirects=False)
        if response and response.status_code == 200:
            self.rvf = Util.midStr('rvf="', '"><', response.text)
            self.period_no = Util.midStr('class="main" {0}="'.format(self.rvf), '" >', response.text)
            print('period_no', self.period_no)
            return self._NetTestNew()
        url = '{0}//App/Index?_={1}#!online_account'.format(self.url, Util.getTimeMs())
        response = self.get(url, allow_redirects=False)
        if response and response.status_code == 200:
            self.rvf = Util.midStr('rvf="', '"><', response.text)
            self.period_no = Util.midStr('class="main" {0}="'.format(self.rvf), '" >', response.text)
            print('period_no', self.period_no)
            return True
        return False
    def _Agreement(self):
        url = '{0}/{1}/Member/Agreement'.format(self.url, self.sessionId)
        response = self.get(url, allow_redirects=False)
        if response and response.status_code == 200:
            return True
        return False
    def _sysNotice(self):
        url = '{0}/{1}/Member/SysNotice?_={2}'.format(self.url, self.sessionId, Util.getTimeMs())
        response = self.get(url, allow_redirects=False)
        if response and (response.status_code == 302 or response.status_code == 200):
            if self._Agreement():
                if self._AcceptAgreement():
                    if self._GetFrontendSysNotice():
                        self.Session.cookies.set("NOTICE_LOGIN_IN", '1')
                        return self._AppIndex()
        return False
    def _AcceptAgreement(self):
        url = '{0}/{1}/Member/AcceptAgreement?_={2}'.format(self.url, self.sessionId, Util.getTimeMs())
        response = self.get(url, allow_redirects=False)
        if response and response.status_code == 200:
            Status = response.json()['Status']
            print(response.text, response.text == '{"Status":1,"Data":"0"}')
            return Status == 1
        return False
    def _GetFrontendSysNotice(self):
        try:
            url = '{0}/{1}/Setting/GetBackendSysNotice?g=&_={2}'.format(self.url, self.sessionId, Util.getTimeMs())
            response = self.get(url)
            if response and response.status_code == 200:
                data = response.json()
                return data['Status'] == 1
        except Exception as e:
            pass
        return False
    def _memberDoLogin(self):
        url = "{0}/Member/DoLogin?_={1}".format(self.url, Util.getTimeMs())

        data = {
            'Account': Util.rsa_encrypt(self.account, self.publickey, self.exponent),
            'Password': Util.rsa_encrypt(self.password, self.publickey, self.exponent),
            'publickey': self.publickey,
            'captchacode': ''
        }

        # b'{"Status":1,"Data":{"member_id":16865,"member_level":4,"sms_status":-1,"ga_status":-1,"sms_err_msg":null,"ga_err_msg":null}}'
        response = self.post(url, data=data, headers={'Accept': 'application/json, text/javascript, */*; q=0.01'})
        if response and response.status_code == 200:
            try:
                responseData = response.json()
                if responseData:
                    Status = responseData['Status']
                    if Status == 1:
                        self.setLastMessage("校验账户成功")
                        return True
            except json.JSONDecodeError as e:
                print('__memberDoLogin:', response.text)
                self.setState(NotLoggedIn)
                self.setLastMessage("登录失败")
        return False
    def _memberLogin(self):
        url = "{0}/Member/Login?_={1}".format(self.url, Util.getTimeMs())
        response = self.get(url, allow_redirects=False)
        return self.checkPublickey(response)
    def _getCompanyUrl(self):
        try:
            self.setState(Logging)
            self.Session.cookies.clear()
            typeDomain = self._testUrl()
            if typeDomain == '':
                self.setLastMessage('测试线路失败')
                self.setState(NotLoggedIn)
                return False
            self.url = typeDomain
            self.setLastMessage('选定线路：{0}'.format(self.url))
            url = '{0}/Member/GetCompanyUrl?is_mobile=0&is_all=1'.format(self.url)
            response = self.get(url, allow_redirects=False)
            if response and response.status_code == 200:
                try:
                    if 'SESSIONID' in response.text:
                        return self.checkPublickey(response)
                    else:
                        data = response.json()
                        if data:
                            if 'Status' in data and data['Status'] == 1:
                                urls = data['Data']
                                return self._memberLogin()
                                # if self._getNetSpeed(urls):
                                #     if self._memberLogin():
                                #         return True

                except json.JSONDecodeError as e:
                    print(response.text)
                    if '用户名或密码不正确' in response.text:
                        self.setLastMessage('用户名或密码不正确')
                        self.setState(NotLoggedIn)
                        return False
                    print('_getCompanyUrl:', response.text)
                    self.setLastMessage('登录失败')
                    self.setState(NotLoggedIn)
                    return False
            elif response and response.status_code == 302:
                location = response.headers['Location']
                url = urllib.parse.urlparse(location).netloc
                self.url = 'https://' + url
                self.setLastMessage('选定路线：{0}'.format(self.url))
        except Exception as e:
            print(f'登录异常{e}')
        return False
    def _login(self):
        if self._getCompanyUrl() == False:
            self.setState(NotLoggedIn)
    def login(self):
        if self.state == NotLoggedIn:
            self.loginExecutor.submit(self._login)
    def _logout(self):
        pass
    def outLogin(self):
        pass
    def _RetriveAccount(self, Member_Id: str = ''):
        for i in range(0, 5):
            if Member_Id == '':
                temp = {}
                temp['Member'] = []
                temp['Odds'] = []
                temp['Company'] = []
                return temp
            try:
                url = '{0}/{1}/Account/RetriveAccount?Member_Id={2}&m=memberadmin&_={3}'.format(self.url,
                                                                                                self.sessionId,
                                                                                                Member_Id,
                                                                                                Util.getTimeMs())
                response = self.get(url, allow_redirects=False)
                data = response.json()
                Status = data['Status']
                if Status == 1:
                    return data['Data']
                print(f'_RetriveAccount{Status}')
            except Exception as e:
                pass
                #print(f'_RetriveAccount{Member_Id}:{response.text}')
                #print(f'_RetriveAccount{Member_Id}:{e}')
        print(f'_RetriveAccount{Member_Id}: 多次尝试未成功')
        return None
    def _GetAccountList(self, m: str = 'memberadmin', Member_Id: str = '', isAouto: bool = False):
        temp_RetriveAccount = {}
        temp_GetAccountList = ""
        self.changedActiongMsg.emit(f'{self.getTopic()}读取账户信息{Member_Id}')
        Data = self._RetriveAccount(Member_Id)
        temp_RetriveAccount = Data
        if Data:
            param = ''
            if Member_Id != '':
                param = '&Member_Id={0}'.format(Member_Id)
            isPrint = False
            for i in range(0, 5):
                try:
                    url = '{0}/{1}/Account/GetAccountList?m={2}{3}&_={4}'.format(self.url, self.sessionId, m, param,
                                                                                 Util.getTimeMs())
                    response = self.get(url, allow_redirects=False)
                    temp_GetAccountList = response.text
                    data = response.json()
                    Status = data['Status']
                    if Status == 1:
                        jiangwangDta = {}
                        Info = []
                        List = []
                        Superior = data['Data']['Superior']
                        MemberLine = []
                        CreditType = 0
                        jiangwang1Data = data['Data']
                        jiangwang1info = jiangwang1Data['Info']

                        for item in jiangwang1info:
                            member_id = str(item['member_id'])
                            account = str(item['account'])
                            is_cash = str(item['is_cash'])
                            credit = str(item['credit'])
                            credit_assigned = str(item['credit_assigned'])
                            credit_balance = str(item['credit_balance'])
                            member_level = str(item['member_level'])
                            is_period_open = str(item['is_period_open'])
                            infoitemData = {}
                            infoitemData['member_id'] = member_id
                            infoitemData['account'] = account
                            infoitemData['is_cash'] = is_cash
                            infoitemData['credit'] = credit
                            infoitemData['credit_assigned'] = credit_assigned
                            infoitemData['credit_balance'] = credit_balance
                            infoitemData['member_level'] = member_level
                            infoitemData['is_period_open'] = is_period_open
                            Info.append(infoitemData)

                        jiangwang1DataList = data['Data']['List']
                        for item in jiangwang1DataList:
                            itemData = {}
                            itemData["member_id"] = str(item['member_id'])
                            itemData["account"] = item['account']
                            itemData["company_id"] = str(item['company_id'])
                            itemData["nick_name"] = item['nick_name']
                            itemData["member_level"] = str(item['member_level'])
                            itemData["parent_id"] = str(item['parent_id'])
                            itemData["parent_member_level"] = str(item['parent_member_level'])
                            itemData["self_hold_rate"] = str(item['self_hold_rate'])
                            itemData["parent_hold_rate"] = str(item['parent_hold_rate'])
                            itemData["total_hold_rate"] = str(item['total_hold_rate'])
                            itemData["credit"] = str(item['credit'])
                            itemData["credit_balance"] = str(item['credit_balance'])
                            itemData["updated_on"] = item['updated_on']
                            itemData["ip_address"] = item['ip_address']
                            itemData["ip_address_extension"] = item['ip_address_extension']
                            itemData["update_by"] = item['update_by']
                            itemData["is_disable"] = str(item['is_disable'])
                            itemData["is_pause"] = str(item['is_pause'])
                            itemData["is_cash"] = str(item['is_cash'])
                            itemData["sms_status"] = item['sms_status']
                            itemData["ga_status"] = item['ga_status']
                            itemData["is_bind"] = str(item['is_bind'])
                            List.append(itemData)

                        jiangwang1MemberLine = data['Data']['MemberLine']
                        for item in jiangwang1MemberLine:
                            itemData = {}
                            itemData["director_id"] = str(item['director_id'])
                            itemData["director_account"] = item['director_account']
                            itemData["director_level"] = str(item['director_level'])
                            itemData["big_shareholder_id"] = str(item['big_shareholder_id'])
                            itemData["big_shareholder_account"] = item['big_shareholder_account']
                            itemData["big_shareholder_level"] = str(item['big_shareholder_level'])
                            itemData["shareholder_id"] = str(item['shareholder_id'])
                            itemData["shareholder_account"] = item['shareholder_account']
                            itemData["shareholder_level"] = str(item['shareholder_level'])
                            itemData["big_agent_id"] = str(item['big_agent_id'])
                            itemData["big_agent_account"] = item['big_agent_account']
                            itemData["big_agent_level"] = str(item['big_agent_level'])
                            itemData["agent_id"] = str(item['agent_id'])
                            itemData["agent_account"] = item['agent_account']
                            itemData["agent_level"] = str(item['agent_level'])
                            itemData["member_id"] = str(item['member_id'])
                            itemData["account"] = item['account']
                            itemData["member_level"] = str(item['member_level'])
                            MemberLine.append(itemData)
                        temp = data['Data']
                        jiangwangDta['Info'] = Info
                        jiangwangDta['List'] = List
                        jiangwangDta['Superior'] = Superior
                        jiangwangDta['MemberLine'] = MemberLine
                        jiangwangDta['CreditType'] = CreditType
                        jiangwangDta['Member'] = Data['Member']
                        jiangwangDta['Odds'] = Data['Odds']
                        jiangwangDta['Company'] = Data['Company']
                        jiangwangDta['isAouto'] = isAouto
                        self.changedAccountData.emit(jiangwangDta)
                        if isPrint:
                            print(f'同步账户信息成功{m} =- {Member_Id}')
                        return temp
                except Exception as e:
                    #print(f'同步账户信息失败{m} =- {Member_Id}')
                    #print(f'同步账户信息失败{e}')
                    #print(f'同步账户信息失败{response.text}')
                    isPrint = True
                    #print('暂停1秒')
                    #print('暂停回来')
        print(f'_GetAccountList{Member_Id}多次尝试未成功  \n 账户内容{temp_GetAccountList}')
        return None
    def GetAccountList(self, memberIds: list, isAouto: bool = False):
        if memberIds:
            if self.state != NotLoggedIn and self.state != Logging and self.state != LoggingOut:
                m: str = 'memberadmin'
                for memberId in memberIds:
                    self.GetAccountListExecutor.submit(self._GetAccountList, m, memberId, isAouto)
    def GetAccountListStop(self):
        self.GetAccountListExecutor.shutdown(False)
    def Heartbeat(self):
        pass
    def CreateAccount(self, member_Id: str, account: str, password: str, company: str = '0', is_cash: str = '0', CaptchaCode: str = ''):
        result = False
        remarks = ''
        memberId = ''
        url = '{0}/{1}/Account/CreateAccount'.format(self.url, self.sessionId)
        data = {}
        data['Member_Id'] = member_Id
        data['account'] = Util.rsa_encrypt(account, self.publickey, self.exponent)
        data['password'] = Util.rsa_encrypt(password, self.publickey, self.exponent)
        data['CaptchaCode'] = CaptchaCode
        data['submitUrlParam'] = 'memberadmin'
        if company == '1':
            data['company'] = company
            data['is_cash'] = is_cash
        response = self.post(url, data=data, allow_redirects=False)
        if response and response.status_code == 200:
            try:
                data = response.json()
                if data:
                    if 'Status' in data and data['Status'] == 1:
                        memberId = data['Data']['member_id']
                        result = True
                        remarks = '创建账户成功'
                    else:
                        print(f'创建账户失败{data}')
                        remarks = json.dumps(data)
            except json.JSONDecodeError as e:
                text = response.text
                remarks = text
            except requests.exceptions.JSONDecodeError as e:
                remarks = response.text
        return result, remarks, memberId
    def _CreateAccountToDo(self, member_Id, account, password, company: str = '0', is_cash: str = '0', max_retries=10):
        result = False
        remarks = ''
        member_id = ''
        while max_retries > 0:
            max_retries -= 1
            res, code = self.CreateAccountFront()
            if res:
                url = '{0}/{1}/Account/CreateAccount'.format(self.url, self.sessionId)
                data = {}
                data['Member_Id'] = member_Id
                data['account'] = Util.rsa_encrypt(account, self.publickey, self.exponent)
                data['password'] = Util.rsa_encrypt(password, self.publickey, self.exponent)
                if company == '1':
                    data['Company_Id'] = company
                    data['is_cash'] = is_cash
                data['CaptchaCode'] = code
                data['submitUrlParam'] = 'memberadmin'
                response = self.post(url, data=data, allow_redirects=False)
                if response and response.status_code == 200:
                    try:
                        data = response.json()
                        if data:
                            Status = data.get('Status', 0)
                            if Status == 1:
                                member_id = data['Data']['member_id']
                                result = True
                                remarks = '创建账户成功'
                                break
                            else:
                                print(f'创建账户失败{data}')
                                Data = data.get('Data', '')
                                remarks = Data
                                return result, remarks, member_id
                    except json.JSONDecodeError as e:
                        text = response.text
                        if '此帐号已被占用，请更换帐号！' in text:
                            remarks = '此帐号已被占用，请更换帐号！'
                            break
                        elif '验证码错误' in text:
                            continue
                        print(f'1创建账户失败{response.text}')
                    except requests.exceptions.JSONDecodeError as e:
                        print(account,response.text)
                        if '新增下级功能已锁定，请在稍后再试' in response.text:
                            remarks = '新增下级功能已锁定，请在稍后再试'
                            self.changedActiongMsg.emit(f'{self.getTopic()}->{remarks}')
                            break
                        elif '此帐号已被占用，请更换帐号！' in response.text:
                            remarks = '此帐号已被占用，请更换帐号！'
                            self.changedActiongMsg.emit(f'{self.getTopic()}->{remarks}')
                            break
                        elif '验证码错误' in response.text:
                            remarks = f'{self.getTopic()}创建账号{account},验证码错误'
                            self.changedActiongMsg.emit(f'{self.getTopic()}->{remarks}')
            else:
                remarks = '验证码识别失败'

        return result, remarks, member_id
    def CreateAccountAuto(self, member_Id, account, config: dict, company: str = '0', is_cash: str = '0'):
        result = False
        remarks = ''
        member_id = ''
        newaccount = account
        DefaultPassword = config.get('DefaultPassword', '')
        if DefaultPassword == '':
            remarks = '请设置默认密码'
            return result, remarks, member_id
        accounts = config.get('Accounts', [])
        new_accounts = []
        new_accounts.append(f'{account}')
        index = 0
        for item in accounts:
            if index == 0:
                new_accounts.append(item + account)
            elif index == 1:
                new_accounts.append(account + item)
            else:
                new_accounts.append(item + account)
            index += 1

        newaccount = ''
        for accounItem in new_accounts:
            result, remarks, member_id = self._CreateAccountToDo(member_Id, accounItem, DefaultPassword, company, is_cash)
            if result:
                if account != accounItem:
                    remarks = f'原{account}'
                newaccount = accounItem
                break
            else:
                if '新增下级功能已锁定，请在稍后再试' in remarks:
                    break

        return result, remarks, member_id, newaccount
    def CreateAccountFront(self, max_retries=3):
        res = False
        code = ''
        if self.GetCreateAccountIsShowCaptcha():
            AppId, Token = self.GetCaptcha()
            if AppId and Token:
                for _ in range(max_retries):
                    content = self.GetCaptchaImage(AppId, Token)
                    image = base64.b64encode(content)
                    solver = CaptchaSolver()
                    vcode = solver.tjvCode(image)
                    if len(vcode) == 4:
                        code = vcode
                        res = True
                        break
        else:
            res = True
        return res, code
    def UpadateAccountData(self, run_id, data):
        remarks = ''
        result = False
        url = '{0}/{1}/Account/UpdateAccount'.format(self.url, self.sessionId)
        hrreader = {
            'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8',
            'Accept': 'application/json, text/javascript, */*; q=0.01'
        }
        response = self.post(url, data=data,headers=hrreader, allow_redirects=False)
        if response and response.status_code == 200:
            try:
                responseData = response.json()
                if data:
                    if 'Status' in responseData and responseData['Status'] == 1:
                        result = True
                        remarks = '更新账户成功'
                    else:
                        remarks = responseData
                        print(f'更新账户失败{responseData}')
            except requests.exceptions.JSONDecodeError as e:
                if response:
                    print(f'更新用户信息失败：{response.text}')
                remarks = response.text
        return remarks, result
    def UpdateAccount(self, accountTreeItem: AccountTreeItem):
        if accountTreeItem and accountTreeItem.member and accountTreeItem.getOdds():
            data = {}
            member = {}
            member['member_id'] = str(accountTreeItem.member_id)
            member['account'] = Util.rsa_encrypt(accountTreeItem.account, self.publickey, self.exponent)
            disable = 0
            is_disable = int(accountTreeItem.member.is_disable)
            is_pause = int(accountTreeItem.member.is_pause)
            if is_disable > 0 and is_pause > 0:
                disable = 1
            elif is_disable > 0 or is_pause > 0:
                disable = 2
            member['is_disable'] = str(disable)
            member['login_pwd'] = ''
            member['email'] = accountTreeItem.member.email
            #取前面10个字符
            #member['nick_name'] = accountTreeItem.member.nick_name[:10]
            member['nick_name'] = accountTreeItem.member.nick_name
            member['contact_phone'] = accountTreeItem.member.contact_phone
            member['parent_hold_rate'] = str(int(accountTreeItem.member.parent_hold_rate))
            member['credit'] = str(accountTreeItem.member.credit)
            member['self_hold_rate'] = str(int(accountTreeItem.member.self_hold_rate))
            member['company_id'] = str(accountTreeItem.member.company_id)

            password = ''
            odds = []
            for odd in accountTreeItem.getOdds():
                oddsItem = {}
                oddsItem['dict_no_type_id'] = str(odd.dict_no_type_id)
                one_bet_limit, one_item_limit = Util.buildeLimit(odd.dict_no_type_id)
                oddsItem['return_water'] = str(odd.parent_return_water_rate)
                oddsItem['one_bet_limit'] = one_bet_limit
                oddsItem['one_item_limit'] = one_item_limit
                #oddsItem['one_bet_limit'] = str(int(odd.one_bet_limit))

                dict_no_type_id = odd.dict_no_type_id
                # if dict_no_type_id == '3' or dict_no_type_id == 3:
                #     oddsItem['one_item_limit'] = '90000'
                # else:
                #     oddsItem['one_item_limit'] = str(int(odd.one_item_limit))
                bet_limit_ = f'bet_limit_{dict_no_type_id - 1}'
                item_limit_ = f'item_limit_{dict_no_type_id - 1}'
                member[bet_limit_] = one_bet_limit
                member[item_limit_] = one_item_limit
                #member[bet_limit_] = str(int(odd.one_bet_limit))
                # member[bet_limit_] = '1000'
                # member[item_limit_] = str(int(odd.one_item_limit))
                odds.append(oddsItem)
            data['member'] = member
            data['password'] = password
            data['odds'] = odds
            remarks, result = self.UpadateAccountData(accountTreeItem.member_id, {'data': json.dumps(data)})
            return result, remarks
    def process_non_sys_accounts(self, member_Id, accountTreeItem: AccountTreeItem, config: dict):
        #是否跳过系统账户
        isSkip = False
        for child in accountTreeItem.childItems:
            if child.getIsSys() is False:
                print(f'{self.getTopic()} 同步账户{child.account}  唯一id:{child.actionId}')
                if isSkip is False:
                    company = '0'
                    if child.member_level == 5 or child.member_level == '5':
                        company = '1'
                    is_Pause = config.get('is_Pause', False)
                    is_Balance = config.get('is_Pause', False)

                    if is_Balance:
                        credit = child.member.credit
                        if credit < 1:
                            child.Remarks = f'{self.domain} 创建{child.account} 额度为0跳过'
                            continue

                    if is_Pause:
                        is_Pause = int(child.member.is_pause)
                        is_disable = int(child.member.is_disable)
                        if is_disable > 0 or is_Pause > 0:
                            child.Remarks = f'{self.domain} 创建{child.account} 状态为禁用或暂停跳过'
                            continue

                    result, remarks, Id, account = self.CreateAccountAuto(member_Id, child.account, config, company, '0')
                    child.Remarks = remarks
                    if result:
                        old_member_id = child.member_id
                        child.member_id = Id
                        accountTreeItem.updateMemberId(f'{self.domain}-{old_member_id}', f'{self.domain}-{Id}')
                        self.changedCreateAccountId.emit(f'{self.domain}-{old_member_id}', f'{self.domain}-{Id}', f'{self.domain}-{child.member_id}')
                        # if account != child.account:
                        #     child.member.nick_name = f'原{accountTreeItem.member.nick_name}'
                        #     child.nick_name = child.member.nick_name
                        child.account = account
                        child.setIsSys(True)
                        result, remarks = self.UpdateAccount(child)
                        child.Remarks = child.Remarks + ' ' + remarks
                        self.process_non_sys_accounts(Id, child, config)  # Recursively process child nodes
                    else:
                        child.Remarks = f'{self.domain} 创建{accountTreeItem.account} 失败'
                        if '新增下级功能已锁定，请在稍后再试' in remarks:
                            isSkip = True
                else:
                    child.Remarks = f'{self.domain} 创建{accountTreeItem.account} 失败,新增下级功能已锁定，请在稍后再试'
    def find_last_sys_account(self, accountTreeItem: AccountTreeItem):
        """
        递归向上查找，找到系统账户的最后一级
        """
        if accountTreeItem.parentItem is None or accountTreeItem.getIsSys() or \
                accountTreeItem.account == self.getAccount():
            return accountTreeItem
        return self.find_last_sys_account(accountTreeItem.parentItem)
    def _SynchronizeAccounts(self, accountTreeItem: AccountTreeItem, config: dict):
        if self.getState() not in [NotLoggedIn, LoggingOut, Logging]:
            print(f'同步账户{accountTreeItem.account}')
            ''''
            现在需要的参数 Member_Id 
            1 
            '''
            parentMemberId = ''
            parentAccountTreeItem = self.find_last_sys_account(accountTreeItem)
            if parentAccountTreeItem:
                print(f'{self.getAccount()} {parentAccountTreeItem.account} {(self.getAccount() == parentAccountTreeItem.account)}')
                if parentAccountTreeItem.account == self.getAccount():
                    parentMemberId = ''
                else:
                    parentMemberId = parentAccountTreeItem.member_id
                self.changedActiongMsg.emit(f"{self.getTopic()}同步{accountTreeItem.account}同步账户")
                self.process_non_sys_accounts(parentMemberId, parentAccountTreeItem, config)
                self.changedActiongMsg.emit(f"{self.getTopic()}同步{accountTreeItem.account}同步账户结束")
    def SynchronizeAccounts(self, accountTreeItem: AccountTreeItem, config: dict):
        self.SynchronizeAccountsExecutor.submit(self._SynchronizeAccounts, accountTreeItem, config)
    def GetCreateAccountIsShowCaptcha(self):
        url = f'{self.getUrl()}/account/GetCreateAccountIsShowCaptcha?_={Util.getTimeMs()}'
        response = self.get(url, allow_redirects=False)
        if response and response.status_code == 200:
            try:
                data = response.json()
                if data:
                    if 'Status' in data and data['Status'] == 1:
                        return data['Data'] == 1
                    else:
                        print(f'获取创建账户是否显示验证码失败{data}')
            except json.JSONDecodeError as e:
                print(e)
                print(f'获取创建账户是否显示验证码失败{response.text}')
        return False
    def GetCaptcha(self):
        AppId = ''
        Token = ''
        url = f'{self.getUrl()}/Member/GetCaptcha?_={Util.getTimeMs()}'
        response = self.get(url, allow_redirects=False)
        if response and response.status_code == 200:
            try:
                data = response.json()
                if data:
                    if 'Status' in data and data['Status'] == 1:
                        responseData = data['Data']
                        if 'AppId' in responseData and 'Token' in responseData:
                            AppId = responseData['AppId']
                            Token = responseData['Token']
                    else:
                        print(f'获取验证码失败{data}')
            except json.JSONDecodeError as e:
                print(e)
                print(f'获取验证码失败{response.text}')
        return AppId, Token
    def GetCaptchaImage(self, appId, token):
        url = f'https://f1.safelogin.cc/Captcha/GetCaptcha?AppId={appId}&Token={token}'
        response = requests.get(url)
        if response and response.status_code == 200:
            headers = response.headers
            contentType = headers.get('Content-Type')
            if contentType == 'image/jpeg':
                # name = f'{Util.generate_custom_unique_id()}captcha.jpg'
                # with open(name, 'wb') as f:
                #     f.write(response.content)
                #     print('图片保存成功')
                #     return name
                return response.content
            else:
                print('不是图片')
        return ''
    def GetMonthReport(self, link, member_id, level, account, period_month, is_view_from_account=''):
        url = f'{self.getUrl()}/{self.sessionId}/Report/GetMonthReport?level={level}&link={link}&' \
              f'period_month={period_month}&member_id={member_id}&account={account}&is_view_from_account={is_view_from_account}&_={Util.getTimeMs()}'
        response = self.get(url, allow_redirects=False)
        if response and response.status_code == 200:
            try:
                data = response.json()
                if data:
                    if 'Status' in data and data['Status'] == 1:
                        return data['Data']
                    else:
                        print(f'获取月报失败{data}')
            except json.JSONDecodeError as e:
                print(e)
                print(f'获取月报失败{response.text}')
            except requests.exceptions.JSONDecodeError as e:
                print(e)
                print(f'获取月报失败{response.text}')
        return None
    def accountTreeItemGetMonthReportAuto(self, accountTreeItem: AccountTreeItem, selected_month):
        if accountTreeItem:
            if accountTreeItem.getIsSys():
                data = self.GetMonthReport('month', accountTreeItem.member_id, accountTreeItem.member_level,
                                                    accountTreeItem.account, selected_month)
                if data:
                    Total = data['Total']
                    accountTreeItem.MemberMonthReport.update_from_json(Total)
                self.changedActiongMsg.emit(f"{self.getTopic()}读取{accountTreeItem.account}月报表")
    def process_GetMonthReportAuto(self, accountTreeItem: AccountTreeItem, selected_month):
        #是否跳过系统账户
        for child in accountTreeItem.childItems:
            if child.getIsSys():
                self.accountTreeItemGetMonthReportAuto(child,selected_month)
                print(f'{child.MemberMonthReport.getHigherLevelContributionMoney()} {type(child.MemberMonthReport.getHigherLevelContributionMoney())}')
                if child.MemberMonthReport.getHigherLevelContributionMoney() > 0:
                    self.process_GetMonthReportAuto(child, selected_month)
    def _GetMonthReportAuto(self, accountTreeItem: AccountTreeItem, selected_month):
        if accountTreeItem:
            if accountTreeItem.getIsSys():
                self.accountTreeItemGetMonthReportAuto(accountTreeItem, selected_month)
                self.process_GetMonthReportAuto(accountTreeItem, selected_month)
                self.changedActiongMsg.emit(f"{self.getTopic()}读取月报表完成")
    def GetMonthReportAuto(self, accountTreeItem: AccountTreeItem, selected_month):
        if accountTreeItem:
            self.GetMonthReportAutoExecutor.submit(self._GetMonthReportAuto, accountTreeItem, selected_month)
    def sss(self,accountTreeItem: AccountTreeItem, accountTreeItemData: dict):
        if accountTreeItem and accountTreeItemData:
            for child in accountTreeItem.childItems:
                #tempAccount = child.account.replace('Za', '')
                tempAccount = child.account[1:]
                if tempAccount in accountTreeItemData:
                    targetAccountTreeItem: AccountTreeItem = accountTreeItemData[tempAccount]
                    data = {}
                    member = {}
                    member['member_id'] = child.member_id
                    member['account'] = Util.rsa_encrypt(child.account, self.publickey, self.exponent)
                    disable = 0
                    is_disable = int(targetAccountTreeItem.member.is_disable)
                    is_pause = int(targetAccountTreeItem.member.is_pause)
                    if is_disable > 0 and is_pause > 0:
                        disable = 1
                    elif is_disable > 0 or is_pause > 0:
                        disable = 2
                    member['is_disable'] = str(disable)
                    member['login_pwd'] = ''
                    member['email'] = targetAccountTreeItem.member.email
                    member['nick_name'] = targetAccountTreeItem.member.nick_name
                    member['contact_phone'] = targetAccountTreeItem.member.contact_phone
                    member['parent_hold_rate'] = str(int(targetAccountTreeItem.member.parent_hold_rate))
                    member['credit'] = str(targetAccountTreeItem.member.credit)
                    member['self_hold_rate'] = str(int(targetAccountTreeItem.member.self_hold_rate))
                    member['company_id'] = targetAccountTreeItem.member.company_id

                    password = ''
                    odds = []
                    for odd in targetAccountTreeItem.getOdds():
                        oddsItem = {}
                        oddsItem['dict_no_type_id'] = odd.dict_no_type_id
                        one_bet_limit, one_item_limit = Util.buildeLimit(odd.dict_no_type_id)
                        oddsItem['return_water'] = odd.parent_return_water_rate
                        oddsItem['one_bet_limit'] = one_bet_limit
                        oddsItem['one_item_limit'] = one_item_limit
                        # oddsItem['one_bet_limit'] = str(int(odd.one_bet_limit))

                        dict_no_type_id = odd.dict_no_type_id
                        # if dict_no_type_id == '3' or dict_no_type_id == 3:
                        #     oddsItem['one_item_limit'] = '90000'
                        # else:
                        #     oddsItem['one_item_limit'] = str(int(odd.one_item_limit))
                        bet_limit_ = f'bet_limit_{dict_no_type_id - 1}'
                        item_limit_ = f'item_limit_{dict_no_type_id - 1}'
                        member[bet_limit_] = one_bet_limit
                        member[item_limit_] = one_item_limit
                        # member[bet_limit_] = str(int(odd.one_bet_limit))
                        # member[bet_limit_] = '1000'
                        # member[item_limit_] = str(int(odd.one_item_limit))
                        odds.append(oddsItem)
                    data['member'] = member
                    data['password'] = password
                    data['odds'] = odds
                    self.UpadateAccountData(child.member_id, {'data': json.dumps(data)})
                self.sss(child, accountTreeItemData)
    def _synchronizationParameters(self, accountTreeItem: AccountTreeItem,targetAccountTreeItem: AccountTreeItem):
        if accountTreeItem and targetAccountTreeItem:
            accountTreeItemData = targetAccountTreeItem.gather_all_items()
            print(accountTreeItemData)
            #
            self.sss(accountTreeItem, accountTreeItemData)
            print('更新账户信息结束')
    def synchronizationParameters(self, accountTreeItem: AccountTreeItem,targetAccountTreeItem: AccountTreeItem):
        if accountTreeItem and targetAccountTreeItem:
            self.synchronizationParametersExecutor.submit(self._synchronizationParameters, accountTreeItem,targetAccountTreeItem)
    def _updatePasswordAction(self, accountTreeItem: AccountTreeItem, password: str):
        if accountTreeItem:
            for child in accountTreeItem.childItems:
                targetAccountTreeItem: AccountTreeItem = child
                data = {}
                member = {}
                member['member_id'] = child.member_id
                member['account'] = Util.rsa_encrypt(child.account, self.publickey, self.exponent)
                disable = 0
                is_disable = int(targetAccountTreeItem.member.is_disable)
                is_pause = int(targetAccountTreeItem.member.is_pause)
                if is_disable > 0 and is_pause > 0:
                    disable = 1
                elif is_disable > 0 or is_pause > 0:
                    disable = 2
                member['is_disable'] = str(disable)
                member['login_pwd'] = Util.rsa_encrypt(password, self.publickey, self.exponent)
                member['email'] = targetAccountTreeItem.member.email
                member['nick_name'] = targetAccountTreeItem.member.nick_name
                member['contact_phone'] = targetAccountTreeItem.member.contact_phone
                member['parent_hold_rate'] = str(int(targetAccountTreeItem.member.parent_hold_rate))
                member['credit'] = str(targetAccountTreeItem.member.credit)
                member['self_hold_rate'] = str(int(targetAccountTreeItem.member.self_hold_rate))
                member['company_id'] = targetAccountTreeItem.member.company_id
                odds = []
                for odd in targetAccountTreeItem.getOdds():
                    oddsItem = {}
                    oddsItem['dict_no_type_id'] = odd.dict_no_type_id
                    #one_bet_limit, one_item_limit = Util.buildeLimit(odd.dict_no_type_id)
                    one_bet_limit = odd.one_bet_limit
                    one_item_limit = odd.one_item_limit
                    if odd.dict_no_type_id == '12' or odd.dict_no_type_id == 12:
                        one_bet_limit = '2000'
                        one_item_limit = '10000'
                    oddsItem['return_water'] = odd.parent_return_water_rate
                    oddsItem['one_bet_limit'] = one_bet_limit
                    oddsItem['one_item_limit'] = one_item_limit
                    # oddsItem['one_bet_limit'] = str(int(odd.one_bet_limit))

                    dict_no_type_id = odd.dict_no_type_id
                    # if dict_no_type_id == '3' or dict_no_type_id == 3:
                    #     oddsItem['one_item_limit'] = '90000'
                    # else:
                    #     oddsItem['one_item_limit'] = str(int(odd.one_item_limit))
                    bet_limit_ = f'bet_limit_{dict_no_type_id - 1}'
                    item_limit_ = f'item_limit_{dict_no_type_id - 1}'
                    member[bet_limit_] = one_bet_limit
                    member[item_limit_] = one_item_limit
                    # member[bet_limit_] = str(int(odd.one_bet_limit))
                    # member[bet_limit_] = '1000'
                    # member[item_limit_] = str(int(odd.one_item_limit))
                    odds.append(oddsItem)
                data['member'] = member
                data['password'] = ''
                data['odds'] = odds
                self.UpadateAccountData(child.member_id, {'data': json.dumps(data)})
                self._updatePasswordAction(child, password)
    def _UpdatePassword(self, accountTreeItem: AccountTreeItem, password: str):
        if accountTreeItem:
            self._updatePasswordAction(accountTreeItem, password)
            self.setLastMessage('更新密码结束')
            print('更新密码结束')
    def UpdatePassword(self,accountTreeItem: AccountTreeItem,password: str):
        if accountTreeItem:
            self.upadatePasswordExecutor.submit(self._UpdatePassword, accountTreeItem, password)

class SiteManager(QObject):

    def __init__(self):
        super.__init__()

    @staticmethod
    def Manager(account: str, password: str, url: str, sitetype: str):
        if account != '' and password != '' and url != '':
            if sitetype == 'JiangWang':
                fenghuang = FengHuang(account, password, url)
                return fenghuang
            elif sitetype == 'JiangWang1':
                fengHuang1 = FengHuang1(account, password, url)
                return fengHuang1
            elif sitetype == 'JiangYing':
                return None
            elif sitetype == 'JiangChong':
                return None
        return None
