import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import numpy as np
from PIL import Image, ImageDraw
import json


class DrawingApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Рисование по ребрам")
        self.root.geometry("800x600")

        # Параметры холста
        self.grid_size = 30
        self.cell_size = 20
        self.canvas_size = self.grid_size * self.cell_size

        # Масштабирование
        self.scale_factor = 1.0
        self.min_scale = 0.5
        self.max_scale = 3.0

        # Состояние рисования
        self.drawing = False
        self.last_point = None
        self.current_tool = "edge"
        self.draw_mode = "free"

        # Цвета
        self.grid_color = "#CCCCCC"
        self.edge_color = "#FF0000"
        self.diagonal_color = "#0000FF"

        # Матрицы для хранения состояния
        self.edges_h = np.zeros((self.grid_size, self.grid_size + 1), dtype=int)
        self.edges_v = np.zeros((self.grid_size + 1, self.grid_size), dtype=int)
        self.edges_d = np.zeros((self.grid_size, self.grid_size, 2), dtype=int)

        self.setup_ui()
        self.setup_bindings()

    def setup_ui(self):
        main_frame = ttk.Frame(self.root)
        main_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        # Панель инструментов
        tool_frame = ttk.LabelFrame(main_frame, text="Инструменты", width=150)
        tool_frame.pack(side=tk.LEFT, fill=tk.Y, padx=(0, 5))
        tool_frame.pack_propagate(False)

        # Инструменты
        ttk.Label(tool_frame, text="Инструмент:").pack(anchor=tk.W, pady=(10, 5))
        self.tool_var = tk.StringVar(value="edge")
        ttk.Radiobutton(tool_frame, text="Ребра", variable=self.tool_var,
                        value="edge", command=self.tool_changed).pack(anchor=tk.W)
        ttk.Radiobutton(tool_frame, text="4 ребра клетки", variable=self.tool_var,
                        value="cell_edges", command=self.tool_changed).pack(anchor=tk.W)

        # Режимы
        ttk.Label(tool_frame, text="Режим:").pack(anchor=tk.W, pady=(20, 5))
        self.mode_var = tk.StringVar(value="free")
        ttk.Radiobutton(tool_frame, text="Свободный", variable=self.mode_var,
                        value="free", command=self.mode_changed).pack(anchor=tk.W)
        ttk.Radiobutton(tool_frame, text="Прямые", variable=self.mode_var,
                        value="straight", command=self.mode_changed).pack(anchor=tk.W)
        ttk.Radiobutton(tool_frame, text="Диагональные", variable=self.mode_var,
                        value="diagonal", command=self.mode_changed).pack(anchor=tk.W)

        # Масштаб
        ttk.Label(tool_frame, text="Масштаб:").pack(anchor=tk.W, pady=(20, 5))
        scale_frame = ttk.Frame(tool_frame)
        scale_frame.pack(fill=tk.X, pady=5)
        ttk.Button(scale_frame, text="─", width=3, command=self.zoom_out).pack(side=tk.LEFT)
        self.scale_label = ttk.Label(scale_frame, text="100%")
        self.scale_label.pack(side=tk.LEFT, padx=5)
        ttk.Button(scale_frame, text="＋", width=3, command=self.zoom_in).pack(side=tk.LEFT)
        ttk.Button(scale_frame, text="⟲", width=3, command=self.zoom_reset).pack(side=tk.LEFT, padx=(5, 0))

        # Управление
        ttk.Button(tool_frame, text="Очистить всё", command=self.clear_all).pack(pady=10)
        ttk.Button(tool_frame, text="Сохранить изображение", command=self.save_canvas).pack(pady=5)
        ttk.Button(tool_frame, text="Экспорт графа (JSON)", command=self.export_graph).pack(pady=5)
        ttk.Button(tool_frame, text="Импорт графа (JSON)", command=self.import_graph).pack(pady=5)

        # Холст с прокруткой
        canvas_frame = ttk.Frame(main_frame)
        canvas_frame.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)

        # Создаем Canvas
        self.canvas = tk.Canvas(
            canvas_frame,
            bg="white",
            scrollregion=(0, 0, self.canvas_size, self.canvas_size)
        )

        # Полосы прокрутки
        self.v_scrollbar = ttk.Scrollbar(canvas_frame, orient=tk.VERTICAL, command=self.canvas.yview)
        self.h_scrollbar = ttk.Scrollbar(canvas_frame, orient=tk.HORIZONTAL, command=self.canvas.xview)
        self.canvas.configure(yscrollcommand=self.v_scrollbar.set, xscrollcommand=self.h_scrollbar.set)

        # Размещаем элементы
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.v_scrollbar.grid(row=0, column=1, sticky="ns")
        self.h_scrollbar.grid(row=1, column=0, sticky="ew")

        # Настраиваем веса для растягивания
        canvas_frame.grid_rowconfigure(0, weight=1)
        canvas_frame.grid_columnconfigure(0, weight=1)

        # Изначально скрываем полосы прокрутки
        self.v_scrollbar.grid_remove()
        self.h_scrollbar.grid_remove()

        self.draw_grid()

    def setup_bindings(self):
        self.canvas.bind("<Button-1>", self.on_click)
        self.canvas.bind("<B1-Motion>", self.on_drag)
        self.canvas.bind("<ButtonRelease-1>", self.on_release)
        self.canvas.bind("<Button-3>", self.on_right_click)
        self.canvas.bind("<B3-Motion>", self.on_right_drag)
        self.canvas.bind("<MouseWheel>", self.on_mousewheel)
        self.canvas.bind("<Configure>", self.on_canvas_configure)

    def on_canvas_configure(self, event=None):
        """Обработчик изменения размера canvas"""
        self.update_scrollbars()

    def update_scrollbars(self):
        """Обновление состояния полос прокрутки"""
        canvas_width = self.canvas.winfo_width()
        canvas_height = self.canvas.winfo_height()

        scaled_content_width = self.canvas_size * self.scale_factor
        scaled_content_height = self.canvas_size * self.scale_factor

        if scaled_content_height > canvas_height:
            self.v_scrollbar.grid()
        else:
            self.v_scrollbar.grid_remove()

        if scaled_content_width > canvas_width:
            self.h_scrollbar.grid()
        else:
            self.h_scrollbar.grid_remove()

    # Масштабирование
    def zoom_in(self, event=None):
        if self.scale_factor < self.max_scale:
            self.scale_factor = min(self.scale_factor * 1.2, self.max_scale)
            self.update_zoom_display()

    def zoom_out(self, event=None):
        if self.scale_factor > self.min_scale:
            self.scale_factor = max(self.scale_factor / 1.2, self.min_scale)
            self.update_zoom_display()

    def zoom_reset(self):
        self.scale_factor = 1.0
        self.update_zoom_display()

    def update_zoom_display(self):
        self.scale_label.config(text=f"{int(self.scale_factor * 100)}%")
        scaled_size = self.canvas_size * self.scale_factor
        self.canvas.config(scrollregion=(0, 0, scaled_size, scaled_size))
        self.draw_grid()
        self.update_scrollbars()

    def on_mousewheel(self, event):
        if event.delta > 0:
            self.zoom_in()
        else:
            self.zoom_out()

    # Основные методы рисования
    def draw_grid(self):
        """Отрисовка сетки с продолжением линий"""
        self.canvas.delete("grid")
        scaled_cell_size = self.cell_size * self.scale_factor
        scaled_size = self.canvas_size * self.scale_factor

        # Рисуем все линии сетки (вертикальные и горизонтальные)
        for i in range(self.grid_size + 1):
            x = i * scaled_cell_size
            self.canvas.create_line(x, 0, x, scaled_size, fill=self.grid_color, tags="grid")

        for i in range(self.grid_size + 1):
            y = i * scaled_cell_size
            self.canvas.create_line(0, y, scaled_size, y, fill=self.grid_color, tags="grid")

        self.update_edges()

    def update_edges(self):
        """Обновление отображения всех ребер"""
        self.canvas.delete("edge")
        scaled_cell_size = self.cell_size * self.scale_factor

        # Горизонтальные ребра - рисуем все
        for y in range(self.grid_size):
            for x in range(self.grid_size + 1):
                if self.edges_h[y, x] == 1:
                    x1, y1 = x * scaled_cell_size, y * scaled_cell_size
                    x2, y2 = x1 + scaled_cell_size, y1
                    self.canvas.create_line(x1, y1, x2, y2, fill=self.edge_color, width=3, tags="edge")

        # Вертикальные ребра - рисуем все
        for y in range(self.grid_size + 1):
            for x in range(self.grid_size):
                if self.edges_v[y, x] == 1:
                    x1, y1 = x * scaled_cell_size, y * scaled_cell_size
                    x2, y2 = x1, y1 + scaled_cell_size
                    self.canvas.create_line(x1, y1, x2, y2, fill=self.edge_color, width=3, tags="edge")

        # Диагональные ребра - рисуем все
        for y in range(self.grid_size):
            for x in range(self.grid_size):
                if self.edges_d[y, x, 0] == 1:
                    x1, y1 = x * scaled_cell_size, y * scaled_cell_size
                    x2, y2 = x1 + scaled_cell_size, y1 + scaled_cell_size
                    self.canvas.create_line(x1, y1, x2, y2, fill=self.diagonal_color, width=2, tags="edge")
                if self.edges_d[y, x, 1] == 1:
                    x1, y1 = x * scaled_cell_size + scaled_cell_size, y * scaled_cell_size
                    x2, y2 = x * scaled_cell_size, y1 + scaled_cell_size
                    self.canvas.create_line(x1, y1, x2, y2, fill=self.diagonal_color, width=2, tags="edge")

    def get_cell_coords(self, event):
        canvas_x = self.canvas.canvasx(event.x)
        canvas_y = self.canvas.canvasy(event.y)
        scaled_cell_size = self.cell_size * self.scale_factor
        return int(canvas_x // scaled_cell_size), int(canvas_y // scaled_cell_size)

    def get_edge_coords(self, event):
        canvas_x = self.canvas.canvasx(event.x)
        canvas_y = self.canvas.canvasy(event.y)
        scaled_cell_size = self.cell_size * self.scale_factor

        cell_x = canvas_x / scaled_cell_size
        cell_y = canvas_y / scaled_cell_size

        dist_to_vert = abs(cell_x - round(cell_x))
        dist_to_horiz = abs(cell_y - round(cell_y))

        center_x, center_y = int(cell_x) + 0.5, int(cell_y) + 0.5
        rel_x, rel_y = cell_x - center_x, cell_y - center_y

        dist_diag1 = abs(rel_x - rel_y) / (2 ** 0.5)
        dist_diag2 = abs(rel_x + rel_y) / (2 ** 0.5)

        min_dist = min(dist_to_vert, dist_to_horiz, dist_diag1, dist_diag2)

        if min_dist < 0.2:
            if min_dist == dist_to_vert:
                return "vertical", int(round(cell_x)), int(cell_y), None
            elif min_dist == dist_to_horiz:
                return "horizontal", int(cell_x), int(round(cell_y)), None
            elif min_dist == dist_diag1:
                return "diagonal", int(cell_x), int(cell_y), 0
            else:
                return "diagonal", int(cell_x), int(cell_y), 1

        return None, None, None, None

    def set_edge(self, edge_type, x, y, direction=None, state=1):
        changed = False
        if edge_type == "horizontal" and 0 <= x < self.grid_size + 1 and 0 <= y < self.grid_size:
            if self.edges_h[y, x] != state:
                self.edges_h[y, x] = state
                changed = True
        elif edge_type == "vertical" and 0 <= x < self.grid_size and 0 <= y < self.grid_size + 1:
            if self.edges_v[y, x] != state:
                self.edges_v[y, x] = state
                changed = True
        elif edge_type == "diagonal" and 0 <= x < self.grid_size and 0 <= y < self.grid_size and direction is not None:
            if self.edges_d[y, x, direction] != state:
                self.edges_d[y, x, direction] = state
                changed = True

        if changed:
            self.update_edges()
            return True
        return False

    def set_cell_edges(self, x, y, state=1):
        if 0 <= x < self.grid_size and 0 <= y < self.grid_size:
            changed = False
            if self.set_edge("horizontal", x, y, None, state):
                changed = True
            if y + 1 < self.grid_size and self.set_edge("horizontal", x, y + 1, None, state):
                changed = True
            if self.set_edge("vertical", x, y, None, state):
                changed = True
            if x + 1 < self.grid_size and self.set_edge("vertical", x + 1, y, None, state):
                changed = True
            return changed
        return False

    def tool_changed(self):
        self.current_tool = self.tool_var.get()

    def mode_changed(self):
        self.draw_mode = self.mode_var.get()

    def on_click(self, event):
        if self.current_tool == "cell_edges":
            x, y = self.get_cell_coords(event)
            if 0 <= x < self.grid_size and 0 <= y < self.grid_size:
                self.set_cell_edges(x, y)
                self.drawing = True
                self.last_cell = (x, y)
        elif self.current_tool == "edge":
            result = self.get_edge_coords(event)
            if result[0]:
                edge_type, x, y, direction = result
                mode = self.mode_var.get()

                # Строгая проверка режима
                if (mode == "free") or \
                        (mode == "straight" and edge_type in ["horizontal", "vertical"]) or \
                        (mode == "diagonal" and edge_type == "diagonal"):
                    self.drawing = True
                    self.last_point = result
                    self.set_edge(edge_type, x, y, direction)

    def on_drag(self, event):
        if not self.drawing:
            return

        if self.current_tool == "cell_edges":
            # Drag and drop для 4 ребер клетки
            x, y = self.get_cell_coords(event)
            if 0 <= x < self.grid_size and 0 <= y < self.grid_size:
                if hasattr(self, 'last_cell') and (x, y) != self.last_cell:
                    self.set_cell_edges(x, y)
                    self.last_cell = (x, y)

        elif self.current_tool == "edge":
            result = self.get_edge_coords(event)
            if result[0] and self.last_point:
                edge_type, x, y, direction = result
                mode = self.mode_var.get()

                # Строгая проверка режима при перетаскивании
                if (mode == "free") or \
                        (mode == "straight" and edge_type in ["horizontal", "vertical"]) or \
                        (mode == "diagonal" and edge_type == "diagonal"):
                    # Временное сохранение состояния
                    temp_edges_h = self.edges_h.copy()
                    temp_edges_v = self.edges_v.copy()
                    temp_edges_d = self.edges_d.copy()

                    # Рисуем линию
                    self.draw_simple_line(self.last_point, result)

                    # Обновляем отображение
                    self.update_edges()

                    # Восстанавливаем состояние (для плавного отображения)
                    self.edges_h = temp_edges_h
                    self.edges_v = temp_edges_v
                    self.edges_d = temp_edges_d

    def draw_simple_line(self, start, end):
        start_type, start_x, start_y, start_dir = start
        end_type, end_x, end_y, end_dir = end

        mode = self.mode_var.get()

        if mode == "straight":
            # Только горизонтальные и вертикальные линии
            if start_type == "horizontal" and end_type == "horizontal" and start_y == end_y:
                for x in range(min(start_x, end_x), max(start_x, end_x) + 1):
                    self.set_edge("horizontal", x, start_y)
            elif start_type == "vertical" and end_type == "vertical" and start_x == end_x:
                for y in range(min(start_y, end_y), max(start_y, end_y) + 1):
                    self.set_edge("vertical", start_x, y)
            else:
                # Если типы не совпадают, рисуем только разрешенные типы
                if start_type in ["horizontal", "vertical"]:
                    self.set_edge(start_type, start_x, start_y, start_dir)
                if end_type in ["horizontal", "vertical"]:
                    self.set_edge(end_type, end_x, end_y, end_dir)

        elif mode == "diagonal":
            # Только диагональные линии
            if start_type == "diagonal" and end_type == "diagonal" and start_dir == end_dir:
                self.draw_diagonal_line(start_x, start_y, end_x, end_y, start_dir)
            else:
                # Рисуем отдельные диагонали
                if start_type == "diagonal":
                    self.set_edge("diagonal", start_x, start_y, start_dir)
                if end_type == "diagonal":
                    self.set_edge("diagonal", end_x, end_y, end_dir)

        else:  # free mode - все типы линий
            if start_type == end_type and start_type != "diagonal":
                if start_type == "horizontal" and start_y == end_y:
                    for x in range(min(start_x, end_x), max(start_x, end_x) + 1):
                        self.set_edge("horizontal", x, start_y)
                elif start_type == "vertical" and start_x == end_x:
                    for y in range(min(start_y, end_y), max(start_y, end_y) + 1):
                        self.set_edge("vertical", start_x, y)
            elif start_type == "diagonal" and end_type == "diagonal" and start_dir == end_dir:
                self.draw_diagonal_line(start_x, start_y, end_x, end_y, start_dir)
            else:
                self.set_edge(start_type, start_x, start_y, start_dir)
                self.set_edge(end_type, end_x, end_y, end_dir)

    def draw_diagonal_line(self, x1, y1, x2, y2, direction):
        dx = abs(x2 - x1)
        dy = abs(y2 - y1)
        sx = 1 if x1 < x2 else -1
        sy = 1 if y1 < y2 else -1
        err = dx - dy

        current_x, current_y = x1, y1

        while True:
            self.set_edge("diagonal", current_x, current_y, direction)
            if current_x == x2 and current_y == y2:
                break
            e2 = 2 * err
            if e2 > -dy:
                err -= dy
                current_x += sx
            if e2 < dx:
                err += dx
                current_y += sy

    def on_release(self, event):
        if self.drawing:
            if self.current_tool == "edge" and self.last_point:
                result = self.get_edge_coords(event)
                if result[0]:
                    # Финальное рисование линии
                    self.draw_simple_line(self.last_point, result)

            self.drawing = False
            self.last_point = None
            if hasattr(self, 'last_cell'):
                del self.last_cell

    def on_right_click(self, event):
        if self.current_tool == "cell_edges":
            x, y = self.get_cell_coords(event)
            if 0 <= x < self.grid_size and 0 <= y < self.grid_size:
                self.set_cell_edges(x, y, 0)
                self.drawing = True
                self.last_cell = (x, y)
        elif self.current_tool == "edge":
            result = self.get_edge_coords(event)
            if result[0]:
                edge_type, x, y, direction = result
                self.set_edge(edge_type, x, y, direction, 0)
                self.drawing = True

    def on_right_drag(self, event):
        if self.drawing:
            if self.current_tool == "cell_edges":
                # Drag and drop стирание для 4 ребер клетки
                x, y = self.get_cell_coords(event)
                if 0 <= x < self.grid_size and 0 <= y < self.grid_size:
                    if hasattr(self, 'last_cell') and (x, y) != self.last_cell:
                        self.set_cell_edges(x, y, 0)
                        self.last_cell = (x, y)
            elif self.current_tool == "edge":
                result = self.get_edge_coords(event)
                if result[0]:
                    edge_type, x, y, direction = result
                    self.set_edge(edge_type, x, y, direction, 0)

    def clear_all(self):
        self.edges_h = np.zeros((self.grid_size, self.grid_size + 1), dtype=int)
        self.edges_v = np.zeros((self.grid_size + 1, self.grid_size), dtype=int)
        self.edges_d = np.zeros((self.grid_size, self.grid_size, 2), dtype=int)
        self.update_edges()

    def export_graph(self):
        """Экспорт графа в JSON файл"""
        try:
            # Собираем данные о графе
            graph_data = {
                "metadata": {
                    "grid_size": self.grid_size,
                    "cell_size": self.cell_size,
                    "export_type": "grid_graph"
                },
                "nodes": [],
                "edges": []
            }

            # Добавляем узлы (клетки)
            for y in range(self.grid_size):
                for x in range(self.grid_size):
                    graph_data["nodes"].append({
                        "id": f"cell_{x}_{y}",
                        "x": x,
                        "y": y,
                        "type": "cell"
                    })

            # Добавляем горизонтальные ребра
            for y in range(self.grid_size):
                for x in range(self.grid_size + 1):
                    if self.edges_h[y, x] == 1:
                        graph_data["edges"].append({
                            "id": f"h_{x}_{y}",
                            "type": "horizontal",
                            "from_node": f"cell_{max(0, x - 1)}_{y}" if x > 0 else None,
                            "to_node": f"cell_{x}_{y}" if x < self.grid_size else None,
                            "x": x,
                            "y": y
                        })

            # Добавляем вертикальные ребра
            for y in range(self.grid_size + 1):
                for x in range(self.grid_size):
                    if self.edges_v[y, x] == 1:
                        graph_data["edges"].append({
                            "id": f"v_{x}_{y}",
                            "type": "vertical",
                            "from_node": f"cell_{x}_{max(0, y - 1)}" if y > 0 else None,
                            "to_node": f"cell_{x}_{y}" if y < self.grid_size else None,
                            "x": x,
                            "y": y
                        })

            # Добавляем диагональные ребра
            for y in range(self.grid_size):
                for x in range(self.grid_size):
                    for direction in [0, 1]:
                        if self.edges_d[y, x, direction] == 1:
                            graph_data["edges"].append({
                                "id": f"d_{x}_{y}_{direction}",
                                "type": "diagonal",
                                "direction": direction,
                                "cell_x": x,
                                "cell_y": y
                            })

            filename = filedialog.asksaveasfilename(
                defaultextension=".json",
                filetypes=[("JSON files", "*.json"), ("All files", "*.*")]
            )

            if filename:
                with open(filename, 'w', encoding='utf-8') as f:
                    json.dump(graph_data, f, indent=2, ensure_ascii=False)
                messagebox.showinfo("Успех", f"Граф экспортирован в {filename}")

        except Exception as e:
            messagebox.showerror("Ошибка", f"Не удалось экспортировать граф: {e}")

    def import_graph(self):
        """Импорт графа из JSON файла"""
        try:
            filename = filedialog.askopenfilename(
                filetypes=[("JSON files", "*.json"), ("All files", "*.*")]
            )

            if filename:
                with open(filename, 'r', encoding='utf-8') as f:
                    graph_data = json.load(f)

                # Очищаем текущий граф
                self.clear_all()

                # Восстанавливаем горизонтальные ребра
                for edge in graph_data.get("edges", []):
                    if edge["type"] == "horizontal" and edge.get("x") is not None and edge.get("y") is not None:
                        x, y = edge["x"], edge["y"]
                        if 0 <= x < self.grid_size + 1 and 0 <= y < self.grid_size:
                            self.edges_h[y, x] = 1

                # Восстанавливаем вертикальные ребра
                for edge in graph_data.get("edges", []):
                    if edge["type"] == "vertical" and edge.get("x") is not None and edge.get("y") is not None:
                        x, y = edge["x"], edge["y"]
                        if 0 <= x < self.grid_size and 0 <= y < self.grid_size + 1:
                            self.edges_v[y, x] = 1

                # Восстанавливаем диагональные ребра
                for edge in graph_data.get("edges", []):
                    if edge["type"] == "diagonal" and edge.get("cell_x") is not None and edge.get("cell_y") is not None:
                        x, y, direction = edge["cell_x"], edge["cell_y"], edge.get("direction", 0)
                        if 0 <= x < self.grid_size and 0 <= y < self.grid_size and direction in [0, 1]:
                            self.edges_d[y, x, direction] = 1

                self.update_edges()
                messagebox.showinfo("Успех", f"Граф импортирован из {filename}")

        except Exception as e:
            messagebox.showerror("Ошибка", f"Не удалось импортировать граф: {e}")

    def save_canvas(self):
        try:
            img_size = self.grid_size * 10
            img = Image.new('RGB', (img_size, img_size), 'white')
            draw = ImageDraw.Draw(img)

            edge_width = max(2, img_size // self.grid_size // 5)

            # Горизонтальные ребра
            for y in range(self.grid_size):
                for x in range(self.grid_size + 1):
                    if self.edges_h[y, x] == 1:
                        x1, y1 = x * img_size // self.grid_size, y * img_size // self.grid_size
                        x2, y2 = x1 + img_size // self.grid_size, y1
                        draw.line([x1, y1, x2, y2], fill='red', width=edge_width)

            # Вертикальные ребра
            for y in range(self.grid_size + 1):
                for x in range(self.grid_size):
                    if self.edges_v[y, x] == 1:
                        x1, y1 = x * img_size // self.grid_size, y * img_size // self.grid_size
                        x2, y2 = x1, y1 + img_size // self.grid_size
                        draw.line([x1, y1, x2, y2], fill='red', width=edge_width)

            # Диагональные ребра
            for y in range(self.grid_size):
                for x in range(self.grid_size):
                    if self.edges_d[y, x, 0] == 1:
                        x1, y1 = x * img_size // self.grid_size, y * img_size // self.grid_size
                        x2, y2 = x1 + img_size // self.grid_size, y1 + img_size // self.grid_size
                        draw.line([x1, y1, x2, y2], fill='blue', width=edge_width)
                    if self.edges_d[y, x, 1] == 1:
                        x1, y1 = x * img_size // self.grid_size + img_size // self.grid_size, y * img_size // self.grid_size
                        x2, y2 = x * img_size // self.grid_size, y1 + img_size // self.grid_size
                        draw.line([x1, y1, x2, y2], fill='blue', width=edge_width)

            filename = filedialog.asksaveasfilename(
                defaultextension=".png",
                filetypes=[("PNG files", "*.png"), ("All files", "*.*")]
            )

            if filename:
                img.save(filename)
                messagebox.showinfo("Успех", f"Изображение сохранено как {filename}")

        except Exception as e:
            messagebox.showerror("Ошибка", f"Не удалось сохранить изображение: {e}")


def main():
    root = tk.Tk()
    app = DrawingApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()