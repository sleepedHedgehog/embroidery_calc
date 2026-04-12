"""
Холст с сеткой для рисования стежков вышивки «роспись».

GridScene — QGraphicsScene с сеткой и логикой рисования стежков.
GridView  — QGraphicsView с масштабированием и скроллингом.
"""


from typing import TYPE_CHECKING

from PySide6.QtCore import QPointF, Qt, Signal
from PySide6.QtGui import (
    QBrush,
    QColor,
    QPainter,
    QPen,
    QWheelEvent,
    QAction,
)
from PySide6.QtWidgets import (
    QGraphicsEllipseItem,
    QGraphicsLineItem,
    QGraphicsScene,
    QGraphicsView,
    QWidget,
    QMenu,
)

from app.models.stitch import Node, Stitch
from app.models.schema import EmbroiderySchema

if TYPE_CHECKING:
    from app.ui.tool_panel import DrawMode

# Размер клетки в пикселях
CELL_SIZE: int = 40

# Порог для определения попадания в ребро (пиксели)
THRESHOLD: int = 10

# Цвета
COLOR_GRID = QColor(200, 200, 200)         # цвет линий сетки
COLOR_STITCH = QColor(0, 0, 0)             # цвет нарисованного стежка
COLOR_CANDIDATE = QColor(150, 150, 150)    # цвет стежка-кандидата (hover)
COLOR_ERASE_CANDIDATE = QColor(255, 100, 100)  # цвет кандидата при удалении
COLOR_START_NODE = QColor(220, 50, 50)     # цвет начального узла

# Толщины линий
PEN_GRID_WIDTH = 1
PEN_STITCH_WIDTH = 3
PEN_CANDIDATE_WIDTH = 2
PEN_ERASE_CANDIDATE_WIDTH = 3

# Радиус кружка начального узла
START_NODE_RADIUS = 8


def _stitch_key(node1: Node, node2: Node) -> frozenset:
    """Нормализованный ключ для стежка."""
    return frozenset([node1, node2])


def _detect_stitch(
    px: float,
    py: float,
    col: int,
    row: int,
) -> Stitch | None:
    """
    Определяет тип стежка по положению курсора внутри клетки.

    Алгоритм попадания:
    - |lx - 0| < THRESHOLD или |lx - CELL_SIZE| < THRESHOLD → вертикальное ребро V
    - |ly - 0| < THRESHOLD или |ly - CELL_SIZE| < THRESHOLD → горизонтальное ребро H
    - |lx - ly| < THRESHOLD                                  → диагональ D2
    - |lx - (CELL_SIZE - ly)| < THRESHOLD                   → диагональ D1

    :param px: X-координата на сцене
    :param py: Y-координата на сцене
    :param col: колонка клетки
    :param row: строка клетки
    :return: Stitch или None
    """
    lx = px - col * CELL_SIZE
    ly = py - row * CELL_SIZE

    # Собираем все «попадания» с их расстоянием
    candidates: list[tuple[float, Stitch]] = []

    # Левое вертикальное ребро: col → col, row → row+1
    d_left = abs(lx - 0)
    if d_left < THRESHOLD:
        candidates.append((d_left, Stitch(
            start=(col, row), end=(col, row + 1), stitch_type="V"
        )))

    # Правое вертикальное ребро: col+1 → col+1, row → row+1
    d_right = abs(lx - CELL_SIZE)
    if d_right < THRESHOLD:
        candidates.append((d_right, Stitch(
            start=(col + 1, row), end=(col + 1, row + 1), stitch_type="V"
        )))

    # Верхнее горизонтальное ребро: col → col+1, row → row
    d_top = abs(ly - 0)
    if d_top < THRESHOLD:
        candidates.append((d_top, Stitch(
            start=(col, row), end=(col + 1, row), stitch_type="H"
        )))

    # Нижнее горизонтальное ребро: col → col+1, row+1 → row+1
    d_bottom = abs(ly - CELL_SIZE)
    if d_bottom < THRESHOLD:
        candidates.append((d_bottom, Stitch(
            start=(col, row + 1), end=(col + 1, row + 1), stitch_type="H"
        )))

    # Диагональ D2 (\): start=(col,row), end=(col+1,row+1)
    d_d2 = abs(lx - ly)
    if d_d2 < THRESHOLD:
        candidates.append((d_d2, Stitch(
            start=(col, row), end=(col + 1, row + 1), stitch_type="D2"
        )))

    # Диагональ D1 (/): start=(col,row+1), end=(col+1,row)
    d_d1 = abs(lx - (CELL_SIZE - ly))
    if d_d1 < THRESHOLD:
        candidates.append((d_d1, Stitch(
            start=(col, row + 1), end=(col + 1, row), stitch_type="D1"
        )))

    if not candidates:
        return None

    # Выбираем ближайший стежок
    candidates.sort(key=lambda x: x[0])
    return candidates[0][1]


