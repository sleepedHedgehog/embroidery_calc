"""Панель инструментов для выбора режима рисования."""



from enum import Enum

from PySide6.QtCore import Signal
from PySide6.QtGui import QActionGroup
from PySide6.QtWidgets import QToolBar, QWidget


class DrawMode(Enum):
    """Режимы рисования."""
    DRAW = "draw"           # Рисование отдельных стежков
    FILL_CELL = "fill"      # Закраска всех 4 рёбер клетки
    ERASE = "erase"         # Удаление стежков
    SET_START = "start"     # Установка точки начала обхода


class ToolPanel(QToolBar):
    """
    Панель инструментов с переключателями режимов рисования.

    Режимы переключаются как radio-кнопки через QActionGroup.
    """

    mode_changed = Signal(DrawMode)  # Сигнал при смене режима

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("Инструменты", parent)
        self.setMovable(False)

        self._current_mode = DrawMode.DRAW
        self._action_group = QActionGroup(self)
        self._action_group.setExclusive(True)

        self._actions: dict[DrawMode, object] = {}
        self._setup_actions()

    def _setup_actions(self) -> None:
        """Создаёт действия для каждого режима."""
        modes_config = [
            (DrawMode.DRAW,      "✏️ Рисование",   "Рисовать стежки (ЛКМ: клик, ПКМ: тянуть)"),
            (DrawMode.FILL_CELL, "⬛ 4 стороны",   "Закрасить все 4 ребра клетки (ЛКМ)"),
            (DrawMode.ERASE,     "🗑️ Удаление",    "Удалить стежок (ЛКМ)"),
            (DrawMode.SET_START, "🔴 Начало",       "Задать точку начала обхода (ЛКМ)"),
        ]

        for mode, label, tooltip in modes_config:
            action = self.addAction(label)
            action.setToolTip(tooltip)
            action.setCheckable(True)
            action.setActionGroup(self._action_group)
            action.setData(mode)
            action.triggered.connect(lambda checked, m=mode: self._on_mode_triggered(m))
            self._actions[mode] = action

        # Установить первый режим активным
        first_action = self._actions[DrawMode.DRAW]
        first_action.setChecked(True)

    def _on_mode_triggered(self, mode: DrawMode) -> None:
        """Обработчик переключения режима."""
        self._current_mode = mode
        self.mode_changed.emit(mode)

    @property
    def current_mode(self) -> DrawMode:
        """Текущий активный режим."""
        return self._current_mode

    def set_mode(self, mode: DrawMode) -> None:
        """
        Программно устанавливает режим.

        :param mode: новый режим
        """
        action = self._actions.get(mode)
        if action:
            action.setChecked(True)
            self._current_mode = mode
            self.mode_changed.emit(mode)
