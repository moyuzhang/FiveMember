import typing

from PyQt5.QtCore import Qt, QAbstractTableModel, QModelIndex, QVariant, QObject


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
