from PyQt5.QtWidgets import QDialog
from ui.generated import Ui_Dialog


class AddSiteDialog(Ui_Dialog, QDialog):
    """添加站点对话框"""

    def __init__(self, parent=None):
        super(AddSiteDialog, self).__init__(parent)
        self.setupUi(self)
        self.btnConfirm.clicked.connect(self.onConfirm)
        self.btnCancel.clicked.connect(self.onCancel)
        self.Data = {}

    def onConfirm(self):
        self.Data = {}
        self.Data['Account'] = self.lineEditAccount.text()
        self.Data['Password'] = self.lineEditPassword.text()
        self.Data['Url'] = self.lineEditUrl.text()
        self.Data['SiteType'] = self.comboBox.currentText()
        self.accept()

    def onCancel(self):
        self.reject()
