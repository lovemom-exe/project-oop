# Giấy phép của mã nguồn và mô hình bên thứ ba

Mã nguồn viết cho đồ án này dùng giấy phép MIT (file `LICENSE`).
Mọi thư viện, repo và trọng số mô hình đưa vào dự án phải được ghi ở đây trước khi merge.

Kiểm tra ngày 13/11/2026 bằng GitHub API (`gh api repos/<repo>`), file LICENSE của từng repo,
PyPI và Hugging Face API. Khi GitHub báo `NOASSERTION`, giấy phép được đọc trực tiếp từ file LICENSE.

## Thư viện Python (cài qua `pyproject.toml`)

| Thành phần | Dùng ở bước | Giấy phép | Nguồn |
| --- | --- | --- | --- |
| NumPy | mọi bước | BSD-3-Clause | [numpy/numpy](https://github.com/numpy/numpy) |
| SciPy | 3, 4 | BSD-3-Clause | [scipy/scipy](https://github.com/scipy/scipy) |
| OpenCV (`opencv-python-headless`) | 1, 3 (ArUco) | Apache-2.0 | [opencv/opencv](https://github.com/opencv/opencv) |
| Open3D | 3, 4, 5 | MIT | [isl-org/Open3D](https://github.com/isl-org/Open3D) |
| trimesh | 7 | MIT | [mikedh/trimesh](https://github.com/mikedh/trimesh) |
| Shapely | 7 | BSD-3-Clause | [PyPI shapely](https://pypi.org/project/shapely/) |
| mapbox-earcut | 7 | ISC | [PyPI mapbox-earcut](https://pypi.org/project/mapbox-earcut/) |
| MapAnything (extra `recon`, commit `3d10cf7`) | 2 | Apache-2.0 | [facebookresearch/map-anything](https://github.com/facebookresearch/map-anything) |
| UniCeption (phụ thuộc của MapAnything) | 2 | BSD-3-Clause | [castacks/UniCeption](https://github.com/castacks/UniCeption) |
| PyTorch (có sẵn trên Colab) | 2, 5 | BSD-3-Clause | [pytorch/pytorch](https://github.com/pytorch/pytorch) |
| Transformers (extra `detect`) | 5 | Apache-2.0 | [huggingface/transformers](https://github.com/huggingface/transformers) |
| Pillow (extra `detect`) | 5 | MIT-CMU | [PyPI pillow](https://pypi.org/project/pillow/) |
| pytest, ruff (extra `dev`) | kiểm thử | MIT | PyPI |

## Thư viện JavaScript (`editor/package.json`)

| Thành phần | Dùng ở bước | Giấy phép | Nguồn |
| --- | --- | --- | --- |
| three.js | 8 | MIT | [mrdoob/three.js](https://github.com/mrdoob/three.js) |
| Vite | 8 (công cụ build) | MIT | [vitejs/vite](https://github.com/vitejs/vite) |

## Trọng số mô hình (tải từ Hugging Face khi chạy, không commit vào repo)

| Mô hình | Dùng ở bước | Giấy phép | Gated |
| --- | --- | --- | --- |
| [`facebook/map-anything-apache`](https://huggingface.co/facebook/map-anything-apache) | 2 | Apache-2.0 | Không |
| [`IDEA-Research/grounding-dino-tiny`](https://huggingface.co/IDEA-Research/grounding-dino-tiny) | 5 | Apache-2.0 | Không |
| [`facebook/sam2.1-hiera-small`](https://huggingface.co/facebook/sam2.1-hiera-small) | 5 | Apache-2.0 | Không |

## Không được dùng trên đường chạy chính

Các thành phần dưới đây có giấy phép phi thương mại. Chỉ được dùng làm đối chứng trong báo cáo,
nằm sau một lớp bọc riêng và không là phụ thuộc bắt buộc.

| Thành phần | Giấy phép | Ghi chú |
| --- | --- | --- |
| [`facebook/map-anything`](https://huggingface.co/facebook/map-anything) (checkpoint mặc định trong README của MapAnything) | CC-BY-NC-4.0 | Dùng bản `-apache` ở trên thay thế |
| [SpatialLM](https://github.com/manycore-research/SpatialLM) 1.1 | Trọng số CC-BY-NC-4.0; file LICENSE của repo là Llama 3.2 Community License | Đối chứng cho bước 4–5, chờ giảng viên đồng ý |
| [VGGT](https://github.com/facebookresearch/vggt) checkpoint `VGGT-1B` | Phi thương mại | Chỉ `VGGT-1B-Commercial` cho phép thương mại |

## Tham khảo, không cài

| Repo | Giấy phép | Lý do tham khảo |
| --- | --- | --- |
| [LiteReality](https://github.com/LiteReality/LiteReality) | Apache-2.0 | Kiến trúc truy xuất nội thất và gán vật liệu |
| [AHa-3D](https://github.com/KevinXu02/aha-3d) | Apache-2.0 (code) | Video phòng thành cảnh Blender chỉnh sửa được |
| [Blueprint3D](https://github.com/furnishup/blueprint3d) | MIT | Ý tưởng tương tác cho trình chỉnh sửa |
| [gsplat](https://github.com/nerfstudio-project/gsplat) | Apache-2.0 | Lớp nền Gaussian splatting ở mức mở rộng |
| [COLMAP](https://github.com/colmap/colmap) | BSD (new BSD) | Đối chứng cho bước 2, chưa tích hợp |
