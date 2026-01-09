import typing

from PyQt5.QtCore import Qt, QAbstractTableModel, QModelIndex, QVariant, QObject

from Site import FictionalSite, NotLoggedIn, Logging, LoginSucceeded, Free, SynData, UpdateSelfAccount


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
            del self.fictionalSites[index.row()]
            self.endRemoveRows()
            return True
        return False

    def onNetDisk(self, fictionalSite: FictionalSite):
        if fictionalSite:
            indexof = self.fictionalSites.index(fictionalSite)
            if indexof > -1:
                self.dataChanged.emit(self.index(indexof, 0, fictionalSite),
                                      self.index(indexof, len(self.headers) - 1, fictionalSite))
