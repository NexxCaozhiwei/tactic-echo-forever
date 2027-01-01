"""本地插件部署内核测试：本地目录快照、逐文件比对、进度回调与备份原子替换。"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tactic_echo_console'))

import plugin_deploy  # noqa: E402


def make_snapshot(files):
    return plugin_deploy.PluginSnapshot(commit='c' * 40, files=files)


def test_local_plugin_snapshot_reads_top_level_files_and_version(tmp_path):
    source = tmp_path / 'Tactic Echo Forever'
    source.mkdir()
    (source / 'Tactic Echo Forever.toc').write_bytes(b'## Interface: 16001\nA.lua\n')
    (source / 'A.lua').write_bytes(b'-- A\n')
    (source / plugin_deploy.VERSION_NAME).write_bytes(b'3.0.0\n')
    cache = source / 'scripts' / '__pycache__'
    cache.mkdir(parents=True)
    (cache / 'deliver.cpython-314.pyc').write_bytes(b'cache')
    (source / '.hidden').write_bytes(b'ignore')
    snapshot = plugin_deploy.local_plugin_snapshot(source)
    assert set(snapshot.files) == {'Tactic Echo Forever.toc', 'A.lua', 'VERSION'}
    assert snapshot.version == '3.0.0'
    assert len(snapshot.commit) == 40
    assert plugin_deploy.local_plugin_snapshot(source).commit == snapshot.commit
    (source / 'A.lua').unlink()
    try:
        plugin_deploy.local_plugin_snapshot(source)
    except RuntimeError as exc:
        assert 'TOC 声明的文件缺失' in str(exc)
    else:
        raise AssertionError('TOC 声明文件缺失未被拒绝')


def test_compare_plugin_detects_missing_changed_and_extra(tmp_path):
    snap = make_snapshot({'Tactic Echo Forever.toc': b'toc', 'A.lua': b'a', 'B.lua': b'b'})
    target = plugin_deploy.plugin_target(tmp_path)
    target.mkdir(parents=True)
    (target / 'Tactic Echo Forever.toc').write_bytes(b'toc')
    (target / 'A.lua').write_bytes(b'stale')
    (target / 'Old.lua').write_bytes(b'old')
    diff = plugin_deploy.compare_plugin(snap, target)
    assert diff.equal is False
    assert diff.missing == ['B.lua'] and diff.changed == ['A.lua'] and diff.extra == ['Old.lua']
    assert '缺失 1' in diff.summary()
    (target / 'Old.lua').unlink()
    (target / 'A.lua').write_bytes(b'a')
    (target / 'B.lua').write_bytes(b'b')
    assert plugin_deploy.compare_plugin(snap, target).equal is True


def test_deploy_plugin_backs_up_and_replaces_atomically(tmp_path):
    snap = make_snapshot({'Tactic Echo Forever.toc': b'toc-v2', 'A.lua': b'a-v2'})
    target = plugin_deploy.plugin_target(tmp_path)
    target.mkdir(parents=True)
    (target / 'Tactic Echo Forever.toc').write_bytes(b'toc-v1')
    (target / 'Old.lua').write_bytes(b'legacy')
    backup_root = tmp_path / 'backups'
    result = plugin_deploy.deploy_plugin(snap, target, backup_root=backup_root)
    assert result['deployed'] is True and result['files'] == 2
    assert plugin_deploy.compare_plugin(snap, target).equal is True
    assert (Path(result['backup']) / 'Old.lua').read_bytes() == b'legacy'
    assert len(list(backup_root.iterdir())) == 1


def test_deploy_plugin_reports_progress(tmp_path):
    snap = make_snapshot({'Tactic Echo Forever.toc': b'toc-v2', 'A.lua': b'a-v2'})
    target = plugin_deploy.plugin_target(tmp_path)
    target.mkdir(parents=True)
    (target / 'Tactic Echo Forever.toc').write_bytes(b'toc-v1')
    events = []
    plugin_deploy.deploy_plugin(snap, target, backup_root=tmp_path / 'backups',
                                progress=lambda *e: events.append(e))
    assert [e[0] for e in events] == sorted(e[0] for e in events)
    assert events[-1][:3] == (6, 6, '完成')
    assert {'写入暂存', '校验暂存', '备份旧版', '完成'} <= {e[2] for e in events}


def test_deploy_plugin_rejects_unexpected_target_name(tmp_path):
    try:
        plugin_deploy.deploy_plugin(make_snapshot({'A.lua': b'a'}), tmp_path / 'WrongName')
    except ValueError as exc:
        assert '目录名' in str(exc)
    else:
        raise AssertionError('错误目录名未被拒绝')
