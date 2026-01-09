# This is a sample Python script.

# Press Shift+F10 to execute it or replace it with your code.
# Press Double Shift to search everywhere for classes, files, tool windows, actions, and settings.
import sys
import os
from PyQt5.QtGui import QIntValidator, QRegExpValidator, QStandardItemModel, QStandardItem, QFont, QGuiApplication
from PyQt5.QtWidgets import QApplication, QMainWindow, QMenu, QAction, QHeaderView, QDialog, QWidget, QAbstractItemView, \
    QMessageBox, QCheckBox, QVBoxLayout, QComboBox, QListView, QLabel, QFileDialog, QStatusBar, QPushButton, QTreeView, \
    QGraphicsOpacityEffect, QGridLayout, QLineEdit, QInputDialog

from PyQt5.QtCore import QObject, QMutex, QMutexLocker, QModelIndex, QRegExp, Qt, pyqtSignal, QFile, QTextStream, \
    QThread, QTimer, QPropertyAnimation, pyqtProperty
from datetime import datetime, timedelta

from Model.Moldes import *
from common import AccountTreeItem, Member, MemberOdd
from MainWindow import Ui_MainWindow
import TestData
from AddSiteDialog import Ui_Dialog
from Site import *
from CustomDialog import Ui_CustomDialog
from CreateAccountDialog import Ui_CreateAccountDialog
import copy
from ConfigSingleton import ConfigSingleton
from IPPool import IPFetcher, IPPool
from Util import Util
def load_stylesheet(stylesheet_file):
    try:
        script_dir = os.path.dirname(os.path.realpath(__file__))
        file_path = os.path.join(script_dir, stylesheet_file)
        file = QFile(file_path)
        if not file.exists():
            raise FileNotFoundError(f"QSS file '{file_name}' not found.")

        if not file.open(QFile.ReadOnly | QFile.Text):
            raise IOError(f"Unable to open QSS file '{file_name}'.")

        stream = QTextStream(file)
        return stream.readAll()
    except Exception as e:
        # 输出错误信息到控制台
        print(f"Error loading stylesheet: {e}")
        # 返回一个空字符串，确保应用不会因为样式表加载失败而崩溃
        return ""

class FadeInOutLabel(QWidget):
    def __init__(self, text, duration=2000):
        super().__init__()
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Tool | Qt.WindowStaysOnTopHint | Qt.X11BypassWindowManagerHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)

        self.label = QLabel(text, self)
        self.label.setFont(QFont('Arial', 60))
        self.label.setAlignment(Qt.AlignCenter)
        self.label.setStyleSheet("""
                    color: Salmon;
                    padding: 10px;
                    border-radius: 10px;
                """)

        layout = QVBoxLayout(self)
        layout.addWidget(self.label)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.adjustSize()  # Adjust size of the window to fit the content

        self.opacity_effect = QGraphicsOpacityEffect()
        self.setGraphicsEffect(self.opacity_effect)

        self.animation = QPropertyAnimation(self, b"opacity")
        self.animation.setDuration(duration)
        self.animation.setStartValue(0)
        self.animation.setKeyValueAt(0.1, 1)  # Adjust the key value for smooth fade-in
        self.animation.setKeyValueAt(0.9, 1)  # Maintain opacity for a bit longer
        self.animation.setEndValue(0)
        self.animation.finished.connect(self.close)
        self.animation.start()

    @pyqtProperty(float)
    def opacity(self):
        return self.opacity_effect.opacity()

    @opacity.setter
    def opacity(self, opacity):
        self.opacity_effect.setOpacity(opacity)

class MonthSelectionDialog(QDialog):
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

class CreateAccountDialog(Ui_CreateAccountDialog,QDialog):
    def __init__(self, parent=None):
        super(CreateAccountDialog, self).__init__(parent)
        self.setupUi(self)
        self.btnConfirm.clicked.connect(self.onConfirm)
        self.btnCancel.clicked.connect(self.onCancel)
        self._fictionalSite: FictionalSite = None
        self._accountTreeItem: AccountTreeItem = None

    def setAccountTreeItem(self, accountTreeItem: AccountTreeItem):
        self._accountTreeItem = accountTreeItem

    def setFictionalSite(self, fictionalSite: FictionalSite):
        self._fictionalSite = fictionalSite
        self._init()

    def _init(self):
        if self._fictionalSite:
            if self._fictionalSite.GetCreateAccountIsShowCaptcha():
                AppId, Token = self.GetCaptcha()
                image_data = self._fictionalSite.GetCaptchaImage(AppId, Token)
                pixmap = QtGui.QPixmap()
                pixmap.loadFromData(image_data)
                self.labelCaptcha.setPixmap(image)

    def onConfirm(self):
        if self._fictionalSite and self._accountTreeItem:
            account = self.lineEditAccount.text()
            password = self.lineEditPassword.text()
            Captcha = self.lineEditCaptchaCode.text()
            company = '0'
            if self._accountTreeItem.member_level == 5 or self._accountTreeItem.member_level == '5':
                company = '1'
            result, remarks, memberId = self._fictionalSite.CreateAccount(
                self._accountTreeItem.member_id, account, password, company, '0', Captcha)
            print(result, remarks, memberId, self._accountTreeItem.member_id)
            if result:
                print('创建账户成功')
                self._fictionalSite.GetAccountList([memberId], False)
                QMessageBox.information(self, '创建账户成功', '创建账户成功')
                self.accept()
            else:
                QMessageBox.warning(self, '创建账户失败', remarks)

    def onCancel(self):
        self.close()

