"""
Диалог отображения результата: схема с пронумерованными стежками.

ResultView — QDialog с GridScene и номерами стежков.
"""



from PySide6.QtCore import Qt
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QPen,
)
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QGraphicsScene,
    QGraphicsTextItem,
    QLabel,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from app.models.stitch import Node, NumberedStitch, NumberedVertex
from app.models.schema import EmbroiderySchema
from app.logic.euler_path import compute_numbered_stitches, compute_numbered_vertices, get_route_summary
from app.ui.grid_canvas import (
    CELL_SIZE,
    COLOR_GRID,
    COLOR_STITCH,
    PEN_GRID_WIDTH,
    PEN_STITCH_WIDTH,
    GridView,
    StitchItem,
    StartNodeItem,
)
from app.logic.renderer import render_schema_to_png


# Цвет фона номера стежка
COLOR_NUMBER_BG = QColor(255, 255, 200, 220)   # светло-жёлтый полупрозрачный
COLOR_RETURN_BG = QColor(255, 220, 220, 220)   # светло-красный для возвратного хода
COLOR_NUMBER_TEXT = QColor(0, 0, 180)           # синий текст
COLOR_RETURN_TEXT = QColor(160, 0, 0)           # тёмно-красный для возврата
COLOR_VERTEX_TEXT = QColor(0, 120, 0)           # зелёный текст для вершин


class NumberLabel(QGraphicsTextItem):
    """Подпись с номером стежка, отображаемая в его середине."""

    def __init__(self, number: int, x: float, y: float, is_return: bool = False) -> None:
        super().__init__(str(number))
        font = QFont("Arial", 7, QFont.Weight.Bold)
        self.setFont(font)

        color = COLOR_RETURN_TEXT if is_return else COLOR_NUMBER_TEXT
        self.setDefaultTextColor(color)
        self.setZValue(5)

        # Центрируем по позиции
        br = self.boundingRect()
        self.setPos(x - br.width() / 2, y - br.height() / 2)


class VertexNumberLabel(QGraphicsTextItem):
    """Подпись с номером вершины, отображаемая рядом с узлом."""

    def __init__(self, number: int, x: float, y: float, side: str = "right") -> None:
        super().__init__(str(number))
        font = QFont("Arial", 8, QFont.Weight.Bold)
        self.setFont(font)
        self.setDefaultTextColor(COLOR_VERTEX_TEXT)
        self.setZValue(6)

        br = self.boundingRect()
        offset = 3

        if side == "right":
            self.setPos(x + offset, y - br.height() / 2)
        else:  # left
            self.setPos(x - br.width() - offset, y - br.height() / 2)

    def bounds_in_scene(self):
        """Возвращает QRectF элемента в координатах сцены."""
        from PySide6.QtCore import QRectF
        return QRectF(self.pos().x(), self.pos().y(),
                      self.boundingRect().width(), self.boundingRect().height())


class ResultScene(QGraphicsScene):
    """Сцена с пронумерованными вершинами."""

    def __init__(
        self,
        schema: EmbroiderySchema,
        numbered_vertices: list[NumberedVertex],
        numbered_stitches: list[NumberedStitch] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)

        self._schema = schema
        self._numbered_vertices = numbered_vertices
        self._numbered_stitches = numbered_stitches or []

        self._draw_grid()
        self._draw_stitches()
        self._draw_vertex_numbers()

    def _draw_grid(self) -> None:
        """Рисует сетку."""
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

        if self._schema.start_node:
            start_item = StartNodeItem(self._schema.start_node)
            self.addItem(start_item)

        self.setSceneRect(0, 0, total_w, total_h)

    def _draw_stitches(self) -> None:
        """Рисует стежки."""
        for ns in self._numbered_stitches:
            stitch_item = StitchItem(ns.stitch)
            self.addItem(stitch_item)

    def _draw_vertex_numbers(self) -> None:
        """Рисует номера вершин рядом с узлами."""
        for i, nv in enumerate(self._numbered_vertices):
            col, row = nv.vertex
            x = col * CELL_SIZE
            y = row * CELL_SIZE

            side = "right" if i % 2 == 0 else "left"

            label = VertexNumberLabel(nv.number, x, y, side)
            self.addItem(label)

        # Расширяем sceneRect чтобы вместить все метки
        self._adjust_scene_rect()

    def _adjust_scene_rect(self) -> None:
        """Расширяет sceneRect чтобы все элементы были видны при экспорте."""
        from PySide6.QtCore import QRectF

        # Базовый rect — сетка
        base_rect = QRectF(
            0,
            0,
            self._schema.grid_cols * CELL_SIZE,
            self._schema.grid_rows * CELL_SIZE,
        )

        # Собираем bounding rect всех элементов
        all_items = self.items()
        if not all_items:
            self.setSceneRect(base_rect)
            return

        # Берём только номера вершин (они могут выходить за пределы сетки)
        vertex_labels = [item for item in all_items if isinstance(item, VertexNumberLabel)]

        if not vertex_labels:
            self.setSceneRect(base_rect)
            return

        # Вычисляем границы всех номеров вершин
        combined = vertex_labels[0].sceneBoundingRect()
        for item in vertex_labels[1:]:
            combined = combined.united(item.sceneBoundingRect())

        # Отступ чтобы ничего не обрезалось
        margin = 8
        combined.adjust(-margin, -margin, margin, margin)

        # Объединяем с базовой сеткой
        final_rect = base_rect.united(combined)
        self.setSceneRect(final_rect)


