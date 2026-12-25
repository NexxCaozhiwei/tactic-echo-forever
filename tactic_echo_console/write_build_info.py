"""构建期生成随产物分发的 build_info.json（OBS-03）。

只在打包阶段运行，不参与产品运行逻辑。写一个 sidecar JSON 到 EXE 同目录，
包含 commit、版本、构建时间、产物路径与 SHA256 等，供冻结程序运行时只读回溯。
"""
import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
import subprocess

UNKNOWN = '未知（构建信息未注入；冻结程序不含源码仓库）'


def _git_head(root):
    try:
        return subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=root, capture_output=True,
                              text=True, timeout=3, check=True).stdout.strip() or UNKNOWN
    except (OSError, subprocess.SubprocessError):
        return UNKNOWN


def _sha256(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def _read_version(path):
    try:
        return Path(path).read_text(encoding='utf-8').strip() or UNKNOWN
    except OSError:
        return UNKNOWN


def build_payload(repo, exe, version_file, product='Tactic Echo Console', capture_backend='wgc'):
    repo = Path(repo).resolve()
    exe = Path(exe).resolve()
    version_file = Path(version_file)
    if not version_file.is_absolute():
        version_file = repo / version_file
    try:
        artifact_path = exe.relative_to(repo).as_posix()
    except ValueError:
        artifact_path = str(exe)
    return {
        'product': product,
        'version': _read_version(version_file),
        'commit': _git_head(repo),
        'build_time_utc': datetime.now(timezone.utc).isoformat(timespec='seconds'),
        'artifact_path': artifact_path,
        'artifact_sha256': _sha256(exe),
        'protocol': 'Format 10',
        'schema': 'diagnostics-bundle-v1',
        'capture_backend': capture_backend,
        'game_build': UNKNOWN,
    }


def write_build_info(repo, exe, version_file, product='Tactic Echo Console', capture_backend='wgc'):
    payload = build_payload(repo, exe, version_file, product, capture_backend)
    destination = Path(exe).resolve().parent / 'build_info.json'
    destination.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
    return destination, payload


def main():
    parser = argparse.ArgumentParser(description='生成随产物分发的构建期版本信息')
    parser.add_argument('--repo', required=True)
    parser.add_argument('--exe', required=True)
    parser.add_argument('--version-file', required=True)
    parser.add_argument('--product', default='Tactic Echo Console')
    parser.add_argument('--capture-backend', default='wgc')
    args = parser.parse_args()
    destination, _ = write_build_info(args.repo, args.exe, args.version_file, args.product, args.capture_backend)
    print(f'构建信息已写入：{destination}')


if __name__ == '__main__':
    main()
