from datetime import datetime, timedelta
from PyQt5.QtWidgets import QDialog, QPushButton, QGridLayout


class MonthSelectionDialog(QDialog):
    """月份选择对话框"""

    def __init__(self):
        super().__init__()
        self.setWindowTitle('月份选择')
        self.selected_month = None

        self.current_date = datetime.now()

        self.current_month_btn = QPushButton(self.current_date.strftime('%Y%m'))
        self.current_month_btn.clicked.connect(self.select_current_month)

        self.prev_month_btn = QPushButton(
            (self.current_date - timedelta(days=self.current_date.day)).replace(day=1).strftime('%Y%m'))
        self.prev_month_btn.clicked.connect(self.select_prev_month)

        self.two_months_ago_btn = QPushButton(
            (self.current_date - timedelta(days=self.current_date.day) - timedelta(days=30)).replace(day=1).strftime('%Y%m'))
        self.two_months_ago_btn.clicked.connect(self.select_two_months_ago)

        layout = QGridLayout()
        layout.addWidget(self.current_month_btn, 0, 0)
        layout.addWidget(self.prev_month_btn, 0, 1)
        layout.addWidget(self.two_months_ago_btn, 0, 2)

        self.setLayout(layout)

    def select_current_month(self):
        self.selected_month = self.current_month_btn.text()
        self.accept()

    def select_prev_month(self):
        self.selected_month = self.prev_month_btn.text()
        self.accept()

    def select_two_months_ago(self):
        self.selected_month = self.two_months_ago_btn.text()
        self.accept()
