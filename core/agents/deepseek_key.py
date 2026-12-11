import ctypes
import os
from ctypes import wintypes
from getpass import getpass
from pathlib import Path
from tempfile import NamedTemporaryFile


class _DataBlob(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_ubyte))]


def _key_file() -> Path | None:
    app_data = os.environ.get("LOCALAPPDATA")
    return Path(app_data) / "WholeHomeDemo" / "deepseek.dpapi" if os.name == "nt" and app_data else None


def _dpapi(value: bytes, *, decrypt: bool) -> bytes:
    crypt = ctypes.WinDLL("Crypt32", use_last_error=True)
    kernel = ctypes.WinDLL("Kernel32", use_last_error=True)
    operation = crypt.CryptUnprotectData if decrypt else crypt.CryptProtectData
    operation.argtypes = [
        ctypes.POINTER(_DataBlob), ctypes.c_void_p, ctypes.c_void_p,
        ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(_DataBlob),
    ]
    operation.restype = wintypes.BOOL
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    kernel.LocalFree.restype = ctypes.c_void_p
    buffer = (ctypes.c_ubyte * len(value)).from_buffer_copy(value)
    source = _DataBlob(len(value), buffer)
    result = _DataBlob()
    if not operation(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(result)):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return ctypes.string_at(result.data, result.size)
    finally:
        kernel.LocalFree(result.data)


def load_api_key() -> str | None:
    configured = os.environ.get("DEEPSEEK_API_KEY", "").strip()
    if configured:
        return configured
    path = _key_file()
    if path:
        try:
            return _dpapi(path.read_bytes(), decrypt=True).decode("utf-8").strip() or None
        except (OSError, UnicodeError):
            return None
    return None


def save_api_key(key: str) -> None:
    if not key.strip():
        raise ValueError("DeepSeek 密钥为空。")
    path = _key_file()
    if path is None:
        raise OSError("当前系统请通过 DEEPSEEK_API_KEY 环境变量配置密钥。")
    encrypted = _dpapi(key.strip().encode("utf-8"), decrypt=False)
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as temp:
        temp.write(encrypted)
        pending = Path(temp.name)
    try:
        pending.replace(path)
    finally:
        pending.unlink(missing_ok=True)


if __name__ == "__main__":
    save_api_key(getpass("DeepSeek API key (hidden): "))
    print("DeepSeek API key saved with Windows DPAPI.")
