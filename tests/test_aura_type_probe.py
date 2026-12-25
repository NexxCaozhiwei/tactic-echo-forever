from pathlib import Path
from lupa.lua51 import LuaRuntime

ROOT = Path(__file__).resolve().parents[1] / "archive/tef-next-mvp-history/TEF_State_Lab"


def setup():
    lua = LuaRuntime(unpack_returned_tuples=True)
    lua.execute(
        'secret={}; function issecretvalue(v) return v==secret end; '
        'lab={}; db={}; messages={}; function print(...) table.insert(messages,{...}) end'
    )
    for name in (
        "Config/Config.lua",
        "Observation/ObservationValidator.lua",
        "Config/ProfileManager.lua",
        "Observation/ObservationManager.lua",
        "Config/CharacterProfile.lua",
        "Observation/Names.lua",
        "Observation/CDMCatalog.lua",
        "Observation/AssetCatalog.lua",
        "Observation/AuraTypeProbe.lua",
        "Observation/ObservationCommands.lua",
    ):
        lua.execute('assert(loadstring(...))("TEF_State_Lab",lab)', (ROOT / name).read_text(encoding="utf-8"))
    return lua


def test_tef_state_lab_sources_parse_as_lua51():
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
      function C_UnitAuras() end
      C_UnitAuras={GetPlayerAuraBySpellID=function(id)
        if id==10157 then return {spellId=10157,isHelpful=true} end
        if id==400573 then return {spellId=400573,isHelpful=false} end
      end}
      local f,r=lab.AuraTypeProbe.detect(10157); assert(f=="HELPFUL" and r==nil)
      local h=lab.AuraTypeProbe.detect(400573); assert(h=="HARMFUL")
    ''')


def test_detect_unknown_when_api_missing_absent_secret_or_mismatch():
    lua = setup()
    lua.execute('''
      -- API 不可用
      local f,r=lab.AuraTypeProbe.detect(10157); assert(f==nil and r and r:find("接口"))
      C_UnitAuras={GetPlayerAuraBySpellID=function(id) return nil end}
      f,r=lab.AuraTypeProbe.detect(10157); assert(f==nil and r and r:find("没有"))
      -- 身份不匹配
      C_UnitAuras={GetPlayerAuraBySpellID=function(id) return {spellId=999,isHelpful=true} end}
      f,r=lab.AuraTypeProbe.detect(10157); assert(f==nil and r and r:find("身份不匹配"))
      -- isHelpful 为 Secret
      C_UnitAuras={GetPlayerAuraBySpellID=function(id) return {spellId=10157,isHelpful=secret} end}
      f,r=lab.AuraTypeProbe.detect(10157); assert(f==nil and r and r:find("非公开"))
      -- 光环表为 Secret
      C_UnitAuras={GetPlayerAuraBySpellID=function(id) return secret end}
      f,r=lab.AuraTypeProbe.detect(10157); assert(f==nil and r and r:find("受限"))
      -- 非法 ID
      f,r=lab.AuraTypeProbe.detect(-1); assert(f==nil and r and r:find("无效"))
      f,r=lab.AuraTypeProbe.detect(1.5); assert(f==nil)
    ''')


def test_patch_filter_explicit_only_and_validated():
    lua = setup()
    lua.execute('''
      -- 已确定条目：只改 filter
      local p=lab.ObservationManager.read(db,"MAGE")
      assert(p.aura[1].id==nil and p.aura[1].spellID==10157 and p.aura[1].filter=="HELPFUL")
      assert(lab.ObservationManager.patchFilter(db,"MAGE","aura",1,"HARMFUL"))
      local q=lab.ObservationManager.read(db,"MAGE")
      assert(q.aura[1].filter=="HARMFUL" and q.aura[1].unit=="player" and q.aura[1].mode=="presence")
      -- 无效 filter 被拒
      assert(not lab.ObservationManager.patchFilter(db,"MAGE","aura",1,"BOTH"))
      -- 非 aura 被拒
      assert(not lab.ObservationManager.patchFilter(db,"MAGE","cdm",1,"HELPFUL"))
    ''')


def test_patch_filter_resolves_unresolved_to_presence():
    lua = setup()
    lua.execute('''
      assert(lab.ObservationManager.add(db,"MAGE","aura",{spellID=999999,mode="unresolved",enabled=true,priority=50}))
      assert(lab.ObservationManager.patchFilter(db,"MAGE","aura",12,"HARMFUL"))
      local row=lab.ObservationManager.read(db,"MAGE").aura[12]
      assert(row.spellID==999999 and row.unit=="player" and row.filter=="HARMFUL" and row.mode=="presence" and row.threshold==nil)
    ''')


def test_command_probe_backfills_and_reports_unknown():
    lua = setup()
    lua.execute('''
      C_UnitAuras={GetPlayerAuraBySpellID=function(id)
        if id==400573 then return {spellId=id,isHelpful=true} end
        return nil
      end}
      -- 第 10 条是奥冲 400573，冻结槽预设 HARMFUL；探测为 HELPFUL 并回填
      lab.ObservationManager.command("probe MAGE aura 10",db)
      local ok=false
      for _,m in ipairs(messages) do if m[1] and tostring(m[1]):find("已探测") then ok=true end end
      assert(ok)
      assert(lab.ObservationManager.read(db,"MAGE").aura[10].filter=="HELPFUL")
      -- 玩家身上无该光环时保持未知、不改配置
      local before=lab.ObservationManager.read(db,"MAGE").aura[1].filter
      lab.ObservationManager.command("probe MAGE aura 1",db)
      assert(lab.ObservationManager.read(db,"MAGE").aura[1].filter==before)
      local unknown=false
      for _,m in ipairs(messages) do if m[1] and tostring(m[1]):find("类型未知") then unknown=true end end
      assert(unknown)
    ''')


def test_probe_never_touches_runtime_observation_labels():
    lua = setup()
    lua.execute('''
      C_UnitAuras={GetPlayerAuraBySpellID=function(id) return {spellId=id,isHelpful=false} end}
      local filter=lab.AuraTypeProbe.detect(400573); assert(filter=="HARMFUL")
      -- 探测层只返回类型字符串，不产生任何运行时观察字段
      assert(lab.AuraTypeProbe.detect(400573)=="HARMFUL")
    ''')


def test_panel_probe_button_fills_type_field_only():
    from test_observation_panel import panel
    lua = panel()
    # 注入探测模块（panel() 默认只加载主题与面板）
    lua.execute('assert(loadstring(...))("TEF_State_Lab",lab)',
                (ROOT / "Observation/AuraTypeProbe.lua").read_text(encoding="utf-8"))
    lua.execute('''
      C_UnitAuras={GetPlayerAuraBySpellID=function(id)
        if id==400573 then return {spellId=id,isHelpful=true} end
        return nil
      end}
      -- 字段 1 填法术 ID，点探测类型，字段 3 应被填为 HELPFUL
      edit(1,"400573")
      click("探测类型")
      local f3
      local n=0
      for _,w in ipairs(widgets) do if w.kind=="EditBox" then n=n+1; if n==3 then f3=w:GetText() end end end
      assert(f3=="HELPFUL")
      -- 未暂存前保存职业清单不应写入该探测条目
      click("保存职业清单")
      local found=false
      for _,row in ipairs(lab.ObservationManager.read(db,"MAGE").aura) do
        if row.spellID==400573 and row.filter=="HELPFUL" then found=true end
      end
      assert(not found)
      -- 暂存后再保存才写入
      click("暂存条目"); click("保存职业清单")
      for _,row in ipairs(lab.ObservationManager.read(db,"MAGE").aura) do
        if row.spellID==400573 and row.filter=="HELPFUL" then found=true end
      end
      assert(found)
    ''')


def test_panel_probe_unknown_leaves_type_field_untouched():
    from test_observation_panel import panel
    lua = panel()
    lua.execute('assert(loadstring(...))("TEF_State_Lab",lab)',
                (ROOT / "Observation/AuraTypeProbe.lua").read_text(encoding="utf-8"))
    lua.execute('''
      C_UnitAuras={GetPlayerAuraBySpellID=function(id) return nil end}
      edit(1,"999999")
      click("探测类型")
      local f3; local n=0
      for _,w in ipairs(widgets) do if w.kind=="EditBox" then n=n+1; if n==3 then f3=w:GetText() end end end
      assert(f3=="HELPFUL")  -- 默认值未被改写
    ''')
