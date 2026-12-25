"""部署完整性校验器测试：用临时目录验证缺失/哈希不一致/一致三种结论。"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

import verify_format10_deployment as verifier  # noqa: E402


def make_tree(tmp_path, files):
    """在临时目录构造源码与游戏端插件树。"""
    source = tmp_path / 'src'
    addons = tmp_path / 'addons'
    addon = addons / verifier.ADDON_NAME
    source.mkdir()
    addon.mkdir(parents=True)
    for name, content in files.items():
        (source / name).write_bytes(content)
        (addon / name).write_bytes(content)
    (source / verifier.SOURCE_TOC_NAME).write_text('\n'.join(files), encoding='utf-8')
    (addon / verifier.TOC_NAME).write_text('\n'.join(files), encoding='utf-8')
    return source, addons


def test_consistent_deployment_passes(tmp_path):
    source, addons = make_tree(tmp_path, {'A.lua': b'a', 'B.lua': b'b'})
    ok, missing, mismatch, count, error = verifier.verify(source, addons)
    assert ok and error is None
    assert missing == [] and mismatch == [] and count == 2


def test_missing_file_is_reported(tmp_path):
    source, addons = make_tree(tmp_path, {'A.lua': b'a', 'Format10Lifecycle.lua': b'x'})
    (addons / verifier.ADDON_NAME / 'Format10Lifecycle.lua').unlink()
    ok, missing, mismatch, count, error = verifier.verify(source, addons)
    assert not ok and error is None
    assert missing == ['Format10Lifecycle.lua']
    assert mismatch == []


def test_hash_mismatch_is_reported(tmp_path):
    source, addons = make_tree(tmp_path, {'A.lua': b'a'})
    (addons / verifier.ADDON_NAME / 'A.lua').write_bytes(b'changed')
    ok, missing, mismatch, count, error = verifier.verify(source, addons)
    assert not ok and error is None
    assert missing == [] and mismatch == ['A.lua']


def test_toc_comments_ignored_and_backslash_normalized(tmp_path):
    source, addons = make_tree(tmp_path, {'A.lua': b'a'})
    toc = '## Interface: 16001\n\n## Notes: 注释\n.\\A.lua'
    (source / verifier.SOURCE_TOC_NAME).write_text(toc, encoding='utf-8')
    (addons / verifier.ADDON_NAME / verifier.TOC_NAME).write_text(toc, encoding='utf-8')
    ok, missing, mismatch, count, error = verifier.verify(source, addons)
    assert ok and error is None and count == 1
    assert missing == [] and mismatch == []


def test_deployed_toc_lag_is_reported(tmp_path):
    """游戏端 TOC 落后时，新模块文件虽已复制但客户端不会加载，必须判定不一致。"""
    source, addons = make_tree(tmp_path, {'A.lua': b'a', 'Format10ComboPoints.lua': b'combo'})
    (source / verifier.SOURCE_TOC_NAME).write_text('A.lua\nFormat10ComboPoints.lua', encoding='utf-8')
    (addons / verifier.ADDON_NAME / verifier.TOC_NAME).write_text('A.lua', encoding='utf-8')
    ok, missing, mismatch, count, error = verifier.verify(source, addons)
    assert not ok and error is None
    assert missing == [] and count == 2
    assert any(verifier.TOC_NAME in item for item in mismatch)


def test_missing_addon_directory_is_error(tmp_path):
    source = tmp_path / 'src'
    source.mkdir()
    (source / verifier.SOURCE_TOC_NAME).write_text('A.lua', encoding='utf-8')
    ok, _missing, _mismatch, count, error = verifier.verify(source, tmp_path / 'none')
    assert not ok and count == 0 and '不存在' in error
