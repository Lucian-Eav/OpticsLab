"""Create a native Windows shortcut to this copy of the portable app."""
import os
import sys
import subprocess
from pathlib import Path
from uuid import uuid4

from PyQt5.QtCore import QFile, QFileInfo, QStandardPaths


def _plain_target_link(link):
    # Shell Link header: without arguments or a custom icon the shell uses
    # icon 0 of the target EXE, including after replacing the executable.
    with link.open('rb') as stream:
        header = stream.read(76)
    return (len(header) == 76 and header[:4] == b'L\0\0\0'
            and not int.from_bytes(header[20:24], 'little') & 0x60
            and header[56:60] == bytes(4))


def offer_shortcut(settings, choose, create):
    key = 'desktopShortcutChoice'
    if settings.contains(key):
        return
    accepted = choose()
    if accepted:
        create()
    settings.setValue(key, 'created' if accepted else 'skipped')
    settings.sync()


def create_desktop_shortcut(existing_only=False):
    if sys.platform != 'win32':
        raise OSError('此功能仅适用于 Windows。')
    frozen = getattr(sys, 'frozen', False)
    target = Path(sys.executable)
    root = target.parent if frozen else Path(__file__).resolve().parents[1]
    if not frozen and target.with_name('pythonw.exe').is_file():
        target = target.with_name('pythonw.exe')
    arguments = '' if frozen else f'"{root / "OpticsLab.py"}"'
    folder = QStandardPaths.writableLocation(QStandardPaths.DesktopLocation)
    if not folder or not Path(folder).is_dir():
        raise OSError('找不到当前用户的桌面文件夹。')
    link = Path(folder) / 'OpticsLab.lnk'
    if existing_only and not link.exists():
        return None
    if link.exists():
        previous = Path(QFileInfo(str(link)).symLinkTarget())
        if previous != target and previous.name.lower() not in ('opticslab.exe', 'opticslab v1.0.exe'):
            if existing_only:
                return None
            raise OSError('桌面已存在其他程序的同名快捷方式，请先将它改名。')
        if existing_only and previous.parent != target.parent:
            return None
    temp = link.with_name(f'.OpticsLab-{uuid4().hex}.lnk')
    try:
        env = dict(os.environ, OL_LINK=str(temp), OL_TARGET=str(target), OL_ARGS=arguments,
                   OL_DIR=str(root), OL_ICON=str(Path(__file__).parent/'assets'/'opticslab-desktop.ico')+',0', OL_OLD=str(link))
        script = '''$ErrorActionPreference='Stop'
$ws=New-Object -ComObject WScript.Shell
if (Test-Path -LiteralPath $env:OL_OLD) {
    $old=$ws.CreateShortcut($env:OL_OLD)
    if ($old.TargetPath -eq $env:OL_TARGET -and $old.Arguments -ne $env:OL_ARGS) { throw 'Shortcut belongs to another application' }
}
$s=$ws.CreateShortcut($env:OL_LINK)
$s.TargetPath=$env:OL_TARGET
$s.Arguments=[string]$env:OL_ARGS
$s.WorkingDirectory=$env:OL_DIR
$s.IconLocation=$env:OL_ICON
$s.Save()'''
        proc = subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-Command',script],
                              env=env, capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
        if proc.returncode: raise OSError('Windows 未能保存桌面快捷方式：' + proc.stderr.decode(errors='replace'))
        os.replace(temp, link)
        import ctypes
        ctypes.windll.shell32.SHChangeNotify(0x2000, 0x5, str(link), None)  # UPDATEITEM / PATHW
    except OSError as exc:
        raise OSError(f'{exc}\n可右键 OpticsLab.exe，选择「显示更多选项 → 发送到 → 桌面快捷方式」。') from exc
    finally:
        temp.unlink(missing_ok=True)
    return link