class ResultView(QDialog):
    """
    Диалог отображения результата расчёта маршрута иглы.

    Показывает схему вышивки с пронумерованными стежками
    и предоставляет возможность экспорта в PNG.
    """

    def __init__(
        self,
        schema: EmbroiderySchema,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Результат — маршрут иглы")
        self.setMinimumSize(700, 550)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)

        self._schema = schema
        self._numbered_stitches: list[NumberedStitch] = []
        self._numbered_vertices: list[NumberedVertex] = []
        self._result_scene: ResultScene | None = None

        self._setup_ui()
        self._compute_and_display()

    def _setup_ui(self) -> None:
        """Инициализирует интерфейс."""
        layout = QVBoxLayout(self)

        # Информационная строка
        self._info_label = QLabel("Вычисление маршрута...")
        self._info_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self._info_label)

        # Сцена + вид (создадим позже после вычисления)
        self._view_placeholder = QLabel("Загрузка...")
        self._view_placeholder.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self._view_placeholder)
        self._view_placeholder.setMinimumHeight(400)

        # Кнопки
        self._export_btn = QPushButton("💾 Экспорт в PNG")
        self._export_btn.clicked.connect(self._on_export)
        self._export_btn.setEnabled(False)
        layout.addWidget(self._export_btn)

        close_btn = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        close_btn.rejected.connect(self.reject)
        layout.addWidget(close_btn)

    def _compute_and_display(self) -> None:
        """Вычисляет маршрут и отображает результат."""
        if not self._schema.stitches:
            self._info_label.setText("❌ Схема пуста — нечего вычислять")
            return

        if not self._schema.start_node:
            self._info_label.setText(
                "⚠️ Начальная точка не задана. Используется автоматически выбранный узел."
            )

        try:
            self._numbered_stitches = compute_numbered_stitches(self._schema)
            self._numbered_vertices = compute_numbered_vertices(self._schema)
        except Exception as e:
            self._info_label.setText(f"❌ Ошибка вычисления: {e}")
            import traceback
            traceback.print_exc()
            return

        if not self._numbered_vertices:
            self._info_label.setText("❌ Не удалось построить маршрут")
            return

        stitch_summary = get_route_summary(self._numbered_stitches)
        self._info_label.setText(
            f"✅ Маршрут построен: {len(self._numbered_vertices)} вершин, "
            f"{stitch_summary['total_stitches']} стежков  "
            f"({stitch_summary['forward_stitches']} прямых + {stitch_summary['return_stitches']} обратных)"
        )

        # Создаём сцену
        self._result_scene = ResultScene(
            self._schema,
            self._numbered_vertices,
            self._numbered_stitches
        )

        # Заменяем placeholder на вид
        layout = self.layout()
        self._view_placeholder.hide()
        view = GridView(self._result_scene)
        view.setMinimumHeight(400)
        # Вставляем вид перед кнопками (индекс 1)
        layout.insertWidget(1, view)
        self._view = view

        self._export_btn.setEnabled(True)

    def _on_export(self) -> None:
        """Обработчик кнопки «Экспорт в PNG»."""
        if not self._result_scene:
            return

        filepath, _ = QFileDialog.getSaveFileName(
            self,
            "Экспорт схемы в PNG",
            "embroidery_result.png",
            "PNG изображения (*.png)",
        )
        if not filepath:
            return

        success = render_schema_to_png(self._result_scene, filepath, scale=2.0)
        if success:
            QMessageBox.information(
                self,
                "Экспорт завершён",
                f"Схема сохранена:\n{filepath}",
            )
        else:
            QMessageBox.warning(
                self,
                "Ошибка экспорта",
                "Не удалось сохранить файл.",
            )