def _stitch_line_coords(stitch: Stitch) -> tuple[float, float, float, float]:
    """
    Вычисляет экранные координаты линии стежка.

    :param stitch: стежок
    :return: (x1, y1, x2, y2) в пикселях
    """
    sc, sr = stitch.start
    ec, er = stitch.end
    x1 = sc * CELL_SIZE
    y1 = sr * CELL_SIZE
    x2 = ec * CELL_SIZE
    y2 = er * CELL_SIZE
    return x1, y1, x2, y2


class StitchItem(QGraphicsLineItem):
    """Графический элемент одного стежка."""

    def __init__(
        self,
        stitch: Stitch,
        is_candidate: bool = False,
        is_erase_candidate: bool = False,
    ) -> None:
        x1, y1, x2, y2 = _stitch_line_coords(stitch)
        super().__init__(x1, y1, x2, y2)

        self.stitch = stitch
        self._is_candidate = is_candidate
        self._is_erase_candidate = is_erase_candidate

        self._update_pen()
        self.setZValue(1)

    def _update_pen(self) -> None:
        if self._is_erase_candidate:
            pen = QPen(COLOR_ERASE_CANDIDATE, PEN_ERASE_CANDIDATE_WIDTH, Qt.PenStyle.DashLine)
        elif self._is_candidate:
            pen = QPen(COLOR_CANDIDATE, PEN_CANDIDATE_WIDTH, Qt.PenStyle.DashLine)
        else:
            pen = QPen(COLOR_STITCH, PEN_STITCH_WIDTH)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        self.setPen(pen)

    def set_candidate(self, is_candidate: bool) -> None:
        """Переключает режим отображения (кандидат/нарисован)."""
        self._is_candidate = is_candidate
        self._is_erase_candidate = False
        self._update_pen()

    def set_erase_candidate(self, is_erase_candidate: bool) -> None:
        """Переключает режим отображения кандидата при удалении."""
        self._is_erase_candidate = is_erase_candidate
        self._is_candidate = False
        self._update_pen()


class StartNodeItem(QGraphicsEllipseItem):
    """Красный кружок — маркер начального узла."""

    def __init__(self, node: Node) -> None:
        col, row = node
        cx = col * CELL_SIZE
        cy = row * CELL_SIZE
        r = START_NODE_RADIUS
        super().__init__(cx - r, cy - r, r * 2, r * 2)

        self.node = node
        pen = QPen(Qt.PenStyle.NoPen)
        brush = QBrush(COLOR_START_NODE)
        self.setPen(pen)
        self.setBrush(brush)
        self.setZValue(3)


