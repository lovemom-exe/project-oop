"""Đám mây điểm: lớp mỏng bọc mảng NumPy, chuyển sang Open3D khi cần thuật toán của nó."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np

from office3d.core.geometry import Similarity, as_points

if TYPE_CHECKING:
    import open3d as o3d


@dataclass
class PointCloud:
    """Tập điểm (N, 3), kèm màu RGB trong [0, 1] và pháp tuyến nếu có."""

    points: np.ndarray
    colors: np.ndarray | None = None
    normals: np.ndarray | None = None

    def __post_init__(self) -> None:
        self.points = as_points(self.points)
        n = len(self.points)
        for name in ("colors", "normals"):
            value = getattr(self, name)
            if value is not None:
                value = as_points(value)
                if len(value) != n:
                    raise ValueError(f"{name} có {len(value)} dòng, cần {n}")
                setattr(self, name, value)

    def __len__(self) -> int:
        return len(self.points)

    def select(self, index: np.ndarray) -> PointCloud:
        """Lấy tập con theo mặt nạ bool hoặc mảng chỉ số."""
        return PointCloud(
            self.points[index],
            None if self.colors is None else self.colors[index],
            None if self.normals is None else self.normals[index],
        )

    def transformed(self, transform: Similarity) -> PointCloud:
        return PointCloud(
            transform.apply(self.points),
            self.colors,
            None if self.normals is None else transform.apply_to_vectors(self.normals),
        )

    def bounds(self, percentile: float = 0.0) -> tuple[np.ndarray, np.ndarray]:
        """Góc nhỏ nhất và lớn nhất; `percentile` > 0 bỏ qua điểm nhiễu ở hai đầu."""
        if len(self) == 0:
            raise ValueError("đám mây điểm rỗng")
        lo = np.percentile(self.points, percentile, axis=0)
        hi = np.percentile(self.points, 100.0 - percentile, axis=0)
        return lo, hi

    def subsample(self, max_points: int, seed: int = 0) -> PointCloud:
        if len(self) <= max_points:
            return self
        idx = np.random.default_rng(seed).choice(len(self), size=max_points, replace=False)
        return self.select(np.sort(idx))

    @staticmethod
    def concatenate(clouds: list[PointCloud]) -> PointCloud:
        if not clouds:
            raise ValueError("danh sách đám mây điểm rỗng")

        def stack(name: str) -> np.ndarray | None:
            parts = [getattr(c, name) for c in clouds]
            return None if any(p is None for p in parts) else np.vstack(parts)

        return PointCloud(np.vstack([c.points for c in clouds]), stack("colors"), stack("normals"))

    # --- Open3D ---------------------------------------------------------------------------

    def to_open3d(self) -> o3d.geometry.PointCloud:
        import open3d as o3d

        pcd = o3d.geometry.PointCloud(o3d.utility.Vector3dVector(self.points))
        if self.colors is not None:
            pcd.colors = o3d.utility.Vector3dVector(np.clip(self.colors, 0.0, 1.0))
        if self.normals is not None:
            pcd.normals = o3d.utility.Vector3dVector(self.normals)
        return pcd

    @classmethod
    def from_open3d(cls, pcd: o3d.geometry.PointCloud) -> PointCloud:
        return cls(
            np.asarray(pcd.points),
            np.asarray(pcd.colors) if pcd.has_colors() else None,
            np.asarray(pcd.normals) if pcd.has_normals() else None,
        )

    def voxel_downsample(self, voxel_size: float) -> PointCloud:
        return PointCloud.from_open3d(self.to_open3d().voxel_down_sample(voxel_size))

    def remove_statistical_outliers(
        self, neighbors: int = 20, std_ratio: float = 2.0
    ) -> PointCloud:
        _, kept = self.to_open3d().remove_statistical_outlier(neighbors, std_ratio)
        return self.select(np.asarray(kept, dtype=np.int64))

    def save(self, path: str | Path) -> None:
        import shutil
        import tempfile

        import open3d as o3d

        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        pcd = self.to_open3d()
        try:
            str(path).encode("ascii")
            is_ascii = True
        except UnicodeEncodeError:
            is_ascii = False
        if is_ascii and o3d.io.write_point_cloud(str(path), pcd):
            return
        with tempfile.NamedTemporaryFile(suffix=path.suffix or ".ply", delete=False) as tmp:
            tmp_path = Path(tmp.name)
        try:
            if not o3d.io.write_point_cloud(str(tmp_path), pcd):
                raise OSError(f"không ghi được {path}")
            shutil.copy2(tmp_path, path)
        finally:
            tmp_path.unlink(missing_ok=True)

    @classmethod
    def load(cls, path: str | Path) -> PointCloud:
        import shutil
        import tempfile

        import open3d as o3d

        path = Path(path)
        if not path.exists():
            raise FileNotFoundError(path)
        try:
            str(path).encode("ascii")
            is_ascii = True
        except UnicodeEncodeError:
            is_ascii = False
        if is_ascii:
            return cls.from_open3d(o3d.io.read_point_cloud(str(path)))
        with tempfile.NamedTemporaryFile(suffix=path.suffix or ".ply", delete=False) as tmp:
            tmp_path = Path(tmp.name)
        try:
            shutil.copy2(path, tmp_path)
            return cls.from_open3d(o3d.io.read_point_cloud(str(tmp_path)))
        finally:
            tmp_path.unlink(missing_ok=True)
