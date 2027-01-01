"""以本地项目插件目录为基线，校验并部署 Tactic Echo Forever 到游戏目录。

设计约束：
- 基线唯一来源为本地项目的 Tactic Echo Forever 目录（源码运行取仓库根，
  冻结 EXE 取打包内置目录），不访问 GitHub REST API，不受匿名限流影响；
- 按 git blob SHA-1 逐文件比对，不一致时提示、备份旧目录并同卷暂存原子替换；
- 部署前校验 TOC 声明完整性，支持进度回调（写入暂存/校验/备份/完成）。
"""
import hashlib
import os
import shutil
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

PLUGIN_DIR = 'Tactic Echo Forever'
TOC_NAME = 'Tactic Echo Forever.toc'
VERSION_NAME = 'VERSION'
ADDONS_SUBDIR = Path('Interface') / 'AddOns'
MAX_FILE_BYTES = 4 * 1024 * 1024
MAX_BACKUPS = 5


@dataclass
class PluginSnapshot:
    commit: str
    files: dict = field(default_factory=dict)
    version: str = ''


@dataclass
class PluginDiff:
    equal: bool
    missing: list = field(default_factory=list)
    changed: list = field(default_factory=list)
    extra: list = field(default_factory=list)
    total: int = 0
    target_dir: str = ''

    def summary(self):
        return (f'缺失 {len(self.missing)} 个、内容不一致 {len(self.changed)} 个、'
                f'多余 {len(self.extra)} 个（共 {self.total} 个文件）')


def git_blob_sha1(data):
    return hashlib.sha1(b'blob ' + str(len(data)).encode('ascii') + b'\0' + data).hexdigest()


def addons_dir(game_root):
    return Path(game_root) / ADDONS_SUBDIR


def plugin_target(game_root):
    return addons_dir(game_root) / PLUGIN_DIR


def _safe_name(name):
    if not name or name in ('.', '..') or '/' in name or '\\' in name or ':' in name or '\0' in name:
        raise ValueError('插件文件名称无效：' + repr(name))
    return name


def toc_files(toc_text):
    """返回 TOC 声明的文件名（跳过注释与空行，与部署校验脚本一致）。"""
    names = []
    for raw in toc_text.splitlines():
        line = raw.strip()
        if not line or line.startswith('#'):
            continue
        names.append(Path(line.replace('\\', '/')).name)
    return names


def local_plugin_dir():
    """本地项目插件目录；冻结布局由 app_resources 指向内置资源目录。"""
    from app_resources import resource_path
    return resource_path(PLUGIN_DIR)


def local_plugin_snapshot(source_dir=None):
    """读取本地项目插件目录全部顶层文件，生成带内容摘要的快照。"""
    source = Path(source_dir) if source_dir else local_plugin_dir()
    if not source.is_dir():
        raise RuntimeError('未找到本地项目插件目录：' + str(source))
    files = {}
    for path in sorted(source.iterdir()):
        if not path.is_file() or path.name.startswith('.'):
            continue
        name = _safe_name(path.name)
        data = path.read_bytes()
        if len(data) > MAX_FILE_BYTES:
            raise RuntimeError('本地插件文件超出大小上限：' + name)
        files[name] = data
    if TOC_NAME not in files:
        raise RuntimeError('本地项目插件目录缺少 TOC 文件：' + str(source))
    toc = files[TOC_NAME].decode('utf-8-sig', errors='replace')
    missing = [name for name in toc_files(toc) if name not in files]
    if missing:
        raise RuntimeError('本地 TOC 声明的文件缺失：' + '、'.join(missing))
    digest = hashlib.sha1()
    for name in sorted(files):
        digest.update(name.encode('utf-8') + b'\0' + git_blob_sha1(files[name]).encode('ascii') + b'\n')
    version = files.get(VERSION_NAME, b'').decode('utf-8', errors='replace').strip()
    return PluginSnapshot(commit=digest.hexdigest(), files=files, version=version)


