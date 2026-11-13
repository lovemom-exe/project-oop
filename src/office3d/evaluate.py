"""So kết quả với đáp án (phòng tổng hợp, hoặc số đo bằng thước dây của phòng thật)."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from office3d.core import FurnitureItem, Room, Scene


@dataclass(frozen=True)
class RoomError:
    estimated: tuple[float, float, float]
    truth: tuple[float, float, float]

    @property
    def relative(self) -> tuple[float, float, float]:
        """Sai số tương đối theo chiều x, y, cao."""
        return tuple(abs(e - t) / t for e, t in zip(self.estimated, self.truth, strict=True))

    @property
    def max_relative(self) -> float:
        return max(self.relative)


def compare_rooms(estimated: Room, truth: Room) -> RoomError:
    return RoomError(estimated.dimensions(), truth.dimensions())


@dataclass(frozen=True)
class ObjectReport:
    matched: int
    truth_count: int
    estimated_count: int
    mean_center_error_m: float
    mean_size_error_m: float

    @property
    def recall(self) -> float:
        return self.matched / self.truth_count if self.truth_count else 1.0

    @property
    def precision(self) -> float:
        """Không có đồ vật nào được phát hiện thì precision không xác định (NaN)."""
        return self.matched / self.estimated_count if self.estimated_count else float("nan")


def compare_objects(
    estimated: list[FurnitureItem], truth: list[FurnitureItem], max_distance_m: float = 0.5
) -> ObjectReport:
    """Ghép tham lam theo cặp gần nhất cùng loại, khoảng cách tâm trên mặt sàn <= ngưỡng."""
    pairs = []
    for i, e in enumerate(estimated):
        for j, t in enumerate(truth):
            if e.category == t.category:
                dist = float(np.linalg.norm(e.box.center[:2] - t.box.center[:2]))
                if dist <= max_distance_m:
                    pairs.append((dist, i, j))
    used_e, used_t, center_err, size_err = set(), set(), [], []
    for _dist, i, j in sorted(pairs):
        if i in used_e or j in used_t:
            continue
        used_e.add(i)
        used_t.add(j)
        center_err.append(float(np.linalg.norm(estimated[i].box.center - truth[j].box.center)))
        size_err.append(float(np.abs(estimated[i].box.size - truth[j].box.size).mean()))
    return ObjectReport(
        matched=len(used_t),
        truth_count=len(truth),
        estimated_count=len(estimated),
        mean_center_error_m=float(np.mean(center_err)) if center_err else float("nan"),
        mean_size_error_m=float(np.mean(size_err)) if size_err else float("nan"),
    )


def format_report(estimated: Scene, truth: Scene) -> str:
    room = compare_rooms(estimated.room, truth.room)
    objects = compare_objects(estimated.objects, truth.objects)
    lines = ["Kích thước phòng (x, y, cao), mét:"]
    for axis, e, t, r in zip("xyz", room.estimated, room.truth, room.relative, strict=True):
        lines.append(f"  {axis}: ước lượng {e:.3f}  đáp án {t:.3f}  sai {r * 100:.2f} %")
    lines.append(
        f"Đồ vật: tìm đúng {objects.matched}/{objects.truth_count}"
        f" (recall {objects.recall:.0%}, precision "
        f"{'không xác định' if objects.estimated_count == 0 else f'{objects.precision:.0%}'})"
    )
    if objects.matched:
        lines.append(
            f"  sai số tâm trung bình {objects.mean_center_error_m * 100:.1f} cm,"
            f" sai số kích thước trung bình {objects.mean_size_error_m * 100:.1f} cm"
        )
    return "\n".join(lines)
