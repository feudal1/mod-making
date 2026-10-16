"""Drive Crowbar's GUI to decompile the four models needed for the Nick port."""
import sys
import time
from pathlib import Path

from pywinauto import Application

EXE = r"C:\modemake\tools\Crowbar_0.74\Crowbar.exe"
JOBS = [
    (r"C:\modemake\l4d2_nick\misaki\models\survivors\survivor_namvet.mdl",
     r"C:\modemake\l4d2_nick\misaki_decompile"),
    (r"C:\modemake\l4d2_nick\misaki\models\weapons\arms\v_arms_bill.mdl",
     r"C:\modemake\l4d2_nick\misaki_decompile_arms"),
    (r"C:\modemake\l4d2_nick\extract\models\survivors\survivor_gambler.mdl",
     r"C:\modemake\l4d2_nick\gambler_decompile"),
    (r"C:\modemake\l4d2_nick\extract\models\weapons\arms\v_arms_gambler_new.mdl",
     r"C:\modemake\l4d2_nick\gambler_decompile_arms"),
]


def connect():
    try:
        app = Application(backend="uia").connect(path=EXE, timeout=3)
    except Exception:
        Application(backend="uia").start(EXE)
        time.sleep(8)
        app = Application(backend="uia").connect(path=EXE, timeout=10)
    return app


def dismiss_popups(win):
    for _ in range(3):
        try:
            pop = win.app.top_window()
            if pop.handle != win.handle and pop.is_visible():
                title = pop.window_text()
                if title and title != "Crowbar":
                    print("popup:", title)
                    for label in ("确定", "OK", "是", "Yes", "关闭", "Close"):
                        try:
                            pop.child_window(title=label).click_input()
                            time.sleep(0.5)
                            break
                        except Exception:
                            continue
                    else:
                        pop.close()
            time.sleep(0.3)
        except Exception:
            break


def decompile_one(win, mdl, out, timeout=420):
    tab = win.child_window(auto_id="MainTabControl", control_type="Tab")
    tab.child_window(title="Decompile", control_type="TabItem").select()
    time.sleep(0.5)
    mdl_box = win.child_window(auto_id="MdlPathFileNameTextBox", control_type="Edit")
    out_box = win.child_window(auto_id="OutputPathTextBox", control_type="Edit")
    mdl_box.set_edit_text(mdl)
    out_box.set_edit_text(out)
    log_box = win.child_window(auto_id="DecompilerLogTextBox", control_type="Edit")
    Path(out).mkdir(parents=True, exist_ok=True)
    button = win.child_window(auto_id="DecompileButton", control_type="Button")
    button.click_input()
    time.sleep(3)
    last, stable = "", 0
    deadline = time.time() + timeout
    while time.time() < deadline:
        time.sleep(4)
        try:
            text = log_box.window_text()
        except Exception:
            continue
        tail = text[-4000:]
        if tail == last:
            stable += 1
        else:
            stable, last = 0, tail
        finished = tail.rstrip().splitlines()[-1:] if tail.strip() else []
        low = tail.lower()
        done = stable >= 2 and ("finished" in low or "done" in low or "error" in low or "fail" in low)
        enabled = False
        try:
            enabled = button.get_status() is not None or True
        except Exception:
            pass
        if done:
            break
    print("---- log tail ----")
    print(last[-1500:])
    return last


def main():
    only = sys.argv[1] if len(sys.argv) > 1 else None
    app = connect()
    win = app.top_window()
    win.set_focus()
    for mdl, out in JOBS:
        if only and only.lower() not in mdl.lower():
            continue
        if not Path(mdl).exists():
            print("MISSING", mdl)
            continue
        print("=== decompile", mdl)
        dismiss_popups(win)
        decompile_one(win, mdl, out)
        names = [p.name for p in Path(out).rglob("*") if p.is_file()][:12]
        print("OUT", out, len(list(Path(out).rglob('*'))), "files:", names)


if __name__ == "__main__":
    main()
