"""
Диалог отображения результата: схема с пронумерованными стежками.

ResultView — QDialog с GridScene и номерами стежков.
"""


import math
from collections import defaultdict

from PySide6.QtCore import Qt
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QPen,
    QPainterPath,
)
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QGraphicsScene,
    QGraphicsTextItem,
    QGraphicsLineItem,
    QGraphicsItemGroup,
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

    def __init__(self, number: int, x: float, y: float, angle: float = 0, radius: float = 15, font_size: int = 8) -> None:
        super().__init__(str(number))
        font = QFont("Arial", font_size, QFont.Weight.Bold)
        self.setFont(font)
        self.setDefaultTextColor(COLOR_VERTEX_TEXT)
        self.setZValue(6)

        # Размещаем номер по кругу вокруг узла
        br = self.boundingRect()
        px = x + radius * math.cos(angle) - br.width() / 2
        py = y + radius * math.sin(angle) - br.height() / 2
        self.setPos(px, py)


class VertexCluster(QGraphicsItemGroup):
    """Группа элементов для одной вершины: кружок + НЕСКОЛЬКО номеров + линии-указатели."""

    def __init__(self, x: float, y: float, numbers: list[int], radius: float = 25,
                 neighbor_angles: list[float] | None = None) -> None:
        super().__init__()
        self.x = x
        self.y = y
        self.numbers = numbers
        self.radius = radius

        # Рисуем маленький кружок в центре узла
        from PySide6.QtWidgets import QGraphicsEllipseItem
        dot = QGraphicsEllipseItem(x - 3, y - 3, 6, 6)
        dot.setBrush(QBrush(COLOR_VERTEX_TEXT))
        dot.setPen(QPen(Qt.PenStyle.NoPen))
        dot.setZValue(4)
        self.addToGroup(dot)

        # Показываем ВСЕ номера вершины (каждый прокол иглы)
        font_size = 9
        
        # Вычисляем оптимальные углы для размещения номеров
        angles = self._compute_optimal_angles(len(numbers), neighbor_angles)
        
        # Размещаем каждый номер с отдельным углом
        for i, number in enumerate(numbers):
            label = VertexNumberLabel(number, x, y, angles[i], self.radius, font_size)
            self.addToGroup(label)
            
            # Рисуем тонкую линию от узла к номеру
            label_center_x = label.pos().x() + label.boundingRect().width() / 2
            label_center_y = label.pos().y() + label.boundingRect().height() / 2
            line = QGraphicsLineItem(x, y, label_center_x, label_center_y)
            line.setPen(QPen(COLOR_VERTEX_TEXT, 0.5))
            line.setZValue(3)
            self.addToGroup(line)

    def _compute_optimal_angles(self, count: int, neighbor_angles: list[float] | None) -> list[float]:
        """Вычисляет оптимальные углы для размещения номеров вершины."""
        if count == 1:
            # Один номер - выбираем лучший угол
            best = self._find_best_angle(neighbor_angles or [])
            return [best]
        
        # Несколько номеров - распределяем равномерно, избегая углов соседей
        if neighbor_angles:
            normalized_neighbors = [a % (2 * math.pi) for a in neighbor_angles]
        else:
            normalized_neighbors = []
        
        # Пробуем 24 направления, выбираем лучшие count углов
        candidate_angles = []
        for trial in range(24):
            trial_angle = (2 * math.pi * trial / 24) - math.pi / 2
            
            # Оцениваем качество угла (расстояние до соседей и уже выбранных углов)
            min_dist_to_neighbor = float('inf')
            for neighbor_angle in normalized_neighbors:
                diff = abs(trial_angle - neighbor_angle) % (2 * math.pi)
                dist = min(diff, 2 * math.pi - diff)
                min_dist_to_neighbor = min(min_dist_to_neighbor, dist)
            
            min_dist_to_chosen = float('inf')
            # Извлекаем только углы из уже выбранных кандидатов
            for _, chosen_angle in candidate_angles:
                diff = abs(trial_angle - chosen_angle) % (2 * math.pi)
                dist = min(diff, 2 * math.pi - diff)
                min_dist_to_chosen = min(min_dist_to_chosen, dist)
            
            # Комбинированная оценка: минимум расстояний до соседей и уже выбранных
            quality = min(min_dist_to_neighbor, min_dist_to_chosen) if candidate_angles else min_dist_to_neighbor
            candidate_angles.append((quality, trial_angle))
        
        # Сортируем по качеству (лучшие первые)
        candidate_angles.sort(reverse=True)
        
        # Берём top-count углов в порядке убывания качества
        best_angles = [angle for _, angle in candidate_angles[:count]]
        
        return best_angles
    
    def _find_best_angle(self, neighbor_angles: list[float]) -> float:
        """Находит лучший угол для размещения номера вдали от соседей."""
        if not neighbor_angles:
            return -math.pi / 2  # по умолчанию сверху

        # Нормализуем углы соседей
        normalized_neighbors = [a % (2 * math.pi) for a in neighbor_angles]

        # Пробуем 16 направлений (вместо 8) для более точного выбора
        best_angle = -math.pi / 2
        max_min_dist = -1

        for trial in range(16):
            trial_angle = (2 * math.pi * trial / 16) - math.pi / 2

            # Находим минимальное расстояние до соседей
            min_dist = float('inf')
            for neighbor_angle in normalized_neighbors:
                # Вычисляем угловое расстояние (учитывая цикличность)
                diff = abs(trial_angle - neighbor_angle) % (2 * math.pi)
                dist = min(diff, 2 * math.pi - diff)
                min_dist = min(min_dist, dist)

            if min_dist > max_min_dist:
                max_min_dist = min_dist
                best_angle = trial_angle

        return best_angle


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
        """Рисует номера вершин рядом с узлами, предотвращая наложение."""
        # Группируем номера по вершинам (координатам)
        vertex_groups: dict[Node, list[int]] = defaultdict(list)
        for nv in self._numbered_vertices:
            vertex_groups[nv.vertex].append(nv.number)
        
        # Рассчитываем оптимальный радиус для всех вершин
        if len(vertex_groups) > 1:
            # Находим минимальное расстояние между соседними вершинами
            min_dist = float('inf')
            vertices = list(vertex_groups.keys())
            for i in range(len(vertices)):
                for j in range(i + 1, len(vertices)):
                    c1, r1 = vertices[i]
                    c2, r2 = vertices[j]
                    # Расстояние в пикселях
                    dist = math.sqrt((c2 - c1)**2 + (r2 - r1)**2) * CELL_SIZE
                    if 0 < dist < min_dist:
                        min_dist = dist

            # Радиус должен быть меньше половины минимального расстояния
            # чтобы кластеры не пересекались
            # Увеличиваем отступ до 25px чтобы цифры не пересекались со стежками
            max_radius = (min_dist / 2) - 25 if min_dist < float('inf') else 30
            # Увеличиваем минимальный радиус чтобы цифры были дальше от стежков
            radius = min(50, max(30, max_radius))
        else:
            radius = 35
        
        # Для каждой вершины вычисляем углы к соседям
        vertex_neighbor_angles: dict[Node, list[float]] = defaultdict(list)
        if len(vertex_groups) > 1:
            for vertex in vertex_groups:
                c1, r1 = vertex
                angles = []
                for other_vertex in vertex_groups:
                    if other_vertex == vertex:
                        continue
                    c2, r2 = other_vertex
                    # Угол от vertex к other_vertex
                    dx = (c2 - c1) * CELL_SIZE
                    dy = (r2 - r1) * CELL_SIZE
                    if dx != 0 or dy != 0:
                        angle = math.atan2(dy, dx)
                        angles.append(angle)
                vertex_neighbor_angles[vertex] = angles

        # Рисуем группы вершин с адаптивным радиусом
        for vertex, numbers in vertex_groups.items():
            col, row = vertex
            x = col * CELL_SIZE
            y = row * CELL_SIZE
            
            neighbor_angles = vertex_neighbor_angles.get(vertex, [])
            
            # Адаптируем радиус под количество номеров
            # Если номеров много, увеличиваем радиус чтобы они не накладывались
            num_count = len(numbers)
            if num_count > 1:
                # Для множественных номеров увеличиваем радиус
                # Минимум 35px для 2 номеров, 40px для 3+, но не больше максимального радиуса
                adaptive_radius = min(radius, 35 + (num_count - 1) * 5)
            else:
                adaptive_radius = radius
            
            cluster = VertexCluster(x, y, numbers, adaptive_radius, neighbor_angles)
            self.addItem(cluster)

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

        # Берём только кластеры вершин (они могут выходить за пределы сетки)
        vertex_clusters = [item for item in all_items if isinstance(item, VertexCluster)]

        if not vertex_clusters:
            self.setSceneRect(base_rect)
            return

        # Вычисляем границы всех кластеров
        combined = vertex_clusters[0].sceneBoundingRect()
        for item in vertex_clusters[1:]:
            combined = combined.united(item.sceneBoundingRect())

        # Отступ чтобы ничего не обрезалось (увеличен для гарантии видимости всех меток с учётом адаптивных радиусов)
        margin = 30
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
        
        # Автоматически масштабируем чтобы все элементы были видны
        view.zoom_to_fit()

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
