"""Lớp mỏng gọi SOLIDWORKS qua COM (late binding).

Gọi theo TÊN HÀM lúc chạy, không cần thư viện kiểu, nên dùng chung được cho nhiều phiên bản SOLIDWORKS.
"""
import time

import pythoncom
import pywintypes
from win32com.client import VARIANT

PROGID = "SldWorks.Application"

E_BUSY = (-2147418111, -2147417846)                  # RPC_E_CALL_REJECTED, RPC_E_SERVERCALL_RETRYLATER
E_GONE = (-2147023174, -2147417848, -2147023170)     # RPC server unavailable, disconnected, call failed
E_NO_MEMBER = (-2147352570, -2147352573)             # DISP_E_UNKNOWNNAME, DISP_E_MEMBERNOTFOUND
BUSY_RETRIES, BUSY_WAIT = 6, 0.5


class SwError(RuntimeError):
    """Lỗi đã đổi sang lời dễ hiểu cho người dùng."""


def _explain(err, what):
    code = err.hresult
    if code in E_BUSY:
        return ("SOLIDWORKS đang bận hoặc đang mở một hộp thoại. Hãy đóng hộp thoại, "
                "bấm Esc để thoát lệnh đang dở rồi thử lại.")
    if code in E_GONE:
        return "Mất kết nối với SOLIDWORKS (có thể SOLIDWORKS vừa đóng hoặc treo). Hãy mở lại SOLIDWORKS rồi thử lại."
    if code in E_NO_MEMBER:
        return f"Phiên bản SOLIDWORKS đang mở không có '{what}'. Hãy báo lại phiên bản cho tác giả."
    detail = err.excepinfo[2] if err.excepinfo and err.excepinfo[2] else err.strerror
    return f"SOLIDWORKS báo lỗi ở '{what}': {str(detail).strip()} (mã {code & 0xFFFFFFFF:#010x})"


class Com:
    """Bọc một đối tượng COM. get = đọc, call = gọi hàm, put = ghi."""

    __slots__ = ("_raw",)

    def __init__(self, raw):
        self._raw = raw

    def _invoke(self, name, flags, want_result, args):
        args = [a._raw if isinstance(a, Com) else a for a in args]
        for attempt in range(BUSY_RETRIES):
            try:
                dispid = self._raw.GetIDsOfNames(0, name)
                return _wrap(self._raw.Invoke(dispid, 0, flags, want_result, *args))
            except pywintypes.com_error as err:
                # Lệnh bị từ chối vì bận thì chưa chạy, nên thử lại là an toàn.
                if err.hresult in E_BUSY and attempt < BUSY_RETRIES - 1:
                    time.sleep(BUSY_WAIT)
                    continue
                raise SwError(_explain(err, name)) from err

    def get(self, name, *args):
        return self._invoke(name, pythoncom.DISPATCH_PROPERTYGET | pythoncom.DISPATCH_METHOD, True, args)

    def call(self, name, *args):
        return self._invoke(name, pythoncom.DISPATCH_METHOD | pythoncom.DISPATCH_PROPERTYGET, True, args)

    def put(self, name, value, *index):
        self._invoke(name, pythoncom.DISPATCH_PROPERTYPUT, False, (*index, value))

    def has(self, name):
        try:
            self._raw.GetIDsOfNames(0, name)
            return True
        except pywintypes.com_error as err:
            if err.hresult in E_NO_MEMBER:
                return False
            raise SwError(_explain(err, name)) from err

    def items(self):
        """Duyệt tập hợp của SOLIDWORKS (đánh số từ 1)."""
        for i in range(1, self.get("Count") + 1):
            yield self.get("Item", i)


def _wrap(value):
    if isinstance(value, pythoncom.TypeIIDs[pythoncom.IID_IDispatch]):
        return Com(value)
    if isinstance(value, pythoncom.TypeIIDs[pythoncom.IID_IUnknown]):
        return Com(value.QueryInterface(pythoncom.IID_IDispatch))
    if isinstance(value, tuple):
        return tuple(_wrap(v) for v in value)
    return value


def connect():
    """Bám vào SOLIDWORKS ĐANG MỞ. Không tự mở cửa sổ mới."""
    pythoncom.CoInitialize()
    try:
        clsid = pywintypes.IID(PROGID)
    except pywintypes.com_error as err:
        raise SwError("Máy này chưa cài SOLIDWORKS bản máy tính.") from err
    try:
        raw = pythoncom.GetActiveObject(clsid)
    except pywintypes.com_error as err:
        raise SwError(
            "Đã cài SOLIDWORKS nhưng không thấy cửa sổ nào đang mở. Hãy mở SOLIDWORKS rồi thử lại. Nếu đang mở sẵn: "
            "SOLIDWORKS và Claude phải cùng chạy ở chế độ thường (không cái nào 'Run as administrator').") from err
    return Com(raw.QueryInterface(pythoncom.IID_IDispatch))


# Tham số để SOLIDWORKS trả giá trị về; đọc bằng .value sau khi gọi.
def out_long():
    return VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)


def out_bool():
    return VARIANT(pythoncom.VT_BYREF | pythoncom.VT_BOOL, False)


def out_text():
    return VARIANT(pythoncom.VT_BYREF | pythoncom.VT_BSTR, "")


EMPTY = pythoncom.Empty                    # ô để trống
NOTHING = VARIANT(pythoncom.VT_DISPATCH, None)  # "không có đối tượng" trong lời gọi hàm
