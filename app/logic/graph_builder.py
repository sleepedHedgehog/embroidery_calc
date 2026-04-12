"""Построение графа смежности для алгоритма Эйлера."""



from collections import defaultdict, deque

from app.models.stitch import Node
from app.models.schema import EmbroiderySchema


def build_multigraph(schema: EmbroiderySchema) -> dict[Node, list[Node]]:
    """
    Строит граф смежности из схемы вышивки.

    Каждое ребро стежка добавляется дважды:
    - u → v  (прямой ход)
    - v → u  (обратный ход)

    :param schema: схема вышивки
    :return: словарь смежности: узел → список соседних узлов
    """
    graph: dict[Node, list[Node]] = defaultdict(list)

    for stitch in schema.stitches:
        u, v = stitch.start, stitch.end
        graph[u].append(v)
        graph[v].append(u)

    return dict(graph)


def find_connected_components(
    graph: dict[Node, list[Node]]
) -> list[list[Node]]:
    """
    Находит все связные компоненты графа методом BFS.

    :param graph: граф смежности
    :return: список компонент, каждая компонента — список узлов
    """
    visited: set[Node] = set()
    components: list[list[Node]] = []

    all_nodes = set(graph.keys())
    # Также добавим узлы, которые могут быть в списках, но не ключами
    for neighbors in graph.values():
        all_nodes.update(neighbors)

    for start in all_nodes:
        if start in visited:
            continue

        component: list[Node] = []
        queue = deque([start])
        visited.add(start)

        while queue:
            node = queue.popleft()
            component.append(node)
            for neighbor in graph.get(node, []):
                if neighbor not in visited:
                    visited.add(neighbor)
                    queue.append(neighbor)

        components.append(component)

    return components


def get_odd_degree_nodes(graph: dict[Node, list[Node]]) -> list[Node]:
    """
    Возвращает узлы нечётной степени.

    Для Эйлерова пути нужно ровно 0 или 2 узла нечётной степени.
    - 0 узлов: существует Эйлеров цикл
    - 2 узла: существует Эйлеров путь (начало и конец)

    :param graph: граф смежности
    :return: список узлов нечётной степени
    """
    return [node for node, neighbors in graph.items() if len(neighbors) % 2 != 0]


def is_eulerian_path_possible(graph: dict[Node, list[Node]]) -> bool:
    """
    Проверяет, существует ли Эйлеров путь в графе.

    :param graph: граф смежности
    :return: True если путь возможен
    """
    odd_nodes = get_odd_degree_nodes(graph)
    return len(odd_nodes) in (0, 2)
