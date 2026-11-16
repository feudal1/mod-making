"""把构建好的 mod 文件上传到 feudalmodmake.ifree.page 列表站。

用法:
  python -m ptools.l4d2_mod.upload_mod <vpk/zip路径> [--game 游戏名] [--title 标题]
      [--desc 描述] [--id 目录名] [--init]

- 凭据走环境变量 IFREE_FTP_USER / IFREE_FTP_PASS（同 ts-assistant 部署脚本；
  密码见 python-tools/db_sync/api_db_proxy.php）。
- 大于 9MiB 自动切分卷，远端由 modsite/dl.php 按序合流下载（InfinityFree
  静态文件 >10MB 不服务，PHP 输出不受限，实测见 python-tools 大文件下载方案.md）。
- --init 顺带（重）传 modsite/index.php + dl.php 站壳。
- 上传完立即出现在 https://feudalmodmake.ifree.page/ 列表页。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import tempfile
import time
from datetime import date
from ftplib import FTP
from pathlib import Path

FTP_HOST = "ftpupload.net"
SITE_DIR = "/feudalmodmake.ifree.page/htdocs"
SITE_URL = "https://feudalmodmake.ifree.page"
PART_BYTES = 9 * 1024 * 1024  # 留余量避开 10MB 静态限制
MODSITE = Path(__file__).parent / "modsite"


def ftp_connect() -> FTP:
    user = os.environ.get("IFREE_FTP_USER")
    password = os.environ.get("IFREE_FTP_PASS")
    if not user or not password:
        sys.exit("需要环境变量 IFREE_FTP_USER / IFREE_FTP_PASS")
    ftp = FTP(FTP_HOST, timeout=60)
    ftp.login(user, password)
    return ftp


def ftp_mkdirs(ftp: FTP, remote_dir: str) -> None:
    parts = remote_dir.strip("/").split("/")
    cur = ""
    for part in parts:
        cur += "/" + part
        if part not in ftp.nlst(cur.rsplit("/", 1)[0] or "/"):
            try:
                ftp.mkd(cur)
            except Exception:
                pass  # 并发或已存在


def upload(ftp: FTP, local: Path, remote: str) -> FTP:
    for attempt in range(6):
        try:
            ftp_mkdirs(ftp, remote.rsplit("/", 1)[0])
            with local.open("rb") as fh:
                ftp.storbinary(f"STOR {remote}", fh, blocksize=512 * 1024)
            return ftp
        except Exception as e:
            print(f"upload {remote} attempt {attempt + 1} failed: {e}", flush=True)
            if attempt == 5:
                raise
            time.sleep(3)
            try:
                ftp.quit()
            except Exception:
                pass
            ftp = ftp_connect()
    return ftp


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file", nargs="?", help="mod 文件（vpk/zip 等）")
    ap.add_argument("--game", default="", help="游戏名，如 Left 4 Dead 2")
    ap.add_argument("--title", default="", help="列表页标题（默认文件名）")
    ap.add_argument("--desc", default="", help="一句话描述")
    ap.add_argument("--id", default="", help="files/ 下的目录名（默认文件去扩展名）")
    ap.add_argument("--init", action="store_true", help="顺带（重）传站壳 index.php / dl.php")
    args = ap.parse_args()

    ftp = ftp_connect()
    try:
        if args.init:
            for name in ("index.php", "dl.php"):
                ftp = upload(ftp, MODSITE / name, f"{SITE_DIR}/{name}")
                print(f"shell {name} ok")

        if not args.file:
            print("仅 --init 部署站壳，完成")
            return
        src = Path(args.file)
        if not src.is_file():
            sys.exit(f"文件不存在: {src}")

        mod_id = args.id or src.stem
        title = args.title or src.stem
        sha256 = hashlib.sha256(src.read_bytes()).hexdigest()

        with tempfile.TemporaryDirectory() as tmp:
            parts: list[Path] = [src]
            if src.stat().st_size > PART_BYTES:
                data = src.read_bytes()
                count = 0
                parts = []
                suffixes = "abcdefghijklmnopqrstuvwxyz"
                for i in range(0, len(data), PART_BYTES):
                    part = Path(tmp) / f"{src.name}.{suffixes[count]}"
                    part.write_bytes(data[i:i + PART_BYTES])
                    parts.append(part)
                    count += 1
                print(f"split into {count} parts")

            for part in parts:
                if src.stat().st_size > PART_BYTES:
                    remote_name = f"{SITE_DIR}/files/{mod_id}/{part.name}"
                    try:
                        existing = ftp.size(remote_name)
                    except Exception:
                        existing = None
                    if existing == part.stat().st_size:
                        print(f"skip {part.name} (already on server)")
                        continue
                ftp = upload(ftp, part, f"{SITE_DIR}/files/{mod_id}/{part.name}")
                print(f"uploaded {part.name}")

        meta = {
            "title": title,
            "description": args.desc,
            "game": args.game,
            "filename": src.name,
            "date": date.today().isoformat(),
            "sha256": sha256,
        }
        local_meta = src.with_name("mod.json")
        local_meta.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
        ftp = upload(ftp, local_meta, f"{SITE_DIR}/files/{mod_id}/mod.json")
        local_meta.unlink()
        print(f"uploaded mod.json (sha256 {sha256[:16]}…)")

        # 只留最新一版：清掉同 id 下旧版本的分卷/文件
        remote_dir = f"{SITE_DIR}/files/{mod_id}"
        keep = {"mod.json"} | {p.name for p in parts}
        try:
            for n in ftp.nlst(remote_dir):
                base = n.rsplit("/", 1)[-1]
                if base in keep or base in (".", "..", ""):
                    continue
                path = n if "/" in n else f"{remote_dir}/{n}"
                try:
                    ftp.delete(path)
                    print(f"removed old {base}")
                except Exception as e:
                    print(f"remove {base} failed: {e}")
        except Exception as e:
            print(f"cleanup list failed: {e}")
    finally:
        try:
            ftp.quit()
        except Exception:
            pass

    print(f"列表页: {SITE_URL}/")
    print(f"下载:   {SITE_URL}/dl.php?m={mod_id}")


if __name__ == "__main__":
    main()
