"""Stable GitHub releases for the Windows portable edition (no external installer)."""
from dataclasses import dataclass
import hashlib
import json
import ntpath
import os
from pathlib import Path, PureWindowsPath
import re
import shutil
import stat
import subprocess
import tempfile
from urllib.request import Request, urlopen
import zipfile


BUILD_TAG = 'v1.0-build.2'
REPO = 'Lucian-Eav/OpticsLab'
API = f'https://api.github.com/repos/{REPO}/releases/latest'
MAX_PACKAGE = 400 * 1024**2
REQUIRED = {'OpticsLab.exe', '_internal/base_library.zip', '_internal/PyQt5/Qt5/plugins/platforms/qwindows.dll'}


def _reserved(part):
    return ntpath.isreserved(part) if hasattr(ntpath, 'isreserved') else PureWindowsPath(part).is_reserved()


@dataclass(frozen=True)
class Release:
    tag: str
    url: str
    size: int
    digest: str


def _version(tag):
    if tag == 'v1.0-optics-workbenches':
        return (1, 0, 0, 0)
    match = re.fullmatch(r'v(\d{1,6})\.(\d{1,6})(?:\.(\d{1,6}))?(?:-build\.(\d{1,9}))?', tag)
    if not match:
        raise ValueError('发布标签不符合桌面更新格式。')
    return tuple(int(v or 0) for v in match.groups())


def offer(meta, current=BUILD_TAG):
    if meta.get('draft') or meta.get('prerelease'):
        return None
    tag = meta['tag_name']
    if _version(tag) <= _version(current):
        return None
    name = f'OpticsLab-{tag}-Windows-x64.zip'
    url = f'https://github.com/{REPO}/releases/download/{tag}/{name}'
    matches = [a for a in meta['assets'] if a['name'] == name]
    if len(matches) != 1:
        raise ValueError('新版尚未附上 Windows 更新包。')
    asset = matches[0]
    digest = asset.get('digest') or ''
    if (asset.get('browser_download_url') != url or not re.fullmatch('sha256:[0-9a-f]{64}', digest)
            or not 0 < asset['size'] <= MAX_PACKAGE):
        raise ValueError('更新包的来源、大小或校验信息无效。')
    return Release(tag, url, asset['size'], digest[7:])


def _open(url):
    return urlopen(Request(url, headers={'User-Agent': 'OpticsLab-Updater', 'Accept-Encoding': 'identity'}), timeout=18)


def check():
    with _open(API) as response:
        return offer(json.loads(response.read(512 * 1024)))


def _unpack(package, target):
    with zipfile.ZipFile(package) as archive:
        entries = archive.infolist()
        if len(entries) > 12000 or sum(i.file_size for i in entries) > 1500 * 1024**2:
            raise ValueError('更新包解压大小超出限制。')
        files = set()
        for item in entries:
            name = item.filename.rstrip('/')
            parts = name.split('/')
            if (any(p in ('', '.', '..') or p.endswith((' ', '.')) or _reserved(p)
                    or re.search(r'[\\:<>"|?*\x00-\x1f]', p) for p in parts)
                    or not (parts[0] == '_internal' or name == 'OpticsLab.exe')
                    or stat.S_ISLNK(item.external_attr >> 16)):
                raise ValueError('更新包包含不属于程序的文件。')
            if item.is_dir():
                continue
            if name.casefold() in files:
                raise ValueError('更新包文件名重复。')
            files.add(name.casefold())
            out = target.joinpath(*parts)
            out.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(item) as src, out.open('xb') as dst:
                shutil.copyfileobj(src, dst)
        if not all((target / n).is_file() for n in REQUIRED):
            raise ValueError('更新包缺少程序或运行库。')


def discard(stage):
    stage = Path(stage)
    # Refuse to clean a linked tree or anything except our direct staging dir.
    if stage.resolve() != stage.absolute() or not re.fullmatch(r'\.optics-update-[a-zA-Z0-9_\-]+', stage.name):
        raise ValueError('更新暂存目录不正确。')
    shutil.rmtree(stage)


def prepare(install, release, opener=_open, progress=lambda n: None):
    install = Path(install).resolve(strict=True)
    stage = Path(tempfile.mkdtemp(prefix='.optics-update-', dir=install))
    try:
        package = stage / 'download.zip'
        size, digest = 0, hashlib.sha256()
        with opener(release.url) as src, package.open('xb') as dst:
            while chunk := src.read(1024**2):
                size += len(chunk)
                if size > release.size:
                    raise ValueError('更新包长度超过发布记录。')
                digest.update(chunk)
                dst.write(chunk)
                progress(size * 100 // release.size)
        if size != release.size or digest.hexdigest() != release.digest:
            raise ValueError('更新包下载不完整或 SHA-256 校验失败，请重试。')
        _unpack(package, stage/'new')
        package.unlink()
        return stage
    except BaseException:
        discard(stage)
        raise


def handoff(stage, parent_pid, *, environment=None):
    stage = Path(stage).resolve(strict=True)
    if not re.fullmatch(r'\.optics-update-[\w-]+', stage.name) or not (stage.parent/'OpticsLab.exe').is_file():
        raise ValueError('无法定位更新目录。')
    powershell = Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'
    script = (Path(__file__).parent/'assets'/'apply_update.ps1').read_text(encoding='utf8')
    env = dict(environment or os.environ, OPTICSLAB_UPDATE_STAGE=str(stage), OPTICSLAB_PARENT_PID=str(parent_pid),
               PYINSTALLER_RESET_ENVIRONMENT='1')
    return subprocess.Popen([str(powershell), '-NoProfile', '-NonInteractive', '-Command', script],
                            cwd=stage.parent, env=env, creationflags=subprocess.CREATE_NO_WINDOW,
                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
