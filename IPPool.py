import requests
import time
import threading

import threading
import requests
import time
from PyQt5.QtCore import QObject, pyqtSignal
class IPPool:
    _instance = None
    _lock = threading.Lock()
    def __new__(cls, *args, **kwargs):
        if not cls._instance:
            with cls._lock:
                if not cls._instance:
                    cls._instance = super(IPPool, cls).__new__(cls)
        return cls._instance

    def __init__(self, capacity=40):
        if not hasattr(self, 'initialized'):  # 防止 __init__ 重复初始化
            super(IPPool, self).__init__()  # 调用父类的初始化方法
            self.capacity = capacity
            self.pool = []
            self.lock = threading.RLock()  # 使用重入锁RLock
            self.condition = threading.Condition(self.lock)
            self.url = ''
            self.sync_thread = None
            self.initialized = True
            self.IsPause = True

    def setUrl(self, url):
        self.url = url

    def add_ip(self, ip_data):
        if self.check_ip(ip_data):
            with self.lock:
                self.pool.append(ip_data)
                self.condition.notify_all()  # 通知等待的线程有新的IP被添加

       #with self.lock:
       #    if self.check_ip(ip_data):  # 在添加之前进行可用性检测
       #        self.pool.append(ip_data)
       #        self.condition.notify_all()  # 通知等待的线程有新的IP被添加
       #        systemMessage = SystemMessage.instance()
       #        systemMessage.sendPoolSize(len(self.pool))
            # if len(self.pool) < self.capacity:
            #     if self.check_ip(ip_data):  # 在添加之前进行可用性检测
            #         self.pool.append(ip_data)
            #         self.condition.notify_all()  # 通知等待的线程有新的IP被添加
            #         systemMessage = SystemMessage.instance()
            #         systemMessage.sendPoolSize(len(self.pool))

    def get_ip(self, timeout_ms=1000):
        timeout_s = timeout_ms / 1000.0  # 将超时时间转换为秒
        if len(self.pool) == 0:
            self.start_sync()
        self.onMessage(f'获取ip 池中数量:{len(self.pool)}')
        with self.condition:
            if not self.condition.wait_for(lambda: len(self.pool) > 0, timeout= timeout_s):
                self.onMessage('获取ip 超时')
                return None  # 超时且无IP可用时返回None

            while self.pool:
                self.lock.acquire()
                ip_data = self.pool.pop(0)
                self.lock.release()
                if self.check_ip(ip_data):
                    #print(f"IP {ip_data} is available.")
                    proxies = {"http": ip_data, "https": ip_data}
                    # 如果池中IP数量低于容量，启动异步更新
                    if self.size() < self.capacity:
                        self.start_sync()
                    self.onMessage(f'从IP池中获取到可用IP:{ip_data}')
                    return proxies
                else:
                    self.onMessage(f'IP {ip_data} 不可用,从IP池中移除！')
                    pass
                    #print(f"IP {ip_data} is not available, removed from pool.")
            # 如果池中没有可用IP，尝试同步一个新IP
            self.start_sync()
            #print("No IP available, synchronizing a new one.", len(self.pools))
            return None

    def size(self):
        with self.lock:
            return len(self.pool)

    def onMessage(self, message: str):
        pass

    def getSyncState(self):
        if self.sync_thread is None:
            return False
        return self.sync_thread.is_alive()

    def getIsPause(self):
        return self.IsPause

    def setIsPause(self, isPause):
        self.IsPause = isPause

    def start_sync(self, url=None, max_attempts=5):
        if not self.sync_thread or not self.sync_thread.is_alive():
            url = self.url if url is None else url
            self.sync_thread = IPFetcher(url=url or 'https://www.baidu.com/', max_attempts=max_attempts, ip_pool=self)
            self.sync_thread.start()
        else:
            print("IP synchronization is already running.")

    def stop_sync(self):
        if self.sync_thread and self.sync_thread.is_alive():
            self.sync_thread.stop()
            self.sync_thread.join()
        else:
            print("No IP synchronization to stop.")

    def check_ip(self, ip_data):
        """ 检查 IP 是否可用的逻辑 """
        try:
            proxies = {"http": ip_data, "https": ip_data}
            # 这里简单发送一个请求来检测IP是否可用
            response = requests.get("https://www.baidu.com/", proxies=proxies, timeout=5)
            return response.status_code == 200
        except requests.exceptions.Timeout:
            self.onMessage(f'检测ip{ip_data},检测失败')
        except requests.exceptions.ProxyError:
            self.onMessage(f'检测ip{ip_data}, 代理配置错误或代理服务器不可用')
        except requests.exceptions.ConnectionError:
            self.onMessage(f'检测ip{ip_data}, 连接错误，可能是网络问题或目标服务器不可用')
        except requests.exceptions.HTTPError as e:
            self.onMessage(f'检测ip{ip_data}, {e}')
        except requests.exceptions.RequestException as e:
            self.onMessage(f'检测ip{ip_data}, {e}')
        return False

    def clean_up(self):
        with self.lock:
            self.pool = [ip for ip in self.pool if self.check_ip(ip)]

