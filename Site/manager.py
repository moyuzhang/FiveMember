from PyQt5.QtCore import QObject

from .fenghuang import FengHuang
from .fenghuang1 import FengHuang1


class SiteManager(QObject):

    def __init__(self):
        super().__init__()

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