class CustomDialog(Ui_CustomDialog, QDialog):
    def __init__(self, parent=None):
        super(CustomDialog, self).__init__(parent)
        self.setupUi(self)
        self.btnConfirm.clicked.connect(self.onConfirm)
        self.btnCancel.clicked.connect(self.onCancel)
        self._accountTreeItem = None
        self.tableView.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tableView.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.tableView.resizeColumnsToContents()
        #提交数据 0 启用 1停用 2暂停下注

        self.status = 0# 0 正常 1 提交 2 提交过

        self._fictionalSite: FictionalSite = None

    def setFictionalSite(self, fictionalSite: FictionalSite):
        self._fictionalSite = fictionalSite

    def setAccountTreeItem(self, accountTreeItem: AccountTreeItem):
        self._accountTreeItem = accountTreeItem
        self._init()
        self._initHold()

    def _initHold(self):
        if self._fictionalSite and self._accountTreeItem and self._accountTreeItem.member and self._accountTreeItem.parentItem and self._accountTreeItem.parentItem.member:
            self.labelpParent_hold_rate.setText(TestData.level.get(int(self._accountTreeItem.parentItem.member.member_level)))
            self.labelpSelf_hold_rate.setText(TestData.level.get(self._accountTreeItem.member.member_level))
            if self._accountTreeItem.member.member_level == '1' or self._accountTreeItem.member.member_level == 1:
                self.labelpParent_hold_rate.setVisible(False)
                self.comboBoxSelf_hold_rate.setVisible(False)
            self.comboBoxParent_hold_rate.setModel(self._holdModel(int(self._accountTreeItem.member.hold_rate_max)))
            self.comboBoxSelf_hold_rate.setModel(self._holdModel(int(self._accountTreeItem.member.hold_rate_max)))
            self.comboBoxParent_hold_rate.setCurrentIndex(int(self._accountTreeItem.member.parent_hold_rate))
            self.comboBoxSelf_hold_rate.setCurrentIndex(int(self._accountTreeItem.member.self_hold_rate))

    def _holdModel(self, count: int):
        model = QStandardItemModel()
        for i in range(count +1):
            item = QStandardItem(str(i))
            model.appendRow(item)
        return model

    def _init(self):
        if self._accountTreeItem:
            self.lineEditAccount.setText(self._accountTreeItem.account)
            self.lineEditCredit.setText(str(self._accountTreeItem.credit))
            self.lineEditNiceName.setText(self._accountTreeItem.member.nick_name if self._accountTreeItem.member else '')
            self.lineEditEmail.setText(self._accountTreeItem.member.email if self._accountTreeItem.member else '')
            self.lineEditContactPhone.setText(self._accountTreeItem.member.contact_phone if self._accountTreeItem.member else '')
            if self._accountTreeItem.member and self._accountTreeItem.parentItem.member:
                print(self._accountTreeItem.member.parent_hold_rate,
                      self._accountTreeItem.parentItem.member.self_hold_rate,
                      self._accountTreeItem.parentItem.member.hold_rate_max)
                credit_assigned = self._accountTreeItem.parentItem.member.credit_balance
                self.label_9.setText(f'可用额度：{credit_assigned}')
                is_pause = int(self._accountTreeItem.member.is_pause)
                is_disable = int(self._accountTreeItem.member.is_disable)
                self.radioButton.setChecked(False)
                self.radioButton_2.setChecked(False)
                self.radioButton_3.setChecked(False)
                if is_disable == 0:
                    if is_pause == 0:
                        self.radioButton.setChecked(True)
                    elif is_pause > 0:
                        self.radioButton_3.setChecked(True)
                elif is_disable > 0:
                    self.radioButton_2.setChecked(True)
            if self._accountTreeItem.Odds:
                self.model = OddsTableModel()
                self.model.odds = self._accountTreeItem.Odds
                self.tableView.setModel(self.model)

    def onConfirm(self):
        if self._accountTreeItem and self._accountTreeItem.member and self._fictionalSite:

            if self._accountTreeItem.getIsSys() is False:
                QMessageBox.warning(self, '提交失败', '只能提交系统账户')
                return

            parent_hold_rate = int(self.comboBoxParent_hold_rate.currentText()) if self.comboBoxParent_hold_rate.currentText() != '' else 0
            self_hold_rate = int(self.comboBoxSelf_hold_rate.currentText()) if self.comboBoxSelf_hold_rate.currentText() != '' else 0

            hold_sum = parent_hold_rate + self_hold_rate

            if hold_sum > self._accountTreeItem.member.hold_rate_max:
                QMessageBox.warning(self, '提交失败', '总占成比例不能超过上级占成比例')
                return

            if (self._accountTreeItem.member_level == 5 or self._accountTreeItem.member_level == '5') and parent_hold_rate < 1:
                QMessageBox.warning(self, '提交失败', '总监必须占至少一1成')
                return

            is_disable = 0
            if self.radioButton.isChecked():
                is_disable = 0
            elif self.radioButton_2.isChecked():
                is_disable = 1
            elif self.radioButton_3.isChecked():
                is_disable = 2
            login_pwd = self.lineEditPassword.text()
            if login_pwd:
                login_pwd = Util.rsa_encrypt(login_pwd, self._fictionalSite.publickey, self._fictionalSite.exponent)
            credit = self.lineEditCredit.text()
            credit = credit.replace('亿', '00000000')
            credit = credit.replace('万', '0000')
            credit = credit.replace(' ', '')
            credit = credit.replace('\t', '')
            credit = credit.strip()
            member = {}
            member['member_id'] = self._accountTreeItem.member_id
            member['account'] = Util.rsa_encrypt(self._accountTreeItem.account, self._fictionalSite.publickey, self._fictionalSite.exponent)
            member['is_disable'] = str(is_disable)
            member['login_pwd'] = login_pwd
            member['email'] = self.lineEditEmail.text()
            member['nick_name'] = self.lineEditNiceName.text()
            member['contact_phone'] = self.lineEditContactPhone.text()
            member['parent_hold_rate'] = str(parent_hold_rate)
            member['credit'] = credit
            member['self_hold_rate'] = str(self_hold_rate)
            member['company_id'] = '1'
            password = ''

            odds = []
            for oddsItem in self._accountTreeItem.Odds:
                dict_no_type_id = str(oddsItem.dict_no_type_id)
                return_water = oddsItem.parent_return_water_rate
                item = {
                    'dict_no_type_id': dict_no_type_id,
                    'return_water_rate': str(return_water),
                    'one_bet_limit': str(int(oddsItem.one_bet_limit)),
                    'one_item_limit': str(int(oddsItem.one_item_limit))
                }
                dict_no_type_id = oddsItem.dict_no_type_id
                bet_limit_ = f'bet_limit_{dict_no_type_id - 1}'
                item_limit_ = f'item_limit_{dict_no_type_id - 1}'
                member[bet_limit_] = str(int(oddsItem.one_bet_limit))
                member[item_limit_] = str(int(oddsItem.one_item_limit))
                odds.append(item)

            Data = {
                'member': member,
                'password': password,
                'odds': odds
            }

            submitted_data = {'data': json.dumps(Data)}

            print(submitted_data)

            if self.status == 0 or self.status == 2:
                self._status = 1
                try:
                    remarks, result = self._fictionalSite.UpadateAccountData(self._accountTreeItem.member_id, submitted_data)
                    if result:
                        self.status = 0
                        self._accountTreeItem.member.is_disable = is_disable
                        self._accountTreeItem.is_disable = is_disable
                        self._accountTreeItem.credit = credit
                        self._accountTreeItem.member.credit = credit
                        self._accountTreeItem.member.email = self.lineEditEmail.text()
                        self._accountTreeItem.member.nick_name = self.lineEditNiceName.text()
                        self._accountTreeItem.nick_name = self.lineEditNiceName.text()
                        self._accountTreeItem.member.nick_name = self.lineEditNiceName.text()
                        self._accountTreeItem.member.contact_phone = self.lineEditContactPhone.text()
                        self._accountTreeItem.contact_phone = self.lineEditContactPhone.text()
                    else:
                        self.status = 2
                    resultStr = '成功' if result else '失败'
                    fadeOutLabel = FadeInOutLabel(f'保存{resultStr} \n {remarks}', duration=1500)
                    fadeOutLabel.resize(200, 100)
                    fadeOutLabel.show()
                    if self._fictionalSite and result:
                        self._fictionalSite.GetAccountList([self._accountTreeItem.member_id], False)
                except requests.exceptions.JSONDecodeError as e:
                    # 捕获 JSONDecodeError 异常
                    error_message = f"JSON 解码错误: {str(e)}"
                    print(error_message)
                    fadeOutLabel = FadeInOutLabel(f'保存失败', duration=1500)
                    fadeOutLabel.resize(200, 100)
                    fadeOutLabel.show()

    def onCancel(self):
        self.reject()

