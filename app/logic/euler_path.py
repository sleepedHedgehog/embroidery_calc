"""
Алгоритм Иерхольцера для поиска Эйлерова пути.

Эйлеров путь — маршрут, проходящий по каждому ребру графа ровно один раз.
Используется для вычисления порядка прошивки стежков вышивки «роспись».
"""



from collections import defaultdict

from app.models.stitch import Node, Stitch, NumberedStitch, NumberedVertex
from app.models.schema import EmbroiderySchema
from app.logic.graph_builder import (
    build_multigraph,
    find_connected_components,
    get_odd_degree_nodes,
)


def _make_eulerian(
    graph: dict[Node, list[Node]],
    odd_nodes: list[Node],
) -> None:
    """
    Делает граф Эйлеровым, добавляя дубликаты рёбер между узлами нечётной степени.

    Для вышивки "роспись" техника выполнения предполагает:
    - Прямой ход: прокладка стежков вперёд
    - Обратный ход: заполнение промежутков назад
    
    Когда есть 2k узлов нечётной степени, нужно добавить k-1 дополнительных
    "перелётов" нити. Мы соединяем пары нечётных узлов кратчайшими путями
    и дублируем рёбра на этих путях.

    :param graph: граф смежности (будет изменён)
    :param odd_nodes: список узлов нечётной степени
    """
    if len(odd_nodes) <= 2:
        # Граф уже Эйлеров (0 или 2 нечётных узла)
        return
    
    # Соединяем пары нечётных узлов последовательно
    # Для простоты соединяем adjacent pairs в списке
    # (в идеале нужно найти минимальное паросочетание, но для вышивки
    # простое соединение работает достаточно хорошо)
    for i in range(0, len(odd_nodes) - 2, 2):
        u = odd_nodes[i]
        v = odd_nodes[i + 1]
        
        # Добавляем ребро u-v (дублируем существующее или создаём виртуальное)
        # Это "перелёт нити" в терминологии вышивки
        graph[u].append(v)
        graph[v].append(u)


def find_euler_path(
    graph: dict[Node, list[Node]],
    start: Node,
) -> list[Node]:
    """
    Обход всех рёбер графа (правильная работа с мультиграфом).

    Для вышивки "роспись" каждый стежок проходится дважды:
    - Прямой ход (вперёд)
    - Обратный ход (назад)
    
    Этот алгоритм находит путь, проходящий по каждому ребру ровно один раз.
    Использует модифицированный алгоритм Иерхольцера с правильной 
    идентификацией рёбер по индексу.

    :param graph: граф смежности
    :param start: начальный узел обхода
    :return: список узлов в порядке обхода
    """
    # Создаём копию графа, где каждое ребро имеет уникальный ID
    # adj[v] = список (сосед, id_ребра)
    adj: dict[Node, list[tuple[Node, int]]] = {}
    edge_id_counter = 0
    edge_ids: dict[frozenset, list[int]] = defaultdict(list)
    
    for v, nbrs in graph.items():
        if v not in adj:
            adj[v] = []
        for u in nbrs:
            edge_key = frozenset([v, u])
            # Проверяем, есть ли уже ID для этого ребра
            if not edge_ids[edge_key] or edge_ids[edge_key].count(edge_key) < 1:
                edge_ids[edge_key].append(edge_id_counter)
                edge_id_counter += 1
            edge_id = edge_ids[edge_key][-1]
            adj[v].append((u, edge_id))
    
    # Убедимся, что start есть в adj
    if start not in adj:
        adj[start] = []
    
    # Отслеживаем использованные рёбра по ID
    used_edge_ids: set[int] = set()
    
    stack = [start]
    path: list[Node] = []
    
    while stack:
        v = stack[-1]
        # Найти неиспользованное ребро
        found_edge = None
        for i, (u, edge_id) in enumerate(adj.get(v, [])):
            if edge_id not in used_edge_ids:
                found_edge = (u, edge_id, i)
                break
        
        if found_edge:
            u, edge_id, idx = found_edge
            # Отметить ребро как использованное
            used_edge_ids.add(edge_id)
            stack.append(u)
        else:
            path.append(stack.pop())
    
    return list(reversed(path))



def _choose_start_node(
    component: list[Node],
    graph: dict[Node, list[Node]],
    preferred: Node | None,
) -> Node:
    """
    Выбирает оптимальный начальный узел для Эйлерова пути в компоненте.

    Правила выбора:
    1. Если preferred находится в компоненте и имеет нечётную степень — использовать его
    2. Иначе — использовать любой узел нечётной степени в компоненте
    3. Иначе — использовать preferred (если в компоненте) или первый узел

    :param component: список узлов компоненты
    :param graph: граф смежности
    :param preferred: предпочтительный начальный узел (или None)
    :return: выбранный начальный узел
    """
    component_set = set(component)
    odd_nodes = [n for n in component if len(graph.get(n, [])) % 2 != 0]

    # Предпочтительный узел + нечётная степень
    if preferred in component_set:
        if preferred in odd_nodes:
            return preferred
        # Предпочтительный есть, но чётная степень — берём любой нечётный или его
        if odd_nodes:
            return odd_nodes[0]
        return preferred

    # Предпочтительного нет в компоненте
    if odd_nodes:
        return odd_nodes[0]

    return component[0]


