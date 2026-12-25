import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tactic_echo_console'))
from observation_presenter import observation_summary, current_actions

def test_quality_sources_and_missing_pages_remain_visible():
    fields={'字段质量诊断':{'公开':{'quality':'PUBLIC','source':'游戏'},'染色':{'quality':'NATIVE_VISUAL','source':'AP_MATRIX'}},'配置观察诊断':{'revision':2,'total':3},'配置观察':[{'kind':'cdm','spellID':10157,'quality':'UNKNOWN','value':None,'reason':'STALE'}],'配置观察质量':'VALID'}
    config,quality=observation_summary('VALID',fields,{})
    assert '已过期' in config and '未知' in config
    assert 'PUBLIC' in quality and 'NATIVE_VISUAL' in quality and '1/3' in quality

def test_stale_frame_cannot_present_old_data_as_current():
    fields={'动作目录':[{'id':10157}],'配置观察':[{'kind':'cdm','spellID':10157,'value':True}],
            '配置观察诊断':{'revision':1,'total':1},'配置观察质量':'VALID',
            '字段质量诊断':{'技能':{'quality':'PUBLIC','source':'游戏'}}}
    config,quality=observation_summary('STALE',fields,{'STALE':'已过期'})
    assert '10157' not in config and 'PUBLIC' not in quality
    assert '已过期' in quality and current_actions('STALE',fields)==[]
    assert current_actions('VALID',fields)==fields['动作目录']

def test_format10_read_only_frame_and_game_controls_are_shown():
    fields={'配置观察':[],'动作目录':[{'id':10157}],
            '游戏派发控制':{'quality':'VALID','mode':'manual','permission':True,
                           'signal':True,'intent':False,'gate':0}}
    _,summary=observation_summary('OBSERVING',fields,{})
    assert 'Format 10 只读观察' in summary
    assert '游戏控制：manual' in summary and '意图关' in summary and '门禁0' in summary
