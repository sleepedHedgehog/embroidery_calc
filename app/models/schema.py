"""Модель схемы вышивки «роспись»."""



from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from app.models.stitch import Node, Stitch, StitchType

if TYPE_CHECKING:
    pass


@dataclass
class EmbroiderySchema:
    """
    Схема вышивки — граф стежков на сетке.

    Каждый стежок хранится как frozenset из двух узлов Node.
    При добавлении стежка он нормализуется для уникальности.
    """

    grid_cols: int = 10
    grid_rows: int = 10
    start_node: Node | None = None

    # Хранилище стежков: ключ = frozenset{start, end}, значение = Stitch
    _stitches: dict[frozenset, Stitch] = field(default_factory=dict, repr=False)

    def add_stitch(self, stitch: Stitch) -> bool:
        """
        Добавляет стежок в схему.

        :param stitch: стежок для добавления
        :return: True если стежок был добавлен, False если уже существует
        """
        key = stitch.as_frozenset()
        if key not in self._stitches:
            self._stitches[key] = stitch
            return True
        return False

    def remove_stitch(self, stitch: Stitch) -> bool:
        """
        Удаляет стежок из схемы.

        :param stitch: стежок для удаления
        :return: True если стежок был удалён, False если не найден
        """
        key = stitch.as_frozenset()
        if key in self._stitches:
            del self._stitches[key]
            return True
        return False

    def remove_stitch_by_nodes(self, node1: Node, node2: Node) -> bool:
        """
        Удаляет стежок по двум узлам (порядок не важен).

        :param node1: первый узел
        :param node2: второй узел
        :return: True если удалён, False если не найден
        """
        key = frozenset([node1, node2])
        if key in self._stitches:
            del self._stitches[key]
            return True
        return False

    def has_stitch(self, stitch: Stitch) -> bool:
        """
        Проверяет наличие стежка.

        :param stitch: стежок для проверки
        :return: True если стежок существует
        """
        return stitch.as_frozenset() in self._stitches

    def has_stitch_by_nodes(self, node1: Node, node2: Node) -> bool:
        """Проверяет наличие стежка по двум узлам (порядок не важен)."""
        return frozenset([node1, node2]) in self._stitches

    def get_stitch_by_nodes(self, node1: Node, node2: Node) -> Stitch | None:
        """Возвращает стежок по двум узлам (порядок не важен) или None."""
        return self._stitches.get(frozenset([node1, node2]))

    def clear(self) -> None:
        """Очищает все стежки схемы."""
        self._stitches.clear()
        self.start_node = None

    @property
    def stitches(self) -> list[Stitch]:
        """Список всех стежков схемы."""
        return list(self._stitches.values())

    @property
    def stitch_count(self) -> int:
        """Количество стежков."""
        return len(self._stitches)

    def add_cell_all_sides(self, col: int, row: int) -> list[Stitch]:
        """
        Добавляет все 4 ребра клетки (col, row).
        Клетка ограничена узлами (col,row), (col+1,row), (col,row+1), (col+1,row+1).

        :param col: колонка клетки (0-based)
        :param row: строка клетки (0-based)
        :return: список добавленных стежков
        """
        added = []
        edges: list[tuple[Node, Node, StitchType]] = [
            ((col, row), (col + 1, row), "H"),       # верхнее ребро
            ((col, row + 1), (col + 1, row + 1), "H"),  # нижнее ребро
            ((col, row), (col, row + 1), "V"),        # левое ребро
            ((col + 1, row), (col + 1, row + 1), "V"),  # правое ребро
        ]
        for start, end, stype in edges:
            s = Stitch(start=start, end=end, stitch_type=stype)
            if self.add_stitch(s):
                added.append(s)
        return added

    def remove_cell_all_sides(self, col: int, row: int) -> list[Stitch]:
        """
        Удаляет все 4 ребра клетки (col, row).
        Клетка ограничена узлами (col,row), (col+1,row), (col,row+1), (col+1,row+1).

        :param col: колонка клетки (0-based)
        :param row: строка клетки (0-based)
        :return: список удалённых стежков
        """
        removed = []
        edges: list[tuple[Node, Node, StitchType]] = [
            ((col, row), (col + 1, row), "H"),       # верхнее ребро
            ((col, row + 1), (col + 1, row + 1), "H"),  # нижнее ребро
            ((col, row), (col, row + 1), "V"),        # левое ребро
            ((col + 1, row), (col + 1, row + 1), "V"),  # правое ребро
        ]
        for start, end, stype in edges:
            s = Stitch(start=start, end=end, stitch_type=stype)
            if self.remove_stitch(s):
                removed.append(s)
        return removed

    def to_dict(self) -> dict:
        """Сериализация схемы в словарь для сохранения проекта."""
        return {
            "grid_cols": self.grid_cols,
            "grid_rows": self.grid_rows,
            "start_node": list(self.start_node) if self.start_node else None,
            "stitches": [s.to_dict() for s in self._stitches.values()],
        }

    @classmethod
    def from_dict(cls, data: dict) -> "EmbroiderySchema":
        """Десериализация схемы из словаря."""
        schema = cls(
            grid_cols=data["grid_cols"],
            grid_rows=data["grid_rows"],
        )
        if data.get("start_node"):
            schema.start_node = tuple(data["start_node"])
        for sdata in data.get("stitches", []):
            schema.add_stitch(Stitch.from_dict(sdata))
        return schema
