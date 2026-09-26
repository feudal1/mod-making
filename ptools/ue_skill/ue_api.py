
# -*- coding: utf-8 -*-
import os
import subprocess
import time
import sys
import socket
import json
import shutil
from pathlib import Path
def log(message=""):
    """日志输出"""
    print(message)

def get_local_ip():
    if sys.platform != "win32":
        out = subprocess.check_output(['ip', 'route', 'show', 'default'], text=True)
        return out.split()[2]  # default via <GATEWAY> ...
    else :
        return "localhost"
def send_python_code_request(code=None, port=8070):
    """
    发送Python代码执行请求到UE服务器
    """
    try:
        host=get_local_ip()
       
        # 创建socket连接
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.connect((host, port))

        # 准备数据
        payload = {
            "code": code or "unreal.SystemLibrary.print_string(None, 'Hello from remote execution!', True, True, unreal.LinearColor(0,1,0,1), 5.0)"
        }

        # 发送JSON数据
        json_data = json.dumps(payload)
        sock.send(json_data.encode('utf-8'))

        # 接收响应（导入可能很慢；服务端若不断开连接，首包后再短超时排空）
        sock.settimeout(600)
        first = sock.recv(65536)
        chunks = [first]
        sock.settimeout(0.8)
        while True:
            try:
                piece = sock.recv(65536)
            except socket.timeout:
                break
            if not piece:
                break
            chunks.append(piece)
            if len(b"".join(chunks)) > 2_000_000:
                break
        response = b"".join(chunks).decode("utf-8", "replace")
        log(f"服务器响应: {response[:2000]}")

        sock.close()
        return {"status": "success", "result": response}

    except Exception as e:
        log(f"发送请求时出错: {str(e)}")
        return {"status": "error", "message": str(e)}
