"""条目拖拽只传递已选路径，排序由业务层核验。"""
from PySide6.QtCore import Qt, QMimeData
from PySide6.QtGui import QDrag
from PySide6.QtWidgets import QAbstractItemView, QTreeView

class DragTree(QTreeView):
    def __init__(self,move,parent=None):
        super().__init__(parent); self.move_path=move; self.path=None
        self.setDragEnabled(True); self.setAcceptDrops(True); self.setDropIndicatorShown(True)
        self.setDragDropMode(QAbstractItemView.DragDropMode.DragDrop)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)
    def startDrag(self,actions):
        index=self.currentIndex().siblingAtColumn(0); path=index.data(Qt.ItemDataRole.UserRole)
        if not isinstance(path,(tuple,list)) or not path: return
        self.path=tuple(path)
        try:
            mime=QMimeData(); mime.setData('application/x-teknext-row',b'row')
            drag=QDrag(self); drag.setMimeData(mime); drag.exec(Qt.DropAction.MoveAction)
        finally: self.path=None
    def dragEnterEvent(self,event):
        if event.source() is self and self.path: event.acceptProposedAction()
        else: event.ignore()
    def dragMoveEvent(self,event):
        index=self.indexAt(event.position().toPoint()).siblingAtColumn(0)
        dest=index.data(Qt.ItemDataRole.UserRole) if index.isValid() else None
        if event.source() is self and self.path and isinstance(dest,(tuple,list)) and tuple(dest[:-1])==self.path[:-1]: event.acceptProposedAction()
        else: event.ignore()
    def dropEvent(self,event):
        point=event.position().toPoint(); index=self.indexAt(point).siblingAtColumn(0)
        dest=index.data(Qt.ItemDataRole.UserRole) if index.isValid() else None
        if event.source() is not self or not self.path or not isinstance(dest,(tuple,list)): event.ignore(); return
        after=point.y()>self.visualRect(index).center().y()
        if self.move_path(self.path,tuple(dest),after): event.acceptProposedAction()
        else: event.ignore()
