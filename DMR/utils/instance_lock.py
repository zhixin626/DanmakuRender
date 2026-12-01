"""按实际任务配置目录与 WebUI 端口隔离的单实例进程锁。

防止同一套任务配置目录（``dmr_engine_args.config_path``）被意外重复多开
导致重复拉流或污染 ``_live_sessions.txt``，同时禁止不同实例占用同一 WebUI 端口。
"""

import atexit
import hashlib
import os
import socket
import tempfile
import time

import yaml

_ERROR_ALREADY_EXISTS = 183
_DEFAULT_CONFIG_PATH = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "Config", "default.yml")
)
_PORT_PROBE_RETRIES = 7
_PORT_PROBE_INTERVAL = 0.2

_lock_handles: list[int] = []
_lock_fps: list = []
_atexit_registered = False


def _load_yaml_dict(path: str) -> dict:
    if not path or not os.path.isfile(path):
        return {}
    with open(path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f)
    return data if isinstance(data, dict) else {}


def _resolve_lock_targets(config_path: str) -> tuple[str, str | None, int | None]:
    """解析真实生效的任务配置目录与 WebUI 监听地址/端口。"""
    resolved_config = os.path.abspath(config_path or "configs/global.yml")
    fallback_dir = os.path.dirname(resolved_config)

    if not os.path.isfile(resolved_config):
        return fallback_dir, None, None

    try:
        default_cfg = _load_yaml_dict(_DEFAULT_CONFIG_PATH)
        user_cfg = _load_yaml_dict(resolved_config)
    except Exception:
        return fallback_dir, None, None

    dmr_engine_args = {
        **(default_cfg.get("dmr_engine_args") or {}),
        **(user_cfg.get("dmr_engine_args") or {}),
    }
    webservice_args = {
        **(default_cfg.get("webservice_kernel_args") or {}),
        **(user_cfg.get("webservice_kernel_args") or {}),
    }

    raw_config_dir = dmr_engine_args.get("config_path") or "./configs"
    config_dir = os.path.abspath(str(raw_config_dir))

    enabled_plugins = dmr_engine_args.get("enabled_plugins") or []
    webui_enabled = ("webservice" in enabled_plugins) and bool(
        webservice_args.get("web_api", True)
    )
    if not webui_enabled:
        return config_dir, None, None

    webui_host = str(webservice_args.get("host") or "127.0.0.1")
    raw_port = webservice_args.get("port", 5000)
    try:
        webui_port = int(5000 if raw_port is None else raw_port)
    except (TypeError, ValueError):
        webui_port = 5000

    return config_dir, webui_host, webui_port


def _acquire_named_lock(lock_key: str) -> bool:
    """尝试获取命名互斥锁（Windows 内核 Mutex / POSIX flock）。"""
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

        mutex_name = f"Local\\{lock_key}"
        handle = kernel32.CreateMutexW(None, False, mutex_name)
        err = ctypes.get_last_error()
        if not handle:
            # 内核创建失败时不阻塞正常启动
            return True
        if err == _ERROR_ALREADY_EXISTS:
            kernel32.CloseHandle(handle)
            return False

        _lock_handles.append(handle)
        return True

    import fcntl

    lock_path = os.path.join(tempfile.gettempdir(), f"{lock_key.lower()}.lock")
    fp = open(lock_path, "w", encoding="utf-8")
    try:
        fcntl.flock(fp.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        fp.close()
        return False

    fp.write(str(os.getpid()))
    fp.flush()
    _lock_fps.append(fp)
    return True


def _is_port_in_use(host: str, port: int) -> bool:
    """探测目标 TCP 端口是否已被占用。"""
    family = socket.AF_INET6 if ":" in host else socket.AF_INET
    with socket.socket(family, socket.SOCK_STREAM) as sock:
        if os.name == "nt" and hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        try:
            sock.bind((host, port))
            return False
        except OSError:
            return True


def _wait_port_in_use(host: str, port: int) -> bool:
    """检查端口是否仍被占用，为重启回收窗口提供短暂重试。"""
    if not _is_port_in_use(host, port):
        return False
    for _ in range(_PORT_PROBE_RETRIES):
        time.sleep(_PORT_PROBE_INTERVAL)
        if not _is_port_in_use(host, port):
            return False
    return True


def acquire_instance_lock(config_path: str) -> tuple[bool, str]:
    """尝试为指定配置获取任务目录锁与 WebUI 端口锁。

    返回 ``(是否获取成功, 成功时为配置目录绝对路径 / 失败时为冲突说明)``。
    """
    global _atexit_registered

    config_dir, webui_host, webui_port = _resolve_lock_targets(config_path)
    digest = hashlib.sha1(
        os.path.normcase(config_dir).encode("utf-8", errors="ignore")
    ).hexdigest()[:16]

    if not _acquire_named_lock(f"DanmakuRender_{digest}"):
        return False, f"配置目录 {config_dir} 已有实例正在运行"

    if webui_port is not None and webui_host is not None:
        if not _acquire_named_lock(f"DanmakuRender_webui_{webui_port}"):
            release_instance_lock()
            return False, f"WebUI 端口 {webui_port} 已有实例正在使用"

        if _wait_port_in_use(webui_host, webui_port):
            release_instance_lock()
            return False, f"WebUI 端口 {webui_port} 已被其他进程占用"

    if not _atexit_registered:
        atexit.register(release_instance_lock)
        _atexit_registered = True

    return True, config_dir


def release_instance_lock() -> None:
    """释放当前进程持有的所有单实例锁（幂等）。"""
    if _lock_handles:
        try:
            import ctypes
            from ctypes import wintypes

            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
            kernel32.CloseHandle.restype = wintypes.BOOL
            for handle in _lock_handles:
                try:
                    kernel32.CloseHandle(handle)
                except Exception:
                    pass
        except Exception:
            pass
        _lock_handles.clear()

    if _lock_fps:
        for fp in _lock_fps:
            try:
                import fcntl

                fcntl.flock(fp.fileno(), fcntl.LOCK_UN)
            except Exception:
                pass
            try:
                fp.close()
            except Exception:
                pass
        _lock_fps.clear()
