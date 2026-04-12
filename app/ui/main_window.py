"""
Главное окно приложения вышивки «роспись».

MainWindow объединяет:
- панель инструментов (ToolPanel)
- центральный холст (GridView + GridScene)
- нижнюю панель кнопок
- строку состояния
- меню с горячими клавишами
- стек отмены/повтора (QUndoStack)
"""



import json

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QKeySequence, QUndoStack, QUndoCommand
from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QDoubleSpinBox,
    QSpinBox,
    QStatusBar,
    QVBoxLayout,
    QWidget,
    QDialogButtonBox,
    QFormLayout,
)

from app.models.schema import EmbroiderySchema
from app.models.stitch import Stitch
from app.ui.tool_panel import DrawMode, ToolPanel
from app.ui.grid_canvas import GridScene, GridView


# ─────────────────────────── Команды Undo/Redo ──────────────────────────────

class AddStitchCommand(QUndoCommand):
    """Команда добавления стежка."""

    def __init__(
        self,
        scene: GridScene,
        stitch: Stitch,
        parent: QUndoCommand | None = None,
    ) -> None:
        super().__init__(f"Добавить стежок", parent)
        self._scene = scene
        self._stitch = stitch

    def redo(self) -> None:
        self._scene._add_stitch_to_scene(self._stitch)

    def undo(self) -> None:
        self._scene._remove_stitch_from_scene(self._stitch)


class RemoveStitchCommand(QUndoCommand):
    """Команда удаления стежка."""

    def __init__(
        self,
        scene: GridScene,
        stitch: Stitch,
        parent: QUndoCommand | None = None,
    ) -> None:
        super().__init__(f"Удалить стежок", parent)
        self._scene = scene
        self._stitch = stitch

    def redo(self) -> None:
        self._scene._remove_stitch_from_scene(self._stitch)

    def undo(self) -> None:
        self._scene._add_stitch_to_scene(self._stitch)


# ─────────────────────────── Диалог настроек сетки ──────────────────────────

