"""Lỗi dữ liệu và tham số của thí nghiệm, tương thích với API bắt ValueError."""


class ExperimentError(ValueError):
    """Vi phạm hợp đồng tính toán giữa các phân hệ."""


class WallError(ExperimentError):
    """Không thể ước lượng tường từ điểm hoặc cấu hình đã cho."""
