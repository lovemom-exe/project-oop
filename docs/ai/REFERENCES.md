# Repo và tài liệu agent đã tham khảo

Agent chỉ lấy ý tưởng và cách dùng API; không chép code. Danh sách đầy đủ repo được cân nhắc cho dự án ở
`docs/PLAN.md` mục "Repo tham khảo"; giấy phép của phụ thuộc ở `LICENSES.md`.

| Ngày | Agent | Nguồn | Dùng để làm gì | Nhiệm vụ |
| --- | --- | --- | --- | --- |
| 13/11/2026 | Claude Opus 5.5 | [facebookresearch/map-anything](https://github.com/facebookresearch/map-anything) README, `pyproject.toml` | API `MapAnything.infer`, khoá đầu ra, checkpoint Apache, phụ thuộc ghim | Khung dự án (lớp `MapAnythingReconstructor`) |
| 13/11/2026 | Claude Opus 5.5 | [googlecolab/google-colab-cli](https://github.com/googlecolab/google-colab-cli) README, docs, issue #73 | Lệnh `colab new/exec/upload/download`, hỗ trợ T4 miễn phí, lỗi 412 | Đánh giá công cụ, T01 |
| 13/11/2026 | Claude Opus 5.5 | [three.js](https://github.com/mrdoob/three.js) r187, `TransformControls.js` | API `getHelper()`, sự kiện `dragging-changed` | Trình chỉnh sửa |
| 13/11/2026 | subagent `web-fetch` | [SpatialLM](https://github.com/manycore-research/SpatialLM), [VGGT](https://github.com/facebookresearch/vggt), [LiteReality](https://github.com/LiteReality/LiteReality), [AHa-3D](https://github.com/KevinXu02/aha-3d), [Colab FAQ](https://research.google.com/colaboratory/faq.html) | So sánh hướng tiếp cận, giấy phép, phần cứng | Kế hoạch |
| 13/11/2026 | Claude Opus 5.5 | [Kaggle: Efficient GPU usage](https://www.kaggle.com/docs/efficient-gpu-usage) | Hạn mức GPU Kaggle | Đánh giá Kaggle, T02 |
| 13/11/2026 | Claude Opus 5.5 (fork T05) | [map-anything `mapanything/utils/image.py` dòng 147–345, `cropping.py` dòng 231–240, 385–468](https://github.com/facebookresearch/map-anything/blob/3d10cf7a3016fc0f9bb13a071ee66c47b10be0d9/mapanything/utils/image.py) | Xác định MapAnything thu nhỏ rồi cắt giữa ảnh, không đệm | T05 |
