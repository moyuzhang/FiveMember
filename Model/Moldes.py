import json
import typing

from PyQt5.QtCore import Qt, QAbstractItemModel, QModelIndex, QVariant, QMimeData, QTextStream, QAbstractTableModel, \
    QObject
from PyQt5.QtGui import QDrag, QBrush, QColor

import TestData
from Site import FictionalSite, NotLoggedIn, Logging, LoginSucceeded, Free, SynData, UpdateSelfAccount
from common import AccountTreeItem

class AccountTreeModel(QAbstractItemModel):
    def __init__(self, parent=None):
        super(AccountTreeModel, self).__init__(parent)
        self.rootItem = AccountTreeItem()
        self.accountTreeItemData = {}
        self.headers = ["账号", "会员ID", "会员等级", "信用额度", "信用余额", "已分配信用额度",
                   "昵称","月报表", "是否禁用", "是否暂停", "是否开放期", "父级ID", "父级会员等级",
                   "自身持有率", "父级持有率", "总持有率", "更新于", "IP地址",
                   "IP地址扩展", "更新者", "是否现金", "公司ID", "短信状态", "GA状态", "是否绑定"]
    def columnCount(self, parent=QModelIndex()):
        if parent.isValid():
            return parent.internalPointer().columnCount()
        return self.rootItem.columnCount()
    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid():
            return QVariant()
        if role == Qt.DisplayRole:
            item = index.internalPointer()
            return item.data(index.column())
        elif role == Qt.TextAlignmentRole:
            return Qt.AlignCenter
        elif role == Qt.BackgroundRole:
            accountTreeItem: AccountTreeItem = index.internalPointer()
            if accountTreeItem:
                try:
                    if accountTreeItem.getIsSys() is False:
                        return QBrush(QColor('#FFF8DC'))
                    else:
                        if accountTreeItem.getIsPause() > 0 or accountTreeItem.getIsDisable() > 0:
                            return QBrush(QColor('#E0457B'))
                    if index.column() == 7:
                        if len(accountTreeItem.getOdds()) == 0:
                            return QBrush(QColor('#2B2A77'))
                except ValueError:
                    print(f'is_pause:{accountTreeItem.is_pause} is not int')

                if accountTreeItem.isNewlyAdded:
                    return QBrush(QColor('#FFDEAD'))
        elif role == Qt.ToolTipRole:
            accountTreeItem: AccountTreeItem = index.internalPointer()
            if accountTreeItem:
                odds = accountTreeItem.getOdds()
                return f'账户：{accountTreeItem.account} ' \
                       f'\n会员ID：{accountTreeItem.member_id}' \
                       f'\nIsSys:{accountTreeItem.getIsSys()} ' \
                       f'\nis_pause:{accountTreeItem.is_pause} {type(accountTreeItem.is_pause)} ' \
                       f'\nis_disable:{accountTreeItem.is_disable} {type(accountTreeItem.is_disable)}' \
                       f'\n月总额：{accountTreeItem.MemberMonthReport.getHigherLevelContributionMoney()}' \
                       f'\n公司:{accountTreeItem.company_id}' \
                       f'\n总成数：{accountTreeItem.total_hold_rate}' \
                       f'\n占成:{accountTreeItem.self_hold_rate}' \
                       f'\nmember:{accountTreeItem.member}' \
                       f'\nOdds:{odds}' \
                       f'\n 备注:{accountTreeItem.Remarks}'
    def flags(self, index):
        if not index.isValid():
            return Qt.ItemIsEnabled
        if index.isValid():
            accountTreeItem: AccountTreeItem = index.internalPointer()
            if accountTreeItem.parent() != self.rootItem and index.column() == 3:
                return Qt.ItemIsEnabled | Qt.ItemIsSelectable | Qt.ItemIsDragEnabled | \
                       Qt.ItemIsDropEnabled | Qt.ItemIsEditable
        return Qt.ItemIsEnabled | Qt.ItemIsSelectable | Qt.ItemIsDragEnabled | Qt.ItemIsDropEnabled
    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if orientation == Qt.Horizontal:
            if role == Qt.DisplayRole:
                try:
                    return self.headers[section]
                except IndexError:
                    return QVariant()
            elif role == Qt.TextAlignmentRole:
                return Qt.AlignCenter
        return QVariant()
    def index(self, row, column, parent=QModelIndex()):
        if not self.hasIndex(row, column, parent):
            return QModelIndex()
        if not parent.isValid():
            parentItem = self.rootItem
        else:
            parentItem = parent.internalPointer()
        childItem = parentItem.child(row)
        if childItem:
            return self.createIndex(row, column, childItem)
        return QModelIndex()
    def parent(self, index):
        if not index.isValid():
            return QModelIndex()
        childItem = index.internalPointer()
        parentItem = childItem.parent()
        if parentItem == self.rootItem:
            return QModelIndex()
        if parentItem is None:
            return QModelIndex()
        return self.createIndex(parentItem.row(), 0, parentItem)
    def rowCount(self, parent=QModelIndex()):
        if parent.column() > 0:
            return 0
        if not parent.isValid():
            parentItem = self.rootItem
        else:
            parentItem = parent.internalPointer()
        return parentItem.childCount()
    def mimeTypes(self):
        return ['application/x-qabstractitemmodeldatalist']
    def mimeData(self, indexes):
        mimeData = QMimeData()
        encodedData = bytearray()
        stream = QTextStream(encodedData)
        for index in indexes:
            if index.isValid():
                text = self.data(index, Qt.DisplayRole)
                stream << text << "\n"
        mimeData.setData('application/x-qabstractitemmodeldatalist', encodedData)
        return mimeData
    def dropMimeData(self, data, action, row, column, parent):
        return True
    def addAccountItem(self, accountTreeItem: AccountTreeItem, parent = QModelIndex()):
        print(f'添加:{accountTreeItem.account} {accountTreeItem.is_pause} {accountTreeItem.is_disable}')
        parentItem = self.findItemById(accountTreeItem.parent_id, accountTreeItem.domain) or self.rootItem
        existingItem = self.findItemById(accountTreeItem.member_id, accountTreeItem.domain)
        if existingItem:
            existingItem.update(accountTreeItem)
            index = self.createIndex(existingItem.row(), 0, existingItem)
            indexend = self.createIndex(existingItem.row(), self.columnCount() - 1, existingItem)
            # 获取 existingItem 的索引
            #index = self.findIndex(existingItem)
            # 发出数据改变信号
            self.dataChanged.emit(index, indexend)
            return False, self.findIndex(existingItem)
        self.beginInsertRows(QModelIndex(), parentItem.childCount(), parentItem.childCount())
        parentItem.appendChild(accountTreeItem)
        self.endInsertRows()
        return True, self.findIndex(accountTreeItem)

    def addAccountItem1(self, accountTreeItem: AccountTreeItem):
        if isinstance(accountTreeItem, AccountTreeItem):
            existingItem: AccountTreeItem = self.accountTreeItemData.get(f'{accountTreeItem.domain}-{accountTreeItem.member_id}', None)
            if existingItem is None:
                existingItem = accountTreeItem
                self.accountTreeItemData[f'{accountTreeItem.domain}-{accountTreeItem.member_id}'] = accountTreeItem
            else:
                existingItem.update(accountTreeItem)
                parentItem = existingItem.parentItem
                index = parentItem.indexOfChild(existingItem)
                self.dataChanged.emit(self.index(index, 0), self.index(index, self.columnCount() - 1))
                return
            parentItem: AccountTreeItem = self.accountTreeItemData.get(f'{accountTreeItem.domain}-{accountTreeItem.parent_id}',None)
            if parentItem is None:
                #self.accountTreeItemData[f'{accountTreeItem.domain}-{accountTreeItem.parent_id}'] = accountTreeItem
                self.beginInsertRows(QModelIndex(), self.rootItem.childCount(), self.rootItem.childCount())
                self.rootItem.appendChild(accountTreeItem, False)
                self.endInsertRows()
            else:
                self.beginInsertRows(QModelIndex(), parentItem.childCount(), parentItem.childCount())
                parentItem.appendChild(accountTreeItem)
                self.endInsertRows()

    #修改member_id
    def updateMemberId(self, old_member_id, new_member_id, parent_member_id):
        accountTreeItem: AccountTreeItem = self.accountTreeItemData.get(old_member_id, None)
        if accountTreeItem:
            accountTreeItem.updateMemberId(old_member_id,new_member_id)
            self.accountTreeItemData.pop(old_member_id)
            self.accountTreeItemData[new_member_id] = accountTreeItem
        parentAccountTreeItem: AccountTreeItem = self.accountTreeItemData.get(parent_member_id, None)
        if parentAccountTreeItem:
            oldAccountTreeItem: AccountTreeItem = parentAccountTreeItem.findChildForKey(old_member_id)
            if oldAccountTreeItem:
                if f'{oldAccountTreeItem.domain}-{oldAccountTreeItem.member_id}' not in self.accountTreeItemData.keys():
                    self.accountTreeItemData[f'{oldAccountTreeItem.domain}-{oldAccountTreeItem.member_id}'] = oldAccountTreeItem

    def findIndex(self, item, parent=QModelIndex()):
        if not parent.isValid():
            parentItem = self.rootItem
        else:
            parentItem = parent.internalPointer()

        if parentItem == item:
            return parent

        for row in range(parentItem.childCount()):
            childItem = parentItem.child(row)
            childIndex = self.index(row, 0, parent)
            result = self.findIndex(item, childIndex)
            if result.isValid():
                return result
        return QModelIndex()

    def findItemById1(self, member_id, domain,parentItem=None):
        return self.accountTreeItemData.get(f'{domain}-{member_id}', None)

    def findItemById(self, member_id, domain,parentItem=None):
        if parentItem is None:
            parentItem = self.rootItem

        if parentItem.member_id == member_id and parentItem.domain == domain:
            return parentItem

        for child in parentItem.childItems:
            result = self.findItemById(member_id, domain, child)
            if result:
                return result
        return None
    def get_top_level_parent(self, accountTreeItem: AccountTreeItem):
        if isinstance(accountTreeItem, AccountTreeItem):
            current_node = accountTreeItem
            parent_node = accountTreeItem.parent()
            while parent_node and parent_node != self.rootItem:
                current_node = parent_node
                parent_node = current_node.parent()
            return current_node
        return None
    def getRootAccountTreeItem(self):
        return self.rootItem
    def removeAccountTreeItemByIndex(self, index: QModelIndex):
        if not index.isValid():
            print("无效的索引")
            return False

        item = index.internalPointer()
        parent_item = item.parent()

        if not parent_item:
            print("根节点不能删除")
            return False

        position = parent_item.indexOfChild(item)
        if position == -1:
            return False

        parent_index = self.createIndex(parent_item.row(), 0, parent_item)
        self.beginRemoveRows(parent_index, position, position)
        success = parent_item.removeChild(item)
        self.endRemoveRows()

        return success
    def addAccountTreeItemByIndex(self, index: QModelIndex, accountTreeItem: AccountTreeItem, isChecked=True):
        if not index.isValid() and isinstance(accountTreeItem, AccountTreeItem):
            print("无效的索引")
            return False

        parent_item = index.internalPointer()

        if not parent_item:
            print("无法获取父节点")
            return False

        position = parent_item.childCount()

        self.beginInsertRows(index, position, position)
        parent_item.appendChild(accountTreeItem,isChecked)
        self.endInsertRows()

        return True