class IPFetcher(threading.Thread):
    _instance = None
    _lock = threading.Lock()

    def __new__(cls, *args, **kwargs):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:  # 双重检查锁定（Double-checked locking）
                    cls._instance = super(IPFetcher, cls).__new__(cls)
        return cls._instance

    def __init__(self, url='', max_attempts=5, ip_pool=None):
        if not hasattr(self, 'initialized'):  # 防止 __init__ 重复初始化
            super(IPFetcher, self).__init__()
            self.url = url
            self.max_attempts = max_attempts
            self.ip_pool = ip_pool
            self.running = True
            self.initialized = True
    def setUrl(self, url):
        self.url = url

    def TestIpSite(self, url):
        try:
            response = requests.get(url)
            if response.status_code == 200:
                ip_data = response.json()  # 假设返回的是JSON
                code = ip_data['code']
                responseData = ip_data['data']
                if 'bapi.51daili' in url:
                    if code == 0:
                        data = ip_data['data']
                        for item in data:
                            ip = item['ip']
                            port = item['port']
                            return f"{ip}:{port}"
                elif 'juliangip' in url:
                    if code == 200:
                        testIp = responseData['proxy_list'][0]
                        return testIp
            else:
                pass
                #print(f"Failed to fetch IP, status code: {response.status_code}")
        except Exception as e:
            pass
            #print(f"Exception during IP fetching: {e}")
        return None

    def run(self):
        while self.running:
            if self.ip_pool.getIsPause() is False:
                time.sleep(0.5)
                continue
            if self.ip_pool.size() < self.ip_pool.capacity:
                try:
                    response = requests.get(self.url)
                    if response.status_code == 200:
                        ip_data = response.json()  # 假设返回的是JSON
                        code = ip_data['code']
                        if 'bapi.51daili' in self.url:
                            if code == 0:
                                data = ip_data['data']
                                for item in data:
                                    ip = item['ip']
                                    port = item['port']
                                    self.ip_pool.add_ip(f"{ip}:{port}")
                        elif 'juliangip' in self.url:
                            responseData = ip_data['data']
                            if code == 200:
                                proxy_list = responseData['proxy_list']
                                for proxy in proxy_list:
                                    self.ip_pool.add_ip(proxy)
                    else:
                        pass
                        # print(f"Failed to fetch IP, status code: {response.status_code}")
                except Exception as e:
                    pass
            time.sleep(0.5)  # 再次检查池的间隔

    def stop(self):
        self.running = False

if __name__ == "__main__":
    #url = 'http://api.huolongip.cn:7772/ProxyiPAPI.aspx?action=GetIP&OrderNumber=30c9842009a8fd0fcfd904137b616507&qty=1&split=json'
    #url = 'https://find.xiaoxiongip.com/find_http?key=8bbd5cab5c31b47a&count=1&type=json&only=1&pw=yes'
    #url = 'http://find.xiaoxiongcloud.com/find_http?key=8bbd5cab5c31b47a&count=1&type=text&only=1&textSep=1&pw=no'
    #url = 'http://v2.api.juliangip.com/unlimited/getips?auto_white=1&num=1&pt=1&result_type=json&trade_no=5971857904136556&sign=acbd75ed8879ee9918265001d69c5d9a'
    #url = 'http://v2.api.juliangip.com/company/postpay/getips?num=1&pt=1&result_type=json&trade_no=6955354248850599&sign=9c25a5eb1a2729f78ec2ecb0bb72e04e'
    url = 'http://v2.api.juliangip.com/company/postpay/getips?auto_white=1&num=1&pt=1&result_type=json&trade_no=6749828355433568&sign=2da5e4f463fec5cdbaea165d9e854348'
    url = 'http://v2.api.juliangip.com/company/postpay/getips?auto_white=1&num=1&pt=1&result_type=json&trade_no=6262763180514060&sign=22ece565ced3caace38d50e97312a38b'
    #'http://v2.api.juliangip.com/company/postpay/getips?auto_white=1&num=1&pt=1&result_type=json&trade_no=6262763180514060&sign=22ece565ced3caace38d50e97312a38b'
    #0.06
    #url = ‘http://v2.api.juliangip.com/company/postpay/getips?auto_white=1&num=1&pt=1&result_type=json&trade_no=6890600481254488&sign=171ee70eebf064b460d29d2754901579’
    #先用
    #http://v2.api.juliangip.com/company/postpay/getips?auto_white=1&num=1&pt=1&result_type=json&trade_no=6262763180514060&sign=22ece565ced3caace38d50e97312a38b
    #fetcher = IPFetcher(url=url, max_attempts=5)
    # proxies = fetcher.get_valid_ip()
    # if proxies:
    #     print(f"Valid Proxies: {proxies}")
    #     session = requests.Session()
    #     session.proxies = proxies
    #     response = session.get(url='https://httpbin.org/ip')
    #     print(response.text)
    #     response1 = requests.get(url='https://httpbin.org/ip', proxies=proxies)
    #     print(response1.text)

    ip_pool = IPPool(capacity=20)  # 设置池的容量

    # 启动IP同步，初次填充IP池
    ip_pool.start_sync(url=url)

    # 模拟一段时间的运行
    #time.sleep(30)

    # 清理不可用的IP
    ip_pool.clean_up()

    # 获取IP进行处理
    ip_data = ip_pool.get_ip()
    if ip_data:
        print(f"Got IP from pool: {ip_data}")
    else:
        print("No IP available in the pool.")

    # 假设 ip_data 已经正确获取
    ip_data = {'http': '36.133.106.155:24993', 'https': '36.133.106.155:24993'}

    # 构造代理地址
    ip = {
        'http': 'http://' + ip_data['http'],
        'https': 'https://' + ip_data['https']
    }

    # 正常请求，不使用代理
    url = 'https://httpbin.org/ip'
    s = requests.Session()
    response1 = s.get(url=url)
    print(response1.text)

    # 使用代理进行请求
    ss = requests.Session()
    ss.proxies.update(ip)

    # 这里使用代理发起请求
    response2 = ss.get(url=url, timeout=5, )
    print("response2", response2.text)

    # 打印代理设置，确保代理被正确更新
    print("ss.proxies", ss.proxies)

