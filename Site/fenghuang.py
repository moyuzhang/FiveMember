import base64
import json
import re
import threading
import urllib.parse
from collections import deque
from concurrent.futures import ThreadPoolExecutor, as_completed
import requests
import time as time1

from services import CaptchaSolver
from common import AccountTreeItem, Member, MemberLevel
from common import get_event_bus, emit, AppEvents  # 事件总线
from common import SiteStateMachine  # 站点状态机
from utils import Util, get_logger, get_monitor, get_counter, measure
from utils import CircuitBreaker, CircuitBreakerConfig, CircuitOpenError
from utils import retry, RetryConfig, BackoffStrategy, RetryError  # 重试机制
from .base import (
    FictionalSite, SyncStatus, NotLoggedIn, Logging, LoginSucceeded, Free, LoggingOut
)

# 性能配置
SIGNAL_BATCH_SIZE = 20  # 每多少个账户发送一次进度信号
SYNC_SIGNAL_INTERVAL = 5  # 同步时每多少个账户更新一次状态栏

# 日志器
logger = get_logger('site.fenghuang')

# 性能监控
monitor = get_monitor()
counter = get_counter()

# 熔断器配置
_breaker_config = CircuitBreakerConfig(
    failure_threshold=5,      # 5次失败后熔断
    success_threshold=2,      # 2次成功后恢复
    timeout=30.0,             # 30秒后尝试恢复
    window_size=10,           # 滑动窗口大小
    failure_rate_threshold=0.5  # 50%失败率触发熔断
)


