"""Blender HTTP 执行服务插件。

FastAPI/Uvicorn 存在时可使用它们；否则自动使用 Python 标准库 HTTP 服务，
因此 Blender 2.93 无需额外安装第三方包也能提供 /exec。
"""
from __future__ import annotations

import json
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable, Dict

import bpy
from bpy.types import Panel

try:
    from fastapi import FastAPI, Request
    import uvicorn
except ImportError:  # Blender 内置 Python 的最小安装不含第三方依赖时走此分支
    FastAPI = None  # type: ignore[assignment]
    Request = None  # type: ignore[assignment]
    uvicorn = None


bl_info = {
    "name": "Blender HTTP Server",
    "author": "ptools",
    "version": (1, 1, 0),
    "blender": (2, 80, 0),
    "location": "View3D > Sidebar > Blender HTTP Server",
    "description": "提供本机 HTTP/JSON 接口执行 Blender Python；无第三方依赖时使用标准库服务",
    "warning": "",
    "category": "Development",
}

HOST = os.environ.get("BLENDER_SERVER_HOST", "127.0.0.1")
PORT = int(os.environ.get("BLENDER_SERVER_PORT", "3000"))
app = None  # 兼容旧版插件对模块级 app 的引用；标准库模式不需要它。

_timer_lock = threading.Lock()
_server_lock = threading.Lock()
_server: Any = None
server_thread = None
server_running = False


def _run_in_main_thread(func: Callable[[], Any], timeout: float = 300) -> Any:
    """将函数调度到 Blender 主线程执行并等待结果。

    timeout 需覆盖 PMX 导入、CATS 修复等重操作的耗时（可达数分钟）。
    """
    event = threading.Event()
    result: Dict[str, Any] = {}

    def timer_func():
        try:
            result["value"] = func()
        except Exception as exc:  # noqa: BLE001 - 将 Blender 异常传回 HTTP 客户端
            result["error"] = f"{type(exc).__name__}: {exc}"
        finally:
            event.set()
        return None

    bpy.app.timers.register(timer_func)
    if not event.wait(timeout=timeout):
        raise TimeoutError("Blender 主线程执行超时")
    if "error" in result:
        raise RuntimeError(result["error"])
    return result.get("value")


def _execute_payload(data: Any) -> tuple[int, dict]:
    if not isinstance(data, dict):
        return 400, {"status": "error", "message": "请求体必须是 JSON 对象"}
    code = data.get("code", "")
    params = data.get("params", {})
    if not isinstance(code, str) or not code.strip():
        return 400, {"status": "error", "message": "未提供要执行的代码"}
    if not isinstance(params, dict):
        return 400, {"status": "error", "message": "params 必须是 JSON 对象"}

    def execute() -> Any:
        # globals 与 locals 必须是同一个 dict：分开时顶层名字进 locals，
        # 列表推导式/函数体按 globals 查找会报 NameError。
        exec_env = {
            "__builtins__": __builtins__,
            "bpy": bpy,
            "mathutils": __import__("mathutils"),
            "os": __import__("os"),
            "sys": __import__("sys"),
            "json": __import__("json"),
            **params,
        }
        exec(code, exec_env)
        return exec_env.get("result", {"status": "success", "message": "代码执行完成"})

    try:
        result = _run_in_main_thread(execute)
    except TimeoutError as exc:
        return 504, {"status": "error", "message": str(exc)}
    except Exception as exc:  # noqa: BLE001 - HTTP API 必须稳定返回 JSON
        return 500, {"status": "error", "message": str(exc)}
    return 200, result if isinstance(result, dict) else {"status": "success", "result": result}


def _root_payload() -> dict:
    return {"message": "Blender HTTP Server is running", "version": "1.0.0", "available_endpoints": ["/exec"]}


class _Handler(BaseHTTPRequestHandler):
    server_version = "BlenderHTTPServer/1.0"

    def log_message(self, fmt: str, *args) -> None:
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

    def _send_json(self, status: int, payload: dict) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()
        self.wfile.write(raw)

    def do_OPTIONS(self) -> None:
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_GET(self) -> None:
        if self.path in ("/", "/health"):
            self._send_json(200, _root_payload())
        else:
            self._send_json(404, {"status": "error", "message": "not found"})

    def do_POST(self) -> None:
        if self.path != "/exec":
            self._send_json(404, {"status": "error", "message": "not found"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            data = json.loads(self.rfile.read(max(0, length)).decode("utf-8"))
        except (ValueError, UnicodeDecodeError, json.JSONDecodeError):
            self._send_json(400, {"status": "error", "message": "无效的 JSON 请求体"})
            return
        status, payload = _execute_payload(data)
        self._send_json(status, payload)


def _fastapi_app():
    global app
    if FastAPI is None or uvicorn is None:
        return None
    app = FastAPI(title="Blender API Server", version="1.0.0")

    @app.get("/")
    async def root():
        return _root_payload()

    @app.get("/health")
    async def health():
        return _root_payload()

    @app.post("/exec")
    async def exec_code(request: Request):
        try:
            data = await request.json()
        except Exception:
            return {"status": "error", "message": "无效的 JSON 请求体"}
        _status, payload = _execute_payload(data)
        return payload

    return app


def run_server() -> None:
    global server_running, _server
    app = _fastapi_app()
    if app is not None:
        try:
            server_running = True
            uvicorn.run(app, host=HOST, port=PORT, log_level="warning")
        except Exception as exc:
            print(f"FastAPI Server Error: {exc}")
        finally:
            server_running = False
        return

    http_server = ThreadingHTTPServer((HOST, PORT), _Handler)
    with _server_lock:
        _server = http_server
    server_running = True
    print(f"Blender 标准库 HTTP Server listening on http://{HOST}:{PORT}")
    try:
        http_server.serve_forever()
    except Exception as exc:
        if server_running:
            print(f"Blender HTTP Server Error: {exc}")
    finally:
        server_running = False
        http_server.server_close()
        with _server_lock:
            if _server is http_server:
                _server = None


class BLENDER_FASTAPI_PT_server_panel(Panel):
    bl_label = "Blender HTTP Server"
    bl_idname = "BLENDER_FASTAPI_PT_server_panel"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "FastAPI Server"

    def draw(self, context):
        col = self.layout.column()
        col.label(text=f"Server Status: {'Running' if server_running else 'Stopped'}")
        col.label(text=f"HTTP/JSON: {HOST}:{PORT}")
        col.label(text="POST /exec")


def register():
    global server_thread
    bpy.utils.register_class(BLENDER_FASTAPI_PT_server_panel)
    server_thread = threading.Thread(target=run_server, daemon=True)
    server_thread.start()
    print("Blender HTTP Server started automatically on plugin registration")


def unregister():
    global server_thread, server_running, _server
    server_running = False
    with _server_lock:
        server = _server
    if server is not None:
        server.shutdown()
        server.server_close()
    if server_thread and server_thread.is_alive():
        server_thread.join(timeout=2)
    bpy.utils.unregister_class(BLENDER_FASTAPI_PT_server_panel)
    server_thread = None


if __name__ == "__main__":
    register()
