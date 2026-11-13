"""Bước 6: chọn mô hình nội thất theo loại đồ vật, đọc từ `assets/catalog.json`."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

from office3d.core import FurnitureItem
from office3d.objects.base import AssetMatcher


class CategoryAssetMatcher(AssetMatcher):
    """Bảng tra loại -> file asset. Loại không có trong bảng thì giữ nguyên dạng hộp."""

    name = "category"

    def __init__(self, catalog: dict[str, str]) -> None:
        self.catalog = {k.lower(): v for k, v in catalog.items()}

    @classmethod
    def from_json(cls, path: str | Path) -> CategoryAssetMatcher:
        return cls(json.loads(Path(path).read_text()))

    def match(self, item: FurnitureItem) -> FurnitureItem:
        return replace(item, asset=self.catalog.get(item.category.lower(), item.asset))
