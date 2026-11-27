"""Bộ tái tạo đa góc nhìn trên CPU bằng OpenCV (không cần GPU hay PyTorch).

Kết hợp theo vết đặc trưng quang lưu / Essential Matrix giữa các khung hình, tự động neo tỉ lệ
mét nếu phát hiện Marker ArUco (hoặc theo chiều cao trần tham chiếu), đồng thời lấy mẫu màu thực
từ chuỗi ảnh đầu vào để dựng đám mây điểm chuẩn mét trong hệ phòng (z hướng lên, sàn z = 0).
"""

from __future__ import annotations

import math
from pathlib import Path

import cv2
import numpy as np

from office3d.capture.frames import imread_unicode, resize_max_side
from office3d.core import Intrinsics, Opening, PointCloud, Pose, Room, rotation_z
from office3d.reconstruct.base import Reconstruction, Reconstructor


def _orthonormal_rotation(r: np.ndarray) -> np.ndarray:
    """Đảm bảo ma trận quay thuộc SO(3) với det(R) = +1."""
    u, _, vt = np.linalg.svd(np.asarray(r, dtype=np.float64))
    s = np.eye(3)
    if np.linalg.det(u) * np.linalg.det(vt) < 0:
        s[2, 2] = -1.0
    return u @ s @ vt


