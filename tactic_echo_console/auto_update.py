"""Tactic Echo Console 源码启动模式的远端同步与重启信标。

设计约束：
- 只做快进同步（git fetch + merge --ff-only），绝不覆盖用户本地未提交改动；
- 冻结 EXE 无 .git 目录时明确降级为「无源码仓库」，不尝试写入或替换程序文件；
- 重启由启动器读取信标完成，避免在运行中替换正在加载的 Python 模块。
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_REMOTE = 'origin'
DEFAULT_BRANCH = 'main'
RESTART_REQUEST_NAME = 'auto-update-restart.json'
STATUS_NAME = 'auto-update-status.json'
GIT_TIMEOUT = 20
FETCH_TIMEOUT = 120
NETWORK_COMMANDS = frozenset(('fetch', 'ls-remote', 'clone'))
PROXY_VARS = ('HTTPS_PROXY', 'HTTP_PROXY', 'https_proxy', 'http_proxy', 'ALL_PROXY', 'all_proxy')


def _git_channels(*args):
    """网络命令的通道回退：先继承环境，代理失效时再直连。

    会话级临时代理（IDE/工具注入）常指向不可用的本地端口；只试单一
    通道会把网络波动暴露成同步失败。无代理环境只跑一次，不额外增加等待。
    """
    if not args or args[0] not in NETWORK_COMMANDS:
        return [('默认', [shutil.which('git') or 'git', *args], None)]
    direct_env = dict(os.environ)
    for key in PROXY_VARS:
        direct_env.pop(key, None)
    exe = shutil.which('git') or 'git'
    if direct_env == dict(os.environ):
        return [('默认', [exe, *args], None)]
    return [('环境代理', [exe, *args], None),
            ('直连', [exe, '-c', 'http.proxy=', *args], direct_env)]


def _git(repo_root, *args, timeout=GIT_TIMEOUT):
    # pythonw.exe 无控制台；不抑制新建控制台会让每次 git 调用弹出一个 cmd 窗口。
    flags = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
    channels = _git_channels(*args)
    if len(channels) > 1:
        timeout = min(timeout, 15)
    first_error = None
    for _label, command, env in channels:
        try:
            result = subprocess.run(command, cwd=str(repo_root), env=env, capture_output=True,
                                    text=True, encoding='utf-8', errors='replace',
                                    timeout=timeout, check=False, creationflags=flags)
        except (OSError, subprocess.TimeoutExpired) as exc:
            if first_error is None:
                first_error = f'{type(exc).__name__}: {exc}'
            continue
        if result.returncode == 0:
            return result, None
        detail = result.stderr.strip() or f'git 退出码 {result.returncode}'
        if first_error is None:
            first_error = detail
    return None, first_error


def local_status(repo_root):
    """返回本地 git 状态；非源码仓库时 is_repo=False。"""
    root = Path(repo_root)
    result, error = _git(root, 'rev-parse', '--is-inside-work-tree')
    if error or result is None or result.returncode != 0 or result.stdout.strip() != 'true':
        return {'is_repo': False, 'head': '', 'branch': '', 'dirty': False, 'remote_url': ''}
    top_result, _ = _git(root, 'rev-parse', '--show-toplevel')
    top = top_result.stdout.strip() if top_result and top_result.returncode == 0 else ''
    head_result, _ = _git(root, 'rev-parse', 'HEAD')
    branch_result, _ = _git(root, 'rev-parse', '--abbrev-ref', 'HEAD')
    status_result, _ = _git(root, 'status', '--porcelain')
    remote_result, _ = _git(root, 'config', '--get', f'remote.{DEFAULT_REMOTE}.url')
    return {
        'is_repo': True,
        'top': top,
        'head': head_result.stdout.strip() if head_result and head_result.returncode == 0 else '',
        'branch': branch_result.stdout.strip() if branch_result and branch_result.returncode == 0 else '',
        'dirty': bool(status_result.stdout.strip()) if status_result and status_result.returncode == 0 else False,
        'remote_url': remote_result.stdout.strip() if remote_result and remote_result.returncode == 0 else '',
    }


def remote_head(repo_root, branch=DEFAULT_BRANCH, remote=DEFAULT_REMOTE):
    """只读取远端分支 HEAD，不改动本地。返回 (sha, error)。"""
    result, error = _git(repo_root, 'ls-remote', remote, f'refs/heads/{branch}', timeout=GIT_TIMEOUT)
    if error:
        return '', error
    if result.returncode != 0:
        return '', result.stderr.strip() or f'git ls-remote 退出码 {result.returncode}'
    lines = [line.split()[0] for line in result.stdout.splitlines() if line.strip()]
    if not lines:
        return '', f'远端不存在分支 {branch}'
    return lines[0], None


def _is_network_error(text):
    lowered = (text or '').lower()
    return any(token in lowered for token in (
        'could not resolve host', 'failed to connect', 'timed out', 'connection refused',
        'unable to access', 'network is unreachable', 'ssl', 'early eof', 'could not read from remote',
    ))


def _write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=path.name + '.', suffix='.tmp', dir=str(path.parent))
    try:
        with os.fdopen(fd, 'w', encoding='utf-8', newline='\n') as stream:
            json.dump(value, stream, ensure_ascii=False, separators=(',', ':'), allow_nan=False)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            try:
                os.unlink(name)
            except OSError:
                pass


def status_path(data_root):
    return Path(data_root) / 'logs' / STATUS_NAME


def restart_request_path(data_root):
    return Path(data_root) / RESTART_REQUEST_NAME


def write_restart_request(data_root, info=None):
    payload = dict(info or {})
    payload['created_at_utc'] = datetime.now(timezone.utc).isoformat()
    _write_json(restart_request_path(data_root), payload)


def read_restart_request(data_root):
    path = restart_request_path(data_root)
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
        return data if isinstance(data, dict) else None
    except (OSError, ValueError, UnicodeError):
        return None


def consume_restart_request(data_root):
    """读取并清除重启信标，确保不会无限重启。"""
    path = restart_request_path(data_root)
    data = read_restart_request(data_root)
    try:
        path.unlink()
    except OSError:
        pass
    return data


def read_last_status(data_root):
    path = status_path(data_root)
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
        return data if isinstance(data, dict) else None
    except (OSError, ValueError, UnicodeError):
        return None


def startup_sync(repo_root, data_root, *, enabled=True, branch=DEFAULT_BRANCH,
                 remote=DEFAULT_REMOTE, fetch_timeout=FETCH_TIMEOUT):
    """启动同步包装：记录总耗时与完成时间到状态文件，便于诊断启动等待。

    实际同步逻辑见 _startup_sync_impl；两次写入保证最终文件含耗时字段。
    """
    started = time.monotonic()
    result = _startup_sync_impl(repo_root, data_root, enabled=enabled, branch=branch,
                                remote=remote, fetch_timeout=fetch_timeout)
    result['duration_seconds'] = round(time.monotonic() - started, 1)
    result['finished_at_utc'] = datetime.now(timezone.utc).isoformat()
    _write_json(status_path(data_root), result)
    return result


def _startup_sync_impl(repo_root, data_root, *, enabled=True, branch=DEFAULT_BRANCH,
                 remote=DEFAULT_REMOTE, fetch_timeout=FETCH_TIMEOUT):
    """启动时与远端 GitHub 对比；有更新且可安全快进时同步并请求重启。

    返回结构：{status, message, updated, restart, from_commit, to_commit, branch}
    status 取值：disabled / no_repo / up_to_date / updated / dirty / branch_mismatch /
                diverged / offline / error
    """
    result = {'status': 'disabled', 'message': '自动更新已关闭', 'updated': False,
              'restart': False, 'from_commit': '', 'to_commit': '', 'branch': branch}
    if not enabled:
        _write_json(status_path(data_root), result)
        return result
    if getattr(sys, 'frozen', False):
        result.update(status='no_repo', message='冻结程序不含源码仓库，已跳过源码同步')
        _write_json(status_path(data_root), result)
        return result
    state = local_status(repo_root)
    if not state['is_repo'] or not state['remote_url']:
        result.update(status='no_repo', message='当前为冻结/非 Git 布局，已跳过源码同步')
        _write_json(status_path(data_root), result)
        return result
    result['from_commit'] = state['head']
    if state['branch'] != branch:
        result.update(status='branch_mismatch',
                      message=f'当前分支 {state["branch"]} 与同步分支 {branch} 不同，已跳过自动同步')
        _write_json(status_path(data_root), result)
        return result
    fetch, error = _git(repo_root, 'fetch', remote, branch, timeout=fetch_timeout)
    if error or fetch is None or fetch.returncode != 0:
        detail = error or (fetch.stderr.strip() if fetch else '未知错误')
        result.update(status='offline' if _is_network_error(detail) else 'error',
                      message=('远端网络暂不可达，稍后重试：' if _is_network_error(detail) else '远端同步失败：')
                      + detail[:400])
        _write_json(status_path(data_root), result)
        return result
    fetch_head, error = _git(repo_root, 'rev-parse', 'FETCH_HEAD')
    if error or fetch_head is None or fetch_head.returncode != 0:
        result.update(status='error', message='无法读取远端提交：' + str(error or 'FETCH_HEAD 无效'))
        _write_json(status_path(data_root), result)
        return result
    target = fetch_head.stdout.strip()
    result['to_commit'] = target
    if not target or target == state['head']:
        result.update(status='up_to_date', message='已与远端 GitHub 最新源码一致')
        _write_json(status_path(data_root), result)
        return result
    if state['dirty']:
        result.update(status='dirty',
                      message='远端有更新，但本地存在未提交修改；已下载远端提交，跳过合并以免覆盖本地改动')
        _write_json(status_path(data_root), result)
        return result
    merged, error = _git(repo_root, 'merge', '--ff-only', 'FETCH_HEAD', timeout=60)
    if error or merged is None or merged.returncode != 0:
        detail = error or (merged.stderr.strip() if merged else '未知错误')
        if 'not possible to fast-forward' in detail.lower() or 'divergent' in detail.lower():
            result.update(status='diverged', message='本地与远端提交已分叉，未执行自动合并，请手动处理')
        else:
            result.update(status='error', message='合并远端更新失败：' + detail[:400])
        _write_json(status_path(data_root), result)
        return result
    after = local_status(repo_root)['head']
    if after == target and after != state['head']:
        result.update(status='updated', updated=True, restart=True,
                      message=f'已同步远端更新 {state["head"][:7]} → {after[:7]}，即将重新启动 TEC')
    else:
        result.update(status='up_to_date', message='已与远端 GitHub 最新源码一致')
    _write_json(status_path(data_root), result)
    return result
