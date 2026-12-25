import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tactic_echo_console'))
from workspace_context import public_class, game_roots, discover_configs, class_plans

def test_public_class_does_not_guess_or_reuse_disconnected():
    assert public_class('VALID',{'职业':8})=='MAGE'
    assert public_class('VALID',{'职业':2})=='PALADIN'
    assert public_class('OBSERVING',{'职业':2})=='PALADIN'
    assert public_class('DISCONNECTED',{'职业':8}) is None
    assert public_class('VALID',{'职业':True}) is None
    assert public_class('VALID',{'职业':255}) is None

def test_multiple_accounts_and_unknown_root(tmp_path):
    root=tmp_path/'World of Warcraft'/'_forever_'
    for name in ('a','b'):
        folder=root/'WTF'/'Account'/name/'SavedVariables'; folder.mkdir(parents=True)
        (folder/'Tactic Echo Forever.lua').write_text('TEF_DB = {}',encoding='utf-8')
    roots=game_roots(root,[tmp_path])
    assert roots==[root]
    assert len(discover_configs(roots))==2
    assert game_roots(tmp_path/'missing',[])==[]

def test_class_filter_retains_all_when_unknown():
    plans=[('列表循环','MAGE:base','single',{}),('优先级推荐','PALADIN:base','third',{})]
    assert class_plans(plans,'MAGE')==plans[:1]
    assert class_plans(plans,'PALADIN')==plans[1:]
    assert class_plans(plans,None)==plans

def test_legacy_config_parser_is_read_only_and_rejects_extra_code(tmp_path):
    from bridge import read_tef_db
    import pytest
    path=tmp_path/'Tactic Echo Forever.lua'
    original='TEF_DB = { ["classProfiles"] = {} }'
    path.write_text(original,encoding='utf-8')
    assert isinstance(read_tef_db(path),dict)
    assert path.read_text(encoding='utf-8')==original
    path.write_text(original+' print(1)',encoding='utf-8')
    with pytest.raises(ValueError): read_tef_db(path)
    assert path.read_text(encoding='utf-8')==original+' print(1)'
