"""RANSAC mặt phẳng có seed; chấm nhiều giả thuyết theo lô để giảm thời gian."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from office3d.core.geometry import Plane, as_points


@dataclass(frozen=True)
class PlaneFit:
    plane: Plane
    inliers: np.ndarray

    @property
    def support(self) -> int:
        return int(self.inliers.sum())


class PlaneRansac:
    def __init__(self, distance: float = 0.02, iterations: int = 256, seed: int = 0) -> None:
        if not np.isfinite(distance) or distance <= 0 or iterations < 1:
            raise ValueError("ngưỡng khoảng cách và số vòng RANSAC phải dương")
        self.distance = distance
        self.iterations = iterations
        self.seed = seed

    def fit(self, points: np.ndarray) -> PlaneFit:
        points = as_points(points)
        if len(points) < 3 or not np.isfinite(points).all():
            raise ValueError("RANSAC cần ít nhất 3 điểm hữu hạn")
        rng = np.random.default_rng(self.seed)
        triples = points[rng.integers(len(points), size=(self.iterations, 3))]
        normals = np.cross(triples[:, 1] - triples[:, 0], triples[:, 2] - triples[:, 0])
        lengths = np.linalg.norm(normals, axis=1)
        valid = lengths > 1e-10
        normals = normals[valid] / lengths[valid, None]
        offsets = -np.einsum("ij,ij->i", normals, triples[valid, 0])
        if not len(normals):
            raise ValueError("các điểm thẳng hàng, không khớp được mặt phẳng")
        best_score, best_plane = -1, None
        for start in range(0, len(normals), 32):
            batch = normals[start : start + 32]
            distances = np.abs(np.einsum("ij,kj->ik", points, batch) + offsets[start : start + 32])
            scores = (distances <= self.distance).sum(axis=0)
            index = int(scores.argmax())
            if scores[index] > best_score:
                best_score = int(scores[index])
                best_plane = Plane(batch[index], offsets[start + index])
        plane = best_plane
        for _ in range(3):
            mask = np.abs(plane.signed_distance(points)) <= self.distance
            if mask.sum() < 3:
                raise ValueError("không đủ điểm trong mặt phẳng")
            plane = Plane.from_points(points[mask])
        return PlaneFit(plane, np.abs(plane.signed_distance(points)) <= self.distance)

    def extract(self, points: np.ndarray, max_planes: int = 8) -> list[PlaneFit]:
        points = as_points(points)
        remaining = np.ones(len(points), dtype=bool)
        fits = []
        minimum = max(40, int(len(points) * 0.025))
        for _ in range(max_planes):
            indices = np.flatnonzero(remaining)
            if len(indices) < minimum:
                break
            try:
                fit = self.fit(points[indices])
            except ValueError:
                break
            if fit.support < minimum:
                break
            inliers = np.zeros(len(points), dtype=bool)
            inliers[indices[fit.inliers]] = True
            fits.append(PlaneFit(fit.plane, inliers))
            remaining[inliers] = False
        return fits
