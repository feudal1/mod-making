
import json
import os
import shutil
import subprocess
import tempfile
import tkinter as tk
from pathlib import Path
from tkinter import filedialog

_SCRIPT_DIR = Path(__file__).resolve().parent
_UNREAL_PAK_EXE = _SCRIPT_DIR / "UnrealPak.exe"
_PATHS_CONFIG_FILE = _SCRIPT_DIR / "file_ops_paths.json"
_PAK_CHUNK_NAME = "pakchunk99-XXX-P"


def _load_paths_config() -> dict[str, str]:
    if not _PATHS_CONFIG_FILE.exists():
        return {}
    try:
        with open(_PATHS_CONFIG_FILE, encoding="utf-8") as f:
            data = json.load(f)
        return {
            "ue_project_dir": (data.get("ue_project_dir") or "").strip(),
            "sifu_dir": (data.get("sifu_dir") or "").strip(),
        }
    except (json.JSONDecodeError, OSError) as e:
        print(f" 读取路径配置失败: {e}")
        return {}


def _save_paths_config(**kwargs: Path) -> None:
    config = _load_paths_config()
    for key, value in kwargs.items():
        config[key] = str(value)
    with open(_PATHS_CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(config, f, ensure_ascii=False, indent=2)
    print(f" 路径已保存到: {_PATHS_CONFIG_FILE}")


UE_PROJECT_DIR: Path | None = None
SIFU_DIR: Path | None = None


def _pick_directory(title: str, initial_dir: str = "") -> Path | None:
    root = tk.Tk()
    root.withdraw()
    path = filedialog.askdirectory(title=title, initialdir=initial_dir or None)
    root.destroy()
    return Path(path) if path else None


def _resolve_characters_dir(ue_project_dir: Path) -> Path:
    # Saved/Cooked/WindowsNoEditor/{项目名}/Content/Characters
    # 项目名取 .uproject 文件名；目录名与项目名不一致（如 "我的项目 4.26"）时也能命中。
    cooked_root = ue_project_dir / "Saved" / "Cooked" / "WindowsNoEditor"
    uprojects = list(ue_project_dir.glob("*.uproject"))
    if uprojects:
        candidates = [cooked_root / uprojects[0].stem / "Content" / "Characters"]
    else:
        candidates = []
    if cooked_root.is_dir():
        candidates.extend(
            sorted(
                (d for d in cooked_root.iterdir() if (d / "Content" / "Characters").is_dir()),
                key=lambda d: d.stat().st_mtime,
                reverse=True,
            )
        )
    for candidate in candidates:
        if candidate.is_dir():
            return candidate
    return candidates[0] if candidates else cooked_root / ue_project_dir.name / "Content" / "Characters"


def _resolve_paks_dir(sifu_dir: Path) -> Path:
    """解析 Content/Paks 目录。支持 E:/game/Sifu 与 E:/game/Sifu/Sifu 两种选法。"""
    if sifu_dir.name == "Paks":
        return sifu_dir
    if sifu_dir.name == "~mods":
        return sifu_dir.parent

    candidates = [
        sifu_dir / "Sifu" / "Content" / "Paks",
        sifu_dir / "Content" / "Paks",
    ]
    for path in candidates:
        if path.exists():
            return path
    return candidates[0]


def _resolve_mod_dir(sifu_dir: Path) -> Path:
    if sifu_dir.name == "~mods":
        return sifu_dir
    return _resolve_paks_dir(sifu_dir) / "~mods"


def _resolve_path(
    config_key: str,
    pick_title: str,
    error_message: str,
    override: Path | str = "",
) -> tuple[Path | None, str | None]:
    """从 JSON 读取路径；未配置或不存在则弹窗选择，选择后写回 JSON。"""
    global UE_PROJECT_DIR, SIFU_DIR

    if override:
        path = Path(override)
        if path.exists():
            _save_paths_config(**{config_key: path})
            if config_key == "ue_project_dir":
                UE_PROJECT_DIR = path
            else:
                SIFU_DIR = path
            return path, None

    config = _load_paths_config()
    path_str = config.get(config_key, "")
    path = Path(path_str) if path_str else None

    if path and path.exists():
        if config_key == "ue_project_dir":
            UE_PROJECT_DIR = path
        else:
            SIFU_DIR = path
        return path, None

    if path:
        print(f" 路径不存在: {path}")
    else:
        print(f" 未配置 {config_key}，请选择目录")

    initial = ""
    if path and path.parent.exists():
        initial = str(path.parent)
    elif path:
        initial = str(path)

    picked = _pick_directory(pick_title, initial_dir=initial)
    if not picked:
        return None, error_message

    _save_paths_config(**{config_key: picked})
    if config_key == "ue_project_dir":
        UE_PROJECT_DIR = picked
    else:
        SIFU_DIR = picked
    print(f" 已更新路径: {picked}")
    return picked, None


_UE4_CMD_CANDIDATES = (
    Path(r"E:\ue\UE_4.26\Engine\Binaries\Win64\UE4Editor-Cmd.exe"),
    Path(r"D:\UE_4.26\Engine\Binaries\Win64\UE4Editor-Cmd.exe"),
)


def _ue4_cmd_exe() -> Path | None:
    for candidate in _UE4_CMD_CANDIDATES:
        if candidate.is_file():
            return candidate
    return None


def cook_windows_no_editor(ue_project_dir: Path | str = ""):
    """Cook 工程 WindowsNoEditor（覆盖 Saved/Cooked）。打包前必须先 Cook。"""
    ue, err = _resolve_path(
        "ue_project_dir",
        "选择 UE 项目文件夹",
        "未选择 UE 项目文件夹",
        override=ue_project_dir,
    )
    if err:
        return {"status": "error", "message": err}
    cmd_exe = _ue4_cmd_exe()
    if not cmd_exe:
        return {"status": "error", "message": "找不到 UE4Editor-Cmd.exe"}
    uprojects = list(Path(ue).glob("*.uproject"))
    if not uprojects:
        return {"status": "error", "message": f"工程目录没有 .uproject: {ue}"}
    cmd = [
        str(cmd_exe),
        str(uprojects[0]),
        "-run=Cook",
        "-TargetPlatform=WindowsNoEditor",
        "-unattended",
        "-utf8output",
        "-stdout",
    ]
    print("执行 Cook:", " ".join(cmd))
    result = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    tail = (result.stdout or "")[-2000:]
    if result.returncode != 0:
        return {"status": "error", "message": f"Cook 失败 returncode={result.returncode}", "log": tail}
    return {"status": "success", "uproject": str(uprojects[0]), "log": tail}


def finish_sifu_mod(fbx_path: str = ""):
    """FBX 导入 UE、绑定 T_slot BaseColor、Cook、打 PAK 到 ~mods。游戏占用 pak 时复制会失败。"""
    if not fbx_path:
        return {"status": "error", "message": "需要 fbx_path"}
    from ptools.ue_skill.fbx_total import import_fbx_and_create_material_instances
    from ptools.ue_skill.ue_api import send_python_code_request

    imported = import_fbx_and_create_material_instances(fbx_path)
    saved = send_python_code_request(
        "import unreal\n"
        "unreal.EditorAssetLibrary.save_directory('/Game/Characters', only_if_is_dirty=False, recursive=True)\n"
        "unreal.EditorLoadingAndSavingUtils.save_dirty_packages(True, True)\n"
        "result = 'saved'\n"
    )
    cooked = cook_windows_no_editor()
    if cooked.get("status") != "success":
        return {"status": "error", "stage": "cook", "import": imported, "save": saved, "cook": cooked}
    packed = build_sifu_mod()
    return {
        "status": packed.get("status", "error"),
        "import": imported,
        "save": saved,
        "cook": cooked,
        "pak": packed,
    }


def build_sifu_mod(ue_project_dir: Path | str = "", sifu_dir: Path | str = ""):
    """
    执行 Sifu MOD 构建流程。
    路径优先从 file_ops_paths.json 读取；没有或不存在则弹窗选择并写回 JSON。
    """
    ue, err = _resolve_path(
        "ue_project_dir",
        "选择 UE 项目文件夹（如 E:/blender/ue4）",
        "未选择 UE 项目文件夹",
        override=ue_project_dir,
    )
    if err:
        return {"status": "error", "message": err}

    sifu, err = _resolve_path(
        "sifu_dir",
        "选择 Sifu 游戏目录（或 Content/Paks/~mods）",
        "未选择 Sifu 目录",
        override=sifu_dir,
    )
    if err:
        return {"status": "error", "message": err}

    ue_project_dir = ue
    sifu_dir = sifu

    char_dir = _resolve_characters_dir(ue_project_dir)
    target_mod_dir = _resolve_mod_dir(sifu_dir)
    source_sig_path = _resolve_paks_dir(sifu_dir) / "pakchunk0-WindowsNoEditor.sig"

    # ================ 第一步：删除 Characters 中的 _Shared 和 Skeleton ================
    if not char_dir.exists():
        print(" 错误：Characters 目录不存在！")
        print(f"  {char_dir}")
        return {"status": "error", "message": f"Characters 目录不存在: {char_dir}"}

    if (char_dir / "_Shared").exists():
        shutil.rmtree(char_dir / "_Shared")
        print(" 已删除 _Shared 文件夹")

    if os.environ.get("SIFU_KEEP_SKELETON") == "1":
        print(" 保留 Skeleton 文件夹（这次骨架要进包）")
    elif (char_dir / "Skeleton").exists():
        shutil.rmtree(char_dir / "Skeleton")
        print(" 已删除 Skeleton 文件夹")

    print()

    # ================ 第二步：复制到临时目录（用于 UnrealPak 打包） ================
    work_dir = Path(tempfile.mkdtemp(prefix="sifu_mod_"))
    pak_folder = work_dir / _PAK_CHUNK_NAME
    target_char_dir = pak_folder / "Sifu" / "Content" / "Characters"

    print(f" 临时工作目录: {work_dir}")

    if target_char_dir.exists():
        shutil.rmtree(target_char_dir)
        print(" 已删除旧的临时 Characters 文件夹")

    print("正在复制 Characters 到临时目录...")
    try:
        shutil.copytree(char_dir, target_char_dir)
        print(" Characters 复制成功")
    except Exception as e:
        print(f" 复制失败：{e}")
        return {"status": "error", "message": f"复制失败: {e}"}

    print()

    # ================ 第三步：调用 UnrealPak 打包生成 .pak 文件 ================
    unreal_pak_exe = _UNREAL_PAK_EXE
    filelist_path = work_dir / "filelist.txt"

    if not unreal_pak_exe.exists():
        print(" 错误：UnrealPak.exe 不存在！")
        print(f"  {unreal_pak_exe}")
        return {"status": "error", "message": f"UnrealPak.exe 不存在: {unreal_pak_exe}"}

    pak_file = Path(f"{pak_folder}.pak")
    if pak_file.exists():
        print(f"正在删除已存在的 .pak 文件: {pak_file}")
        pak_file.unlink()
        print(" 已删除旧的 .pak 文件")

    print("正在创建文件列表...")
    try:
        with open(filelist_path, "w", encoding="utf-8") as f:
            f.write(f'"{pak_folder}\\*.*" "..\\..\\..\\Characters"')
        print(" 文件列表创建成功")
    except Exception as e:
        print(f" 创建文件列表失败：{e}")
        return {"status": "error", "message": f"创建文件列表失败: {e}"}

    print("正在调用 UnrealPak 打包...")
    try:
        cmd = f'"{unreal_pak_exe}" "{pak_file}" -create="{filelist_path}" -compress'
        print(f"执行命令: {cmd}")

        result = subprocess.run(
            cmd,
            shell=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="gbk",
            errors="replace",
        )

        if result.returncode != 0:
            print(f" 打包警告！返回码: {result.returncode}")
            print(f"错误信息: {result.stderr}")
            print(f"输出信息: {result.stdout}")
        else:
            print(" 打包成功！")
            try:
                print(result.stdout)
            except Exception:
                print("(输出包含无法显示的字符)")
    except Exception as e:
        print(f" 打包过程中出现错误：{e}")
        import traceback

        error_detail = traceback.format_exc()
        print(f"详细错误: {error_detail}")
        return {"status": "error", "message": f"打包过程中出现错误: {e}", "detail": error_detail}

    if not pak_file.exists():
        print(" 打包失败：未生成 .pak 文件！")
        return {"status": "error", "message": "打包失败：未生成 .pak 文件"}

    print(" .pak 文件已生成：")
    print(f"  {pak_file}")
    print()

    # ================ 第四步：将 .pak 文件复制到游戏 MOD 目录 ================
    target_pak = target_mod_dir / f"{_PAK_CHUNK_NAME}.pak"

    target_mod_dir.mkdir(parents=True, exist_ok=True)
    print(" MOD 目录已准备：")
    print(f"  {target_mod_dir}")

    try:
        shutil.copy2(pak_file, target_pak)
        print(" 已替换 MOD 文件到：")
        print(f"  {target_pak}")
    except Exception as e:
        print(f" 复制 MOD 文件失败：{e}")
        return {"status": "error", "message": f"复制 MOD 文件失败: {e}"}

    # ================ 第五步：处理签名文件 ================
    sig_filename = f"{_PAK_CHUNK_NAME}.sig"
    target_sig_path = target_mod_dir / sig_filename

    if not target_sig_path.exists():
        if source_sig_path.exists():
            try:
                shutil.copy2(source_sig_path, target_sig_path)
                print(" 已复制签名文件到：")
                print(f"  {target_sig_path}")
            except Exception as e:
                print(f" 复制签名文件失败：{e}")
        else:
            print(f" 源签名文件不存在：{source_sig_path}")
    else:
        print(f" 签名文件已存在：{target_sig_path}")

    try:
        shutil.rmtree(work_dir)
        print(f" 已清理临时目录: {work_dir}")
    except Exception as e:
        print(f" 清理临时目录失败（可手动删除）: {e}")

    return {
        "status": "success",
        "result": "MOD build completed",
        "pak_file": str(target_pak),
    }


if __name__ == "__main__":
    build_sifu_mod()
