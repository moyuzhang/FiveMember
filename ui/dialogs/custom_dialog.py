import json
import requests
from PyQt5.QtWidgets import QDialog, QMessageBox, QHeaderView
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QStandardItemModel, QStandardItem

from ui.generated import Ui_CustomDialog
from Model import OddsTableModel
from Site import FictionalSite
from common import AccountTreeItem
from utils import Util
from ui.widgets import FadeInOutLabel
from data import TestData


class CustomDialog(Ui_CustomDialog, QDialog):
    """账户详情对话框"""

    def __init__(self, parent=None):
        super(CustomDialog, self).__init__(parent)
        self.setupUi(self)
        self.btnConfirm.clicked.connect(self.onConfirm)
        self.btnCancel.clicked.connect(self.onCancel)
        self._accountTreeItem = None
        self.tableView.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tableView.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.tableView.resizeColumnsToContents()
        # 提交数据 0 启用 1停用 2暂停下注
        self.status = 0  # 0 正常 1 提交 2 提交过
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
        for i in range(count + 1):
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
                    error_message = f"JSON 解码错误: {str(e)}"
                    print(error_message)
                    fadeOutLabel = FadeInOutLabel(f'保存失败', duration=1500)
                    fadeOutLabel.resize(200, 100)
                    fadeOutLabel.show()

    def onCancel(self):
        self.reject()
