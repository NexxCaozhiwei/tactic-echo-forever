from dataclasses import replace
from pathlib import Path
import sys
from lupa.lua51 import LuaRuntime
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tek_lab'))
from protocol import decode, describe_cast_only
from test_protocol import image_for, packet
from visual_colors import decode_cast_signals


def test_cast_colors_and_inconsistent_time_are_unknown():
    image=image_for(packet(),3)
    colors=[(40,255,40),(40,100,255),(40,255,40)] + [(40,255,40)]*7+[(255,40,40)]*23 + [(40,255,40)]*5+[(255,40,40)]*25 + [(255,40,40)] + [(40,255,40)]*10+[(255,40,40)]*20 + [(40,255,40)]*4+[(255,40,40)]*26 + [(40,100,255),(255,40,40)]
    for n,color in enumerate(colors):
        index=895+n
        for x in range(3):
            for y in range(3): image.putpixel(((index%32)*3+x,(index//32)*3+y),color)
    states=decode_cast_signals(image,3)
    assert states[:3]==('YES','CHANNEL','YES')
    obs=decode(image)
    values=list(obs.values); values[5]=1
    text=describe_cast_only(replace(obs,values=tuple(values),cast_signals=states))
    assert '总时长：1.4～1.6秒' in text and '剩余时间：1.0～1.2秒' in text
    assert '目标：引导' in text and '目标可打断：可打断' in text
    assert '目标总时长：2.0～2.2秒' in text and '目标剩余时间：0.8～1.0秒' in text
    assert '目标事件：引导｜打断事件：不可打断' in text
    invalid=list(states); invalid[4]='NO'; invalid[5]='YES'
    assert '总时长：未知' in describe_cast_only(replace(obs,cast_signals=tuple(invalid)))
    assert decode_cast_signals(image,3,False)==('UNKNOWN',)*126


def test_lua_unknown_on_missing_apis_and_clear():
    lua=LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''
      function issecretvalue(v) return false end
      lab={SignalFrame={},PixelGeometry={Layout={matrixCell=3}}}; textures={}
      function lab.SignalFrame:CreateTexture()
        local t={}; function t:SetColorTexture(...) self.rgb={...} end
        function t:ClearAllPoints() end; function t:SetPoint() end; function t:SetSize() end
        table.insert(textures,t); return t
      end
      function CreateFrame(kind)
        if kind=='StatusBar' then error('unavailable') end
        return {RegisterEvent=function() end,SetScript=function() end}
      end
    ''')
    source=Path(__file__).resolve().parents[1]/'archive/tef-next-mvp-history/TEF_State_Lab'/'CastSignal.lua'
    lua.execute('assert(loadstring(...))("TEF_State_Lab",lab); lab.Casts.update(1)',source.read_text(encoding='utf8'))
    assert all(abs(lua.globals().textures[i].rgb[1]-128/255)<1e-9 for i in list(range(1,64))+list(range(65,127)))
    assert lua.globals().textures[64].rgb[1]==1

def test_target_event_can_color_secret_name_and_delays_first_time():
    lua=LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''
      secret={}; function issecretvalue(v) return v==secret end
      time=10; function GetTime() return time end
      lab={SignalFrame={},PixelGeometry={Layout={matrixCell=3}}}; textures={}; frames={}
      function lab.SignalFrame:CreateTexture()
        local t={}; function t:SetColorTexture(...) self.rgb={...} end
        function t:ClearAllPoints() end; function t:SetPoint() end; function t:SetSize() end
        table.insert(textures,t); return t
      end
      function CreateFrame(kind)
        local f={}; function f:ClearAllPoints() end; function f:SetPoint() end; function f:SetSize() end
        function f:SetStatusBarTexture() end; function f:SetStatusBarColor() end; function f:SetMinMaxValues() end
        function f:Hide() end; function f:Show() end; function f:SetValue(v) self.value=v end
        function f:RegisterEvent() end; function f:SetScript(_,fn) self.handler=fn end
        table.insert(frames,f); return f
      end
      function UnitExists() return true end
      function UnitCastingInfo(unit) if unit=='target' then return secret,nil,nil,nil,nil,nil,nil,secret end end
      function UnitChannelInfo() return nil end
      function UnitCastingDuration() return {GetTotalDuration=function() return 2.5 end,GetRemainingDuration=function() return 2 end} end
      function CreateColor(r,g,b,a) return {GetRGBA=function() return r,g,b,a end} end
      C_CurveUtil={EvaluateColorFromBoolean=function(v,a,b) assert(v==secret); return b end}
    ''')
    source=Path(__file__).resolve().parents[1]/'archive/tef-next-mvp-history/TEF_State_Lab'/'CastSignal.lua'
    lua.execute('assert(loadstring(...))("TEF_State_Lab",lab); frames[121].handler(nil,"UNIT_SPELLCAST_START","target"); lab.Casts.update(1)',source.read_text(encoding='utf8'))
    g=lua.globals()
    assert g.textures[3].rgb[2]==1
    assert abs(g.textures[65].rgb[1]-128/255)<1e-9
    lua.execute('time=10.5; lab.Casts.update(1)')
    assert g.textures[65].rgb[1]==1
    lua.execute('frames[121].handler(nil,"PLAYER_TARGET_CHANGED"); lab.Casts.update(1)')
    assert abs(g.textures[3].rgb[1]-128/255)<1e-9
