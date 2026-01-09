import typing

from PyQt5.QtCore import Qt, QAbstractItemModel, QModelIndex, QVariant, QMimeData, QTextStream
from PyQt5.QtGui import QBrush, QColor

from common import AccountTreeItem
from utils.logger import get_logger

logger = get_logger('model.account_tree')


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
                    logger.warning(f'is_pause:{accountTreeItem.is_pause} 不是整数类型')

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

    def addAccountItem(self, accountTreeItem: AccountTreeItem, parent=QModelIndex()):
        """添加账户节点，自动维护缓存字典"""
        cache_key = f'{accountTreeItem.domain}-{accountTreeItem.member_id}'
        parentItem = self.findItemById(accountTreeItem.parent_id, accountTreeItem.domain) or self.rootItem
        existingItem = self.findItemById(accountTreeItem.member_id, accountTreeItem.domain)
        if existingItem:
            existingItem.update(accountTreeItem)
            index = self.createIndex(existingItem.row(), 0, existingItem)
            indexend = self.createIndex(existingItem.row(), self.columnCount() - 1, existingItem)
            self.dataChanged.emit(index, indexend)
            return False, self.findIndex(existingItem)
        # 添加到缓存
        self.accountTreeItemData[cache_key] = accountTreeItem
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
            parentItem: AccountTreeItem = self.accountTreeItemData.get(f'{accountTreeItem.domain}-{accountTreeItem.parent_id}', None)
            if parentItem is None:
                self.beginInsertRows(QModelIndex(), self.rootItem.childCount(), self.rootItem.childCount())
                self.rootItem.appendChild(accountTreeItem, False)
                self.endInsertRows()
            else:
                # 获取父节点的正确索引，避免折叠
                parentIndex = self.findIndex(parentItem)
                self.beginInsertRows(parentIndex, parentItem.childCount(), parentItem.childCount())
                parentItem.appendChild(accountTreeItem)
                self.endInsertRows()

    def updateMemberId(self, old_member_id, new_member_id, parent_member_id):
        accountTreeItem: AccountTreeItem = self.accountTreeItemData.get(old_member_id, None)
        logger.debug(f'updateMemberId: old={old_member_id}, new={new_member_id}, found={accountTreeItem is not None}')
        if accountTreeItem:
            accountTreeItem.updateMemberId(old_member_id, new_member_id)
            self.accountTreeItemData.pop(old_member_id)
            self.accountTreeItemData[new_member_id] = accountTreeItem
            # 通知视图刷新该行
            index = self.findIndex(accountTreeItem)
            logger.debug(f'updateMemberId: index.isValid()={index.isValid()}, row={index.row() if index.isValid() else -1}')
            if index.isValid():
                self.dataChanged.emit(index, self.index(index.row(), self.columnCount() - 1, index.parent()))
                logger.debug(f'updateMemberId: dataChanged emitted for {accountTreeItem.account}')
        parentAccountTreeItem: AccountTreeItem = self.accountTreeItemData.get(parent_member_id, None)
        if parentAccountTreeItem:
            oldAccountTreeItem: AccountTreeItem = parentAccountTreeItem.findChildForKey(old_member_id)
            if oldAccountTreeItem:
                if f'{oldAccountTreeItem.domain}-{oldAccountTreeItem.member_id}' not in self.accountTreeItemData.keys():
                    self.accountTreeItemData[f'{oldAccountTreeItem.domain}-{oldAccountTreeItem.member_id}'] = oldAccountTreeItem

    def findIndex(self, item, parent=QModelIndex()):
        """
        查找节点的 QModelIndex

        优化: 利用父节点信息从节点向上遍历，复杂度从 O(n) 优化到 O(h)
        其中 h 是树的高度
        """
        if item is None:
            return QModelIndex()

        if item == self.rootItem:
            return QModelIndex()

        # 优化路径: 从节点向上遍历到根，收集路径
        path = []
        current = item
        while current is not None and current != self.rootItem:
            parent_item = current.parent()
            if parent_item is None:
                break
            row = parent_item.indexOfChild(current)
            if row == -1:
                # 如果找不到，回退到递归方法
                return self._findIndexRecursive(item, parent)
            path.append((current, row))
            current = parent_item

        # 从根向下构建索引
        if not path:
            return QModelIndex()

        path.reverse()
        current_index = QModelIndex()
        for node, row in path:
            current_index = self.index(row, 0, current_index)
            if not current_index.isValid():
                return QModelIndex()

        return current_index

    def _findIndexRecursive(self, item, parent=QModelIndex()):
        """递归查找索引（备用方法）"""
        if not parent.isValid():
            parentItem = self.rootItem
        else:
            parentItem = parent.internalPointer()

        if parentItem == item:
            return parent

        for row in range(parentItem.childCount()):
            childItem = parentItem.child(row)
            childIndex = self.index(row, 0, parent)
            result = self._findIndexRecursive(item, childIndex)
            if result.isValid():
                return result
        return QModelIndex()

    def findItemById(self, member_id, domain, parentItem=None):
        """
        通过 member_id 和 domain 查找账户节点
        使用缓存字典实现 O(1) 查询，替代原来的 O(n) 递归遍历
        """
        return self.accountTreeItemData.get(f'{domain}-{member_id}', None)

    def findItemByIdRecursive(self, member_id, domain, parentItem=None):
        """
        递归查找账户节点（保留作为备用方法）
        当缓存未命中时可以使用此方法
        """
        if parentItem is None:
            parentItem = self.rootItem

        if parentItem.member_id == member_id and parentItem.domain == domain:
            return parentItem

        for child in parentItem.childItems:
            result = self.findItemByIdRecursive(member_id, domain, child)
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
            logger.warning("removeAccountTreeItemByIndex: 无效的索引")
            return False

        item = index.internalPointer()
        parent_item = item.parent()

        if not parent_item:
            logger.warning("removeAccountTreeItemByIndex: 根节点不能删除")
            return False

        position = parent_item.indexOfChild(item)
        if position == -1:
            return False

        # 从缓存中移除
        cache_key = f'{item.domain}-{item.member_id}'
        if cache_key in self.accountTreeItemData:
            del self.accountTreeItemData[cache_key]

        parent_index = self.createIndex(parent_item.row(), 0, parent_item)
        self.beginRemoveRows(parent_index, position, position)
        success = parent_item.removeChild(item)
        self.endRemoveRows()

        return success

    def addAccountTreeItemByIndex(self, index: QModelIndex, accountTreeItem: AccountTreeItem, isChecked=True):
        if not index.isValid() and isinstance(accountTreeItem, AccountTreeItem):
            logger.warning("addAccountTreeItemByIndex: 无效的索引")
            return False

        parent_item = index.internalPointer()

        if not parent_item:
            logger.warning("addAccountTreeItemByIndex: 无法获取父节点")
            return False

        position = parent_item.childCount()

        self.beginInsertRows(index, position, position)
        parent_item.appendChild(accountTreeItem, isChecked)
        self.endInsertRows()

        return True

    def addAccountItemsBatch(self, items: list):
        """
        批量添加账户节点

        优化: 使用 beginResetModel/endResetModel 减少 UI 刷新次数
        适用于一次性添加大量节点的场景

        Args:
            items: AccountTreeItem 列表
        """
        if not items:
            return

        logger.debug(f"批量添加 {len(items)} 个账户节点")

        # 开始重置模型（暂停 UI 更新）
        self.beginResetModel()

        try:
            for accountTreeItem in items:
                if not isinstance(accountTreeItem, AccountTreeItem):
                    continue

                cache_key = f'{accountTreeItem.domain}-{accountTreeItem.member_id}'

                # 查找父节点
                parentItem = self.findItemById(accountTreeItem.parent_id, accountTreeItem.domain)
                if parentItem is None:
                    parentItem = self.rootItem

                # 检查是否已存在
                existingItem = self.accountTreeItemData.get(cache_key)
                if existingItem:
                    existingItem.update(accountTreeItem)
                else:
                    # 添加到缓存和树
                    self.accountTreeItemData[cache_key] = accountTreeItem
                    parentItem.appendChild(accountTreeItem)

        finally:
            # 结束重置（触发一次 UI 更新）
            self.endResetModel()

        logger.debug(f"批量添加完成，缓存大小: {len(self.accountTreeItemData)}")

    def updateItemsBatch(self, items: list):
        """
        批量更新账户节点

        Args:
            items: AccountTreeItem 列表
        """
        if not items:
            return

        updated_count = 0
        for accountTreeItem in items:
            if not isinstance(accountTreeItem, AccountTreeItem):
                continue

            cache_key = f'{accountTreeItem.domain}-{accountTreeItem.member_id}'
            existingItem = self.accountTreeItemData.get(cache_key)

            if existingItem:
                existingItem.update(accountTreeItem)
                updated_count += 1

        # 批量通知数据变更
        if updated_count > 0:
            # 通知整个模型数据可能已更改
            top_left = self.index(0, 0)
            bottom_right = self.index(self.rowCount() - 1, self.columnCount() - 1)
            self.dataChanged.emit(top_left, bottom_right)

        logger.debug(f"批量更新 {updated_count} 个账户节点")

    def clearAll(self):
        """清空所有数据"""
        self.beginResetModel()
        self.rootItem = AccountTreeItem()
        self.accountTreeItemData.clear()
        self.endResetModel()
        logger.debug("已清空所有账户数据")
