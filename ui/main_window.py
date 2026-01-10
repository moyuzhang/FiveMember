import copy
import os
from PyQt5.QtGui import QGuiApplication
from PyQt5.QtWidgets import (QMainWindow, QMenu, QAction, QHeaderView, QWidget,
                             QMessageBox, QVBoxLayout, QPushButton, QFileDialog, QInputDialog)
from PyQt5.QtCore import QModelIndex, Qt

from Model import AccountTreeModel, AccountTableModel
from common import AccountTreeItem, Member, MemberOdd
from ui.generated import Ui_MainWindow
from data import TestData
from Site import FictionalSite, SiteManager, NotLoggedIn, LoginSucceeded, SynData
from config import ConfigSingleton
from services import IPPool
from utils import Util

from ui.widgets import FadeInOutLabel, DragDropTreeView
from ui.dialogs import MonthSelectionDialog, CreateAccountDialog, CustomDialog, AddSiteDialog


class MainWindou(QMainWindow, Ui_MainWindow):
    """主窗口"""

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
        # 自动加载账户文件
        self.loadAccountsFromFile()

    def loadAccountsFromFile(self, filename: str = 'account.ini'):
        """从文件加载账户并自动添加"""
        if not os.path.exists(filename):
            print(f"账户文件 {filename} 不存在")
            return

        try:
            with open(filename, 'r', encoding='utf-8') as f:
                content = f.read()

            # 按空行分割账户块
            blocks = content.strip().split('\n\n')

            for block in blocks:
                lines = [line.strip() for line in block.strip().split('\n') if line.strip()]
                if len(lines) >= 4:
                    url = lines[0]
                    account = lines[1]
                    password = lines[2]
                    siteType = lines[3]
                    print(f"加载账户: {account} @ {url}")
                    self.buildSite(account, password, url, siteType)
                elif len(lines) > 0:
                    print(f"账户格式不完整，跳过: {lines}")

        except Exception as e:
            print(f"加载账户文件失败: {e}")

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

    def handle_treeView_doubleClicked(self, index: QModelIndex):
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
                    actionFetchAll = QAction("采集全部账户", menu)
                    actionFetchAll.setData(index)
                    actionFetchAll.triggered.connect(self.onTreeViewAction)
                    menu.addAction(actionFetchAll)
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

                actionMonthReportAll = QAction("月报全部", menu)
                actionMonthReportAll.setData(index)
                actionMonthReportAll.triggered.connect(self.onTreeViewAction)
                menu.addAction(actionMonthReportAll)
                menu.addSeparator()

                actionExportMonthReport = QAction("导出月报", menu)
                actionExportMonthReport.setData(index)
                actionExportMonthReport.triggered.connect(self.onTreeViewAction)
                menu.addAction(actionExportMonthReport)
                menu.addSeparator()

                actionExportSynchronizationParameters = QAction("同步参数", menu)
                actionExportSynchronizationParameters.setData(index)
                actionExportSynchronizationParameters.triggered.connect(self.onTreeViewAction)
                menu.addAction(actionExportSynchronizationParameters)
                menu.addSeparator()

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
        elif action.text() == "粘贴":
            if self.copyAccountTreeItemList and index.isValid():
                try:
                    actionAccountTreeItem: AccountTreeItem = index.internalPointer()
                    self.model1.beginInsertRows(index, index.row(), index.row())
                    for item in self.copyAccountTreeItemList:
                        if int(item.member_level) == (int(actionAccountTreeItem.member_level) - 1) and \
                                actionAccountTreeItem.accountExists(item.account) is False:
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
        elif action.text() == "采集全部账户":
            accountTreeItem: AccountTreeItem = index.internalPointer()
            if accountTreeItem:
                parent = self.model1.get_top_level_parent(accountTreeItem)
                if parent:
                    fictionalSite: FictionalSite = self.fictionalSiteModel.findFictionalSite(parent.getTopic())
                    if fictionalSite:
                        fictionalSite.GetAllAccountsRecursive()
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
                domain, ok = QInputDialog.getText(self, "输入网址", "请输入网址")
                if ok and domain:
                    id, ok = QInputDialog.getText(self, "输入账号", "请输入id")
                    if ok and id:
                        siteTopic = f'{domain}-{id}'
                        accountTreeItemData = self.model1.accountTreeItemData
                        if siteTopic in accountTreeItemData:
                            targetAccountTreeItem = accountTreeItemData[siteTopic]
                            parent = self.model1.get_top_level_parent(accountTreeItem)
                            if parent:
                                fictionalSite: FictionalSite = self.fictionalSiteModel.findFictionalSite(
                                    parent.getTopic())
                                if fictionalSite:
                                    fictionalSite.synchronizationParameters(accountTreeItem, targetAccountTreeItem)
                        else:
                            QMessageBox.warning(self, "错误", "未找到该会员")
        elif action.text() == "更新密码":
            accountTreeItem: AccountTreeItem = index.internalPointer()
            parent = self.model1.get_top_level_parent(accountTreeItem)
            if parent:
                fictionalSite: FictionalSite = self.fictionalSiteModel.findFictionalSite(parent.getTopic())
                if fictionalSite:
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

    def checkMember(self, accountTreeItem: AccountTreeItem):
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
            site.recursiveFetchAccountData.connect(self.onRecursiveFetchAccountData, Qt.QueuedConnection)
            site.recursiveFetchProgress.connect(self.onRecursiveFetchProgress, Qt.QueuedConnection)
            site.recursiveFetchStarted.connect(self.onRecursiveFetchStarted, Qt.QueuedConnection)
            site.recursiveFetchCompleted.connect(self.onRecursiveFetchCompleted, Qt.QueuedConnection)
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
            button.setCheckable(True)
            button.clicked.connect(self.onHandleButtonClick)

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

        if button.objectName() == "btnHome":
            self.stackedWidget.setCurrentIndex(0)
            print("主页")
        elif button.objectName() == "btnSettings":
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
                memberOdd.no_type_name = item.get('no_type_name')
                memberOdd.fix_num = item.get('fix_num')
                memberOdd.dict_no_type_id = item.get('dict_no_type_id')
                memberOdd.min_bet = item.get('min_bet')
                memberOdd.odds_max_limit1 = item.get('odds_max_limit1')
                memberOdd.odds_max_limit2 = item.get('odds_max_limit2')
                memberOdd.odds_max_limit3 = item.get('odds_max_limit3')
                memberOdd.odds_max_limit4 = item.get('odds_max_limit4')
                memberOdd.one_bet_limit = item.get('one_bet_limit')
                memberOdd.one_item_limit = item.get('one_item_limit')
                memberOdd.hold_money = item.get('hold_money')
                memberOdd.parent_return_water_rate = item.get('parent_return_water_rate')
                memberOdd.odds1 = item.get('odds1')
                memberOdd.odds2 = item.get('odds2')
                memberOdd.odds3 = item.get('odds3')
                memberOdd.odds4 = item.get('odds4')
                memberOdd.return_water_min = item.get('return_water_min')
                memberOdd.return_water_sum = item.get('return_water_sum')
                memberOdd.return_water_max = item.get('return_water_max')
                memberOdd.return_water_diff1 = item.get('return_water_diff1')
                memberOdd.return_water_diff2 = item.get('return_water_diff2')
                memberOdd.return_water_diff3 = item.get('return_water_diff3')
                memberOdd.return_water_diff4 = item.get('return_water_diff4')
                root.Odds.append(memberOdd)

            existAccountTreeItem: AccountTreeItem = self.model1.findItemById(root.member_id, root.domain)
            if existAccountTreeItem is None:
                self.model1.addAccountItem1(root)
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
                self.model1.addAccountItem1(child_item)
                if isAouto:
                    self.synchronizeSubNodeData(child_item, isAouto)

    def onChangeAccountId(self, old_member_id, new_member_id, parent_member_id):
        self.model1.updateMemberId(old_member_id, new_member_id, parent_member_id)

    def onSiteActiongMsg(self, msg: str):
        self.statusbar.showMessage(msg)

    def onRecursiveFetchAccountData(self, item: dict):
        """动态添加账户到树视图 - 递归获取时每获取一个账户就调用"""
        site: FictionalSite = self.sender()
        if item and site:
            child_item = AccountTreeItem()
            child_item.account = item.get("account", "")
            child_item.member_id = item.get("member_id", "")
            child_item.member_level = item.get("member_level", "")
            child_item.credit = item.get("credit", 0)
            child_item.credit_balance = item.get("credit_balance", 0)
            child_item.is_cash = item.get("is_cash", 0)
            child_item.company_id = item.get("company_id", "")
            child_item.nick_name = item.get("nick_name", "")
            child_item.parent_id = item.get("parent_id", "")
            child_item.parent_member_level = item.get("parent_member_level", "")
            child_item.self_hold_rate = item.get("self_hold_rate", 0)
            child_item.parent_hold_rate = item.get("parent_hold_rate", 0)
            child_item.total_hold_rate = item.get("total_hold_rate", 0)
            child_item.updated_on = item.get("updated_on", "")
            child_item.ip_address = item.get("ip_address", "")
            child_item.ip_address_extension = item.get("ip_address_extension", "")
            child_item.update_by = item.get("update_by", "")
            child_item.is_disable = item.get("is_disable", 0)
            child_item.is_pause = item.get("is_pause", 0)
            child_item.sms_status = item.get("sms_status", 0)
            child_item.ga_status = item.get("ga_status", 0)
            child_item.is_bind = item.get("is_bind", 0)
            child_item.domain = item.get("_domain", site.getDomain())
            child_item.isNewlyAdded = False
            self.model1.addAccountItem1(child_item)

    def onRecursiveFetchStarted(self, topic: str):
        """递归获取开始"""
        self.statusbar.showMessage(f'{topic} 开始采集账户...')
        self.statusbar.setStyleSheet("background-color: #FFE4B5;")

    def onRecursiveFetchProgress(self, topic: str, count: int, elapsed: float, account: str):
        """递归获取进度更新"""
        # 格式化耗时为 mm:ss
        minutes = int(elapsed // 60)
        seconds = int(elapsed % 60)
        time_str = f'{minutes:02d}:{seconds:02d}'
        # 计算速率
        rate = count / elapsed if elapsed > 0 else 0
        self.statusbar.showMessage(f'{topic} 已采集 {count} | 用时 {time_str} | {rate:.1f}个/秒 | {account}')

    def onRecursiveFetchCompleted(self, topic: str, total: int, account_list: list):
        """递归获取完成"""
        self.statusbar.setStyleSheet("")  # 恢复默认颜色
        self.statusbar.showMessage(f'{topic} 采集完成! 共 {total} 个账户')
        # 弹窗提示
        QMessageBox.information(self, '采集完成', f'{topic}\n共采集 {total} 个账户')

    def closeEvent(self, event):
        """退出时确认提示"""
        reply = QMessageBox.question(
            self,
            '确认退出',
            '确定要退出程序吗？',
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )
        if reply == QMessageBox.Yes:
            event.accept()
        else:
            event.ignore()