class AddSiteDialog(Ui_Dialog, QDialog):
    def __init__(self, parent=None):
        super(AddSiteDialog, self).__init__(parent)
        self.setupUi(self)
        self.btnConfirm.clicked.connect(self.onConfirm)
        self.btnCancel.clicked.connect(self.onCancel)

    def onConfirm(self):
        self.Data = {}
        self.Data['Account'] = self.lineEditAccount.text()
        self.Data['Password'] = self.lineEditPassword.text()
        self.Data['Url'] = self.lineEditUrl.text()
        self.Data['SiteType'] = self.comboBox.currentText()
        self.accept()  # 关闭对话框

    def onCancel(self):
        self.reject()  # 关闭对话框

class CustomDialog1(QDialog):
    def __init__(self, accountTreeItem: AccountTreeItem, parent=None):
        super(CustomDialog, self).__init__(parent)
        self.accountTreeItem = accountTreeItem

        self.setWindowTitle("Custom Dialog")
        self.setGeometry(100, 100, 1200, 800)

        # Create layout
        layout = QVBoxLayout()

        # Top grid layout
        top_layout = QGridLayout()

        # Add widgets to the top layout
        top_layout.addWidget(QLabel("账号"), 0, 0)
        self.account_input = QLineEdit("myzdl01")
        top_layout.addWidget(self.account_input, 0, 1)

        top_layout.addWidget(QLabel("密码"), 1, 0)
        self.password_input = QLineEdit()
        top_layout.addWidget(self.password_input, 1, 1)

        top_layout.addWidget(QLabel("代号"), 2, 0)
        self.code_input = QLineEdit()
        top_layout.addWidget(self.code_input, 2, 1)

        self.enable_radio = QCheckBox("启用")
        self.disable_radio = QCheckBox("停用")
        self.temp_stop_radio = QCheckBox("暂停下注")
        top_layout.addWidget(self.enable_radio, 3, 1)
        top_layout.addWidget(self.disable_radio, 3, 2)
        top_layout.addWidget(self.temp_stop_radio, 3, 3)

        top_layout.addWidget(QLabel("Email"), 4, 0)
        self.email_input = QLineEdit()
        top_layout.addWidget(self.email_input, 4, 1)

        top_layout.addWidget(QLabel("联系电话"), 5, 0)
        self.phone_input = QLineEdit()
        top_layout.addWidget(self.phone_input, 5, 1)

        # Credit limit section
        credit_layout = QGridLayout()
        credit_layout.addWidget(QLabel("信用额度"), 0, 0)
        self.credit_input = QLineEdit("10万")
        credit_layout.addWidget(self.credit_input, 0, 1)

        credit_layout.addWidget(QLabel("已分配信用额度:"), 1, 0)
        self.allocated_credit_input = QLineEdit("100000")
        credit_layout.addWidget(self.allocated_credit_input, 1, 1)

        credit_layout.addWidget(QLabel("总代理"), 2, 0)
        self.total_agent_input = QLineEdit()
        credit_layout.addWidget(self.total_agent_input, 2, 1)

        credit_layout.addWidget(QLabel("代理上限"), 2, 2)
        self.agent_limit_input = QLineEdit()
        credit_layout.addWidget(self.agent_limit_input, 2, 3)

        top_layout.addLayout(credit_layout, 6, 0, 1, 4)

        layout.addLayout(top_layout)

        # Table layout
        table_layout = QGridLayout()
        table_layout.setHorizontalSpacing(10)
        table_layout.setVerticalSpacing(10)

        headers = ["类别", "最小下注", "赔率上限 (多个用分开)", "单注上限", "单项上限", "货币金额"]
        for col, header in enumerate(headers):
            table_layout.addWidget(QLabel(header), 0, col)

        categories = [
            ("二定位", "口口XX", 1, 100, 2000, 90000),
            ("", "口X口X", 1, 100, 2000, 90000),
            ("", "口XX口", 1, 100, 2000, 120000),
            ("", "X口X口", 1, 100, 2000, 90000),
            ("", "X口口X", 1, 100, 2000, 90000),
            ("", "XX口口", 1, 100, 2000, 90000),
            ("三定位", "口口口X", 0.1, 1000, 200, 6000),
            ("", "口口X口", 0.1, 1000, 200, 6000),
            ("", "口X口口", 0.1, 1000, 200, 6000),
            ("", "X口口口", 0.1, 1000, 200, 6000),
            ("四定位", "", 0.1, 10000, 200, 3000),
            ("", "三字现", 1, 10000, 2000, 10000),
            ("", "四字现", 1, 50000, 1000, 50000),
        ]

        for row, (category, description, min_bet, max_odds, max_single, max_item) in enumerate(categories, start1):
            table_layout.addWidget(QLabel(category), row, 0)
            table_layout.addWidget(QLabel(description), row, 1)
            table_layout.addWidget(QSpinBox(), row, 2).setValue(min_bet)
            table_layout.addWidget(QLineEdit(str(max_odds)), row, 3)
            table_layout.addWidget(QLineEdit(str(max_single)), row, 4)
            table_layout.addWidget(QLineEdit(str(max_item)), row, 5)

        layout.addLayout(table_layout)

        # Submit button
        self.submit_button = QPushButton("提交")
        layout.addWidget(self.submit_button)

        self.setLayout(layout)

class DragDropTreeView(QTreeView):
    def __init__(self, parent=None):
        super(DragDropTreeView, self).__init__(parent)
        self.setAcceptDrops(True)
        self.setDragEnabled(True)
        self.setDragDropMode(QTreeView.InternalMove)
        self.setDefaultDropAction(Qt.MoveAction)
        self.setDropIndicatorShown(True)
        self.setSelectionMode(QTreeView.SingleSelection)

    def startDrag(self, supportedActions):
        index = self.currentIndex()
        if not index.isValid():
            return
        return
        drag = QtGui.QDrag(self)
        mimeData = self.model().mimeData([index])
        drag.setMimeData(mimeData)

        pixmap = self.viewport().grab()
        drag.setPixmap(pixmap)

        if drag.exec_(Qt.MoveAction) == Qt.MoveAction:
            self.model().removeRow(index.row(), index.parent())
    def dragMoveEvent(self, event):
        event.setDropAction(Qt.MoveAction)
        event.accept()
    def dropEvent(self, event):
        source = event.source()
        if source == self:
            super(DragDropTreeView, self).dropEvent(event)
        else:
            event.setDropAction(Qt.MoveAction)
            event.accept()
            mimeData = event.mimeData()
            dropIndex = self.indexAt(event.pos())
            if not dropIndex.isValid():
                dropIndex = self.rootIndex()
            self.model().dropMimeData(mimeData, Qt.MoveAction, dropIndex.row(), dropIndex.column(), dropIndex)

class Worker(QObject):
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

