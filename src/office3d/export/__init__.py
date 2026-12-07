from pathlib import Path

from office3d.export.exporters import (
    Z_UP_TO_Y_UP,
    GltfExporter,
    JsonExporter,
    SceneExporter,
    load_scene,
)
from office3d.export.floorplan import (
    FloorplanExporter,
    FloorplanPngExporter,
    FloorplanSvgExporter,
)


def default_exporters(
    glb: bool, pixels_per_meter: float = 120, asset_root: str | Path | None = None
) -> list[SceneExporter]:
    """Bộ xuất chuẩn: JSON và mặt bằng 2D, thêm GLB nếu cần."""
    exporters = [
        JsonExporter(),
        FloorplanSvgExporter(pixels_per_meter),
        FloorplanPngExporter(pixels_per_meter),
    ]
    if glb:
        exporters.append(GltfExporter(asset_root))
    return exporters


__all__ = [
    "Z_UP_TO_Y_UP",
    "FloorplanExporter",
    "FloorplanPngExporter",
    "FloorplanSvgExporter",
    "GltfExporter",
    "JsonExporter",
    "SceneExporter",
    "default_exporters",
    "load_scene",
]