class FengHuang(FictionalSite):

    def __init__(self, account, password, url):
        super().__init__(account, password, url, 'JiangWang')
        self.period_no: str = ''
        self.fastest_url = None
        self.lock = threading.Lock()  # 锁，用于线程间同步
        # 递归获取相关
        self._stop_recursive_fetch = False
        self._all_accounts = {}  # member_id -> account_info
        self.RecursiveFetchExecutor = ThreadPoolExecutor(max_workers=1)
        # 登录账户信息
        self.member_id = None
        self.member_level = None
        self.oddsItems = []  # 存储 odds 数据
        # 熔断器 - 每个站点实例独立
        self._circuit_breaker = CircuitBreaker(
            name=f"site_{account}",
            config=_breaker_config,
            on_state_change=self._on_circuit_state_change
        )
        # 站点状态机 - 管理登录状态流转
        self._state_machine = SiteStateMachine(f"site_{account}")
        self._setup_state_machine_callbacks()

    def _on_circuit_state_change(self, old_state, new_state):
        """熔断器状态变更回调"""
        from utils import CircuitState
        if new_state == CircuitState.OPEN:
            self.setLastMessage(f"网络异常，暂停请求 {self._circuit_breaker.config.timeout}秒")
            logger.warning(f"[{self.getTopic()}] 熔断器开启")
        elif new_state == CircuitState.HALF_OPEN:
            self.setLastMessage("正在尝试恢复连接...")
            logger.info(f"[{self.getTopic()}] 熔断器半开，测试恢复")
        elif new_state == CircuitState.CLOSED:
            self.setLastMessage("连接已恢复")
            logger.info(f"[{self.getTopic()}] 熔断器关闭，恢复正常")

    def _setup_state_machine_callbacks(self):
        """设置状态机回调"""
        State = SiteStateMachine.State

        @self._state_machine.on_enter(State.LOGGED_IN)
        def on_logged_in():
            logger.info(f"[{self.getTopic()}] 状态机: 进入已登录状态")

        @self._state_machine.on_enter(State.SYNCING)
        def on_syncing():
            logger.info(f"[{self.getTopic()}] 状态机: 进入同步中状态")

        @self._state_machine.on_enter(State.ERROR)
        def on_error():
            logger.warning(f"[{self.getTopic()}] 状态机: 进入错误状态")
            emit(AppEvents.ERROR_OCCURRED, {
                'site': self.getTopic(),
                'state': 'error',
                'message': self._LastMessage
            })

        @self._state_machine.on_change
        def on_state_change(old_state, new_state):
            logger.debug(f"[{self.getTopic()}] 状态机: {old_state.value} -> {new_state.value}")
            # 发送状态变更事件
            emit(AppEvents.SITE_STATE_CHANGED, {
                'site': self.getTopic(),
                'old_state': old_state.value,
                'new_state': new_state.value
            })

    def get(self, url, timeout=(10.05, 10), max_retries=5, isSetSate=True, **kwargs):
        """
        GET 请求，带指数退避重试和熔断器保护

        Args:
            url: 请求URL
            timeout: 超时配置 (connect, read)
            max_retries: 最大重试次数
            isSetSate: 失败时是否设置状态为未登录
        """
        # 检查熔断器状态
        if not self._circuit_breaker.allow_request():
            remaining = self._circuit_breaker.get_remaining_timeout()
            logger.warning(f"[{self.getTopic()}] 熔断中，剩余 {remaining:.1f}秒")
            return None

        start_time = time1.perf_counter()
        for attempt in range(max_retries):
            try:
                response = self.Session.get(url, timeout=timeout, **kwargs)
                # 记录成功请求
                elapsed = time1.perf_counter() - start_time
                monitor.record('http_get', elapsed)
                counter.success('http_request')
                self._circuit_breaker.record_success()  # 熔断器记录成功
                return self.checkResponse(response)
            except requests.exceptions.RequestException as e:
                # 判断是否可重试
                is_retryable = isinstance(e, (
                    requests.exceptions.ConnectionError,
                    requests.exceptions.Timeout,
                    requests.exceptions.ChunkedEncodingError
                ))

                if is_retryable and attempt < max_retries - 1:
                    # 指数退避: 1s, 2s, 4s, ...
                    backoff = min(2 ** attempt, 30)
                    logger.warning(
                        f"[{self.getTopic()}] 请求错误，{backoff}秒后重试 "
                        f"(尝试 {attempt + 1}/{max_retries}): {e}"
                    )
                    time1.sleep(backoff)
                else:
                    # 记录失败请求
                    elapsed = time1.perf_counter() - start_time
                    monitor.record('http_get', elapsed, error=True)
                    counter.failure('http_request')
                    self._circuit_breaker.record_failure()  # 熔断器记录失败
                    logger.error(f"[{self.getTopic()}] 请求最终失败: {e}")
                    break

        if isSetSate:
            self.setState(NotLoggedIn)
        # 记录超时/失败
        elapsed = time1.perf_counter() - start_time
        monitor.record('http_get_failed', elapsed)
        return None

    def post(self, url, data=None, json=None, timeout=(30.05, 30), max_retries=3, **kwargs):
        """
        POST 请求，带指数退避重试和熔断器保护

        Args:
            url: 请求URL
            data: 表单数据
            json: JSON数据
            timeout: 超时配置 (connect, read)
            max_retries: 最大重试次数
        """
        # 检查熔断器状态
        if not self._circuit_breaker.allow_request():
            remaining = self._circuit_breaker.get_remaining_timeout()
            logger.warning(f"[{self.getTopic()}] 熔断中，剩余 {remaining:.1f}秒")
            return None

        start_time = time1.perf_counter()
        for attempt in range(max_retries):
            try:
                response = self.Session.post(url, data=data, json=json, timeout=timeout, **kwargs)
                response = self.checkResponse(response)
                # 记录成功请求
                elapsed = time1.perf_counter() - start_time
                monitor.record('http_post', elapsed)
                counter.success('http_post')
                self._circuit_breaker.record_success()  # 熔断器记录成功
                if response and response.status_code == 302:
                    pass
                return response
            except requests.exceptions.RequestException as e:
                # 判断是否可重试
                is_retryable = isinstance(e, (
                    requests.exceptions.ConnectionError,
                    requests.exceptions.Timeout,
                    requests.exceptions.ChunkedEncodingError
                ))

                if is_retryable and attempt < max_retries - 1:
                    backoff = min(2 ** attempt, 30)
                    logger.warning(
                        f"[{self.getTopic()}] POST请求错误，{backoff}秒后重试 "
                        f"(尝试 {attempt + 1}/{max_retries}): {e}"
                    )
                    time1.sleep(backoff)
                else:
                    # 记录失败请求
                    elapsed = time1.perf_counter() - start_time
                    monitor.record('http_post', elapsed, error=True)
                    counter.failure('http_post')
                    self._circuit_breaker.record_failure()  # 熔断器记录失败
                    logger.error(f"[{self.getTopic()}] POST请求最终失败: {e}")
                    break

        if self.state == Free:
            self.setState(NotLoggedIn)
        # 记录超时/失败
        elapsed = time1.perf_counter() - start_time
        monitor.record('http_post_failed', elapsed)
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
            logger.error(f"[{self.getTopic()}] 502错误: {response.url}")
        elif response and response.status_code == 301:
            location = response.headers['Location']
            url = urllib.parse.urlparse(location).netloc
            #self.url = 'https://' + url
            #self.setLastMessage('选定路线：{0}'.format(self.url))
            return self.get(location)
        elif response and response.status_code == 302:
            location = response.headers.get('Location', '')
            logger.debug(f'[{self.getTopic()}] 302重定向: {location}')
            if "/App/ClearSession?errMsg" in location:
                logger.warning(f'[{self.getTopic()}] 检测到ClearSession，会话已失效')
                self.setState(NotLoggedIn)
                self.setLastMessage("在别的地方登陆")
                return None
            if "/Member/Login" in location or "/member/login" in location:
                parsed = urllib.parse.urlparse(location)
                self.url = f'{parsed.scheme}://{parsed.netloc}'
                logger.warning(f'[{self.getTopic()}] 重定向到登录页，会话已失效，新线路: {self.url}')
                self.setState(NotLoggedIn)
                self.setLastMessage(f"会话已过期，新线路: {self.url}")
                return None
            if '/Member/Agreement' in location or '/member/agreement' in location:
                url = self.url + location
                logger.debug(f'[{self.getTopic()}] 重定向到协议页面: {url}')
                return self.get(url)
            else:
                url = urllib.parse.urlparse(location).netloc
                logger.debug(f'[{self.getTopic()}] 302其他重定向: {location}')
                #self.url = 'https://' + url
                #self.setLastMessage('选定路线：{0}'.format(self.url))
                #return self.get(location)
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

        优化:
        1. 使用 Event 替代轮询，避免 CPU 空转
        2. 使用线程池替代原始线程
        3. 添加超时机制防止永久等待
        """
        _start = time1.perf_counter()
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

        logger.debug(f"测试的 URL 列表: {urls}")
        start_time = time1.time()

        # 使用 Event 替代轮询
        found_event = threading.Event()
        self.fastest_url = None

        def worker(url):
            """测试单个 URL"""
            if found_event.is_set():
                return  # 已找到最快线路，跳过

            result = self._testDomain(url)
            if result and not found_event.is_set():
                with self.lock:
                    if self.fastest_url is None:
                        self.fastest_url = result
                        found_event.set()  # 通知其他线程停止
                        logger.info(f"找到最快线路: {result['url']}，响应时间: {result['elapsed']:.2f}秒")

        # 使用线程池执行
        with ThreadPoolExecutor(max_workers=len(urls)) as executor:
            futures = [executor.submit(worker, url) for url in urls]

            # 等待找到结果或超时（15秒）
            found_event.wait(timeout=15)

        elapsed = time1.time() - start_time
        logger.debug(f"线路测试用时: {elapsed:.2f}秒")

        # 记录性能指标
        monitor.record('test_url', time1.perf_counter() - _start)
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
                        self._state_machine.trigger("login_success")  # 状态机: 登录成功
                        self.setLastMessage('登录成功')
                        # 发送登录成功事件
                        emit(AppEvents.SITE_LOGIN_SUCCESS, {
                            'site': self.getTopic(),
                            'account': self.account,
                            'member_id': self.member_id,
                            'member_level': self.member_level
                        })
                        counter.success('login')
                        # 根据账户等级获取 odds 数据
                        self._fetchOddsData()
                        self._GetAccountList()
                        return True
        elif response and response.status_code == 302:
            response = self.Session.get(response.headers['Location'])
            if response.status_code == 200:
                domain = response.url.replace(response.request.path_url, '')
                logger.debug(f"新域名: {domain}")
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
            logger.debug(f'period_no: {self.period_no}')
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
            logger.debug(f'AcceptAgreement响应: {response.text}')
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
                        # 保存登录账户信息
                        loginData = responseData.get('Data', {})
                        self.member_id = loginData.get('member_id')
                        self.member_level = loginData.get('member_level')
                        self.setLastMessage("校验账户成功")
                        return True
            except json.JSONDecodeError as e:
                logger.error(f'[{self.getTopic()}] 登录响应解析失败: {response.text}')
                self.setState(NotLoggedIn)
                self.setLastMessage("登录失败")
            except Exception as e:
                logger.error(f'[{self.getTopic()}] 登录异常: {e}')
                self.setLastMessage(str(e))
        return False

    def _memberLogin(self):
        url = "{0}/Member/Login?_={1}".format(self.url, Util.getTimeMs())
        response = self.get(url, allow_redirects=False)
        return self.checkPublickey(response)

    def _GetSettingFixData(self):
        """总监号获取 odds 数据"""
        url = '{0}/{1}/Setting/GetSettingFixData?type=handicap&_={2}'.format(
            self.url, self.sessionId, Util.getTimeMs())
        try:
            response = self.get(url, allow_redirects=False)
            if response and response.status_code == 200:
                data = response.json()
                if data.get('Status') == 1:
                    self.oddsItems = data.get('Data', {}).get('dt', [])
                    logger.info(f'[{self.getTopic()}] 总监号获取 odds 成功, 共 {len(self.oddsItems)} 项')
                    return True
        except Exception as e:
            logger.error(f'[{self.getTopic()}] _GetSettingFixData 失败: {e}')
        return False

    def _RetriveSelfAccount(self):
        """非总监号获取 odds 数据"""
        url = '{0}/{1}/Account/RetriveSelfAccount?_={2}'.format(
            self.url, self.sessionId, Util.getTimeMs())
        try:
            response = self.get(url, allow_redirects=False)
            if response and response.status_code == 200:
                data = response.json()
                if data.get('Status') == 1:
                    self.oddsItems = data.get('Data', {}).get('Setting', [])
                    logger.info(f'[{self.getTopic()}] 非总监号获取 odds 成功, 共 {len(self.oddsItems)} 项')
                    return True
        except Exception as e:
            logger.error(f'[{self.getTopic()}] _RetriveSelfAccount 失败: {e}')
        return False

    def _fetchOddsData(self):
        """根据账户等级获取 odds 数据"""
        logger.debug(f'[{self.getTopic()}] member_level={self.member_level}')
        if self.member_level == MemberLevel.DIRECTOR:
            return self._GetSettingFixData()
        else:
            return self._RetriveSelfAccount()

    def _getCompanyUrl(self):
        try:
            self.setState(Logging)
            self._state_machine.trigger("start_login")  # 状态机: 开始登录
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
        except Exception as e:
            pass
        return False

    def _login(self):
        with measure('login'):
            if self._getCompanyUrl() == False:
                self.setState(NotLoggedIn)
                self._state_machine.trigger("login_error")  # 状态机: 登录失败
                # 发送登录失败事件
                emit(AppEvents.SITE_LOGIN_FAILED, {
                    'site': self.getTopic(),
                    'account': self.account,
                    'reason': self._LastMessage
                })
                counter.failure('login')

    def login(self):
        if self.state == NotLoggedIn:
            self.loginExecutor.submit(self._login)

    def _logout(self):
        pass

    def outLogin(self):
        pass

    def _RetriveAccount(self, Member_Id: str = ''):
        """
        获取账户详情 - 使用重试机制
        """
        if Member_Id == '':
            return {'Member': [], 'Odds': [], 'Company': []}

        # 配置重试策略
        retry_config = RetryConfig(
            max_attempts=5,
            base_delay=1.0,
            backoff=BackoffStrategy.EXPONENTIAL,
            max_delay=30.0,
            retryable_exceptions=(requests.exceptions.RequestException, json.JSONDecodeError)
        )

        @retry(config=retry_config)
        def _fetch():
            url = '{0}/{1}/Account/RetriveAccount?Member_Id={2}&m=memberadmin&_={3}'.format(
                self.url, self.sessionId, Member_Id, Util.getTimeMs())
            response = self.get(url, allow_redirects=False)
            if response is None:
                raise requests.exceptions.RequestException("请求失败")
            data = response.json()
            if data.get('Status') != 1:
                logger.warning(f'[{self.getTopic()}] _RetriveAccount 状态码: {data.get("Status")}')
                raise RetryError(f"状态码错误: {data.get('Status')}")
            return data['Data']

        try:
            return _fetch()
        except RetryError as e:
            logger.error(f'[{self.getTopic()}] _RetriveAccount {Member_Id} 重试失败: {e}')
            return None
        except Exception as e:
            logger.error(f'[{self.getTopic()}] _RetriveAccount {Member_Id} 异常: {e}')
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
                    # 根账户使用 oddsItems
                    if Member_Id == '' and self.oddsItems:
                        temp['Odds'] = self.oddsItems
                    else:
                        temp['Odds'] = Data['Odds']
                    temp['Company'] = Data['Company']
                    temp['isAouto'] = isAouto
                    self.changedAccountData.emit(temp)
                    return temp
                logger.warning(f'[{self.getTopic()}] 同步数据失败, 状态码: {Status}')
            except Exception as e:
                logger.error(f'[{self.getTopic()}] 同步账户信息失败: {e}')
        logger.debug(f'[{self.getTopic()}] 读取账户信息 {Member_Id}')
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
        _start = time1.perf_counter()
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
                        logger.warning(f'[{self.getTopic()}] 创建账户失败: {data}')
                        remarks = json.dumps(data)
            except json.JSONDecodeError as e:
                remarks = response.text
        # 记录创建账户性能
        monitor.record('create_account', time1.perf_counter() - _start, error=not result)
        if result:
            counter.success('create_account')
        else:
            counter.failure('create_account')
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
                                logger.warning(f'[{self.getTopic()}] 创建账户失败: {data}')
                    except json.JSONDecodeError as e:
                        text = response.text
                        if '此帐号已被占用，请更换帐号！' in text:
                            remarks = '此帐号已被占用，请更换帐号！'
                            break
                        elif '验证码错误' in text:
                            continue
                        logger.warning(f'[{self.getTopic()}] 创建账户响应异常: {response.text}')
                    except requests.exceptions.JSONDecodeError as e:
                        logger.warning(f'[{self.getTopic()}] 创建账户 {account} 响应: {response.text}')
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
                                account = memberInfo['account']
                                if account == searchaccount:
                                    return True
                        else:
                            return False
                    else:
                        logger.warning(f'[{self.getTopic()}] 搜索账户失败: {searchaccount}')
                        return True
        except requests.exceptions.JSONDecodeError as e:
            logger.error(f'[{self.getTopic()}] 搜索账户异常: {searchaccount}')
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
                        logger.warning(f'[{self.getTopic()}] 更新账户失败: {responseData}')
            except requests.exceptions.JSONDecodeError as e:
                logger.error(f'[{self.getTopic()}] 更新账户 {run_id} 失败: {response.text if response else "无响应"}')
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
                    oddsItem['return_water'] = odd.parent_return_water_rate
                    oddsItem['one_bet_limit'] = odd.one_bet_limit
                    oddsItem['one_item_limit'] = odd.one_item_limit

                    dict_no_type_id = odd.dict_no_type_id
                    bet_limit_ = f'bet_limit_{dict_no_type_id - 1}'
                    item_limit_ = f'item_limit_{dict_no_type_id - 1}'
                    member[bet_limit_] = one_bet_limit
                    member[item_limit_] = one_item_limit
                    odds.append(oddsItem)
                data['member'] = member
                data['password'] = password
                data['odds'] = odds
                remarks, result = self.UpadateAccountData(accountTreeItem.member_id, {'data': json.dumps(data)})
                return result, remarks
        except Exception as e:
            logger.error(f'[{self.getTopic()}] 更新账户失败: {e}')
            if accountTreeItem:
                accountTreeItem.Remarks = f'{self.domain} 更新账户失败{e}'

    def process_non_sys_accounts(self, member_Id, accountTreeItem: AccountTreeItem, config: dict):
        #是否跳过系统账户
        isSkip = False
        for child in accountTreeItem.childItems:
            if child.getIsSys() is False:
                logger.debug(f'[{self.getTopic()}] 同步账户 {child.account} (ID:{child.actionId})')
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

    # ==================== 新的清晰同步流程 ====================

    def _collect_pending_accounts(self, accountTreeItem: AccountTreeItem, pending_list: list):
        """
        Step 1: 收集所有待同步的非系统账户
        返回扁平化的账户列表，便于追踪进度
        """
        for child in accountTreeItem.childItems:
            if child.getIsSys() is False:
                pending_list.append({
                    'account': child,
                    'parent': accountTreeItem,
                    'parent_member_id': accountTreeItem.member_id if accountTreeItem.account != self.getAccount() else ''
                })
                # 递归收集子节点的待同步账户
                self._collect_pending_accounts(child, pending_list)

    def _should_skip_account(self, account: AccountTreeItem, config: dict) -> tuple:
        """
        Step 2: 检查账户是否应该跳过
        返回: (是否跳过, 跳过原因)
        """
        is_Pause = config.get('is_Pause', False)
        is_Balance = config.get('is_Balance', False)

        # 检查额度
        if is_Balance and account.member:
            credit = account.member.credit
            if credit < 1:
                return True, f'额度为0'

        # 检查暂停/禁用状态
        if is_Pause and account.member:
            is_pause = int(account.member.is_pause)
            is_disable = int(account.member.is_disable)
            if is_disable > 0 or is_pause > 0:
                return True, f'状态为禁用或暂停'

        return False, ''

    def _sync_single_account(self, item: dict, config: dict, index: int, total: int) -> tuple:
        """
        Step 3: 同步单个账户
        返回: (成功, 跳过, 消息)
        """
        account = item['account']
        parent = item['parent']
        parent_member_id = item['parent_member_id']

        # 检查是否跳过
        should_skip, skip_reason = self._should_skip_account(account, config)
        if should_skip:
            account.Remarks = f'{self.domain} {account.account} {skip_reason}，跳过'
            self.syncProgress.emit(index, total, account.account, SyncStatus.SKIPPED, skip_reason)
            return False, True, skip_reason

        # 发送创建中状态
        self.syncProgress.emit(index, total, account.account, SyncStatus.CREATING, '创建账户中...')

        # 创建账户
        company = '1' if account.member_level in [5, '5'] else '0'
        result, remarks, new_id, new_account = self.CreateAccountAuto(
            parent_member_id, account.account, config, company, '0'
        )

        if not result:
            account.Remarks = f'{self.domain} 创建{account.account}失败: {remarks}'
            self.syncProgress.emit(index, total, account.account, SyncStatus.FAILED, remarks)
            return False, False, remarks

        # 更新账户信息
        old_member_id = account.member_id
        account.member_id = new_id
        account.account = new_account
        account.setIsSys(True)

        # 更新 member_id 映射
        parent.updateMemberId(f'{self.domain}-{old_member_id}', f'{self.domain}-{new_id}')
        self.changedCreateAccountId.emit(
            f'{self.domain}-{old_member_id}',
            f'{self.domain}-{new_id}',
            f'{self.domain}-{account.member_id}'
        )

        # 发送更新中状态
        self.syncProgress.emit(index, total, account.account, SyncStatus.UPDATING, '更新参数中...')

        # 更新账户参数
        update_result, update_remarks = self.UpdateAccount(account)
        account.Remarks = f'{remarks} {update_remarks}'

        if update_result:
            self.syncProgress.emit(index, total, account.account, SyncStatus.SUCCESS, '同步成功')
            return True, False, '同步成功'
        else:
            self.syncProgress.emit(index, total, account.account, SyncStatus.FAILED, f'更新失败: {update_remarks}')
            return False, False, update_remarks

    def _SynchronizeAccounts(self, accountTreeItem: AccountTreeItem, config: dict):
        """
        重构后的同步流程 - 清晰的步骤
        """
        _sync_start = time1.perf_counter()
        if self.getState() in [NotLoggedIn, LoggingOut, Logging]:
            self.changedActiongMsg.emit(f"{self.getTopic()} 未登录，无法同步")
            return

        logger.info(f'[{self.getTopic()}] 开始同步账户: {accountTreeItem.account}')

        # Step 1: 找到起始同步点
        startAccountTreeItem = self.find_last_sys_account(accountTreeItem)
        if not startAccountTreeItem:
            self.changedActiongMsg.emit(f"{self.getTopic()} 找不到起始同步点")
            return

        # Step 2: 收集所有待同步账户
        pending_accounts = []
        self._collect_pending_accounts(startAccountTreeItem, pending_accounts)

        total = len(pending_accounts)
        if total == 0:
            self.changedActiongMsg.emit(f"{self.getTopic()} 没有需要同步的账户")
            self.syncCompleted.emit(0, 0, 0)
            return

        # Step 3: 发送开始信号
        self._state_machine.trigger("start_sync")  # 状态机: 开始同步
        self.syncStarted.emit(total)
        self.changedActiongMsg.emit(f"{self.getTopic()} 开始同步 {total} 个账户")
        logger.info(f'[{self.getTopic()}] 待同步账户数: {total}')

        # Step 4: 逐个同步
        success_count = 0
        failed_count = 0
        skipped_count = 0
        is_locked = False  # 是否被锁定

        for index, item in enumerate(pending_accounts, 1):
            account = item['account']

            # 如果被锁定，跳过剩余账户
            if is_locked:
                account.Remarks = f'{self.domain} 新增下级功能已锁定，跳过'
                # 批量跳过时减少信号发送
                if index % SYNC_SIGNAL_INTERVAL == 0 or index == total:
                    self.syncProgress.emit(index, total, account.account, SyncStatus.SKIPPED, '功能已锁定')
                skipped_count += 1
                continue

            # 同步单个账户
            success, skipped, message = self._sync_single_account(item, config, index, total)

            if success:
                success_count += 1
            elif skipped:
                skipped_count += 1
            else:
                failed_count += 1
                # 检查是否被锁定
                if '新增下级功能已锁定' in message:
                    is_locked = True

            # 批量更新状态栏消息（每 SYNC_SIGNAL_INTERVAL 个或最后一个）
            if index % SYNC_SIGNAL_INTERVAL == 0 or index == total:
                self.changedActiongMsg.emit(
                    f"{self.getTopic()} 同步进度: {index}/{total} "
                    f"(成功:{success_count} 失败:{failed_count} 跳过:{skipped_count})"
                )

        # Step 5: 发送完成信号
        self._state_machine.trigger("sync_complete")  # 状态机: 同步完成
        self.syncCompleted.emit(success_count, failed_count, skipped_count)
        self.changedActiongMsg.emit(
            f"{self.getTopic()} 同步完成! 成功:{success_count} 失败:{failed_count} 跳过:{skipped_count}"
        )
        logger.info(f'[{self.getTopic()}] 同步完成 - 成功:{success_count} 失败:{failed_count} 跳过:{skipped_count}')

        # 发送同步完成事件
        emit(AppEvents.SYNC_COMPLETED, {
            'site': self.getTopic(),
            'success': success_count,
            'failed': failed_count,
            'skipped': skipped_count,
            'total': total,
            'duration': time1.perf_counter() - _sync_start
        })

        # 记录同步性能
        monitor.record('sync_accounts', time1.perf_counter() - _sync_start)

    def SynchronizeAccounts(self, accountTreeItem: AccountTreeItem, config: dict):
        """同步账户入口 - 在线程池中执行"""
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
                        logger.warning(f'[{self.getTopic()}] 获取创建账户是否显示验证码失败: {data}')
            except json.JSONDecodeError as e:
                logger.error(f'[{self.getTopic()}] 获取创建账户是否显示验证码异常: {e}')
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
                        logger.warning(f'[{self.getTopic()}] 获取验证码失败: {data}')
            except json.JSONDecodeError as e:
                logger.error(f'[{self.getTopic()}] 获取验证码异常: {e}')
        return AppId, Token

    def GetCaptchaImage(self, appId, token):
        url = f'https://f1.safelogin.cc/Captcha/GetCaptcha?AppId={appId}&Token={token}'
        response = requests.get(url)
        if response and response.status_code == 200:
            headers = response.headers
            contentType = headers.get('Content-Type')
            if contentType == 'image/jpeg':
                return response.content
            else:
                logger.warning(f'[{self.getTopic()}] 验证码响应不是图片')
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
                        logger.warning(f'[{self.getTopic()}] 获取月报失败: {data}')
            except (json.JSONDecodeError, requests.exceptions.JSONDecodeError) as e:
                logger.error(f'[{self.getTopic()}] 获取月报异常: {e}')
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
                self.accountTreeItemGetMonthReportAuto(child, selected_month)
                logger.debug(f'[{self.getTopic()}] {child.account} 上级贡献: {child.MemberMonthReport.getHigherLevelContributionMoney()}')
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

    def _syncParametersRecursive(self, accountTreeItem: AccountTreeItem, accountTreeItemData: dict):
        try:
            logger.debug(f'[{self.getTopic()}] 更新参数: {accountTreeItem.account}')
            if accountTreeItem and accountTreeItemData:
                for child in accountTreeItem.childItems:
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
                            oddsItem['return_water'] = odd.parent_return_water_rate
                            oddsItem['one_bet_limit'] = odd.one_bet_limit
                            oddsItem['one_item_limit'] = odd.one_item_limit

                            dict_no_type_id = odd.dict_no_type_id
                            bet_limit_ = f'bet_limit_{dict_no_type_id - 1}'
                            item_limit_ = f'item_limit_{dict_no_type_id - 1}'
                            member[bet_limit_] = one_bet_limit
                            member[item_limit_] = one_item_limit
                            odds.append(oddsItem)
                        data['member'] = member
                        data['password'] = password
                        data['odds'] = odds
                        self.UpadateAccountData(child.member_id, {'data': json.dumps(data)})
                    self._syncParametersRecursive(child, accountTreeItemData)
            logger.debug(f'[{self.getTopic()}] 更新参数完成: {accountTreeItem.account}')
        except Exception as e:
            logger.error(f'[{self.getTopic()}] 更新参数异常: {e}')

    def _synchronizationParameters(self, accountTreeItem: AccountTreeItem, targetAccountTreeItem: AccountTreeItem):
        if accountTreeItem and targetAccountTreeItem:
            accountTreeItemData = targetAccountTreeItem.gather_all_items()
            self._syncParametersRecursive(accountTreeItem, accountTreeItemData)
            logger.info(f'[{self.getTopic()}] 更新账户信息结束')

    def synchronizationParameters(self, accountTreeItem: AccountTreeItem, targetAccountTreeItem: AccountTreeItem):
        if accountTreeItem and targetAccountTreeItem:
            self.synchronizationParametersExecutor.submit(self._synchronizationParameters, accountTreeItem, targetAccountTreeItem)

    def _updatePasswordAction(self, accountTreeItem: AccountTreeItem, password: str):
        if accountTreeItem:
            for child in accountTreeItem.childItems:
                targetAccountTreeItem: AccountTreeItem = child
                if targetAccountTreeItem.member.account == 'we44':
                    logger.debug(f'[{self.getTopic()}] 特殊账户: {targetAccountTreeItem.account}')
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
                    one_bet_limit = odd.one_bet_limit
                    one_item_limit = odd.one_item_limit
                    if odd.dict_no_type_id == '12' or odd.dict_no_type_id == 12:
                        one_bet_limit = '2000'
                        one_item_limit = '10000'
                    oddsItem['return_water'] = odd.parent_return_water_rate
                    oddsItem['one_bet_limit'] = one_bet_limit
                    oddsItem['one_item_limit'] = one_item_limit

                    dict_no_type_id = odd.dict_no_type_id
                    bet_limit_ = f'bet_limit_{dict_no_type_id - 1}'
                    item_limit_ = f'item_limit_{dict_no_type_id - 1}'
                    member[bet_limit_] = one_bet_limit
                    member[item_limit_] = one_item_limit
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
            logger.info(f'[{self.getTopic()}] 更新密码结束')

    def UpdatePassword(self, accountTreeItem: AccountTreeItem, password: str):
        if accountTreeItem:
            self.upadatePasswordExecutor.submit(self._UpdatePassword, accountTreeItem, password)

    # ==================== 递归获取所有账户 ====================

    def _GetAccountListSync(self, member_id: str = '') -> list:
        """
        同步获取账户列表（内部方法）- 使用重试机制
        返回账户列表，不发送信号
        """
        self.changedActiongMsg.emit(f'{self.getTopic()}读取账户信息 {member_id}')
        Data = self._RetriveAccount(member_id)
        if not Data:
            return []

        param = ''
        if member_id != '':
            param = f'&Member_Id={member_id}'

        # 配置重试策略
        retry_config = RetryConfig(
            max_attempts=3,
            base_delay=1.0,
            backoff=BackoffStrategy.EXPONENTIAL,
            max_delay=15.0,
            retryable_exceptions=(requests.exceptions.RequestException, json.JSONDecodeError)
        )

        @retry(config=retry_config)
        def _fetch_list():
            url = f'{self.url}/{self.sessionId}/Account/GetAccountList?m=memberadmin{param}&_={Util.getTimeMs()}'
            response = self.get(url, allow_redirects=False)
            if response is None:
                raise requests.exceptions.RequestException("请求失败")
            data = response.json()
            if data.get('Status') != 1:
                raise RetryError(f"状态码错误: {data.get('Status')}")
            return data['Data'].get('List', [])

        try:
            return _fetch_list()
        except (RetryError, Exception) as e:
            logger.error(f'[{self.getTopic()}] _GetAccountListSync 失败: {e}')
            return []

    def _RecursiveFetchAccounts(self):
        """
        递归获取所有账户的内部实现
        使用广度优先遍历，优化：
        1. 使用 deque 替代 list，pop(0) 从 O(n) 优化到 O(1)
        2. 批量发送信号，减少 UI 更新频率
        """
        _fetch_start = time1.perf_counter()
        if self.state in [NotLoggedIn, Logging, LoggingOut]:
            self.changedActiongMsg.emit(f'{self.getTopic()} 未登录，无法获取账户')
            return

        # 重置状态
        self._stop_recursive_fetch = False
        self._all_accounts = {}
        visited = set()  # 已访问的 member_id，防止重复处理
        pending_ids = deque([''])  # 使用 deque，popleft() 是 O(1)

        # 发送开始信号
        self.recursiveFetchStarted.emit()
        self.changedActiongMsg.emit(f'{self.getTopic()} 开始递归获取所有账户...')
        logger.info(f'[{self.getTopic()}] 开始递归获取所有账户')

        # 批量信号缓存
        last_signal_count = 0

        while pending_ids and not self._stop_recursive_fetch:
            current_id = pending_ids.popleft()  # O(1) 操作

            # 获取当前层级的账户
            accounts = self._GetAccountListSync(current_id)

            for item in accounts:
                member_id = item.get('member_id')
                account = item.get('account')

                if member_id and member_id not in self._all_accounts:
                    # 保存账户信息
                    self._all_accounts[member_id] = item
                    count = len(self._all_accounts)

                    # 批量发送进度信号（每 SIGNAL_BATCH_SIZE 个发送一次）
                    if count - last_signal_count >= SIGNAL_BATCH_SIZE:
                        self.recursiveFetchProgress.emit(count, account, str(member_id))
                        last_signal_count = count

                    # 发送完整账户数据用于UI动态添加
                    account_data = item.copy()
                    account_data['_domain'] = self.getDomain()
                    self.recursiveFetchAccountData.emit(account_data)

                    logger.debug(f'[{self.getTopic()}] [{count}] {account} (ID:{member_id})')

                    # 将此账户加入待获取队列（仅当未访问过时）
                    if member_id not in visited:
                        visited.add(member_id)
                        pending_ids.append(member_id)

                    # 检查是否需要停止
                    if self._stop_recursive_fetch:
                        break

            # 批量更新状态消息（每处理完一个父账户更新一次）
            total_count = len(self._all_accounts)
            if total_count - last_signal_count >= SIGNAL_BATCH_SIZE or len(pending_ids) == 0:
                self.changedActiongMsg.emit(
                    f'{self.getTopic()} 已获取 {total_count} 个账户, 待处理 {len(pending_ids)} 个'
                )

        # 发送最终进度信号（确保最后的账户也被通知）
        if len(self._all_accounts) > last_signal_count:
            last_account = list(self._all_accounts.values())[-1] if self._all_accounts else {}
            self.recursiveFetchProgress.emit(
                len(self._all_accounts),
                last_account.get('account', ''),
                str(last_account.get('member_id', ''))
            )

        # 获取完成
        total = len(self._all_accounts)
        account_list = list(self._all_accounts.values())

        if self._stop_recursive_fetch:
            self.changedActiongMsg.emit(f'{self.getTopic()} 递归获取已停止，共获取 {total} 个账户')
            logger.info(f'[{self.getTopic()}] 递归获取已停止，共获取 {total} 个账户')
        else:
            self.changedActiongMsg.emit(f'{self.getTopic()} 递归获取完成，共 {total} 个账户')
            logger.info(f'[{self.getTopic()}] 递归获取完成，共 {total} 个账户')

        # 发送完成信号
        self.recursiveFetchCompleted.emit(total, account_list)

        # 记录递归获取性能
        monitor.record('recursive_fetch', time1.perf_counter() - _fetch_start)
        logger.info(f'[{self.getTopic()}] 递归获取耗时: {time1.perf_counter() - _fetch_start:.2f}秒')

    def GetAllAccountsRecursive(self):
        """
        递归获取所有账户（公开方法）
        在线程池中执行，避免阻塞UI
        """
        if self.state in [NotLoggedIn, Logging, LoggingOut]:
            self.changedActiongMsg.emit(f'{self.getTopic()} 未登录，无法获取账户')
            return
        self._stop_recursive_fetch = False
        self.RecursiveFetchExecutor.submit(self._RecursiveFetchAccounts)

    def StopRecursiveFetch(self):
        """停止递归获取"""
        self._stop_recursive_fetch = True
        self.changedActiongMsg.emit(f'{self.getTopic()} 正在停止递归获取...')

    def GetAllAccounts(self) -> dict:
        """获取已缓存的所有账户"""
        return self._all_accounts.copy()