class GridScene(QGraphicsScene):
    """
    Сцена QGraphicsScene с сеткой и логикой рисования стежков.

    Сигналы:
    - stitch_added(Stitch): стежок добавлен
    - stitch_removed(Stitch): стежок удалён
    - start_node_changed(Node|None): изменился начальный узел
    - cursor_moved(int, int): курсор переместился на (col, row)
    - stitch_count_changed(int): изменилось количество стежков
    """

    stitch_added = Signal(object)
    stitch_removed = Signal(object)
    start_node_changed = Signal(object)
    cursor_moved = Signal(int, int)
    stitch_count_changed = Signal(int)

    def __init__(
        self,
        schema: EmbroiderySchema,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)

        self._schema = schema
        self._draw_mode: DrawMode | None = None

        # Графические элементы стежков: key → StitchItem
        self._stitch_items: dict[frozenset, StitchItem] = {}

        # Текущий элемент-кандидат (hover для рисования)
        self._candidate_item: StitchItem | None = None

        # Текущий элемент-кандидат для удаления (hover для удаления)
        self._erase_candidate_item: StitchItem | None = None

        # Маркер начального узла
        self._start_node_item: StartNodeItem | None = None

        # Флаги нажатия кнопок мыши
        self._left_pressed = False
        self._right_pressed = False

        # Последний обработанный стежок (для предотвращения дублирования)
        self._last_drawn_key: frozenset | None = None

        self._draw_grid()
        self._rebuild_stitch_items()

    @property
    def schema(self) -> EmbroiderySchema:
        return self._schema

    def set_draw_mode(self, mode: DrawMode) -> None:
        """Устанавливает текущий режим рисования."""
        self._draw_mode = mode
        self._clear_candidate()

    def reset_schema(self, schema: EmbroiderySchema) -> None:
        """Полностью перестраивает сцену с новой схемой."""
        self._schema = schema
        # Убрать старые стежки
        for item in list(self._stitch_items.values()):
            self.removeItem(item)
        self._stitch_items.clear()

        if self._start_node_item:
            self.removeItem(self._start_node_item)
            self._start_node_item = None

        # Перерисовать сетку
        for item in self.items():
            self.removeItem(item)
        self._draw_grid()
        self._rebuild_stitch_items()

        if schema.start_node:
            self._update_start_node_marker(schema.start_node)

    def _draw_grid(self) -> None:
        """Рисует линии сетки."""
        pen = QPen(COLOR_GRID, PEN_GRID_WIDTH)
        cols = self._schema.grid_cols
        rows = self._schema.grid_rows

        total_w = cols * CELL_SIZE
        total_h = rows * CELL_SIZE

        for c in range(cols + 1):
            x = c * CELL_SIZE
            item = self.addLine(x, 0, x, total_h, pen)
            item.setZValue(0)

        for r in range(rows + 1):
            y = r * CELL_SIZE
            item = self.addLine(0, y, total_w, y, pen)
            item.setZValue(0)

        self.setSceneRect(0, 0, total_w, total_h)

    def _rebuild_stitch_items(self) -> None:
        """Перестраивает все графические элементы стежков из схемы."""
        for stitch in self._schema.stitches:
            key = stitch.as_frozenset()
            if key not in self._stitch_items:
                item = StitchItem(stitch)
                self.addItem(item)
                self._stitch_items[key] = item

    def _get_cell_at(self, pos: QPointF) -> tuple[int, int] | None:
        """
        Вычисляет номер клетки под позицией.

        :return: (col, row) или None если вне сетки
        """
        col = int(pos.x() // CELL_SIZE)
        row = int(pos.y() // CELL_SIZE)
        if 0 <= col < self._schema.grid_cols and 0 <= row < self._schema.grid_rows:
            return col, row
        return None

    def _get_nearest_node(self, pos: QPointF) -> Node | None:
        """
        Находит ближайший узел сетки к позиции.

        :param pos: позиция на сцене
        :return: (col, row) узла или None если вне сетки
        """
        col = round(pos.x() / CELL_SIZE)
        row = round(pos.y() / CELL_SIZE)
        if 0 <= col <= self._schema.grid_cols and 0 <= row <= self._schema.grid_rows:
            return col, row
        return None

    def _clear_candidate(self) -> None:
        """Удаляет элемент-кандидат из сцены."""
        if self._candidate_item:
            self.removeItem(self._candidate_item)
            self._candidate_item = None

    def _show_candidate(self, stitch: Stitch) -> None:
        """Показывает стежок-кандидат (hover)."""
        self._clear_candidate()
        key = stitch.as_frozenset()
        # Не показывать кандидата если стежок уже нарисован
        if key in self._stitch_items:
            return
        self._candidate_item = StitchItem(stitch, is_candidate=True)
        self.addItem(self._candidate_item)

    def _clear_erase_candidate(self) -> None:
        """Удаляет элемент-кандидат для удаления из сцены."""
        if self._erase_candidate_item:
            self.removeItem(self._erase_candidate_item)
            self._erase_candidate_item = None

    def _show_erase_candidate(self, stitch: Stitch) -> None:
        """Показывает стежок-кандидат для удаления (hover при ПКМ)."""
        self._clear_erase_candidate()
        key = stitch.as_frozenset()
        # Показывать кандидата только если стежок существует
        if key not in self._stitch_items:
            return
        self._erase_candidate_item = StitchItem(stitch, is_erase_candidate=True)
        self.addItem(self._erase_candidate_item)

    def _add_stitch_to_scene(self, stitch: Stitch) -> bool:
        """
        Добавляет стежок в схему и на сцену.

        :return: True если добавлен, False если уже существовал
        """
        if self._schema.add_stitch(stitch):
            key = stitch.as_frozenset()
            item = StitchItem(stitch)
            self.addItem(item)
            self._stitch_items[key] = item
            self.stitch_added.emit(stitch)
            self.stitch_count_changed.emit(self._schema.stitch_count)
            return True
        return False

    def _remove_stitch_from_scene(self, stitch: Stitch) -> bool:
        """
        Удаляет стежок из схемы и со сцены.

        :return: True если удалён, False если не найден
        """
        key = stitch.as_frozenset()
        if self._schema.remove_stitch(stitch):
            item = self._stitch_items.pop(key, None)
            if item:
                self.removeItem(item)
            self.stitch_removed.emit(stitch)
            self.stitch_count_changed.emit(self._schema.stitch_count)
            return True
        return False

    def _update_start_node_marker(self, node: Node | None) -> None:
        """Обновляет маркер начального узла."""
        if self._start_node_item:
            self.removeItem(self._start_node_item)
            self._start_node_item = None

        if node:
            self._start_node_item = StartNodeItem(node)
            self.addItem(self._start_node_item)

    def _handle_draw_at(self, pos: QPointF) -> None:
        """Обрабатывает рисование стежка в позиции."""
        cell = self._get_cell_at(pos)
        if not cell:
            return
        col, row = cell
        stitch = _detect_stitch(pos.x(), pos.y(), col, row)
        if not stitch:
            return

        key = stitch.as_frozenset()
        if key == self._last_drawn_key:
            return

        self._add_stitch_to_scene(stitch)
        self._last_drawn_key = key

    def _handle_erase_at(self, pos: QPointF) -> None:
        """Обрабатывает удаление стежка в позиции."""
        cell = self._get_cell_at(pos)
        if not cell:
            return
        col, row = cell
        stitch = _detect_stitch(pos.x(), pos.y(), col, row)
        if not stitch:
            return

        key = stitch.as_frozenset()
        # Пробуем найти существующий стежок с этим ключом
        existing = self._schema.get_stitch_by_nodes(stitch.start, stitch.end)
        if existing:
            self._remove_stitch_from_scene(existing)

    def _handle_fill_cell_at(self, pos: QPointF) -> None:
        """Обрабатывает заливку всех 4 рёбер клетки."""
        cell = self._get_cell_at(pos)
        if not cell:
            return
        col, row = cell
        added = self._schema.add_cell_all_sides(col, row)
        for stitch in added:
            key = stitch.as_frozenset()
            item = StitchItem(stitch)
            self.addItem(item)
            self._stitch_items[key] = item
            self.stitch_added.emit(stitch)
        if added:
            self.stitch_count_changed.emit(self._schema.stitch_count)

    def _handle_remove_cell_at(self, pos: QPointF) -> None:
        """Обрабатывает удаление всех 4 рёбер клетки."""
        cell = self._get_cell_at(pos)
        if not cell:
            return
        col, row = cell
        removed = self._schema.remove_cell_all_sides(col, row)
        for stitch in removed:
            key = stitch.as_frozenset()
            item = self._stitch_items.pop(key, None)
            if item:
                self.removeItem(item)
            self.stitch_removed.emit(stitch)
        if removed:
            self.stitch_count_changed.emit(self._schema.stitch_count)

    def _handle_set_start_at(self, pos: QPointF) -> None:
        """Обрабатывает установку начального узла."""
        node = self._get_nearest_node(pos)
        if not node:
            return
        self._schema.start_node = node
        self._update_start_node_marker(node)
        self.start_node_changed.emit(node)

    def mousePressEvent(self, event) -> None:
        """Обработчик нажатия кнопки мыши."""
        from app.ui.tool_panel import DrawMode

        pos = event.scenePos()
        btn = event.button()

        if btn == Qt.MouseButton.LeftButton:
            self._left_pressed = True
            self._last_drawn_key = None

            if self._draw_mode == DrawMode.DRAW:
                self._handle_draw_at(pos)
            elif self._draw_mode == DrawMode.FILL_CELL:
                self._handle_fill_cell_at(pos)
            elif self._draw_mode == DrawMode.ERASE:
                self._handle_erase_at(pos)
            elif self._draw_mode == DrawMode.SET_START:
                self._handle_set_start_at(pos)

        elif btn == Qt.MouseButton.RightButton:
            self._right_pressed = True
            self._last_drawn_key = None
            # ПКМ: в режиме "4 стороны" удаляет все 4 ребра, в остальных — один стежок
            if self._draw_mode == DrawMode.FILL_CELL:
                self._handle_remove_cell_at(pos)
            else:
                self._handle_erase_at(pos)
            # Предотвратить появление контекстного меню
            event.accept()

        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        """Обработчик движения мыши."""
        from app.ui.tool_panel import DrawMode

        pos = event.scenePos()

        # Обновить статус курсора
        cell = self._get_cell_at(pos)
        if cell:
            self.cursor_moved.emit(cell[0], cell[1])

        # Удаление стежков при зажатой ПКМ
        if self._right_pressed:
            if self._draw_mode == DrawMode.FILL_CELL:
                self._handle_remove_cell_at(pos)
            else:
                self._handle_erase_at(pos)
                # Показать кандидата для удаления
                if cell:
                    col, row = cell
                    stitch = _detect_stitch(pos.x(), pos.y(), col, row)
                    if stitch:
                        self._show_erase_candidate(stitch)
                    else:
                        self._clear_erase_candidate()
                else:
                    self._clear_erase_candidate()
            super().mouseMoveEvent(event)
            return

        # Рисование при зажатой ЛКМ
        if self._left_pressed and self._draw_mode == DrawMode.DRAW:
            self._handle_draw_at(pos)
            super().mouseMoveEvent(event)
            return

        # Hover: показать кандидата
        if self._draw_mode in (DrawMode.DRAW, DrawMode.ERASE):
            cell = self._get_cell_at(pos)
            if cell:
                col, row = cell
                stitch = _detect_stitch(pos.x(), pos.y(), col, row)
                if stitch:
                    self._show_candidate(stitch)
                else:
                    self._clear_candidate()
            else:
                self._clear_candidate()

        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        """Обработчик отпускания кнопки мыши."""
        if event.button() == Qt.MouseButton.LeftButton:
            self._left_pressed = False
            self._last_drawn_key = None
        elif event.button() == Qt.MouseButton.RightButton:
            self._right_pressed = False
            self._last_drawn_key = None
            self._clear_erase_candidate()
        super().mouseReleaseEvent(event)

    def leaveEvent(self, event) -> None:
        """Курсор покинул сцену — убрать кандидатов."""
        self._clear_candidate()
        self._clear_erase_candidate()


class GridView(QGraphicsView):
    """
    Вид QGraphicsView с масштабированием колесом мыши и скроллингом.
    """

    zoom_changed = Signal(float)  # Сигнал изменения масштаба (коэффициент)

    def __init__(
        self,
        scene: GridScene,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(scene, parent)
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setDragMode(QGraphicsView.DragMode.NoDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self._zoom_factor = 1.0
        self._min_zoom = 0.2
        self._max_zoom = 8.0

    def wheelEvent(self, event: QWheelEvent) -> None:
        """Масштабирование колесом мыши."""
        delta = event.angleDelta().y()
        if delta > 0:
            factor = 1.15
        else:
            factor = 1.0 / 1.15

        new_zoom = self._zoom_factor * factor
        if new_zoom < self._min_zoom or new_zoom > self._max_zoom:
            return

        self._zoom_factor = new_zoom
        self.scale(factor, factor)
        self.zoom_changed.emit(self._zoom_factor)

    def contextMenuEvent(self, event) -> None:
        """Отключаем стандартное контекстное меню — ПКМ используется для удаления стежков."""
        # Просто игнорируем событие, чтобы не показывать контекстное меню
        event.accept()

    def zoom_to_fit(self) -> None:
        """Масштабирует вид так, чтобы вся сцена была видна."""
        self.fitInView(self.scene().sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)
        # Обновить zoom_factor
        transform = self.transform()
        self._zoom_factor = transform.m11()
        self.zoom_changed.emit(self._zoom_factor)

    def zoom_in(self) -> None:
        """Увеличить масштаб."""
        factor = 1.25
        new_zoom = self._zoom_factor * factor
        if new_zoom <= self._max_zoom:
            self._zoom_factor = new_zoom
            self.scale(factor, factor)
            self.zoom_changed.emit(self._zoom_factor)

    def zoom_out(self) -> None:
        """Уменьшить масштаб."""
        factor = 1.0 / 1.25
        new_zoom = self._zoom_factor * factor
        if new_zoom >= self._min_zoom:
            self._zoom_factor = new_zoom
            self.scale(factor, factor)
            self.zoom_changed.emit(self._zoom_factor)

    def reset_zoom(self) -> None:
        """Сбросить масштаб к 100%."""
        reset_factor = 1.0 / self._zoom_factor
        self._zoom_factor = 1.0
        self.scale(reset_factor, reset_factor)
        self.zoom_changed.emit(self._zoom_factor)

    @property
    def zoom_percent(self) -> float:
        """Возвращает текущий масштаб в процентах."""
        return self._zoom_factor * 100.0
