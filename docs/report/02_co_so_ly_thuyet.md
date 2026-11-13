# Chương 2. Cơ sở lý thuyết

## 2.1 Mô hình camera pinhole

Một điểm X = (X, Y, Z) trong hệ camera chiếu lên ảnh tại pixel (u, v):

```math
u = f_x \frac{X}{Z} + c_x, \qquad v = f_y \frac{Y}{Z} + c_y
```

với f_x, f_y là tiêu cự theo pixel và (c_x, c_y) là tâm ảnh, gộp thành ma trận nội K.
Tư thế camera là phép biến đổi cứng [R | t] từ hệ camera sang hệ thế giới.
Cài đặt: `Intrinsics.project`, `Intrinsics.backproject`, `Pose` trong `src/office3d/core/geometry.py`.

> TODO (A): méo ống kính, quy ước OpenCV, vì sao cần độ sâu để nâng pixel lên 3D.

## 2.2 Structure from Motion và mơ hồ tỉ lệ

> TODO (A): khớp đặc trưng, hình học epipolar, tam giác hoá, bundle adjustment [Schönberger & Frahm, 2016].

Từ ảnh của một camera, cảnh chỉ được khôi phục đến một phép đồng dạng: nhân mọi toạ độ với s > 0
và dời toàn bộ camera theo cùng tỉ lệ cho ra đúng cùng chuỗi ảnh. Vì vậy cần một vật chuẩn có kích thước đã biết.

## 2.3 Mô hình tái tạo feed-forward

> TODO (A): DUSt3R, VGGT, MapAnything [Keetha et al., 2026]: một mạng nhận nhiều ảnh, trả về
> trực tiếp bản đồ điểm 3D, tư thế camera và độ sâu; so sánh với SfM cổ điển về tốc độ và độ bền.

## 2.4 Phép đồng dạng và thuật toán Umeyama

Cho hai tập điểm tương ứng {x_i} và {y_i}, tìm s, R, t cực tiểu hoá

```math
\sum_i \lVert \mathbf{y}_i - (s\,\mathbf{R}\,\mathbf{x}_i + \mathbf{t}) \rVert^2 .
```

Thuật toán Umeyama [Umeyama, 1991] đưa hai tập về tâm, lấy SVD của ma trận hiệp phương sai
Σ = U D Vᵀ, đặt S = diag(1, 1, det(U)·det(V)) để R là phép xoay thật, rồi

```math
\mathbf{R} = \mathbf{U}\mathbf{S}\mathbf{V}^\top, \qquad
s = \frac{\operatorname{tr}(\mathbf{D}\mathbf{S})}{\sigma_x^2}, \qquad
\mathbf{t} = \boldsymbol{\mu}_y - s\,\mathbf{R}\,\boldsymbol{\mu}_x .
```

Cài đặt: `Similarity.estimate`; kiểm thử khôi phục phép đồng dạng ngẫu nhiên với sai số dưới 1e-9.

## 2.5 Khớp mặt phẳng và RANSAC

Mặt phẳng bình phương tối thiểu qua tập điểm có pháp tuyến là vector suy biến phải ứng với giá trị suy biến
nhỏ nhất của ma trận điểm đã đưa về tâm (`Plane.from_points`).

> TODO (B): RANSAC (chọn ngẫu nhiên 3 điểm, đếm điểm nằm trong ngưỡng, lặp), số vòng lặp cần thiết
> theo tỉ lệ ngoại lai, giả thiết Manhattan.

## 2.6 Biểu diễn cảnh và glTF 2.0

> TODO (B): scene graph, node và mesh trong glTF 2.0, quy ước trục Y hướng lên, lý do chọn glTF;
> raycasting và điều khiển biến đổi trong three.js.

## Tài liệu tham khảo của chương

- Hartley, R., Zisserman, A. *Multiple View Geometry in Computer Vision*, 2nd ed., 2004.
- Schönberger, J. L., Frahm, J.-M. Structure-from-Motion Revisited. CVPR 2016.
- Umeyama, S. Least-squares estimation of transformation parameters between two point patterns. IEEE TPAMI, 1991.
- Fischler, M. A., Bolles, R. C. Random Sample Consensus. Communications of the ACM, 1981.
- Keetha, N. et al. MapAnything: Universal Feed-Forward Metric 3D Reconstruction. 3DV 2026.
