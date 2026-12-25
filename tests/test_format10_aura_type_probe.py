from pathlib import Path
from lupa.lua51 import LuaRuntime
from format10_lua_env import ensure_codec

ROOT = Path(__file__).resolve().parents[1] / "Tactic Echo Forever"


def setup():
    """加载主线探测模块与配置校验器；C_UnitAuras 由具体测试注入。"""
    lua = LuaRuntime(unpack_returned_tuples=True)
    lua.execute(
        'secret={}; function issecretvalue(v) return v==secret end; '
        'lab={}; TEF10DB={}; db=TEF10DB; messages={}; '
        'function print(...) table.insert(messages,{...}) end'
    )
    ensure_codec(lua)
    for name in ("Config.lua", "ObservationValidator.lua", "AuraTypeDetect.lua"):
        lua.execute(
            'assert(loadstring(...))("TEF_Format10_Probe",lab)',
            (ROOT / name).read_text(encoding="utf-8"),
        )
    return lua


def test_format10_sources_parse_as_lua51():
    runtime = LuaRuntime(unpack_returned_tuples=True)
    sources = sorted(ROOT.rglob("*.lua"))
    assert sources
    for source in sources:
        try:
            runtime.execute("assert(loadstring(...))", source.read_text(encoding="utf-8-sig"))
        except Exception as exc:
            raise AssertionError(f"Lua 5.1 语法错误：{source}：{exc}") from exc


def test_detect_public_helpful_and_harmful():
    lua = setup()
    lua.execute('''
      C_UnitAuras={GetPlayerAuraBySpellID=function(id)
        if id==10157 then return {spellId=10157,isHelpful=true} end
        if id==400573 then return {spellId=400573,isHelpful=false} end
      end}
      local f=lab.AuraTypeProbe.detect(10157); assert(f=="HELPFUL")
      local h=lab.AuraTypeProbe.detect(400573); assert(h=="HARMFUL")
    ''')


def test_detect_unknown_when_absent_secret_or_mismatch():
    lua = setup()
    lua.execute('''
      C_UnitAuras={GetPlayerAuraBySpellID=function(id)
        if id==1 then return nil end
        if id==2 then return secret end
        if id==3 then return {spellId=999,isHelpful=true} end
        if id==4 then return {spellId=4,isHelpful=secret} end
      end}
      assert(lab.AuraTypeProbe.detect(1)==nil)
      assert(lab.AuraTypeProbe.detect(2)==nil)
      assert(lab.AuraTypeProbe.detect(3)==nil)
      assert(lab.AuraTypeProbe.detect(4)==nil)
      assert(lab.AuraTypeProbe.detect(nil)==nil)
      C_UnitAuras=nil
      assert(lab.AuraTypeProbe.detect(400573)==nil)
    ''')


PROFILE_LUA = '''
profile={
 version=1, budgets={aura=16,cdm=16,total=32},
 aura={
  {spellID=400573,unit="player",filter="HARMFUL",mode="threshold",threshold=1,enabled=true,priority=50},
  {spellID=400573,unit="player",filter="HELPFUL",mode="threshold",threshold=2,enabled=true,priority=50},
  {spellID=400573,unit="player",filter="HELPFUL",mode="threshold",threshold=3,enabled=true,priority=50},
  {spellID=400625,unit="player",filter="HELPFUL",mode="threshold",threshold=1,enabled=true,priority=50},
 },
 cdm={},
}
'''


def setup_profile(lua):
    lua.execute(PROFILE_LUA)
    return lua


def test_unify_filter_updates_only_matching_spell_and_preserves_fields():
    lua = setup()
    setup_profile(lua)
    lua.execute('''
      local clean,count=lab.AuraTypeProbe.unifyFilter(profile,400573,"HARMFUL")
      assert(clean~=nil, "统一后配置应通过校验")
      assert(count==2, "应统一 2 条混杂条目，实际 "..tostring(count))
      for i=1,4 do
        local row=clean.aura[i]
        if row.spellID==400573 then
          assert(row.filter=="HARMFUL", "400573 应全部为 HARMFUL")
          assert(row.mode=="threshold" and row.threshold~=nil, "不应改动层数模式")
          assert(row.threshold==i, "不应改动阈值")
        else
          assert(row.filter=="HELPFUL", "其他光环不应被改动")
        end
      end
      -- 原 profile 不被就地修改
      assert(profile.aura[2].filter=="HELPFUL")
    ''')


def test_unify_filter_to_helpful_and_zero_change():
    lua = setup()
    setup_profile(lua)
    lua.execute('''
      local clean,count=lab.AuraTypeProbe.unifyFilter(profile,400573,"HELPFUL")
      assert(clean~=nil)
      assert(count==1, "只有 1 条 HARMFUL 需改为 HELPFUL，实际 "..tostring(count))
      local clean2,count2=lab.AuraTypeProbe.unifyFilter(clean,400573,"HELPFUL")
      assert(clean2~=nil and count2==0, "已一致时不应再改动")
    ''')


def test_unify_filter_rejects_invalid_inputs():
    lua = setup()
    setup_profile(lua)
    lua.execute('''
      assert(lab.AuraTypeProbe.unifyFilter(profile,0,"HELPFUL")==nil)
      assert(lab.AuraTypeProbe.unifyFilter(profile,-1,"HELPFUL")==nil)
      assert(lab.AuraTypeProbe.unifyFilter(profile,400573,"UNKNOWN")==nil)
      assert(lab.AuraTypeProbe.unifyFilter(profile,400573,secret)==nil)
      assert(lab.AuraTypeProbe.unifyFilter(nil,400573,"HELPFUL")==nil)
    ''')


def test_probe_result_is_public_only_and_not_written_to_runtime_observation():
    """探测层只返回配置草稿，不产生任何运行时观察字段或来源标签。"""
    lua = setup()
    setup_profile(lua)
    lua.execute('''
      C_UnitAuras={GetPlayerAuraBySpellID=function(id)
        return {spellId=400573,isHelpful=false}
      end}
      local filter=lab.AuraTypeProbe.detect(400573); assert(filter=="HARMFUL")
      local clean,count=lab.AuraTypeProbe.unifyFilter(profile,400573,filter)
      assert(clean~=nil and count==2)
      -- 探测/回填不注入任何运行时来源或质量标签
      for i=1,#clean.aura do
        assert(clean.aura[i].source==nil)
        assert(clean.aura[i].quality==nil)
        assert(clean.aura[i].observed_at==nil)
      end
      -- detect 只返回字符串
      assert(type(filter)=="string")
    ''')
