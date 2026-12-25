from pathlib import Path
from lupa.lua51 import LuaRuntime
from test_protocol import packet, image_for
from protocol import checksum, decode
from display_colors import display_color
from batch_catalog import BatchCatalog
from dataclasses import replace
import pytest

def test_lua_secret_boolean_goes_directly_to_color_and_fail_clears():
    lua=LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''
      secret={}; function issecretvalue(v) return v==secret end
      function CreateColor(r,g,b,a) return {GetRGBA=function() return r,g,b,a end} end
      textures={}; lab={SignalFrame={},PixelGeometry={Layout={matrixCell=3}}}
      function lab.SignalFrame:CreateTexture()
        local t={}; function t:SetTexture() end; function t:SetVertexColor(...) self.rgb={...} end
        function t:ClearAllPoints() end; function t:SetPoint() end; function t:SetSize() end
        function t:Show() end; function t:Hide() end; table.insert(textures,t); return t
      end
      C_Spell={GetSpellCooldownDuration=function(id,ignore) assert(ignore==true); return {IsActive=function() return secret end} end}
      C_CurveUtil={EvaluateColorFromBoolean=function(v,a,b) assert(v==secret); return a end}
    ''')
    path=Path(__file__).resolve().parents[1]/"archive/tef-next-mvp-history/TEF_State_Lab"/"CooldownSignal.lua"
    lua.execute('assert(loadstring(...))("TEF_State_Lab",lab)',path.read_text(encoding="utf-8"))
    lua.execute('lab.Cooldowns.layout(1); lab.Cooldowns.update(1,{133,0,0})')
    assert lua.globals().lab.Cooldowns.status[1]==1
    lua.execute('C_Spell.GetSpellCooldownDuration=function() return nil end; lab.Cooldowns.update(1,{133,0,0})')
    assert lua.globals().lab.Cooldowns.status[1]==3
    assert abs(lua.globals().textures[1].rgb[1]-128/255)<1e-9

def test_fixed_signals_have_one_group_per_30_skills():
    lua=LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''
      function issecretvalue(v) return false end
      function CreateColor(r,g,b,a) return {GetRGBA=function() return r,g,b,a end} end
      textures={}; lab={SignalFrame={},PixelGeometry={Layout={matrixCell=3}}}
      function lab.SignalFrame:CreateTexture()
        local t={}; function t:SetTexture() end; function t:SetVertexColor(...) self.rgb={...} end
        function t:ClearAllPoints() end; function t:SetPoint(...) self.point={...} end; function t:SetSize() end
        function t:Show() end; function t:Hide() end; table.insert(textures,t); return t
      end
      C_Spell={GetSpellCooldownDuration=function(id,ignore) return {IsActive=function() return id==1 end} end,
         IsSpellUsable=function(id) return true,id==1 end, IsSpellInRange=function() return false end}
      C_CurveUtil={EvaluateColorFromBoolean=function(v,a,b) if v then return a else return b end end}
      rows={}; for i=1,31 do rows[i]={id=i} end; lab.ActionCatalog={buttons=rows}
    ''')
    path=Path(__file__).resolve().parents[1]/"archive/tef-next-mvp-history/TEF_State_Lab"/"CooldownSignal.lua"
    lua.execute('assert(loadstring(...))("TEF_State_Lab",lab)',path.read_text(encoding="utf-8"))
    lua.execute('lab.Cooldowns.layout(1); first=lab.Cooldowns.updateBatch(rows,1); second=lab.Cooldowns.updateBatch(rows,1)')
    assert (lua.globals().first,lua.globals().second)==(1,2)
    assert (lua.globals().textures[4].point[4],lua.globals().textures[4].point[5])==(12,-15)
    assert lua.globals().textures[4].rgb[1]==1