class AccountTableModel(QAbstractTableModel):
    def __init__(self, headers, parent=None):
        super(AccountTableModel, self).__init__(parent)
        self.headers = headers
        self.fictionalSites = []
        self.fictionalSiteData = {}
    def headerData(self, section: int, orientation: Qt.Orientation, role: int = ...) -> typing.Any:
        if orientation == Qt.Horizontal:
            if role == Qt.DisplayRole:
                try:
                    return self.headers[section]
                except IndexError:
                    return QVariant()
            elif role == Qt.TextAlignmentRole:
                return Qt.AlignCenter
    def rowCount(self, parent: QModelIndex = ...) -> int:
        if parent.isValid():
            return 0
        return len(self.fictionalSites)
    def columnCount(self, parent: QModelIndex = ...) -> int:
        if parent.isValid():
            return 0
        return len(self.headers)
    def parent(self) -> typing.Optional[QObject]:
        return QModelIndex()
    def index(self, row: int, column: int, parent: QModelIndex = ...) -> QModelIndex:
        if row < 0:
            return QModelIndex()
        return self.createIndex(row, column, self.fictionalSites[row])
    def data(self, index: QModelIndex, role: int = ...) -> typing.Any:
        if not index.isValid():
            return QVariant()

        if role == Qt.DisplayRole:
            fictionalSite: FictionalSite = index.internalPointer()
            if fictionalSite:
               if index.column() == 0:
                   return fictionalSite.getTopic()
               elif index.column() == 1:
                   if fictionalSite.state == NotLoggedIn:
                       return '未登录'
                   elif fictionalSite.state == Logging:
                       return '正在登录'
                   elif fictionalSite.state == LoginSucceeded:
                       return '已登录'
                   elif fictionalSite.state == Free:
                       return '空闲'
                   elif fictionalSite.state == SynData:
                       return '同步数据'
                   elif fictionalSite.state == UpdateSelfAccount:
                       return '设置拦货数据'
                   else:
                       return ''
               elif index.column() == 2:
                       return fictionalSite.getSiteType()
               elif index.column() == 3:
                   return fictionalSite.getLastMessage()
    def addFictionalSite(self, fictionalSite: FictionalSite):
        if fictionalSite:
            if fictionalSite.getTopic() not in self.fictionalSiteData.keys():
                self.beginInsertRows(QModelIndex(), len(self.fictionalSites), len(self.fictionalSites))
                self.fictionalSites.append(fictionalSite)
                self.fictionalSiteData[fictionalSite.getTopic()] = fictionalSite
                self.endInsertRows()
    def findFictionalSite(self, topic: str):
        if topic in self.fictionalSiteData.keys():
            return self.fictionalSiteData[topic]
        return None
    def removeFictionalSite(self, index: QModelIndex):
        if index.isValid():
            self.beginRemoveRows(QModelIndex(), index.row(), index.row())
            fictionalSite: FictionalSite = self.fictionalSites[index.row()]
            if fictionalSite:
                if fictionalSite.getTopic() in self.fictionalSiteData.keys():
                    del self.fictionalSiteData[fictionalSite.getTopic()]
            del self.fictionalSites[index.row()]  # 从数据列表中删除指定行
            self.endRemoveRows()
            return True
        return False
    def onNetDisk(self, fictionalSite: FictionalSite):
        if fictionalSite:
            indexof = self.fictionalSites.index(fictionalSite)
            if indexof > -1:
                self.dataChanged.emit(self.index(indexof, 0, fictionalSite),
                                      self.index(indexof, len(self.headers)-1, fictionalSite))

