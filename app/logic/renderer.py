"""Экспорт схемы вышивки в PNG через QGraphicsScene + QPainter."""



from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QGraphicsScene


def render_schema_to_png(
    scene: QGraphicsScene,
    filepath: str,
    scale: float = 2.0,
) -> bool:
    """
    Рендерит QGraphicsScene в PNG через QPainter + QImage.

    scale=2.0 → retina-качество (двойное разрешение).

    :param scene: сцена для рендеринга
    :param filepath: путь к файлу PNG
    :param scale: масштаб рендеринга (>1 = выше качество)
    :return: True при успехе, False при ошибке
    """
    rect = scene.sceneRect()
    if rect.isEmpty():
        return False

    image = QImage(
        int(rect.width() * scale),
        int(rect.height() * scale),
        QImage.Format.Format_ARGB32,
    )
    image.fill(Qt.GlobalColor.white)

    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    painter.scale(scale, scale)

    # Явно указываем target (в координатах изображения) и source (в координатах сцены)
    target = QRectF(0, 0, rect.width(), rect.height())
    scene.render(painter, target=target, source=rect)

    painter.end()

    return image.save(filepath, "PNG")
