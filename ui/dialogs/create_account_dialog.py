from PyQt5 import QtGui
from PyQt5.QtWidgets import QDialog, QMessageBox

from ui.generated import Ui_CreateAccountDialog
from Site import FictionalSite
from common import AccountTreeItem


class CreateAccountDialog(Ui_CreateAccountDialog, QDialog):
    """创建账户对话框"""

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
                self.labelCaptcha.setPixmap(pixmap)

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