def compute_numbered_stitches(
    schema: EmbroiderySchema,
) -> list[NumberedStitch]:
    """
    Вычисляет пронумерованные стежки в порядке прошивки.

    Обрабатывает несвязные компоненты: для каждой находит Эйлеров путь независимо,
    объединяет маршруты с пометкой «перелёт нити» между компонентами.

    :param schema: схема вышивки
    :return: список пронумерованных стежков
    """
    if not schema.stitches:
        return []

    graph = build_multigraph(schema)
    components = find_connected_components(graph)

    # Сортируем компоненты: сначала та, что содержит start_node
    if schema.start_node:
        components.sort(
            key=lambda comp: 0 if schema.start_node in comp else 1
        )

    # Строим обратный маппинг: по frozenset{u,v} → Stitch
    stitch_map: dict[frozenset, Stitch] = {}
    for stitch in schema.stitches:
        stitch_map[stitch.as_frozenset()] = stitch

    numbered: list[NumberedStitch] = []
    stitch_number = 1

    # Отслеживаем, какие рёбра уже использованы
    used_edges: set[frozenset] = set()

    for comp_idx, component in enumerate(components):
        # Строим подграф для этой компоненты
        comp_set = set(component)
        comp_graph: dict[Node, list[Node]] = {}
        for node in component:
            neighbors = [n for n in graph.get(node, []) if n in comp_set]
            comp_graph[node] = neighbors

        start = _choose_start_node(component, comp_graph, schema.start_node)
        path = find_euler_path(comp_graph, start)

        # Подсчитываем оригинальные рёбра в компоненте
        comp_available: dict[frozenset, int] = defaultdict(int)
        for node in component:
            for neighbor in graph.get(node, []):
                if neighbor in comp_set:
                    key = frozenset([node, neighbor])
                    comp_available[key] += 1
        # Нормализуем (каждое ребро считается дважды)
        for key in comp_available:
            comp_available[key] //= 2

        # Обходим путь и извлекаем стежки
        edge_counters: dict[frozenset, int] = defaultdict(int)
        for i in range(len(path) - 1):
            u, v = path[i], path[i + 1]
            key = frozenset([u, v])
            
            # Проверяем, что это оригинальное ребро
            if key not in comp_available:
                continue
            
            edge_counters[key] += 1
            
            stitch = stitch_map.get(key)
            if stitch is None:
                continue

            # Определяем, первый или второй проход
            is_return = edge_counters[key] > 1

            ns = NumberedStitch(
                stitch=stitch,
                number=stitch_number,
                is_return=is_return,
            )
            numbered.append(ns)
            stitch_number += 1

    return numbered


def get_route_summary(numbered_stitches: list[NumberedStitch]) -> dict:
    """
    Возвращает сводку по маршруту.

    :param numbered_stitches: список пронумерованных стежков
    :return: словарь со статистикой
    """
    if not numbered_stitches:
        return {
            "total_stitches": 0,
            "return_stitches": 0,
            "forward_stitches": 0,
        }

    return_count = sum(1 for ns in numbered_stitches if ns.is_return)
    return {
        "total_stitches": len(numbered_stitches),
        "return_stitches": return_count,
        "forward_stitches": len(numbered_stitches) - return_count,
    }


def compute_numbered_vertices(
    schema: EmbroiderySchema,
) -> list[NumberedVertex]:
    """
    Вычисляет пронумерованные вершины в порядке обхода Эйлерова пути.

    В отличие от compute_numbered_stitches (который нумерует рёбра/стежки),
    эта функция нумерует вершины (узлы) в порядке их посещения.

    :param schema: схема вышивки
    :return: список пронумерованных вершин
    """
    if not schema.stitches:
        return []

    graph = build_multigraph(schema)
    components = find_connected_components(graph)

    # Сортируем компоненты: сначала та, что содержит start_node
    if schema.start_node:
        components.sort(
            key=lambda comp: 0 if schema.start_node in comp else 1
        )

    numbered_vertices: list[NumberedVertex] = []
    vertex_number = 1

    for comp_idx, component in enumerate(components):
        # Строим подграф для этой компоненты
        comp_set = set(component)
        comp_graph: dict[Node, list[Node]] = {}
        for node in component:
            neighbors = [n for n in graph.get(node, []) if n in comp_set]
            comp_graph[node] = neighbors

        start = _choose_start_node(component, comp_graph, schema.start_node)
        path = find_euler_path(comp_graph, start)

        # Нумеруем вершины в порядке обхода
        for vertex in path:
            nv = NumberedVertex(vertex=vertex, number=vertex_number)
            numbered_vertices.append(nv)
            vertex_number += 1

    return numbered_vertices
