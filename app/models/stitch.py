"""Модели данных для стежков вышивки «роспись»."""


from dataclasses import dataclass
from typing import Literal


# (col, row) — точка пересечения сетки
Node = tuple[int, int]

# Тип стежка:
# H  — горизонталь: start=(c,r), end=(c+1,r)
# V  — вертикаль:   start=(c,r), end=(c,r+1)
# D1 — диагональ /: start=(c,r+1), end=(c+1,r)
# D2 — диагональ \: start=(c,r), end=(c+1,r+1)
StitchType = Literal["H", "V", "D1", "D2"]


@dataclass(frozen=True)
class Stitch:
    """Один стежок — ребро между двумя узлами сетки."""

    start: Node          # начальный узел
    end: Node            # конечный узел
    stitch_type: StitchType

    def as_frozenset(self) -> frozenset[Node]:
        """Возвращает стежок как неупорядоченную пару узлов (для множества уникальных рёбер)."""
        return frozenset([self.start, self.end])

    def nodes(self) -> tuple[Node, Node]:
        """Возвращает упорядоченную пару узлов."""
        return self.start, self.end

    def reversed(self) -> "Stitch":
        """Возвращает стежок в обратном направлении."""
        return Stitch(start=self.end, end=self.start, stitch_type=self.stitch_type)

    def to_dict(self) -> dict:
        """Сериализация в словарь."""
        return {
            "start": list(self.start),
            "end": list(self.end),
            "stitch_type": self.stitch_type,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Stitch":
        """Десериализация из словаря."""
        return cls(
            start=tuple(data["start"]),
            end=tuple(data["end"]),
            stitch_type=data["stitch_type"],
        )


@dataclass
class NumberedStitch:
    """Стежок с порядковым номером в маршруте иглы."""

    stitch: Stitch
    number: int        # порядковый номер в маршруте
    is_return: bool    # True = обратный ход (второй проход)

    def midpoint_px(self, cell_size: int) -> tuple[float, float]:
        """
        Вычисляет координаты середины стежка в пикселях.

        :param cell_size: размер клетки в пикселях
        :return: (x, y) — пиксельные координаты середины
        """
        sc, sr = self.stitch.start
        ec, er = self.stitch.end
        x = (sc + ec) / 2 * cell_size
        y = (sr + er) / 2 * cell_size
        return x, y


@dataclass
class NumberedVertex:
    """Вершина с порядковым номером в маршруте иглы."""

    vertex: Node       # узел (col, row)
    number: int        # порядковый номер в маршруте