def test_item_uses_action_slot_apis_and_unknowns_stay_gray():
    lua=LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''
      function issecretvalue(v) return false end
      function CreateColor(r,g,b,a) return {GetRGBA=function() return r,g,b,a end} end
      textures={}; lab={SignalFrame={},PixelGeometry={Layout={matrixCell=3}},ActionCatalog={buttons={{id=555,item=true,slot=42}}}}
      function lab.SignalFrame:CreateTexture()
        local t={}; function t:SetTexture() end; function t:SetVertexColor(...) self.rgb={...} end
        function t:ClearAllPoints() end; function t:SetPoint() end; function t:SetSize() end
        function t:Show() end; function t:Hide() end; table.insert(textures,t); return t
      end
      C_ActionBar={GetActionCooldownDuration=function(slot,ignore) assert(slot==42 and ignore); return {IsActive=function() return true end} end,
        IsUsableAction=function(slot) assert(slot==42); return true,false end,
        IsActionInRange=function(slot,target) assert(slot==42 and target=='target'); return nil end}
      C_CurveUtil={EvaluateColorFromBoolean=function(v,a,b) if v then return a else return b end end}
    ''')
    path=Path(__file__).resolve().parents[1]/'archive/tef-next-mvp-history/TEF_State_Lab'/'CooldownSignal.lua'
    lua.execute('assert(loadstring(...))("TEF_State_Lab",lab); lab.Cooldowns.updateBatch({},1)',path.read_text(encoding='utf8'))
    t=lua.globals().textures
    assert t[4].rgb[1]==1 and t[5].rgb[2]==1 and t[6].rgb[2]==1
    assert abs(t[7].rgb[1]-128/255)<1e-9

@pytest.mark.parametrize("gamma",[1.0,1.2])
def test_cooldown_colors_and_not_ready(gamma):
    data=packet(); data[39:43]=[1,1,3,1]; data[126:]=checksum(data[:126])
    image=image_for(data,3)
    for i,c in enumerate(((255,40,40),(40,255,40),(255,40,40))):
        for x in range(3):
            for y in range(3): image.putpixel(((14+i)*3+x,12+y),c)
    image.putdata([display_color(p,gamma) for p in image.getdata()])
    assert decode(image).cooldown_visual==("ACTIVE","INACTIVE","UNKNOWN")

def test_fixed_per_skill_signals_map_to_catalog_identity_and_expire():
    data=packet(); data[43:50]=[1,1,1,1,4,0,0]
    data[69:72]=[0,0,133]; data[72:78]=[0]*6
    data[126:]=checksum(data[:126]); image=image_for(data,3)
    colors=((255,40,40),(40,255,40),(255,40,40),(255,40,40))
    for i,color in enumerate(colors):
        index=160+i
        for x in range(3):
            for y in range(3): image.putpixel(((index%32)*3+x,(index//32)*3+y),color)
    obs=decode(image); assert obs.fixed_skills==((True,True,True,False),)
    catalog=BatchCatalog(); catalog.accept(obs,1.0)
    assert catalog.rows[1].spell_id==133
    assert catalog.signals(1,2.0)==(True,True,True,False)
    assert catalog.signals(1,2.5)==(None,None,None,None)

def test_skipped_update_group_uses_conservative_time_and_repeated_frame_does_not_refresh():
    data=packet(); data[43:50]=[1,1,31,1,4,0,0]
    data[69:78]=[0,0,133,0,0,116,0,0,145]; data[126:]=checksum(data[:126])
    obs=decode(image_for(data,3)); fixed=tuple((False,True,False,None) for _ in range(31))
    first=replace(obs,session=1,tick=10,fixed_skills=fixed)
    catalog=BatchCatalog(); catalog.accept(first,1.0)
    catalog.accept(first,2.0)
    assert catalog.signals(1,2.5)==(None,None,None,None)
    # 第11帧经过第2组，第12帧回到第1组，截图只看到后者。
    after=replace(first,tick=12)
    catalog.accept(after,2.1)
    assert catalog.signals(31,2.4)==(False,True,False,None)
    assert catalog.signals(31,2.5)==(None,None,None,None)
    assert catalog.signals(1,2.5)==(False,True,False,None)

def test_target_change_keeps_catalog_and_invalidates_only_other_groups_range():
    data=packet(); data[43:50]=[1,1,31,1,4,0,0]
    data[69:78]=[0,0,133,0,0,116,0,0,145]; data[126:]=checksum(data[:126])
    obs=decode(image_for(data,3)); states=tuple((False,True,False,True) for _ in range(31))
    catalog=BatchCatalog(); first=replace(obs,session=1,tick=10,fixed_skills=states)
    catalog.accept(first,1.0)
    b=list(first.batch); b[-1]=2
    second=replace(first,tick=11,batch=tuple(b)); catalog.accept(second,1.2)
    catalog.rows[1].name="火球术"
    changed=replace(first,tick=12,target_revision=1)
    catalog.accept(changed,1.4)
    assert catalog.rows[1].name=="火球术" and catalog.total==31
    assert catalog.signals(1,1.4)==(False,True,False,True)
    assert catalog.signals(31,1.4)==(False,True,False,None)
