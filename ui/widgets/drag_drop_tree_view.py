from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QTreeView
from PyQt5 import QtGui


class DragDropTreeView(QTreeView):
    """支持拖放的树形视图"""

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