class MainWindou(QMainWindow, Ui_MainWindow):
    def __init__(self, parent=None):
        super(MainWindou, self).__init__(parent)
        self.setupUi(self)
        url = 'http://v2.api.juliangip.com/company/postpay/getips?auto_white=1&num=1&pt=1&result_type=json&trade_no=6890600481254488&sign=171ee70eebf064b460d29d2754901579'
        ipPool = IPPool()
        ipPool.setUrl(url)
        self.setWindowTitle("账户搬运工")
        self.initHeaderBtn()
        self.fictionalSiteModel = AccountTableModel(["账户", "状态", "类型", "消息"])
        self.tableViewAccounts.setModel(self.fictionalSiteModel)
        self.tableViewAccounts.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tableViewAccounts.customContextMenuRequested.connect(self.showTableViewAccountsContextMenu)
        self.tableViewAccounts.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.tableViewAccounts.resizeColumnsToContents()
        self.treeView1 = DragDropTreeView(self)
        w: QWidget = self.stackedWidget.widget(0)
        page1_layout = QVBoxLayout(w)
        page1_layout.addWidget(self.treeView1)
        w.layout().addLayout(page1_layout)

        self.model1 = AccountTreeModel()
        self.treeView1.setModel(self.model1)
        self.treeView1.setContextMenuPolicy(Qt.CustomContextMenu)
        self.treeView1.customContextMenuRequested.connect(self.showTreeViewContextMenu)
        self.treeView1.doubleClicked.connect(self.handle_treeView_doubleClicked)
        #self.initeData()
        self.copyAccountTreeItemList: [AccountTreeItem] = []
        self.copyAccountTreeItem = None
        self.btnSaveSettings.clicked.connect(self.onBtnSaveSettingsClicked)
        self.initConfig()

    def initConfig(self):
        config = ConfigSingleton.getInstance()
        print("配置文件:", config.config_to_string())
        self.lineEditPrefix.setText(config.get_config('App', 'Prefix'))
        self.lineEditSuffix.setText(config.get_config('App', 'Suffix'))
        self.lineEditPassword.setText(config.get_config('App', 'DefaultPassword'))
        self.lineEditTtUsername.setText(config.get_config('Tt', 'TtUsername'))
        self.lineEditTtPassword.setText(config.get_config('Tt', 'TtPassword'))
        self.checkBoxPause.setChecked(config.get_config('App', 'Pause') == 'True')
        self.checkBoxBalance.setChecked(config.get_config('App', 'Balance') == 'True')
        
    def onBtnSaveSettingsClicked(self):
        print("保存设置")
        config = ConfigSingleton.getInstance()
        config.set_config('App', 'Prefix', self.lineEditPrefix.text())
        config.set_config('App', 'Suffix', self.lineEditSuffix.text())
        config.set_config('App', 'DefaultPassword', self.lineEditPassword.text())
        config.set_config('App', 'Pause', str(self.checkBoxPause.isChecked()))
        config.set_config('App', 'Balance', str(self.checkBoxBalance.isChecked()))
        config.set_config('Tt', 'TtUsername', self.lineEditTtUsername.text())
        config.set_config('Tt', 'TtPassword', self.lineEditTtPassword.text())
        config.save_config()

        self.initConfig()
    def handle_treeView_doubleClicked(self,index: QModelIndex):
        if index.isValid():
            if index.column() == 7:
                QGuiApplication.clipboard().setText(index.data())
                fadeOutLabel = FadeInOutLabel(f'复制{index.data()}成功', duration=1000)
                fadeOutLabel.resize(200, 100)
                fadeOutLabel.show()
            else:
                accountTreeItem: AccountTreeItem = index.internalPointer()
                if accountTreeItem and accountTreeItem.parentItem.parentItem:
                    parent = self.model1.get_top_level_parent(accountTreeItem)
                    if parent:
                        fictionalSite: FictionalSite = self.fictionalSiteModel.findFictionalSite(parent.getTopic())
                        if fictionalSite:
                            customDialog = CustomDialog(self)
                            customDialog.setFictionalSite(fictionalSite)
                            customDialog.setAccountTreeItem(accountTreeItem)
                            customDialog.setWindowTitle(accountTreeItem.account + '详情')
                            customDialog.exec_()
    def showTreeViewContextMenu(self, point):
        menu = QMenu(self)
        index = self.treeView1.indexAt(point)

        if self.copyAccountTreeItemList:
            actionPaste = QAction("粘贴", menu)
            actionPaste.setData(index)
            actionPaste.triggered.connect(self.onTreeViewAction)
            menu.addAction(actionPaste)
            menu.addSeparator()

        if index.isValid():
            accountTreeItem: AccountTreeItem = index.internalPointer()
            if accountTreeItem:
                if accountTreeItem.member_level != "1":
                    actionRefresh = QAction("刷新", menu)
                    actionRefresh.setData(index)
                    actionRefresh.triggered.connect(self.onTreeViewAction)
                    menu.addAction(actionRefresh)
                    menu.addSeparator()

                    level = int(accountTreeItem.member_level)
                    actionCreateAccount = QAction(f'新增{TestData.level.get(level - 1)}', menu)
                    actionCreateAccount.setObjectName('actionCreateAccount')
                    actionCreateAccount.setData(index)
                    actionCreateAccount.triggered.connect(self.onTreeViewAction)
                    menu.addAction(actionCreateAccount)
                    menu.addSeparator()

                if int(accountTreeItem.member_level) > 1:
                    actionRefreshAll = QAction("刷新全部", menu)
                    actionRefreshAll.setData(index)
                    actionRefreshAll.triggered.connect(self.onTreeViewAction)
                    menu.addAction(actionRefreshAll)
                    menu.addSeparator()
                if accountTreeItem.parentItem.parentItem:
                    actionView = QAction("查看", menu)
                    actionView.setData(index)
                    actionView.triggered.connect(self.onTreeViewAction)
                    menu.addAction(actionView)
                    menu.addSeparator()

                actionCopy = QAction("复制", menu)
                actionCopy.setData(index)
                actionCopy.triggered.connect(self.onTreeViewAction)
                menu.addAction(actionCopy)
                menu.addSeparator()

                actionRemove = QAction("删除", menu)
                actionRemove.setData(index)
                actionRemove.triggered.connect(self.onTreeViewAction)
                menu.addAction(actionRemove)
                menu.addSeparator()

                checkmember = QAction("检测参数", menu)
                checkmember.setData(index)
                checkmember.triggered.connect(self.onTreeViewAction)
                menu.addAction(checkmember)
                menu.addSeparator()

                for i in range(1, int(accountTreeItem.member_level)):
                    action = QAction(f'复制{TestData.level.get(i)}', menu)
                    action.setData(index)
                    action.triggered.connect(self.onTreeViewAction)
                    menu.addAction(action)
                    menu.addSeparator()

                if accountTreeItem.hasNonSysNode():
                    actionSynchronizeAccount = QAction("同步账户", menu)
                    actionSynchronizeAccount.setData(index)
                    actionSynchronizeAccount.triggered.connect(self.onTreeViewAction)
                    menu.addAction(actionSynchronizeAccount)
                    menu.addSeparator()


                actionMonthReport = QAction("月报", menu)
                actionMonthReport.setData(index)
                actionMonthReport.triggered.connect(self.onTreeViewAction)
                menu.addAction(actionMonthReport)
                menu.addSeparator()

                #月报全部
                actionMonthReportAll = QAction("月报全部", menu)
                actionMonthReportAll.setData(index)
                actionMonthReportAll.triggered.connect(self.onTreeViewAction)
                menu.addAction(actionMonthReportAll)
                menu.addSeparator()

                #导出月报
                actionExportMonthReport = QAction("导出月报", menu)
                actionExportMonthReport.setData(index)
                actionExportMonthReport.triggered.connect(self.onTreeViewAction)
                menu.addAction(actionExportMonthReport)
                menu.addSeparator()

                # 导出月报
                actionExportSynchronizationParameters = QAction("同步参数", menu)
                actionExportSynchronizationParameters.setData(index)
                actionExportSynchronizationParameters.triggered.connect(self.onTreeViewAction)
                menu.addAction(actionExportSynchronizationParameters)
                menu.addSeparator()

                #修改密码
                actionExportUpdaetePassword = QAction("更新密码", menu)
                actionExportUpdaetePassword.setData(index)
                actionExportUpdaetePassword.triggered.connect(self.onTreeViewAction)
                menu.addAction(actionExportUpdaetePassword)
                menu.addSeparator()

                actionexpansion = QAction("全部展开", menu)
                actionexpansion.setData(index)
                actionexpansion.triggered.connect(self.onTreeViewAction)
                menu.addAction(actionexpansion)
                menu.addSeparator()

                actionFold = QAction("全部折叠", menu)
                actionFold.setData(index)
                actionFold.triggered.connect(self.onTreeViewAction)
                menu.addAction(actionFold)
                menu.addSeparator()
        else:
            print('无效的index')

        menu.exec_(self.treeView1.mapToGlobal(point))
    def getConifgData(self):
        data = {}
        data['DefaultPassword'] = self.lineEditPassword.text()
        data['is_Pause'] = self.checkBoxPause.isChecked()
        data['is_Balance'] = self.checkBoxBalance.isChecked()
        lst = []
        lst.append(self.lineEditPrefix.text())
        lst.append(self.lineEditSuffix.text())
        lst.append(self.lineEditPrefix.text() + self.lineEditSuffix.text())
        lst.append(self.lineEditSuffix.text() + self.lineEditPrefix.text())
        data['Accounts'] = lst
        return data
    def onTreeViewAction(self):
        action: QAction = self.sender()
        index: QModelIndex = action.data()
        if action.text() != '粘贴':
            self.copyAccountTreeItemList.clear()
        if action.text() == "刷新":
            accountTreeItem: AccountTreeItem = index.internalPointer()
            self.synchronizeSubNodeData(accountTreeItem)
        elif action.text() == "查看":
            if index.isValid():
                accountTreeItem: AccountTreeItem = index.internalPointer()
                parent = self.model1.get_top_level_parent(accountTreeItem)
                if parent:
                    fictionalSite: FictionalSite = self.fictionalSiteModel.findFictionalSite(parent.getTopic())
                    if fictionalSite:
                        customDialog = CustomDialog(self)
                        customDialog.setFictionalSite(fictionalSite)
                        customDialog.setAccountTreeItem(accountTreeItem)
                        customDialog.setWindowTitle(accountTreeItem.account + '详情')
                        customDialog.exec_()
        elif action.text() == "复制":
            accountTreeItem: AccountTreeItem = index.internalPointer()
            if accountTreeItem:
                self.copyAccountTreeItemList.append(copy.deepcopy(accountTreeItem))
                fadeOutLabel = FadeInOutLabel(f'复制{accountTreeItem.account}成功', duration=1500)
                fadeOutLabel.resize(200, 100)
                fadeOutLabel.show()
                # self.worker = Worker(accountTreeItem)
                # self.thread = QThread()
                #
                # # 将 Worker 移动到新线程中
                # self.worker.moveToThread(self.thread)
                # # 连接信号和槽
                # self.thread.started.connect(self.worker.run)
                # self.worker.finished.connect(self.on_json_generated)
                # self.worker.finished.connect(self.thread.quit)
                # self.worker.finished.connect(self.worker.deleteLater)
                # self.thread.finished.connect(self.thread.deleteLater)
                # self.thread.start()
                #print(f'accountTreeItem:{accountTreeItem.to_json()}')
        elif action.text() == "粘贴":
            if self.copyAccountTreeItemList and index.isValid():
                try:
                    actionAccountTreeItem: AccountTreeItem = index.internalPointer()
                    # 确保新的行号不超出范围
                    self.model1.beginInsertRows(index, index.row(), index.row())
                    for item in self.copyAccountTreeItemList:
                        if int(item.member_level) == (int(actionAccountTreeItem.member_level) - 1) and \
                                actionAccountTreeItem.accountExists(item.account) is False:
                            # 将复制的节点添加为目标节点的子节点
                            item.setisSysRecursive(False)
                            item.parent_id = actionAccountTreeItem.member_id
                            item.parentItem = actionAccountTreeItem
                            item.member_id = Util.generate_custom_unique_id()
                            item.distributorId()
                            item.domain = actionAccountTreeItem.domain
                            actionAccountTreeItem.appendChild(item)
                    index1 = self.model1.index(index.row(), 0, QModelIndex())
                    index2 = self.model1.index(index.row(), self.model1.columnCount() - 1, QModelIndex())
                    self.model1.dataChanged.emit(index1, index2)
                    self.model1.endInsertRows()
                    # 展开树视图中的目标节点
                    self.treeView1.expand(index)
                except Exception as e:
                    print(f'粘贴操作失败: {e}')
            else:
                print('无效的复制节点或索引')
        elif action.text() == "删除":
            if index.isValid():
                self.model1.removeAccountTreeItemByIndex(index)
        elif action.text() == "复制大股东":
            accountTreeItem: AccountTreeItem = index.internalPointer()
            if accountTreeItem:
                self.copyAccountTreeItemList = self.copyType(5, accountTreeItem)
                fadeOutLabel = FadeInOutLabel(f'复制大股东共:{len(self.copyAccountTreeItemList)}', duration=1500)
                fadeOutLabel.resize(200, 100)
                fadeOutLabel.show()
        elif action.text() == '复制股东':
            accountTreeItem: AccountTreeItem = index.internalPointer()
            if accountTreeItem:
                self.copyAccountTreeItemList = self.copyType(4, accountTreeItem)
                fadeOutLabel = FadeInOutLabel(f'复制股东共:{len(self.copyAccountTreeItemList)}', duration=1500)
                fadeOutLabel.resize(200, 100)
                fadeOutLabel.show()
        elif action.text() == "复制总代理":
            accountTreeItem: AccountTreeItem = index.internalPointer()
            if accountTreeItem:
                self.copyAccountTreeItemList = self.copyType(3, accountTreeItem)
                fadeOutLabel = FadeInOutLabel(f'复制总代理共:{len(self.copyAccountTreeItemList)}', duration=1500)
                fadeOutLabel.resize(200, 100)
                fadeOutLabel.show()
        elif action.text() == "复制代理":
            accountTreeItem: AccountTreeItem = index.internalPointer()
            if accountTreeItem:
                self.copyAccountTreeItemList = self.copyType(2, accountTreeItem)
                fadeOutLabel = FadeInOutLabel(f'复制代理共:{len(self.copyAccountTreeItemList)}', duration=1500)
                fadeOutLabel.resize(200, 100)
                fadeOutLabel.show()
        elif action.text() == "复制会员":
            accountTreeItem: AccountTreeItem = index.internalPointer()
            if accountTreeItem:
                self.copyAccountTreeItemList = self.copyType(1, accountTreeItem)
                fadeOutLabel = FadeInOutLabel(f'会员代理共:{len(self.copyAccountTreeItemList)}', duration=1500)
                fadeOutLabel.resize(200, 100)
                fadeOutLabel.show()
        elif action.text() == "全部展开":
            self.treeView1.expandAll()
        elif action.text() == "全部折叠":
            self.treeView1.collapseAll()
        elif action.text() == "同步账户":
            accountTreeItem: AccountTreeItem = index.internalPointer()
            if accountTreeItem:
                parent = self.model1.get_top_level_parent(accountTreeItem)
                if parent:
                    fictionalSite: FictionalSite = self.fictionalSiteModel.findFictionalSite(parent.getTopic())
                    if fictionalSite:
                        data = self.getConifgData()
                        fictionalSite.SynchronizeAccounts(accountTreeItem, data)
        elif action.text() == "刷新全部":
            accountTreeItem: AccountTreeItem = index.internalPointer()
            if accountTreeItem and int(accountTreeItem.member_level) > 1:
                self.synchronizeSubNodeData(accountTreeItem, isAuto=True)
        elif action.text() == "月报":
            accountTreeItem: AccountTreeItem = index.internalPointer()
            parent = self.model1.get_top_level_parent(accountTreeItem)
            if parent:
                fictionalSite: FictionalSite = self.fictionalSiteModel.findFictionalSite(parent.getTopic())
                if fictionalSite:
                    dialog = MonthSelectionDialog()
                    if dialog.exec_() == dialog.Accepted:
                        selected_month = dialog.selected_month
                        print('最终选择的月份为:', selected_month)
                    data = fictionalSite.GetMonthReport('month', accountTreeItem.member_id, accountTreeItem.member_level,
                                                    accountTreeItem.account, selected_month)

                    if data:
                        Total = data['Total']
                        accountTreeItem.MemberMonthReport.update_from_json(Total)
        elif action.text() == "月报全部":
            accountTreeItem: AccountTreeItem = index.internalPointer()
            parent = self.model1.get_top_level_parent(accountTreeItem)
            if parent:
                fictionalSite: FictionalSite = self.fictionalSiteModel.findFictionalSite(parent.getTopic())
                if fictionalSite:
                    dialog = MonthSelectionDialog()
                    if dialog.exec_() == dialog.Accepted:
                        selected_month = dialog.selected_month
                        print('最终选择的月份为:', selected_month)
                        fictionalSite.GetMonthReportAuto(accountTreeItem, selected_month)
        elif action.text() == "导出月报":
            accountTreeItem: AccountTreeItem = index.internalPointer()
            if accountTreeItem:
                full_info = accountTreeItem.get_info()
                if full_info:
                    file_path, _ = QFileDialog.getSaveFileName(None, "保存文件", "", "Text Files (*.txt)")
                    if file_path:
                        with open(file_path, 'w') as file:
                            file.write(full_info)
        elif action.text() == '同步参数':
            accountTreeItem: AccountTreeItem = index.internalPointer()
            if accountTreeItem:
                # 输入网址
                domain, ok = QInputDialog.getText(self, "输入网址", "请输入网址")
                if ok and domain:  # 确保用户输入了网址并确认
                    id, ok = QInputDialog.getText(self, "输入账号", "请输入id")
                    if ok and id:  # 确保用户输入了账号并确认
                        siteTopic = f'{domain}-{id}'
                        accountTreeItemData = self.model1.accountTreeItemData
                        if siteTopic in accountTreeItemData:
                            targetAccountTreeItem = accountTreeItemData[siteTopic]
                            parent = self.model1.get_top_level_parent(accountTreeItem)
                            if parent:
                                fictionalSite: FictionalSite = self.fictionalSiteModel.findFictionalSite(
                                    parent.getTopic())
                                if fictionalSite:
                                    fictionalSite.synchronizationParameters(accountTreeItem, targetAccountTreeItem)  # 在这里添加处理逻辑
                        else:
                            QMessageBox.warning(self, "错误", "未找到该会员")

        elif action.text() == "更新密码":
            accountTreeItem: AccountTreeItem = index.internalPointer()
            parent = self.model1.get_top_level_parent(accountTreeItem)
            if parent:
                fictionalSite: FictionalSite = self.fictionalSiteModel.findFictionalSite(parent.getTopic())
                if fictionalSite:
                    #提示输入密码
                    password, result = QInputDialog.getText(self, "修改密码", "请输入密码")
                    if result:
                        print(f'密码为:{password}')
                        fictionalSite.UpdatePassword(accountTreeItem, password)
        elif action.text() == "检测参数":
            accountTreeItem: AccountTreeItem = index.internalPointer()
            if accountTreeItem:
                self.checkMember(accountTreeItem)


        if action.objectName() == 'actionCreateAccount':
            if index.isValid():
                accountTreeItem: AccountTreeItem = index.internalPointer()
                parent = self.model1.get_top_level_parent(accountTreeItem)
                if parent:
                    fictionalSite: FictionalSite = self.fictionalSiteModel.findFictionalSite(parent.getTopic())
                    if fictionalSite:
                        createAccountDialog = CreateAccountDialog(self)
                        createAccountDialog.setFictionalSite(fictionalSite)
                        createAccountDialog.setAccountTreeItem(accountTreeItem)
                        createAccountDialog.exec_()
                        print('aaaa', createAccountDialog.result())
                        if createAccountDialog.result() == createAccountDialog.Accepted:
                            pass

    def checkMember(self,accountTreeItem:AccountTreeItem):
        if accountTreeItem:
            if accountTreeItem.member is None:
                if accountTreeItem.member_level == 1:
                    self.synchronizeSubNodeData(accountTreeItem.parentItem)
                else:
                    self.synchronizeSubNodeData(accountTreeItem)
            for child in accountTreeItem.childItems:
                self.checkMember(child)
    def copyType(self, level: int, accountTreeItem: AccountTreeItem):
        tempAccountTreeItem = copy.deepcopy(accountTreeItem)
        return tempAccountTreeItem.findChildrenByMemberLevel(level)
    def on_json_generated(self, json_data):
        pass
    def synchronizeSubNodeData(self, accountTreeItem: AccountTreeItem, isAuto: bool = False):
        if isinstance(accountTreeItem, AccountTreeItem):
            parent = self.model1.get_top_level_parent(accountTreeItem)
            if parent:
                muberids = accountTreeItem.traverse()
                #print(f'账号{parent.getTopic()}')
                #print(f'刷新项{accountTreeItem.traverse()}')
                fictionalSite: FictionalSite = self.fictionalSiteModel.findFictionalSite(parent.getTopic())
                if fictionalSite:
                    fictionalSite.GetAccountList(muberids, isAuto)
    def showTableViewAccountsContextMenu(self, point):
        menu = QMenu(self)
        selected_indexes = self.tableViewAccounts.selectedIndexes()
        if selected_indexes:
            fictionalSite: FictionalSite = selected_indexes[0].internalPointer()
            if fictionalSite:
                if fictionalSite.state == NotLoggedIn:
                    actionLogin = QAction("登录", menu)
                    actionLogin.setData(selected_indexes[0])
                    actionLogin.triggered.connect(self.onAction)
                    menu.addAction(actionLogin)
                    menu.addSeparator()
                elif fictionalSite.state == LoginSucceeded:
                    synData = QAction('同步数据', menu)
                    synData.setData(selected_indexes[0])
                    synData.triggered.connect(self.onAction)
                    menu.addAction(synData)
                    menu.addSeparator()
                    relist = QAction('重新登录', menu)
                    relist.setData(selected_indexes[0])
                    relist.triggered.connect(self.onAction)
                    menu.addAction(relist)
                    menu.addSeparator()
                    viewdata = QAction("查看数据", menu)
                    viewdata.triggered.connect(self.onAction)
                    viewdata.setData(selected_indexes[0])
                    menu.addAction(viewdata)
                    menu.addSeparator()
                    actionOutLogin = QAction("退出", menu)
                    actionOutLogin.setData(selected_indexes[0])
                    actionOutLogin.triggered.connect(self.onAction)
                    menu.addAction(actionOutLogin)
                    menu.addSeparator()
                removeLogin = QAction("删除", menu)
                removeLogin.setData(selected_indexes[0])
                removeLogin.triggered.connect(self.onAction)
                menu.addAction(removeLogin)
                menu.addSeparator()
        actionAddFenghuangMember = QAction("添加", menu)
        actionAddFenghuangMember.triggered.connect(self.onAction)
        menu.addAction(actionAddFenghuangMember)
        menu.addSeparator()
        menu.exec_(self.tableViewAccounts.mapToGlobal(point))
    def onAction(self):
        action: QAction = self.sender()
        index: QModelIndex = action.data()
        if action:
            if action.text() == '登录':
                fictionalSite: FictionalSite = index.internalPointer()
                if fictionalSite and fictionalSite.state == NotLoggedIn:
                    fictionalSite.login()
            elif action.text() == '添加':
                addSiteDialog = AddSiteDialog(self)
                addSiteDialog.setWindowTitle('添加账户')
                result = addSiteDialog.exec_()
                if result:
                    data = addSiteDialog.Data
                    if data:
                        account = data['Account']
                        password = data['Password']
                        url = data['Url']
                        siteType = data['SiteType']
                        self.buildSite(account, password, url, siteType)
            elif action.text() == '删除':
                index: QModelIndex = action.data()
                self.fictionalSiteModel.removeFictionalSite(index)
            elif action.text() == '重新登录':
                fictionalSite: FictionalSite = index.internalPointer()
                if fictionalSite and fictionalSite.state != SynData:
                    fictionalSite.setState(NotLoggedIn)
                    fictionalSite.login()
    def buildSite(self, account: str, password: str, url: str, siteType: str):
        site = SiteManager.Manager(account, password, url, siteType)
        if site:
            site.changedSiteData.connect(self.onfictionalSite)
            site.changedAccountData.connect(self.onSiteAccount)
            site.changedCreateAccountId.connect(self.onChangeAccountId)
            site.changedActiongMsg.connect(self.onSiteActiongMsg)
            self.fictionalSiteModel.addFictionalSite(site)
    def onfictionalSite(self, fictionalSite: FictionalSite):
        if fictionalSite:
            self.fictionalSiteModel.onNetDisk(fictionalSite)
    def initeData(self):
        info = TestData.info_data[0]
        root: AccountTreeItem = AccountTreeItem()
        root.account = info["account"]
        root.member_id = info["member_id"]
        root.member_level = info["member_level"]
        root.credit = info["credit"]
        root.credit_balance = info["credit_balance"]
        root.credit_assigned = info["credit_assigned"]
        root.is_period_open = info["is_period_open"]
        root.is_cash = info["is_cash"]
        self.model1.addAccountItem1(root)

        lst = TestData.list_data

        for item in lst:
            child_item = AccountTreeItem()
            child_item.account = item["account"]
            child_item.member_id = item["member_id"]
            child_item.member_level = item["member_level"]
            child_item.credit = item["credit"]
            child_item.credit_balance = item["credit_balance"]
            #child_item.credit_assigned = item["credit_assigned"]
            #child_item.is_period_open = item["is_period_open"]
            child_item.is_cash = item["is_cash"]
            child_item.company_id = item["company_id"]
            child_item.nick_name = item["nick_name"]
            child_item.parent_id = item["parent_id"]
            child_item.parent_member_level = item["parent_member_level"]
            child_item.self_hold_rate = item["self_hold_rate"]
            child_item.parent_hold_rate = item["parent_hold_rate"]
            child_item.total_hold_rate = item["total_hold_rate"]
            child_item.updated_on = item["updated_on"]
            child_item.ip_address = item["ip_address"]
            child_item.ip_address_extension = item["ip_address_extension"]
            child_item.update_by = item["update_by"]
            child_item.is_disable = item["is_disable"]
            child_item.is_pause = item["is_pause"]
            child_item.sms_status = item["sms_status"]
            child_item.ga_status = item["ga_status"]
            child_item.is_bind = item["is_bind"]
            self.model1.addAccountItem1(child_item)
    def initHeaderBtn(self):
        buttons = self.findChildren(QPushButton)
        for button in buttons:
            button.setCheckable(True)  # 设置按钮为可选中状态
            button.clicked.connect(self.onHandleButtonClick)

        # 设置初始选中按钮
        self.findChild(QPushButton, "btnHome").setChecked(True)
        self.updateButtonStyles()
        self.setStackedWidgetIndex(self.findChild(QPushButton, "btnHome"))
    def updateButtonStyles(self):
        buttons = self.findChildren(QPushButton)
        for button in buttons:
            if button.isChecked():
                button.setStyleSheet("background-color: #005BBB; color: white;")
            else:
                button.setStyleSheet("background-color: #007AFF; color: white;")
    def onHandleButtonClick(self):
        button: QPushButton = self.sender()
        for btn in self.findChildren(QPushButton):
            btn.setChecked(False)
        button.setChecked(True)
        self.updateButtonStyles()

        # 根据按钮名称切换页面
        if button.objectName() == "btnHome":
            self.stackedWidget.setCurrentIndex(0)
            print("主页")
            #self.stackedWidget.setCurrentIndex(0)
        elif button.objectName() == "btnSettings":
            #self.stackedWidget.setCurrentIndex(1)
            print("设置")
        self.setStackedWidgetIndex(button)
    def setStackedWidgetIndex(self, button: QPushButton):
        for index, btn in enumerate(self.findChildren(QPushButton)):
            if btn == button:
                self.stackedWidget.setCurrentIndex(index)
                break
    def onSiteAccount(self, data: dict):
        site: FictionalSite = self.sender()
        if data and site:
            info = data.get('Info')[0]
            root: AccountTreeItem = AccountTreeItem()
            root.account = info["account"]
            root.member_id = info["member_id"]
            root.member_level = info["member_level"]
            root.credit = info["credit"]
            root.credit_balance = info["credit_balance"]
            root.credit_assigned = info["credit_assigned"]
            root.is_period_open = info["is_period_open"]
            root.is_cash = info["is_cash"]
            root.domain = site.getDomain()
            memberList = data.get('Member')

            for item in memberList:
                member = Member()
                member.parent_member_id = item["parent_member_id"]
                member.parent_account = item["parent_account"]
                member.hold_rate_max = item["hold_rate_max"]
                member.parent_member_level = item["parent_member_level"]
                member.parent_credit = item["parent_credit"]
                member.parent_credit_balance = item["parent_credit_balance"]
                member.parent_cadit_assigned = item["parent_credit_assigned"]
                member.member_id = item["member_id"]
                member.account = item["account"]
                member.email = item["email"]
                member.member_level = item["member_level"]
                member.nick_name = item["nick_name"]
                member.is_pause = item["is_pause"]
                member.is_disable = item["is_disable"]
                member.must_change_pwd = item["must_change_pwd"]
                member.contribution_rate = item["contribution_rate"]
                member.contribution_max_limit = item["contribution_max_limit"]
                member.contact_phone = item["contact_phone"]
                member.self_hold_rate = item["self_hold_rate"]
                member.parent_hold_rate = item["parent_hold_rate"]
                member.credit = item["credit"]
                member.credit_balance = item["credit_balance"]
                member.credit_assigned = item["credit_assigned"]
                member.company_id = item["company_id"]
                member.allow_view_higher = item["allow_view_higher"]
                member.juior_count = item["juior_count"]
                member.is_period_open = item["is_period_open"]
                member.is_use_admin_pwd = item["is_use_admin_pwd"]
                member.one_bet_or_one_item_close = item["one_bet_or_one_item_close"]
                member.shareholder_lower_return_water_limit = item["shareholder_lower_return_water_limit"]
                member.big_shareholder_report_show_benefit = item["big_shareholder_report_show_benefit"]
                member.limit_big_shareholder_modify_return_water = item["limit_big_shareholder_modify_return_water"]
                member.is_cash = item["is_cash"]
                member.has_custom_account = item["has_custom_account"]
                root.member = member
                root.parent_id = str(member.parent_member_id)
                break

            isAouto = data.get('isAouto')
            oods = data.get('Odds')
            for item in oods:
                memberOdd = MemberOdd()
                memberOdd.no_type_name = item.get('no_type_name') #item["no_type_name"]
                memberOdd.fix_num = item.get('fix_num') #item["fix_num"]
                memberOdd.dict_no_type_id = item.get('dict_no_type_id') #item["dict_no_type_id"]
                memberOdd.min_bet = item.get('min_bet') #item["min_bet"]
                memberOdd.odds_max_limit1 = item.get('odds_max_limit1') #item["odds_max_limit1"]
                memberOdd.odds_max_limit2 = item.get('odds_max_limit2') #item["odds_max_limit2"]
                memberOdd.odds_max_limit3 = item.get('odds_max_limit3') #item["odds_max_limit3"]
                memberOdd.odds_max_limit4 = item.get('odds_max_limit4') #item["odds_max_limit4"]
                memberOdd.one_bet_limit = item.get('one_bet_limit') #item["one_bet_limit"]
                memberOdd.one_item_limit = item.get('one_item_limit') # item["one_item_limit"]
                memberOdd.hold_money = item.get('hold_money') # item["hold_money"]
                memberOdd.parent_return_water_rate = item.get('parent_return_water_rate') #item["parent_return_water_rate"]
                memberOdd.odds1 = item.get('odds1') #item["odds1"]
                memberOdd.odds2 = item.get('odds2') #item["odds2"]
                memberOdd.odds3 = item.get('odds3') #item["odds3"]
                memberOdd.odds4 = item.get('odds4') #item["odds4"]
                memberOdd.return_water_min = item.get('return_water_min')   #item["return_water_min"]
                memberOdd.return_water_sum = item.get('return_water_sum')   #item["return_water_sum"]
                memberOdd.return_water_max = item.get('return_water_max')   #item["return_water_max"]
                memberOdd.return_water_diff1 = item.get('return_water_diff1') #item["return_water_diff1"]
                memberOdd.return_water_diff2 = item.get('return_water_diff2') #item["return_water_diff2"]
                memberOdd.return_water_diff3 = item.get('return_water_diff3') #item["return_water_diff3"]
                memberOdd.return_water_diff4 = item.get('return_water_diff4') #item["return_water_diff4"]
                root.Odds.append(memberOdd)

            existAccountTreeItem: AccountTreeItem = self.model1.findItemById1(root.member_id, root.domain)
            if existAccountTreeItem is None:
                self.model1.addAccountItem1(root)
                # res, index = self.model1.addAccountItem1(root)
                # if res:
                #     print(f'同步{root.account}    {root.member_id}')
                #     self.synchronizeSubNodeData(root, isAouto)
                # if index.isValid():
                #     self.treeView1.expand(index)
            else:
                existAccountTreeItem.member = root.member
                existAccountTreeItem.Odds = root.Odds

            lst = data.get('List')

            for item in lst:
                child_item = AccountTreeItem()
                child_item.account = item["account"]
                child_item.member_id = item["member_id"]
                child_item.member_level = item["member_level"]
                child_item.credit = item["credit"]
                child_item.credit_balance = item["credit_balance"]
                # child_item.credit_assigned = item["credit_assigned"]
                # child_item.is_period_open = item["is_period_open"]
                child_item.is_cash = item["is_cash"]
                child_item.company_id = item["company_id"]
                child_item.nick_name = item["nick_name"]
                child_item.parent_id = item["parent_id"]
                child_item.parent_member_level = item["parent_member_level"]
                child_item.self_hold_rate = item["self_hold_rate"]
                child_item.parent_hold_rate = item["parent_hold_rate"]
                child_item.total_hold_rate = item["total_hold_rate"]
                child_item.updated_on = item["updated_on"]
                child_item.ip_address = item["ip_address"]
                child_item.ip_address_extension = item["ip_address_extension"]
                child_item.update_by = item["update_by"]
                child_item.is_disable = item["is_disable"]
                child_item.is_pause = item["is_pause"]
                child_item.sms_status = item["sms_status"]
                child_item.ga_status = item["ga_status"]
                child_item.is_bind = item["is_bind"]
                child_item.domain = site.getDomain()
                #print(f'数据:{child_item.account} {child_item.is_pause} {child_item.is_disable}')
                #res1, index1 = self.model1.addAccountItem1(child_item)
                self.model1.addAccountItem1(child_item)
                if isAouto:
                    self.synchronizeSubNodeData(child_item, isAouto)
                # if res1 and isAouto:
                #     self.synchronizeSubNodeData(child_item, isAouto)
                # if index1.isValid():
                #     self.treeView1.expand(index1)

                # if index1.isValid():
                #     self.treeView1.expand(index1)
                #     print('展开', index.row(), index.column())
            #self.treeView1.expandAll()
    def onChangeAccountId(self, old_member_id, new_member_id, parent_member_id):
        self.model1.updateMemberId(old_member_id, new_member_id, parent_member_id)
    def onSiteActiongMsg(self, msg: str):
        self.statusbar.showMessage(msg)

# Press the green button in the gutter to run the script.
if __name__ == "__main__":
    app = QApplication(sys.argv)
    stylesheet = load_stylesheet('style.qss')
    if stylesheet:
        app.setStyleSheet(stylesheet)
    else:
        # 弹出一个警告对话框，告知用户 QSS 文件加载失败
        QMessageBox.warning(None, "Warning",
                            "Failed to load stylesheet. The application will run without custom styles.")
    main_window = MainWindou()
    main_window.show()
    sys.exit(app.exec_())

# See PyCharm help at https://www.jetbrains.com/help/pycharm/