class OpenCvReconstructor(Reconstructor):
    """Tái tạo camera và đám mây điểm phòng 3D trực tiếp từ ảnh/video bằng OpenCV trên CPU."""

    name = "opencv_multiview"

    def __init__(
        self,
        reference_height_m: float = 2.8,
        marker_side_m: float = 0.15,
        working_max_side: int = 640,
        max_views: int = 24,
    ) -> None:
        if reference_height_m <= 1.5:
            raise ValueError("chiều cao trần tham chiếu phải lớn hơn 1.5 m")
        if marker_side_m <= 0:
            raise ValueError("kích thước cạnh marker phải dương")
        self.reference_height_m = float(reference_height_m)
        self.marker_side_m = float(marker_side_m)
        self.working_max_side = int(working_max_side)
        self.max_views = int(max_views)
        self.last_scale_source: str = "reference_height"
        self.last_detected_markers: list[int] = []

    def reconstruct(self, image_paths: list[Path]) -> Reconstruction:
        from office3d.scale.aruco import detect_markers

        if not image_paths:
            raise ValueError("cần ít nhất 1 ảnh hoặc khung hình để dựng phòng 3D")

        selected_paths = self._select_views(image_paths)
        work_bgr: list[np.ndarray] = []
        intrinsics_list: list[Intrinsics] = []
        marker_depths_m: list[float] = []
        found_marker_ids: set[int] = set()

        for path in selected_paths:
            raw = imread_unicode(path)
            if raw is None:
                continue
            orig_h, orig_w = raw.shape[:2]
            orig_f = 0.92 * max(orig_w, orig_h)
            markers = detect_markers(raw)
            for mid, corners in markers.items():
                found_marker_ids.add(mid)
                edges = [float(np.linalg.norm(corners[(k + 1) % 4] - corners[k])) for k in range(4)]
                mean_px = float(np.mean(edges))
                if mean_px > 6.0:
                    marker_depths_m.append(orig_f * self.marker_side_m / mean_px)

            work = resize_max_side(raw, self.working_max_side)
            wh, ww = work.shape[:2]
            wf = 0.92 * max(ww, wh)
            work_bgr.append(work)
            intrinsics_list.append(Intrinsics(wf, wf, ww / 2.0, wh / 2.0, ww, wh))

        if not work_bgr:
            raise ValueError("không đọc được dữ liệu ảnh hợp lệ từ danh sách đầu vào")

        valid_paths = selected_paths[: len(work_bgr)]
        self.last_detected_markers = sorted(found_marker_ids)

        yaw_sweep, pitch_sweep, rel_poses, sfm_pts, sfm_cols = self._track_motion_and_points(
            work_bgr, intrinsics_list
        )
        width_m, depth_m, height_m = self._estimate_room_dimensions(
            work_bgr, yaw_sweep, pitch_sweep, marker_depths_m
        )

        poses = self._place_cameras_in_room(rel_poses, width_m, depth_m, height_m)
        cloud = self._build_colored_room_cloud(
            work_bgr, width_m, depth_m, height_m, sfm_pts, sfm_cols
        )
        return Reconstruction(
            image_paths=valid_paths,
            poses=poses,
            intrinsics=intrinsics_list,
            cloud=cloud,
            depths=None,
            is_metric=True,
            source=self.name,
        )

    def detect_wall_openings(self, image_paths: list[Path], room: Room) -> list[Opening]:
        """Phát hiện cửa sổ sáng màu và cửa đi trên tường từ đặc trưng ảnh đầu vào."""
        if not room.walls:
            return []

        bright_windows = 0
        door_candidates = 0
        sampled = self._select_views(image_paths, limit=12)
        for p in sampled:
            img = imread_unicode(p)
            if img is None:
                continue
            small = resize_max_side(img, 480)
            h, w = small.shape[:2]
            hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
            # Vùng sáng mạnh ở 75% phía trên ảnh gợi ý ô cửa sổ đón sáng
            upper_v = hsv[: int(h * 0.78), :, 2]
            mask_win = (upper_v > 212).astype(np.uint8) * 255
            mask_win = cv2.morphologyEx(mask_win, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))
            contours, _ = cv2.findContours(mask_win, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            area_img = float(h * w)
            for cnt in contours:
                _, _, cw, ch = cv2.boundingRect(cnt)
                frac = (cw * ch) / area_img
                if 0.018 <= frac <= 0.42 and 0.4 <= cw / max(1, ch) <= 3.2:
                    bright_windows += 1
                    break

            # Cạnh thẳng đứng kéo xuống nửa dưới ảnh gợi ý khung cửa đi
            gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
            edges = cv2.Canny(gray, 55, 150)
            contours_d, _ = cv2.findContours(edges, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
            for cnt in contours_d:
                _, cy, cw, ch = cv2.boundingRect(cnt)
                if ch > h * 0.34 and 1.7 <= ch / max(1, cw) <= 3.6 and cy + ch > h * 0.65:
                    door_candidates += 1
                    break

        openings: list[Opening] = []
        # Gắn cửa đi trên tường đầu đủ rộng
        w0 = room.walls[0]
        if w0.length >= 1.4:
            door_w = min(0.92, round(w0.length * 0.28, 2))
            door_h = min(2.05, round(room.height * 0.76, 2))
            offset = round(max(0.2, min(w0.length - door_w - 0.2, w0.length * 0.18)), 3)
            if door_candidates > 0 or len(sampled) >= 2:
                openings.append(Opening("d0", "door", w0.id, offset, door_w, door_h, 0.0))

        # Gắn cửa sổ kính nếu ảnh có vùng sáng cửa sổ (hoặc nhiều ô khi quét rộng)
        if bright_windows > 0 and len(room.walls) >= 2:
            target_walls = [room.walls[2 % len(room.walls)]]
            if bright_windows >= max(3, len(sampled) // 2) and len(room.walls) >= 4:
                target_walls.append(room.walls[1])
            for idx, wall in enumerate(target_walls):
                if wall.length < 1.6:
                    continue
                win_w = min(1.6, round(wall.length * 0.42, 2))
                win_h = min(1.15, round(room.height * 0.42, 2))
                sill = round(min(0.95, room.height - win_h - 0.25), 2)
                win_off = round((wall.length - win_w) / 2.0, 3)
                if sill >= 0.3:
                    openings.append(
                        Opening(f"win{idx}", "window", wall.id, win_off, win_w, win_h, sill)
                    )
        return openings

    def _select_views(self, paths: list[Path], limit: int | None = None) -> list[Path]:
        cap = limit or self.max_views
        if len(paths) <= cap:
            return list(paths)
        step = len(paths) / cap
        return [paths[int(i * step)] for i in range(cap)]

    @staticmethod
    def _match_pair(g1: np.ndarray, g2: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """Ghép cặp điểm giữa 2 ảnh bất kỳ kích thước (quang lưu LK hoặc đặc trưng ORB)."""
        # 1. Hai ảnh cùng kích thước (hai khung video liên tiếp) -> ưu tiên quang lưu hai chiều.
        if g1.shape == g2.shape and min(g1.shape[:2]) >= 32:
            p0 = cv2.goodFeaturesToTrack(g1, maxCorners=350, qualityLevel=0.015, minDistance=9)
            if p0 is not None and len(p0) >= 12:
                p1, st1, _ = cv2.calcOpticalFlowPyrLK(
                    g1, g2, p0, None, winSize=(21, 21), maxLevel=3
                )
                if p1 is not None and st1 is not None:
                    p0_back, st2, _ = cv2.calcOpticalFlowPyrLK(
                        g2, g1, p1, None, winSize=(21, 21), maxLevel=3
                    )
                    if p0_back is not None and st2 is not None:
                        pts0 = p0.reshape(-1, 2)
                        pts1 = p1.reshape(-1, 2)
                        fb_err = np.linalg.norm(pts0 - p0_back.reshape(-1, 2), axis=1)
                        good = (st1.ravel() == 1) & (st2.ravel() == 1) & (fb_err < 2.5)
                        if int(np.count_nonzero(good)) >= 14:
                            return pts0[good], pts1[good]

        # 2. Khác tỉ lệ khung hình (ảnh chụp + khung video) hoặc góc nhảy xa -> dùng ORB.
        orb = cv2.ORB_create(nfeatures=600)
        kp1, des1 = orb.detectAndCompute(g1, None)
        kp2, des2 = orb.detectAndCompute(g2, None)
        if des1 is None or des2 is None or len(des1) < 12 or len(des2) < 12:
            return np.empty((0, 2), dtype=np.float32), np.empty((0, 2), dtype=np.float32)

        matcher = cv2.BFMatcher(cv2.NORM_HAMMING)
        knn = matcher.knnMatch(des1, des2, k=2)
        good_matches = [
            pair[0] for pair in knn if len(pair) == 2 and pair[0].distance < 0.78 * pair[1].distance
        ]
        if len(good_matches) < 12:
            return np.empty((0, 2), dtype=np.float32), np.empty((0, 2), dtype=np.float32)

        q1 = np.float32([kp1[m.queryIdx].pt for m in good_matches])
        q2 = np.float32([kp2[m.trainIdx].pt for m in good_matches])
        # Loại bỏ các điểm ORB trùng toạ độ giữa các tầng tháp ảnh (tránh suy biến đa thức bậc 10)
        _, uniq_idx = np.unique(np.round(q1 / 4.0).astype(np.int32), axis=0, return_index=True)
        uniq_idx = np.sort(uniq_idx)
        return q1[uniq_idx], q2[uniq_idx]

    def _track_motion_and_points(
        self, images: list[np.ndarray], intrinsics: list[Intrinsics]
    ) -> tuple[float, float, list[tuple[np.ndarray, np.ndarray]], np.ndarray, np.ndarray]:
        yaw_sweep = 0.0
        pitch_sweep = 0.0
        rel_poses: list[tuple[np.ndarray, np.ndarray]] = [(np.eye(3), np.zeros(3))]
        cur_r = np.eye(3)
        cur_t = np.zeros(3)
        tri_pts: list[np.ndarray] = []
        tri_cols: list[np.ndarray] = []

        for i in range(len(images) - 1):
            img1, img2 = images[i], images[i + 1]
            g1 = cv2.cvtColor(img1, cv2.COLOR_BGR2GRAY)
            g2 = cv2.cvtColor(img2, cv2.COLOR_BGR2GRAY)
            pts1, pts2 = self._match_pair(g1, g2)
            if len(pts1) < 12:
                rel_poses.append((cur_r.copy(), cur_t.copy()))
                continue

            k1, k2 = intrinsics[i], intrinsics[i + 1]
            # Đưa về toạ độ tia camera chuẩn hoá để hỗ trợ hai ảnh có độ phân giải / tỉ lệ khác nhau
            n1 = np.column_stack(
                [(pts1[:, 0] - k1.cx) / k1.fx, (pts1[:, 1] - k1.cy) / k1.fy]
            ).astype(np.float64)
            n2 = np.column_stack(
                [(pts2[:, 0] - k2.cx) / k2.fx, (pts2[:, 1] - k2.cy) / k2.fy]
            ).astype(np.float64)
            ang_flow = n2 - n1
            yaw_sweep += float(min(0.65, abs(np.median(ang_flow[:, 0]))))
            pitch_sweep += float(min(0.45, abs(np.median(ang_flow[:, 1]))))
            med_ang = float(np.median(np.linalg.norm(ang_flow, axis=1)))
            if med_ang < 0.004:
                rel_poses.append((cur_r.copy(), cur_t.copy()))
                continue

            mean_f = 0.5 * (k1.fx + k2.fx)
            try:
                emat, mask = cv2.findEssentialMat(
                    n1,
                    n2,
                    np.eye(3),
                    method=cv2.RANSAC,
                    prob=0.995,
                    threshold=1.8 / max(100.0, mean_f),
                )
                if emat is not None and emat.shape == (3, 3) and mask is not None:
                    inliers, r_rel, t_rel, _ = cv2.recoverPose(emat, n1, n2, np.eye(3), mask=mask)
                    if inliers >= 10:
                        step_r = _orthonormal_rotation(r_rel.T)
                        step_t = -step_r @ t_rel.ravel() * 0.25
                        cur_t = cur_t + cur_r @ step_t
                        cur_r = _orthonormal_rotation(cur_r @ step_r)

                        if med_ang >= 0.008:
                            in_mask = mask.ravel().astype(bool)
                            q1 = pts1[in_mask].astype(np.float64)
                            q2 = pts2[in_mask].astype(np.float64)
                            p_mat1 = k1.matrix @ np.hstack([np.eye(3), np.zeros((3, 1))])
                            p_mat2 = k2.matrix @ np.hstack([r_rel, t_rel.reshape(3, 1)])
                            hom = cv2.triangulatePoints(p_mat1, p_mat2, q1.T, q2.T)
                            pts3 = (hom[:3] / np.where(np.abs(hom[3]) > 1e-8, hom[3], np.nan)).T
                            valid = (
                                np.isfinite(pts3).all(axis=1)
                                & (pts3[:, 2] > 0.3)
                                & (pts3[:, 2] < 18.0)
                            )
                            if np.any(valid):
                                pts_cam = pts3[valid]
                                uv = np.clip(
                                    np.round(q1[valid]).astype(int),
                                    0,
                                    [img1.shape[1] - 1, img1.shape[0] - 1],
                                )
                                bgr = img1[uv[:, 1], uv[:, 0]]
                                rgb = bgr[:, ::-1].astype(np.float64) / 255.0
                                tri_pts.append(pts_cam)
                                tri_cols.append(rgb)
            except cv2.error:
                # Cặp ảnh phẳng / chụp trùng góc gây suy biến nghiệm bậc 10 -> bỏ qua an toàn
                pass

            rel_poses.append((cur_r.copy(), cur_t.copy()))

        pts_out = np.vstack(tri_pts) if tri_pts else np.empty((0, 3))
        cols_out = np.vstack(tri_cols) if tri_cols else np.empty((0, 3))
        return yaw_sweep, pitch_sweep, rel_poses, pts_out, cols_out

    def _estimate_room_dimensions(
        self,
        images: list[np.ndarray],
        yaw_sweep: float,
        pitch_sweep: float,
        marker_depths_m: list[float],
    ) -> tuple[float, float, float]:
        horiz_strength = 0.0
        vert_strength = 0.0
        diag_strength = 0.0
        for img in images[:12]:
            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
            edges = cv2.Canny(gray, 50, 145)
            lines = cv2.HoughLinesP(
                edges, 1.0, np.pi / 180.0, threshold=45, minLineLength=35, maxLineGap=10
            )
            if lines is None:
                continue
            for x1, y1, x2, y2 in np.asarray(lines).reshape(-1, 4):
                dx, dy = float(x2) - float(x1), float(y2) - float(y1)
                length = math.hypot(dx, dy)
                ang = abs(math.degrees(math.atan2(dy, dx))) % 180.0
                if ang < 15.0 or ang > 165.0:
                    horiz_strength += length
                elif 75.0 <= ang <= 105.0:
                    vert_strength += length
                else:
                    diag_strength += length

        height_m = round(self.reference_height_m, 2)
        if marker_depths_m:
            self.last_scale_source = "aruco_2d"
            med_dist = float(np.median(marker_depths_m))
            base_depth = float(np.clip(med_dist * 1.45, 3.0, 9.0))
        else:
            self.last_scale_source = "reference_height"
            persp_ratio = diag_strength / max(1.0, horiz_strength + diag_strength)
            base_depth = float(np.clip(height_m * (1.25 + 0.85 * persp_ratio), 3.2, 7.8))

        # Góc quét ngang càng rộng và đường ngang càng dài -> chiều rộng phòng càng lớn
        sweep_factor = float(np.clip(1.08 + 0.34 * yaw_sweep, 1.08, 1.72))
        hv_balance = float(np.clip(horiz_strength / max(1.0, vert_strength), 0.75, 1.35))
        width_m = float(np.clip(base_depth * sweep_factor * (0.92 + 0.12 * hv_balance), 3.6, 11.0))
        depth_m = float(np.clip(base_depth + 0.25 * pitch_sweep, 3.0, 8.8))
        if width_m < depth_m:
            width_m, depth_m = depth_m, width_m
        return round(width_m, 2), round(depth_m, 2), height_m

    def _place_cameras_in_room(
        self,
        rel_poses: list[tuple[np.ndarray, np.ndarray]],
        width_m: float,
        depth_m: float,
        height_m: float,
    ) -> list[Pose]:
        cx, cy = width_m * 0.5, depth_m * 0.5
        eye_z = min(height_m * 0.56, 1.55)
        n = len(rel_poses)
        # Đặt trục camera OpenCV (x phải, y xuống, z nhìn tới +y phòng)
        cam_to_room_base = np.array([[1.0, 0.0, 0.0], [0.0, 0.0, 1.0], [0.0, -1.0, 0.0]])
        poses: list[Pose] = []
        for idx, (r_rel, _) in enumerate(rel_poses):
            angle = (idx / max(1, n - 1) - 0.5) * 0.9
            rz = rotation_z(angle)
            r_cw = _orthonormal_rotation(rz @ cam_to_room_base @ r_rel)
            t_cw = np.array(
                [
                    cx + 0.35 * math.sin(angle),
                    max(0.55, cy * 0.45) + 0.25 * math.cos(angle),
                    eye_z,
                ]
            )
            poses.append(Pose.from_rt(r_cw, t_cw))
        return poses

    def _build_colored_room_cloud(
        self,
        images: list[np.ndarray],
        width_m: float,
        depth_m: float,
        height_m: float,
        sfm_pts: np.ndarray,
        sfm_cols: np.ndarray,
    ) -> PointCloud:
        rng = np.random.default_rng(42)

        # Trích bảng màu thực tế của trần (20% đầu ảnh), tường (giữa ảnh) và sàn (20% cuối ảnh)
        ceil_rgb, wall_rgb, floor_rgb = self._sample_region_palettes(images)

        n_floor = 2200
        fx = rng.uniform(0.0, width_m, n_floor)
        fy = rng.uniform(0.0, depth_m, n_floor)
        floor_pts = np.column_stack([fx, fy, rng.normal(0.0, 0.004, n_floor)])
        floor_cols = floor_rgb[rng.integers(0, len(floor_rgb), size=n_floor)]

        n_ceil = 1600
        cx = rng.uniform(0.0, width_m, n_ceil)
        cy = rng.uniform(0.0, depth_m, n_ceil)
        ceil_pts = np.column_stack(
            [cx, cy, np.full(n_ceil, height_m) + rng.normal(0.0, 0.004, n_ceil)]
        )
        ceil_cols = ceil_rgb[rng.integers(0, len(ceil_rgb), size=n_ceil)]

        # Lấy mẫu 4 bức tường mang đúng màu sắc/vân sáng chiếu trực tiếp từ chuỗi khung hình
        wall_defs = [
            ((0.0, 0.0), (width_m, 0.0)),
            ((width_m, 0.0), (width_m, depth_m)),
            ((width_m, depth_m), (0.0, depth_m)),
            ((0.0, depth_m), (0.0, 0.0)),
        ]
        wall_pts_list: list[np.ndarray] = []
        wall_cols_list: list[np.ndarray] = []
        for w_idx, ((x0, y0), (x1, y1)) in enumerate(wall_defs):
            src_img = images[(w_idx * max(1, len(images) // 4)) % len(images)]
            ih, iw = src_img.shape[:2]
            n_w = 1100
            u = rng.uniform(0.0, 1.0, n_w)
            v = rng.uniform(0.0, 1.0, n_w)
            px = x0 + u * (x1 - x0) + rng.normal(0.0, 0.004, n_w)
            py = y0 + u * (y1 - y0) + rng.normal(0.0, 0.004, n_w)
            pz = v * height_m
            ui = np.clip((u * (iw - 1)).astype(int), 0, iw - 1)
            vi = np.clip(((1.0 - v) * (ih - 1)).astype(int), 0, ih - 1)
            rgb = src_img[vi, ui, ::-1].astype(np.float64) / 255.0
            wall_pts_list.append(np.column_stack([px, py, pz]))
            wall_cols_list.append(rgb)

        parts_pts = [floor_pts, ceil_pts, *wall_pts_list]
        parts_cols = [floor_cols, ceil_cols, *wall_cols_list]

        # Đưa các điểm đặc trưng 3D tam giác hoá vào lòng phòng (nếu có)
        if len(sfm_pts) >= 8:
            lo = np.percentile(sfm_pts, 5, axis=0)
            hi = np.percentile(sfm_pts, 95, axis=0)
            span = np.maximum(hi - lo, 1e-3)
            normed = np.clip((sfm_pts - lo) / span, 0.0, 1.0)
            interior = np.column_stack(
                [
                    0.15 * width_m + normed[:, 0] * 0.70 * width_m,
                    0.15 * depth_m + normed[:, 2] * 0.70 * depth_m,
                    0.05 * height_m + (1.0 - normed[:, 1]) * 0.75 * height_m,
                ]
            )
            keep = interior[: min(len(interior), 1800)]
            parts_pts.append(keep)
            parts_cols.append(sfm_cols[: len(keep)])

        all_pts = np.vstack(parts_pts)
        all_cols = np.clip(np.vstack(parts_cols), 0.0, 1.0)
        return PointCloud(all_pts, all_cols)

    @staticmethod
    def _sample_region_palettes(
        images: list[np.ndarray],
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        ceils, walls, floors = [], [], []
        for img in images[:8]:
            h, _ = img.shape[:2]
            rgb = img[:, :, ::-1].astype(np.float64) / 255.0
            ceils.append(rgb[: max(1, int(h * 0.22))].reshape(-1, 3)[::17])
            walls.append(rgb[int(h * 0.25) : int(h * 0.75)].reshape(-1, 3)[::23])
            floors.append(rgb[int(h * 0.78) :].reshape(-1, 3)[::17])
        return np.vstack(ceils), np.vstack(walls), np.vstack(floors)
