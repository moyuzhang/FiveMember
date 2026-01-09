import os
from PyQt5.QtCore import QObject, pyqtSignal


class Worker(QObject):
    """后台工作线程"""
    finished = pyqtSignal(str)

    def __init__(self, accountTreeItem):
        super().__init__()
        self.accountTreeItem = accountTreeItem

    def run(self):
        json_data = self.accountTreeItem.to_json()
        file_path = os.path.join(os.getcwd(), 'member.json')
        with open(file_path, 'w', encoding='utf-8') as file:
            file.write(json_data)
        self.finished.emit(json_data)
