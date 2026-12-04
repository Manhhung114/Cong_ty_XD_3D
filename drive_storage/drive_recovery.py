"""Bounded retry of snapshot reads; never retry a user write or bypass integrity checks."""
import logging
import time

from google.auth.exceptions import RefreshError, TransportError
from googleapiclient.errors import HttpError

LOG = logging.getLogger(__name__)


def classify_error(exc):
    # Never emit exception text, response bodies, URLs, or credential material.
    if isinstance(exc, RefreshError):
        if getattr(exc, "retryable", False):
            return "oauth_temporary", True
        return "oauth_refresh_failed", False
    if isinstance(exc, HttpError):
        status = getattr(exc.resp, "status", None)
        if status in (401, 408, 429, 500, 502, 503, 504):
            return f"drive_http_{status}", True
        if status in (400, 403, 404):
            return f"drive_http_{status}", False
        return "drive_http_other", False
    if isinstance(exc, (TimeoutError, ConnectionError, TransportError)):
        return "network_temporary", True
    if isinstance(exc, (PermissionError, ValueError)):
        return "access_or_integrity", False
    return "snapshot_failed", False


def read_with_recovery(read, *, sleep=time.sleep):
    """Each attempt invokes the caller anew, rebuilding Drive credentials."""
    for attempt in range(1, 4):
        try:
            return read()
        except Exception as exc:
            code, retryable = classify_error(exc)
            LOG.warning("Drive snapshot: code=%s attempt=%d/3 type=%s",
                        code, attempt, type(exc).__name__)
            if not retryable or attempt == 3:
                raise
            sleep(2 ** (attempt - 1))


def render_recovery(st, role, exc):
    code, _ = classify_error(exc)
    st.error("Không đọc được dữ liệu dự án dùng chung từ Drive. Đã chặn thao tác để bảo vệ dữ liệu.")
    st.caption("Mã chẩn đoán: " + code)
    if role == "admin":
        st.subheader("Cài đặt quản trị · Khôi phục Google Drive")
        st.info("Không tạo lại dữ liệu, không sửa Secrets. Nếu OAuth hết hiệu lực, kiểm tra cấu hình hiện có trong Manage app → Settings → Secrets.")
        if st.button("Kiểm tra kết nối Google Drive", key="v755_drive_health"):
            try:
                from drive_storage.manager import from_streamlit_secrets
                storage = from_streamlit_secrets(dict(st.secrets.get("drive", {})))
                storage.verify_connection()
            except Exception as health_exc:
                health_code, _ = classify_error(health_exc)
                LOG.warning("Drive health: code=%s type=%s", health_code, type(health_exc).__name__)
                st.error("Kiểm tra kết nối thất bại: " + health_code)
            else:
                st.success("Kết nối thư mục gốc thành công. Nhật ký dự án vẫn cần được đọc và xác minh.")
    if st.button("Kết nối lại và tải dữ liệu", key="v755_drive_retry", type="primary"):
        st.rerun()
