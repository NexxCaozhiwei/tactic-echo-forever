"""R2 构建期版本信息回归（OBS-03）：冻结 EXE 也能绑定 commit 与产物 SHA256。

纯离线：用临时目录伪造 EXE 与 sidecar，不依赖真实打包。
"""
import hashlib
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tactic_echo_console'))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tek_lab'))

import build_info as build_info_module
from build_info import build_info, empty_build_info, read_build_info, UNKNOWN
from write_build_info import build_payload, write_build_info


def _fake_repo(tmp_path):
    (tmp_path / 'VERSION').write_text('2.5.0\n', encoding='utf-8')
    return tmp_path


def test_build_payload_binds_commit_version_and_artifact_sha(tmp_path):
    repo = _fake_repo(tmp_path)
    exe = repo / 'Tactic Echo Console.exe'
    exe.write_bytes(b'fake-exe-content-for-hash')
    payload = build_payload(repo, exe, repo / 'VERSION')
    assert payload['version'] == '2.5.0'
    assert payload['product'] == 'Tactic Echo Console'
    assert payload['protocol'] == 'Format 10'
    assert payload['capture_backend'] == 'wgc'
    assert payload['artifact_sha256'] == hashlib.sha256(b'fake-exe-content-for-hash').hexdigest()
    assert payload['artifact_path'].endswith('Tactic Echo Console.exe')
    assert payload['commit']  # 源码仓库中可取；离线环境失败时回落 UNKNOWN 也非空
    assert payload['build_time_utc']


def test_write_build_info_places_sidecar_next_to_exe(tmp_path):
    repo = _fake_repo(tmp_path)
    exe = repo / 'Tactic Echo Console.exe'
    exe.write_bytes(b'exe')
    destination, payload = write_build_info(repo, exe, repo / 'VERSION')
    assert destination == exe.parent / 'build_info.json'
    data = json.loads(destination.read_text(encoding='utf-8'))
    assert data['artifact_sha256'] == payload['artifact_sha256'] == hashlib.sha256(b'exe').hexdigest()


def test_runtime_reads_injected_sidecar_and_reports_source(tmp_path, monkeypatch):
    fake_module = tmp_path / 'build_info.json'
    fake_module.write_text(json.dumps({'commit': 'deadbeef', 'version': '2.5.0',
        'artifact_sha256': 'a' * 64, 'product': 'Tactic Echo Console',
        'build_time_utc': '2026-12-10T10:00:00+00:00', 'artifact_path': 'dist/x.exe',
        'protocol': 'Format 10', 'schema': 'diagnostics-bundle-v1',
        'capture_backend': 'wgc', 'game_build': UNKNOWN}), encoding='utf-8')
    monkeypatch.setattr(build_info_module, '_sidecar_paths', lambda: [fake_module])
    injected = read_build_info()
    assert injected is not None
    assert injected['commit'] == 'deadbeef'
    info = build_info()
    assert info['source'] == '构建期注入'
    assert info['commit'] == 'deadbeef'


def test_missing_sidecar_falls_back_without_crash(tmp_path, monkeypatch):
    monkeypatch.setattr(build_info_module, '_sidecar_paths', lambda: [tmp_path / 'missing.json'])
    assert read_build_info() is None
    info = build_info()
    assert info['commit']  # 源码运行回退 git；无仓库时为 UNKNOWN，均不报错
    assert info['source'] == '源码运行回退（无注入信息）'


def test_diagnostics_repo_info_exposes_all_version_fields(tmp_path, monkeypatch):
    from qt_prototype import diagnostics_bundle
    monkeypatch.setattr(diagnostics_bundle, 'build_info', lambda: {
        'product': 'TEK Next', 'version': '2.5.0', 'commit': 'abc123',
        'build_time_utc': 't', 'artifact_path': 'dist/x.exe', 'artifact_sha256': 'b' * 64,
        'protocol': 'Format 10', 'schema': 's', 'capture_backend': 'wgc',
        'game_build': UNKNOWN, 'source': '构建期注入'})
    info = diagnostics_bundle._repo_info()
    assert info['commit'] == 'abc123'
    assert info['产物SHA256'] == 'b' * 64
    assert info['版本'] == '2.5.0'
    assert info['采集后端'] == 'wgc'