class OddsTableModel(QAbstractTableModel):
    def __init__(self, parent=None):
        super(OddsTableModel, self).__init__(parent)
        self.odds = []
        self.oddsData = {}
        self.headers = ['类别', '最小下注', '赔率上限(多个用/分开)', '单注上限', '单项上限', '拦货金额', '赚水', '赔率']

    def headerData(self, section: int, orientation: Qt.Orientation, role: int = ...) -> typing.Any:
        if orientation == Qt.Horizontal:
            if role == Qt.DisplayRole:
                try:
                    return self.headers[section]
                except IndexError:
                    return QVariant()
            elif role == Qt.TextAlignmentRole:
                return Qt.AlignCenter

    def rowCount(self, parent: QModelIndex = ...) -> int:
        if parent.isValid():
            return 0
        return len(self.odds)

    def columnCount(self, parent: QModelIndex = ...) -> int:
        if parent.isValid():
            return 0
        return len(self.headers)

    def parent(self) -> typing.Optional[QObject]:
        return QModelIndex()

    def index(self, row: int, column: int, parent: QModelIndex = ...) -> QModelIndex:
        if row < 0:
            return QModelIndex()
        return self.createIndex(row, column, self.odds[row])

    def data(self, index: QModelIndex, role: int = ...) -> typing.Any:
        if not index.isValid():
            return QVariant()

        if role == Qt.DisplayRole:
            odds = index.internalPointer()
            if odds:
                if index.column() == 0:
                    return odds.no_type_name
                elif index.column() == 1:
                    return odds.min_bet
                elif index.column() == 2:
                    l = [odds.odds_max_limit1, odds.odds_max_limit2, odds.odds_max_limit3, odds.odds_max_limit4]
                    return f'{odds.odds_max_limit1}/{odds.odds_max_limit2}/{odds.odds_max_limit3}/{odds.odds_max_limit4}'
                elif index.column() == 3:
                    return odds.one_bet_limit
                elif index.column() == 4:
                    return odds.one_item_limit
                elif index.column() == 5:
                    return odds.hold_money
                elif index.column() == 6:
                    return odds.parent_return_water_rate
                elif index.column() == 7:
                    return f'{odds.odds_max_limit1}/{odds.odds_max_limit2}/{odds.odds_max_limit3}/{odds.odds_max_limit4}'
        elif role == Qt.TextAlignmentRole:
            return Qt.AlignCenter