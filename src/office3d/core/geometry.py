"""Hình học cơ bản: camera, phép biến đổi, mặt phẳng, hộp bao có hướng.

Quy ước toàn dự án:
- Đơn vị mét, hệ toạ độ phòng có trục z hướng lên, sàn nằm trên mặt z = 0.
- Camera theo quy ước OpenCV: x sang phải, y xuống dưới, z nhìn về phía trước.
- `Pose` luôn là phép biến đổi camera -> thế giới (cam2world).
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np


def as_points(points: np.ndarray | list, dim: int = 3) -> np.ndarray:
    """Chuyển đầu vào thành mảng float64 kích thước (N, dim), báo lỗi nếu sai hình dạng."""
    arr = np.asarray(points, dtype=np.float64)
    if arr.ndim != 2 or arr.shape[1] != dim:
        raise ValueError(f"cần mảng ({'N'}, {dim}), nhận được hình dạng {arr.shape}")
    return arr


def rotation_z(yaw: float) -> np.ndarray:
    """Ma trận xoay 3x3 quanh trục z một góc `yaw` (radian, ngược chiều kim đồng hồ)."""
    c, s = np.cos(yaw), np.sin(yaw)
    return np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]])


@dataclass(frozen=True)
class Intrinsics:
    """Tham số nội của camera pinhole, ứng với ảnh kích thước `width` x `height` pixel."""

    fx: float
    fy: float
    cx: float
    cy: float
    width: int
    height: int

    @property
    def matrix(self) -> np.ndarray:
        return np.array([[self.fx, 0.0, self.cx], [0.0, self.fy, self.cy], [0.0, 0.0, 1.0]])

    @classmethod
    def from_matrix(cls, k: np.ndarray, width: int, height: int) -> Intrinsics:
        k = np.asarray(k, dtype=np.float64)
        return cls(float(k[0, 0]), float(k[1, 1]), float(k[0, 2]), float(k[1, 2]), width, height)

    def project(self, points_cam: np.ndarray) -> np.ndarray:
        """Chiếu điểm trong hệ camera (N, 3) xuống pixel (N, 2). Điểm sau camera cho NaN."""
        p = as_points(points_cam)
        z = np.where(p[:, 2] > 0, p[:, 2], np.nan)
        u = self.fx * p[:, 0] / z + self.cx
        v = self.fy * p[:, 1] / z + self.cy
        return np.stack([u, v], axis=1)

    def backproject(self, uv: np.ndarray, depth: np.ndarray) -> np.ndarray:
        """Nâng pixel (N, 2) có độ sâu z (N,) lên điểm trong hệ camera (N, 3)."""
        uv = as_points(uv, dim=2)
        d = np.asarray(depth, dtype=np.float64).reshape(-1)
        x = (uv[:, 0] - self.cx) / self.fx * d
        y = (uv[:, 1] - self.cy) / self.fy * d
        return np.stack([x, y, d], axis=1)


@dataclass(frozen=True)
class Pose:
    """Phép biến đổi cứng camera -> thế giới, lưu dưới dạng ma trận 4x4."""

    matrix: np.ndarray

    def __post_init__(self) -> None:
        m = np.asarray(self.matrix, dtype=np.float64)
        if m.shape != (4, 4):
            raise ValueError(f"Pose cần ma trận 4x4, nhận được {m.shape}")
        object.__setattr__(self, "matrix", m.copy())

    @classmethod
    def from_rt(cls, rotation: np.ndarray, translation: np.ndarray) -> Pose:
        m = np.eye(4)
        m[:3, :3] = rotation
        m[:3, 3] = translation
        return cls(m)

    @property
    def rotation(self) -> np.ndarray:
        return self.matrix[:3, :3]

    @property
    def translation(self) -> np.ndarray:
        """Vị trí tâm camera trong hệ thế giới."""
        return self.matrix[:3, 3]

    def inverse(self) -> Pose:
        r_t = self.rotation.T
        return Pose.from_rt(r_t, -r_t @ self.translation)

    def transform_points(self, points: np.ndarray) -> np.ndarray:
        """Đưa điểm từ hệ camera sang hệ thế giới."""
        return as_points(points) @ self.rotation.T + self.translation


@dataclass(frozen=True)
class Similarity:
    """Phép biến đổi đồng dạng 7 bậc tự do: x -> s * R @ x + t.

    Dùng để quy đám mây điểm tái tạo (tỉ lệ tuỳ ý) về hệ toạ độ phòng tính bằng mét.
    """

    scale: float = 1.0
    rotation: np.ndarray = field(default_factory=lambda: np.eye(3))
    translation: np.ndarray = field(default_factory=lambda: np.zeros(3))

    def __post_init__(self) -> None:
        if not self.scale > 0:
            raise ValueError(f"hệ số tỉ lệ phải dương, nhận được {self.scale}")
        r = np.asarray(self.rotation, dtype=np.float64)
        t = np.asarray(self.translation, dtype=np.float64).reshape(3)
        if r.shape != (3, 3):
            raise ValueError(f"ma trận xoay phải 3x3, nhận được {r.shape}")
        object.__setattr__(self, "scale", float(self.scale))
        object.__setattr__(self, "rotation", r.copy())
        object.__setattr__(self, "translation", t.copy())

    @property
    def matrix(self) -> np.ndarray:
        m = np.eye(4)
        m[:3, :3] = self.scale * self.rotation
        m[:3, 3] = self.translation
        return m

    def apply(self, points: np.ndarray) -> np.ndarray:
        return self.scale * (as_points(points) @ self.rotation.T) + self.translation

    def apply_to_vectors(self, vectors: np.ndarray) -> np.ndarray:
        """Xoay vector hướng (ví dụ pháp tuyến): không co giãn, không tịnh tiến."""
        return as_points(vectors) @ self.rotation.T

    def apply_to_pose(self, pose: Pose) -> Pose:
        """Đưa tư thế camera sang hệ mới; camera vẫn là phép biến đổi cứng."""
        return Pose.from_rt(
            self.rotation @ pose.rotation,
            self.scale * self.rotation @ pose.translation + self.translation,
        )

    def compose(self, first: Similarity) -> Similarity:
        """Trả về phép `self ∘ first`: áp dụng `first` trước rồi đến `self`."""
        return Similarity(
            scale=self.scale * first.scale,
            rotation=self.rotation @ first.rotation,
            translation=self.scale * self.rotation @ first.translation + self.translation,
        )

    def inverse(self) -> Similarity:
        r_t = self.rotation.T
        return Similarity(1.0 / self.scale, r_t, -(r_t @ self.translation) / self.scale)

    def to_dict(self) -> dict:
        return {
            "scale": self.scale,
            "rotation": self.rotation.tolist(),
            "translation": self.translation.tolist(),
        }

    @classmethod
    def from_dict(cls, data: dict) -> Similarity:
        return cls(data["scale"], np.array(data["rotation"]), np.array(data["translation"]))

    @classmethod
    def estimate(cls, source: np.ndarray, target: np.ndarray) -> Similarity:
        """Ước lượng phép đồng dạng khớp `source` vào `target` theo bình phương tối thiểu.

        Thuật toán Umeyama (1991): đưa hai tập điểm về tâm, SVD ma trận hiệp phương sai,
        sửa dấu để R là phép xoay thật (det = +1), rồi suy ra tỉ lệ và tịnh tiến.
        Cần ít nhất 3 cặp điểm không thẳng hàng.
        """
        src, dst = as_points(source), as_points(target)
        if src.shape != dst.shape or len(src) < 3:
            raise ValueError("cần ít nhất 3 cặp điểm tương ứng cùng kích thước")
        mu_src, mu_dst = src.mean(axis=0), dst.mean(axis=0)
        xs, xd = src - mu_src, dst - mu_dst
        var_src = (xs**2).sum() / len(src)
        if var_src < 1e-12:
            raise ValueError("các điểm nguồn trùng nhau, không xác định được tỉ lệ")
        cov = xd.T @ xs / len(src)
        u, d, vt = np.linalg.svd(cov)
        s = np.eye(3)
        if np.linalg.det(u) * np.linalg.det(vt) < 0:
            s[2, 2] = -1.0
        rotation = u @ s @ vt
        scale = float(np.trace(np.diag(d) @ s) / var_src)
        translation = mu_dst - scale * rotation @ mu_src
        return cls(scale, rotation, translation)


@dataclass(frozen=True)
class Plane:
    """Mặt phẳng n·x + d = 0 với pháp tuyến đơn vị n."""

    normal: np.ndarray
    offset: float

    def __post_init__(self) -> None:
        n = np.asarray(self.normal, dtype=np.float64).reshape(3)
        norm = np.linalg.norm(n)
        if norm < 1e-12:
            raise ValueError("pháp tuyến không được bằng 0")
        object.__setattr__(self, "normal", n / norm)
        object.__setattr__(self, "offset", float(self.offset) / norm)

    @classmethod
    def from_points(cls, points: np.ndarray) -> Plane:
        """Khớp mặt phẳng bình phương tối thiểu qua SVD (pháp tuyến = hướng biến thiên nhỏ nhất)."""
        p = as_points(points)
        if len(p) < 3:
            raise ValueError("cần ít nhất 3 điểm để khớp mặt phẳng")
        centroid = p.mean(axis=0)
        _, _, vt = np.linalg.svd(p - centroid, full_matrices=False)
        normal = vt[-1]
        return cls(normal, -float(normal @ centroid))

    def signed_distance(self, points: np.ndarray) -> np.ndarray:
        return as_points(points) @ self.normal + self.offset

    def flipped_towards(self, point: np.ndarray) -> Plane:
        """Đổi dấu pháp tuyến nếu cần, để `point` nằm ở phía dương của mặt phẳng."""
        if float(self.signed_distance(np.asarray(point).reshape(1, 3))[0]) < 0:
            return Plane(-self.normal, -self.offset)
        return self


@dataclass(frozen=True)
class OrientedBox:
    """Hộp bao chỉ xoay quanh trục z đứng: hợp với đồ nội thất đặt trên sàn.

    `size` = (dài theo trục x cục bộ, rộng theo trục y cục bộ, cao), `yaw` tính bằng radian.
    """

    center: np.ndarray
    size: np.ndarray
    yaw: float = 0.0

    def __post_init__(self) -> None:
        c = np.asarray(self.center, dtype=np.float64).reshape(3)
        s = np.asarray(self.size, dtype=np.float64).reshape(3)
        if np.any(s <= 0):
            raise ValueError(f"kích thước hộp phải dương, nhận được {s}")
        object.__setattr__(self, "center", c.copy())
        object.__setattr__(self, "size", s.copy())
        object.__setattr__(self, "yaw", float(self.yaw))

    @property
    def rotation(self) -> np.ndarray:
        return rotation_z(self.yaw)

    @property
    def volume(self) -> float:
        return float(np.prod(self.size))

    @property
    def bottom_z(self) -> float:
        return float(self.center[2] - self.size[2] / 2)

    def corners(self) -> np.ndarray:
        """8 đỉnh của hộp, 4 đỉnh đáy trước rồi 4 đỉnh nóc, mỗi tầng ngược chiều kim đồng hồ."""
        sx, sy, sz = self.size / 2
        local = np.array(
            [
                [-sx, -sy, -sz],
                [sx, -sy, -sz],
                [sx, sy, -sz],
                [-sx, sy, -sz],
                [-sx, -sy, sz],
                [sx, -sy, sz],
                [sx, sy, sz],
                [-sx, sy, sz],
            ]
        )
        return local @ self.rotation.T + self.center

    def footprint(self) -> np.ndarray:
        """Đa giác chân hộp trên mặt sàn (4, 2)."""
        return self.corners()[:4, :2]

    def contains(self, points: np.ndarray) -> np.ndarray:
        local = (as_points(points) - self.center) @ self.rotation
        return np.all(np.abs(local) <= self.size / 2 + 1e-9, axis=1)
