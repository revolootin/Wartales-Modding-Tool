"""Wartales Modding Tool: starts the window.

python main.py [--game "C:\\...\\Wartales"]

The game folder is found from the command line, then from the Steam libraries, then next to the tool.
"""
import ctypes
import json
import os
import pathlib
import re
import sys
import winreg

HERE = sys._MEIPASS if getattr(sys, 'frozen', False) else os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, 'core'))
sys.path.append(os.path.join(HERE, '..', 'chareditor', 'core'))     # gamedata.py; inside the exe it is already there

import webview  # noqa: E402

import api  # noqa: E402
import oneapp  # noqa: E402


def steam_libraries():
    roots = [r'C:\Program Files (x86)\Steam', r'C:\Program Files\Steam']
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r'Software\Valve\Steam') as k:
            roots.insert(0, os.path.normpath(winreg.QueryValueEx(k, 'SteamPath')[0]))
    except OSError:
        pass
    out = []
    for root in roots:
        out.append(root)
        try:
            with open(os.path.join(root, 'steamapps', 'libraryfolders.vdf'), encoding='utf-8', errors='replace') as f:
                out += [p.replace('\\\\', '\\') for p in re.findall(r'"path"\s+"([^"]+)"', f.read())]
        except OSError:
            pass
    return out


def find_game():
    args = sys.argv[1:]
    if '--game' in args:
        return args[args.index('--game') + 1]
    for lib in steam_libraries():
        p = os.path.join(lib, 'steamapps', 'common', 'Wartales')
        if os.path.isfile(os.path.join(p, 'res.pak')):
            return p
    exe_dir = os.path.dirname(sys.executable if getattr(sys, 'frozen', False) else os.path.abspath(__file__))
    for p in (exe_dir, os.path.dirname(exe_dir), os.path.dirname(os.path.dirname(exe_dir))):
        if os.path.isfile(os.path.join(p, 'res.pak')):
            return p
    return exe_dir


def main():
    if not oneapp.only_one('WartalesModdingTool', 'Wartales Modding Tool'):
        return
    a = api.Api(find_game())
    # a file address: with a plain path pywebview would start a web server on a local port
    page = pathlib.Path(HERE, 'ui', 'index.html').as_uri()
    w = webview.create_window('Wartales Modding Tool', page, js_api=a,
                              width=1400, height=860, min_size=(1100, 680), background_color='#0E0E0F')
    w.events.loaded += lambda: catch_drops(w)
    w.events.closed += lambda: quit_now(a)            # every change is already saved in the mod
    webview.start(debug='--debug' in sys.argv, icon=os.path.join(HERE, 'ui', 'icon.ico'),
                  private_mode=False, storage_path=oneapp.window_folder('WartalesModdingTool'))
    quit_now(a)


def catch_drops(w):
    """A mod dropped on the window: only Python can see where the file is."""
    from webview.dom import DOMEventHandler

    def drop(e):
        files = (e.get('dataTransfer') or {}).get('files') or []
        p = files[0].get('pywebviewFullPath') if files else None
        if p:
            w.evaluate_js('dropped(%s)' % json.dumps(p))
    w.dom.document.events.drop += DOMEventHandler(drop, True, True)


def quit_now(a):
    """Ends the process. Something still being written holds the lock: wait for it to end, 60 s at most."""
    a._lock.acquire(timeout=60)
    # TerminateProcess, not os._exit: that waits ~2 s for WebView2 and .NET to shut down (measured in the Character Editor)
    try:
        from ctypes import wintypes
        k = ctypes.windll.kernel32
        k.GetCurrentProcess.restype = wintypes.HANDLE
        k.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
        k.TerminateProcess(k.GetCurrentProcess(), 0)
    finally:
        os._exit(0)


if __name__ == '__main__':
    main()
