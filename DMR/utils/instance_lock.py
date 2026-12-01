"""按配置目录隔离的单实例进程锁。

防止同一套配置目录（例如 ``configs/``）被意外重复多开导致重复拉流或污染
``_live_sessions.txt``；同时允许不同配置目录（例如 ``configs_test/``）并发运行。
"""

import atexit
import hashlib
import os
import tempfile

_ERROR_ALREADY_EXISTS = 183
_lock_handle = None
_lock_fp = None


def _resolve_config_dir(config_path: str) -> str:
    return os.path.dirname(os.path.abspath(config_path or "configs/global.yml"))


def acquire_instance_lock(config_path: str) -> tuple[bool, str]:
    """尝试为指定配置目录获取单实例锁。

    返回 ``(是否获取成功, 规范化后的配置目录绝对路径)``。
    """
    global _lock_handle, _lock_fp

    config_dir = _resolve_config_dir(config_path)
    digest = hashlib.sha1(
        os.path.normcase(config_dir).encode("utf-8", errors="ignore")
    ).hexdigest()[:16]

    if os.name == "nt":
        import ctypes
        from ctypes import wintypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateMutexW.argtypes = [
            wintypes.LPVOID,
            wintypes.BOOL,
            wintypes.LPCWSTR,
        ]
        kernel32.CreateMutexW.restype = wintypes.HANDLE
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        kernel32.CloseHandle.restype = wintypes.BOOL

        mutex_name = f"Local\\DanmakuRender_{digest}"
        handle = kernel32.CreateMutexW(None, False, mutex_name)
        err = ctypes.get_last_error()
        if not handle:
            # 内核创建失败时不阻塞正常启动
            return True, config_dir
        if err == _ERROR_ALREADY_EXISTS:
            kernel32.CloseHandle(handle)
            return False, config_dir

        _lock_handle = handle
        atexit.register(release_instance_lock)
        return True, config_dir

    import fcntl

    lock_path = os.path.join(tempfile.gettempdir(), f"danmakurender_{digest}.lock")
    fp = open(lock_path, "w", encoding="utf-8")
    try:
        fcntl.flock(fp.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        fp.close()
        return False, config_dir

    fp.write(str(os.getpid()))
    fp.flush()
    _lock_fp = fp
    atexit.register(release_instance_lock)
    return True, config_dir


def release_instance_lock() -> None:
    """释放当前进程持有的单实例锁（幂等）。"""
    global _lock_handle, _lock_fp

    if _lock_handle is not None:
        try:
            import ctypes
            from ctypes import wintypes

            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
            kernel32.CloseHandle.restype = wintypes.BOOL
            kernel32.CloseHandle(_lock_handle)
        except Exception:
            pass
        _lock_handle = None

    if _lock_fp is not None:
        try:
            import fcntl

            fcntl.flock(_lock_fp.fileno(), fcntl.LOCK_UN)
        except Exception:
            pass
        try:
            _lock_fp.close()
        except Exception:
            pass
        _lock_fp = None
