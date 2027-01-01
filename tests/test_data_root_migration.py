"""用户数据目录兼容迁移：新目录优先，首次从旧目录完整迁移并保留旧目录。"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tactic_echo_console'))


def _env_base(monkeypatch, tmp_path):
    base = tmp_path / 'LOCALAPPDATA'
    base.mkdir()
    monkeypatch.setenv('LOCALAPPDATA', str(base))
    return base


def test_data_root_migrates_legacy_directory_without_deleting_it(monkeypatch, tmp_path):
    """旧目录含配置与待核查记录时完整迁移，旧目录保留供取证与回退。"""
    from app_resources import data_root
    base = _env_base(monkeypatch, tmp_path)
    legacy = base / 'TEKNextLab'
    (legacy / 'logs').mkdir(parents=True)
    (legacy / 'logs' / 'audit.jsonl').write_text('{"event":"pending"}\n', encoding='utf-8')
    (legacy / 'maintenance-pending-v1.json').write_text(
        json.dumps({'version': 1, 'records': [{'request_id': 'req-1', 'status': 'UNCONFIRMED'}]}),
        encoding='utf-8',
    )

    root = data_root('TacticEchoLab', 'TEKNextLab')

    assert root == base / 'TacticEchoLab'
    assert (root / 'logs' / 'audit.jsonl').read_text(encoding='utf-8') == '{"event":"pending"}\n'
    assert json.loads((root / 'maintenance-pending-v1.json').read_text(encoding='utf-8'))['records'][0]['request_id'] == 'req-1'
    assert (legacy / 'maintenance-pending-v1.json').is_file()
    assert data_root('TacticEchoLab', 'TEKNextLab') == root


def test_data_root_prefers_existing_new_directory(monkeypatch, tmp_path):
    """新目录已存在时不回退、不覆盖新目录内容。"""
    from app_resources import data_root
    base = _env_base(monkeypatch, tmp_path)
    new = base / 'TacticEchoLab'
    new.mkdir()
    (new / 'maintenance-pending-v1.json').write_text('{"version":1,"records":[]}', encoding='utf-8')
    legacy = base / 'TEKNextLab'
    legacy.mkdir()
    (legacy / 'maintenance-pending-v1.json').write_text('{"version":1,"records":[{"request_id":"old"}]}', encoding='utf-8')

    assert data_root('TacticEchoLab', 'TEKNextLab') == new
    assert (new / 'maintenance-pending-v1.json').read_text(encoding='utf-8') == '{"version":1,"records":[]}'
    assert (legacy / 'maintenance-pending-v1.json').is_file()


def test_data_root_creates_new_directory_when_no_legacy(monkeypatch, tmp_path):
    """无旧目录时直接创建并返回新目录。"""
    from app_resources import data_root
    base = _env_base(monkeypatch, tmp_path)

    root = data_root('TacticEchoLab', 'TEKNextLab')

    assert root == base / 'TacticEchoLab'
    assert root.is_dir()


def test_pending_journal_reads_migrated_unconfirmed_record(monkeypatch, tmp_path):
    """迁移后待核查记录仍可被权威账本读取，不把未知改写成成功或失败。"""
    from app_resources import data_root
    from maintenance_journal import PendingJournal
    base = _env_base(monkeypatch, tmp_path)
    legacy = base / 'TEKNextLab'
    legacy.mkdir()
    active = {
        'request_id': 'req-unconfirmed', 'status': 'PENDING',
        'stage': 'INPUT_UNKNOWN', 'spellID': 6603, 'source': 'priority',
    }
    (legacy / 'maintenance-pending-v1.json').write_text(
        json.dumps({'version': 2, 'active': active, 'history': []}), encoding='utf-8'
    )

    root = data_root('TacticEchoLab', 'TEKNextLab')
    journal = PendingJournal(root / 'maintenance-pending-v1.json')
    snapshot = journal.snapshot()

    assert journal.state() == 'INPUT_UNKNOWN'
    assert journal.exists() is True
    assert snapshot['request_id'] == 'req-unconfirmed'