def _compare_hashes(expected, target_dir):
    target = Path(target_dir)
    diff = PluginDiff(equal=False, total=len(expected), target_dir=str(target))
    if not target.is_dir():
        diff.missing = sorted(expected)
        return diff
    local = {}
    for path in target.rglob('*'):
        if path.is_file():
            local[path.relative_to(target).as_posix()] = git_blob_sha1(path.read_bytes())
    for name, sha in expected.items():
        if name not in local:
            diff.missing.append(name)
        elif local[name] != sha:
            diff.changed.append(name)
    for name in local:
        if name not in expected:
            diff.extra.append(name)
    diff.missing.sort()
    diff.changed.sort()
    diff.extra.sort()
    diff.equal = not (diff.missing or diff.changed or diff.extra)
    return diff


def compare_plugin(snapshot, target_dir):
    """按文件内容比对本地插件目录与游戏端目标目录。"""
    return _compare_hashes({name: git_blob_sha1(data) for name, data in snapshot.files.items()}, target_dir)


def _report(progress, done, total, stage, detail=''):
    """向可选进度回调上报 (已完成, 总数, 阶段, 详情)，回调异常不影响部署。"""
    if progress is None:
        return
    try:
        progress(done, total, stage, detail)
    except Exception:
        pass


def _prune_backups(backup_root):
    backups = sorted((p for p in backup_root.iterdir() if p.is_dir()), key=lambda p: p.name)
    for old in backups[:-MAX_BACKUPS]:
        shutil.rmtree(old, ignore_errors=True)


def deploy_plugin(snapshot, target_dir, backup_root=None, progress=None):
    """备份现有目录并原子替换目标插件目录。返回部署摘要。"""
    target = Path(target_dir)
    if target.name != PLUGIN_DIR:
        raise ValueError('部署目标目录名必须为：' + PLUGIN_DIR)
    parent = target.parent
    parent.mkdir(parents=True, exist_ok=True)
    stage = parent / f'.{PLUGIN_DIR}.staging-{os.getpid()}'
    old = parent / f'.{PLUGIN_DIR}.old-{os.getpid()}'
    if stage.exists() or old.exists():
        raise RuntimeError('检测到未完成的部署暂存目录，已阻止重复部署：' + str(parent))
    total = len(snapshot.files) * 2 + 2
    done = 0
    _report(progress, done, total, '写入暂存', '准备写入插件文件')
    backup = None
    try:
        stage.mkdir()
        for name, data in snapshot.files.items():
            _safe_name(name)
            (stage / name).write_bytes(data)
            done += 1
            _report(progress, done, total, '写入暂存', name)
        for name, data in snapshot.files.items():
            if (stage / name).read_bytes() != data:
                raise RuntimeError('部署暂存文件校验失败：' + name)
            done += 1
            _report(progress, done, total, '校验暂存', name)
        if target.is_dir() and backup_root is not None:
            _report(progress, done, total, '备份旧版', '正在备份现有插件目录')
            root = Path(backup_root)
            root.mkdir(parents=True, exist_ok=True)
            stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
            backup = root / f'{PLUGIN_DIR}-{stamp}-{snapshot.commit[:7]}'
            shutil.copytree(target, backup)
            _prune_backups(root)
        done += 1
        _report(progress, done, total, '备份旧版',
                '旧版备份完成' if backup else '无旧版需要备份')
        if target.exists():
            os.rename(target, old)
        try:
            os.rename(stage, target)
        except OSError:
            if old.exists():
                os.rename(old, target)
            raise
        if old.exists():
            shutil.rmtree(old, ignore_errors=True)
        done += 1
        _report(progress, total, total, '完成', '插件已替换')
        return {'deployed': True, 'target': str(target), 'files': len(snapshot.files),
                'commit': snapshot.commit, 'backup': str(backup) if backup else None}
    finally:
        if stage.exists():
            shutil.rmtree(stage, ignore_errors=True)
        if old.exists():
            shutil.rmtree(old, ignore_errors=True)