class GridSettingsDialog(QDialog):
    """Диалог настройки размера сетки."""

    def __init__(
        self,
        current_cols: int,
        current_rows: int,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Настройки сетки")
        self.setFixedSize(300, 150)

        layout = QVBoxLayout(self)
        form = QFormLayout()

        self._cols_spin = QSpinBox()
        self._cols_spin.setMinimum(2)
        self._cols_spin.setValue(current_cols)
        form.addRow("Колонки:", self._cols_spin)

        self._rows_spin = QSpinBox()
        self._cols_spin.setMinimum(2)
        self._rows_spin.setValue(current_rows)
        form.addRow("Строки:", self._rows_spin)

        layout.addLayout(form)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    @property
    def cols(self) -> int:
        return self._cols_spin.value()

    @property
    def rows(self) -> int:
        return self._rows_spin.value()


# ─────────────────────────── Главное окно ───────────────────────────────────

class MainWindow(QMainWindow):
    """
    Главное окно приложения.

    Компоновка:
    ┌─────────────────────────────┐
    │ Меню                        │
    ├─────────────────────────────┤
    │ ToolPanel (toolbar)         │
    ├─────────────────────────────┤
    │ GridView (central widget)   │
    ├─────────────────────────────┤
    │ Нижняя панель кнопок        │
    ├─────────────────────────────┤
    │ StatusBar                   │
    └─────────────────────────────┘
    """

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Вышивка «роспись» — схема")
        self.setMinimumSize(900, 700)

        # Модель данных
        self._schema = EmbroiderySchema(grid_cols=10, grid_rows=10)

        # Стек отмены
        self._undo_stack = QUndoStack(self)

        # Создаём сцену и вид
        self._scene = GridScene(self._schema)
        self._view = GridView(self._scene)

        # Панель инструментов
        self._tool_panel = ToolPanel(self)
        self.addToolBar(self._tool_panel)

        # Центральный виджет
        central = QWidget()
        main_layout = QVBoxLayout(central)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.addWidget(self._view, stretch=1)

        # Нижняя панель кнопок
        bottom_panel = self._create_bottom_panel()
        main_layout.addWidget(bottom_panel)

        self.setCentralWidget(central)

        # Статусная строка
        self._status_bar = QStatusBar()
        self.setStatusBar(self._status_bar)
        self._status_mode_label = QLabel("Режим: Рисование")
        self._status_cursor_label = QLabel("Курсор: —")
        self._status_count_label = QLabel("Стежков: 0")
        self._status_bar.addPermanentWidget(self._status_mode_label)
        self._status_bar.addPermanentWidget(self._status_cursor_label)
        self._status_bar.addPermanentWidget(self._status_count_label)

        # Меню
        self._setup_menu()

        # Соединения сигналов
        self._connect_signals()

        # Установить начальный режим
        self._tool_panel.set_mode(DrawMode.DRAW)
        self._scene.set_draw_mode(DrawMode.DRAW)

    def _create_bottom_panel(self) -> QWidget:
        """Создаёт нижнюю панель с кнопками."""
        panel = QWidget()
        layout = QHBoxLayout(panel)
        layout.setContentsMargins(8, 4, 8, 4)

        # Кнопка «Сохранить рисунок»
        save_draw_btn = QPushButton("💾 Сохранить рисунок")
        save_draw_btn.setToolTip("Сохранить рабочий холст в PNG (Ctrl+S)")
        save_draw_btn.clicked.connect(self._save_drawing)
        layout.addWidget(save_draw_btn)

        # Кнопка «Рассчитать маршрут»
        calc_btn = QPushButton("🧮 Рассчитать маршрут")
        calc_btn.setToolTip("Рассчитать порядок прошивки и показать результат")
        calc_btn.clicked.connect(self._calculate_route)
        layout.addWidget(calc_btn)

        layout.addSpacing(20)

        # Панель управления масштабом
        zoom_out_btn = QPushButton("➖")
        zoom_out_btn.setToolTip("Уменьшить масштаб")
        zoom_out_btn.setFixedSize(32, 32)
        zoom_out_btn.clicked.connect(self._view.zoom_out)
        layout.addWidget(zoom_out_btn)

        self._zoom_label = QLabel("100%")
        self._zoom_label.setMinimumWidth(60)
        self._zoom_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self._zoom_label)

        zoom_in_btn = QPushButton("➕")
        zoom_in_btn.setToolTip("Увеличить масштаб")
        zoom_in_btn.setFixedSize(32, 32)
        zoom_in_btn.clicked.connect(self._view.zoom_in)
        layout.addWidget(zoom_in_btn)

        zoom_fit_btn = QPushButton("🔍 Вписать")
        zoom_fit_btn.setToolTip("Вписать в экран")
        zoom_fit_btn.clicked.connect(self._view.zoom_to_fit)
        layout.addWidget(zoom_fit_btn)

        zoom_reset_btn = QPushButton("1:1")
        zoom_reset_btn.setToolTip("Сбросить масштаб (100%)")
        zoom_reset_btn.setFixedSize(40, 32)
        zoom_reset_btn.clicked.connect(self._view.reset_zoom)
        layout.addWidget(zoom_reset_btn)

        layout.addStretch()

        # Кнопка «Новая схема»
        new_btn = QPushButton("🆕 Новая схема")
        new_btn.setToolTip("Очистить схему и начать заново (Ctrl+N)")
        new_btn.clicked.connect(self._new_schema)
        layout.addWidget(new_btn)

        # Кнопка «Настройки сетки»
        grid_btn = QPushButton("⚙️ Сетка")
        grid_btn.setToolTip("Изменить размер сетки")
        grid_btn.clicked.connect(self._show_grid_settings)
        layout.addWidget(grid_btn)

        return panel

    def _setup_menu(self) -> None:
        """Настраивает главное меню с горячими клавишами."""
        menubar = self.menuBar()

        # Меню «Файл»
        file_menu = menubar.addMenu("Файл")

        new_action = QAction("Новая схема", self)
        new_action.setShortcut(QKeySequence("Ctrl+N"))
        new_action.triggered.connect(self._new_schema)
        file_menu.addAction(new_action)

        file_menu.addSeparator()

        open_action = QAction("Открыть проект...", self)
        open_action.setShortcut(QKeySequence("Ctrl+O"))
        open_action.triggered.connect(self._open_project)
        file_menu.addAction(open_action)

        save_project_action = QAction("Сохранить проект...", self)
        save_project_action.setShortcut(QKeySequence("Ctrl+Shift+S"))
        save_project_action.triggered.connect(self._save_project)
        file_menu.addAction(save_project_action)

        file_menu.addSeparator()

        save_drawing_action = QAction("Сохранить рисунок в PNG...", self)
        save_drawing_action.setShortcut(QKeySequence("Ctrl+S"))
        save_drawing_action.triggered.connect(self._save_drawing)
        file_menu.addAction(save_drawing_action)

        # Меню «Правка»
        edit_menu = menubar.addMenu("Правка")

        undo_action = self._undo_stack.createUndoAction(self, "Отменить")
        undo_action.setShortcut(QKeySequence("Ctrl+Z"))
        edit_menu.addAction(undo_action)

        redo_action = self._undo_stack.createRedoAction(self, "Повторить")
        redo_action.setShortcut(QKeySequence("Ctrl+Y"))
        edit_menu.addAction(redo_action)

        edit_menu.addSeparator()

        clear_action = QAction("Очистить все стежки", self)
        clear_action.triggered.connect(self._clear_stitches)
        edit_menu.addAction(clear_action)

        # Меню «Вид»
        view_menu = menubar.addMenu("Вид")

        zoom_in_action = QAction("Увеличить", self)
        zoom_in_action.setShortcut(QKeySequence("Ctrl+="))
        zoom_in_action.setShortcuts([QKeySequence("Ctrl+="), QKeySequence("Ctrl++")])
        zoom_in_action.triggered.connect(self._view.zoom_in)
        view_menu.addAction(zoom_in_action)

        zoom_out_action = QAction("Уменьшить", self)
        zoom_out_action.setShortcut(QKeySequence("Ctrl+-"))
        zoom_out_action.triggered.connect(self._view.zoom_out)
        view_menu.addAction(zoom_out_action)

        zoom_reset_action = QAction("100%", self)
        zoom_reset_action.setShortcut(QKeySequence("Ctrl+1"))
        zoom_reset_action.triggered.connect(self._view.reset_zoom)
        view_menu.addAction(zoom_reset_action)

        view_menu.addSeparator()

        fit_action = QAction("Вписать в экран", self)
        fit_action.setShortcut(QKeySequence("Ctrl+0"))
        fit_action.triggered.connect(self._view.zoom_to_fit)
        view_menu.addAction(fit_action)

        grid_settings_action = QAction("Настройки сетки...", self)
        grid_settings_action.triggered.connect(self._show_grid_settings)
        view_menu.addAction(grid_settings_action)

        # Меню «Расчёт»
        calc_menu = menubar.addMenu("Расчёт")

        calc_action = QAction("Рассчитать маршрут", self)
        calc_action.setShortcut(QKeySequence("F5"))
        calc_action.triggered.connect(self._calculate_route)
        calc_menu.addAction(calc_action)

    def _connect_signals(self) -> None:
        """Соединяет сигналы и слоты."""
        self._tool_panel.mode_changed.connect(self._on_mode_changed)
        self._scene.cursor_moved.connect(self._on_cursor_moved)
        self._scene.stitch_count_changed.connect(self._on_stitch_count_changed)
        self._view.zoom_changed.connect(self._on_zoom_changed)

    def _on_mode_changed(self, mode: DrawMode) -> None:
        """Обработчик смены режима."""
        self._scene.set_draw_mode(mode)
        mode_names = {
            DrawMode.DRAW: "Рисование",
            DrawMode.FILL_CELL: "4 стороны",
            DrawMode.ERASE: "Удаление",
            DrawMode.SET_START: "Начало",
        }
        self._status_mode_label.setText(f"Режим: {mode_names.get(mode, str(mode))}")

    def _on_cursor_moved(self, col: int, row: int) -> None:
        """Обработчик движения курсора."""
        self._status_cursor_label.setText(f"Курсор: ({col}, {row})")

    def _on_stitch_count_changed(self, count: int) -> None:
        """Обработчик изменения количества стежков."""
        self._status_count_label.setText(f"Стежков: {count}")

    def _on_zoom_changed(self, zoom: float) -> None:
        """Обработчик изменения масштаба."""
        self._zoom_label.setText(f"{zoom * 100:.0f}%")

    def _save_drawing(self) -> None:
        """Сохраняет рабочий холст в PNG."""
        from app.logic.renderer import render_schema_to_png

        filepath, _ = QFileDialog.getSaveFileName(
            self,
            "Сохранить рисунок",
            "embroidery_drawing.png",
            "PNG изображения (*.png)",
        )
        if not filepath:
            return

        success = render_schema_to_png(self._scene, filepath, scale=2.0)
        if success:
            self._status_bar.showMessage(f"Рисунок сохранён: {filepath}", 3000)
        else:
            QMessageBox.warning(self, "Ошибка", "Не удалось сохранить файл.")

    def _calculate_route(self) -> None:
        """Рассчитывает маршрут иглы и открывает диалог результата."""
        from app.ui.result_view import ResultView

        if not self._schema.stitches:
            QMessageBox.information(
                self,
                "Расчёт маршрута",
                "Схема пуста. Нарисуйте стежки перед расчётом.",
            )
            return

        dlg = ResultView(self._schema, self)
        dlg.exec()

    def _new_schema(self) -> None:
        """Создаёт новую пустую схему."""
        if self._schema.stitch_count > 0:
            reply = QMessageBox.question(
                self,
                "Новая схема",
                "Создать новую схему? Все несохранённые стежки будут удалены.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if reply != QMessageBox.StandardButton.Yes:
                return

        self._schema = EmbroiderySchema(
            grid_cols=self._schema.grid_cols,
            grid_rows=self._schema.grid_rows,
        )
        self._undo_stack.clear()
        self._scene.reset_schema(self._schema)
        self._status_bar.showMessage("Новая схема создана", 2000)
        self._on_stitch_count_changed(0)

    def _clear_stitches(self) -> None:
        """Очищает все стежки."""
        if self._schema.stitch_count == 0:
            return
        reply = QMessageBox.question(
            self,
            "Очистить стежки",
            "Удалить все стежки?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            self._schema.clear()
            self._undo_stack.clear()
            self._scene.reset_schema(self._schema)
            self._on_stitch_count_changed(0)

    def _show_grid_settings(self) -> None:
        """Открывает диалог настроек сетки."""
        dlg = GridSettingsDialog(
            self._schema.grid_cols,
            self._schema.grid_rows,
            self,
        )
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return

        new_cols, new_rows = dlg.cols, dlg.rows
        if (new_cols == self._schema.grid_cols
                and new_rows == self._schema.grid_rows):
            return

        if self._schema.stitch_count > 0:
            reply = QMessageBox.warning(
                self,
                "Изменение сетки",
                "Изменение размера сетки приведёт к очистке всех стежков. Продолжить?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if reply != QMessageBox.StandardButton.Yes:
                return

        self._schema = EmbroiderySchema(grid_cols=new_cols, grid_rows=new_rows)
        self._undo_stack.clear()
        self._scene.reset_schema(self._schema)
        self._on_stitch_count_changed(0)

    def _save_project(self) -> None:
        """Сохраняет проект в JSON файл."""
        filepath, _ = QFileDialog.getSaveFileName(
            self,
            "Сохранить проект",
            "embroidery_project.json",
            "Файлы проекта (*.json)",
        )
        if not filepath:
            return

        try:
            data = self._schema.to_dict()
            with open(filepath, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            self._status_bar.showMessage(f"Проект сохранён: {filepath}", 3000)
        except Exception as e:
            QMessageBox.critical(self, "Ошибка сохранения", str(e))

    def _open_project(self) -> None:
        """Открывает проект из JSON файла."""
        filepath, _ = QFileDialog.getOpenFileName(
            self,
            "Открыть проект",
            "",
            "Файлы проекта (*.json)",
        )
        if not filepath:
            return

        try:
            with open(filepath, "r", encoding="utf-8") as f:
                data = json.load(f)
            schema = EmbroiderySchema.from_dict(data)
            self._schema = schema
            self._undo_stack.clear()
            self._scene.reset_schema(schema)
            self._on_stitch_count_changed(schema.stitch_count)
            self._status_bar.showMessage(f"Проект открыт: {filepath}", 3000)
        except Exception as e:
            QMessageBox.critical(self, "Ошибка открытия", str(e))
