"""AP 信号框交互与外框状态：Ctrl+左键启停、Ctrl+右键运行设置、鲜绿／琥珀／灰三态。"""
from pathlib import Path
import pytest
lupa=pytest.importorskip('lupa.lua51')
from format10_lua_env import ensure_codec

ROOT=Path(__file__).resolve().parents[1]/'Tactic Echo Forever'


def _ap_bar_lua():
    lua=lupa.LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''
      lab={}; shown=false; opened=nil; borders={}; cells={}; scripts={}; points={}; mouse=false
      ctrl=false; ctrlSecret=false
      function IsControlKeyDown()
        if ctrlSecret then return {} end
        return ctrl
      end
      UIParent={GetEffectiveScale=function() return 1 end}
      PixelUtil={GetPixelToUIUnitFactor=function() return 1 end}
      function issecretvalue(v) return type(v)=="table" end
      function print(v) end
      C_AddOns={IsAddOnLoaded=function() return false end}
      function CreateFrame()
        local f={scripts=scripts}
        function f:SetFrameStrata() end
        function f:EnableMouse(v) mouse=v end
        function f:Hide() shown=false end
        function f:Show() shown=true end
        function f:SetScript(k,v) scripts[k]=v end
        function f:RegisterEvent() end
        function f:ClearAllPoints() end
        function f:SetPoint(point,parent,relative,x,y) points[#points+1]={point,relative,x,y} end
        function f:SetSize(w,h) self.width=w; self.height=h end
        function f:CreateTexture(layer,layerName)
          local t={layer=layerName or layer,color={0,0,0,0}}
          function t:ClearAllPoints() end
          function t:SetPoint(a,b,c,d,e) t.point={a,d,e} end
          function t:SetSize(w,h) t.width=w; t.height=h end
          function t:SetColorTexture(r,g,b,a) t.color={r,g,b,a} end
          if t.layer=="BORDER" then borders[#borders+1]=t else cells[#cells+1]=t end
          return t
        end
        probe=f; return f
      end
      lab.RuntimeControls={
        state={intent=true,gate=1},
        snapshot=function() return lab.RuntimeControls.state end,
        startFromHUD=function() lab.RuntimeControls.state.intent=true; lab.RuntimeControls.state.gate=1 end,
        stopFromHUD=function() lab.RuntimeControls.state.intent=false; lab.RuntimeControls.state.gate=0 end,
        openPanel=function() opened="controls"; return true end,
      }
      SlashCmdList={}
    ''')
    ensure_codec(lua)
    lua.execute('assert(loadstring(...))("TEF_Format10_Probe",lab)',(ROOT/'Probe.lua').read_text(encoding='utf-8'))
    lua.execute('SlashCmdList.TEFFORMAT10PROBE("start"); probe.scripts.OnUpdate(probe,0.06)')
    return lua


def test_ap_bar_origin_mouse_and_border_geometry():
    lua=_ap_bar_lua()
    g=lua.globals()
    assert g.shown is True and g.mouse is True
    assert g.points[1][3]==20 and g.points[1][4]==-20
    assert lua.eval('probe.width')==160 and lua.eval('probe.height')==16
    assert len(g.cells)==2560 and len(g.borders)==4
    for index in range(1,5):
        assert lua.eval('borders[%d].layer'%index)=='BORDER'
        assert lua.eval('borders[%d].width'%index)==1 or lua.eval('borders[%d].height'%index)==1
        assert lua.eval('borders[%d].point[2]'%index)!=0 or lua.eval('borders[%d].point[3]'%index)!=0


def test_ap_bar_requires_public_ctrl_key_to_accept_clicks():
    lua=_ap_bar_lua()
    lua.execute('ctrl=false; probe.scripts.OnMouseDown(probe,"LeftButton"); probe.scripts.OnMouseDown(probe,"RightButton")')
    assert lua.eval('lab.RuntimeControls.snapshot().intent') is True
    assert lua.eval('opened') is None
    lua.execute('ctrlSecret=true; probe.scripts.OnMouseDown(probe,"LeftButton"); probe.scripts.OnMouseDown(probe,"RightButton")')
    assert lua.eval('lab.RuntimeControls.snapshot().intent') is True
    assert lua.eval('opened') is None


def test_ap_bar_ctrl_left_click_toggles_gate_and_border_color():
    lua=_ap_bar_lua()
    green=(0,1,0.25,1); gray=(0.45,0.45,0.45,1)
    assert lua.eval('borders[1].color[1]')==pytest.approx(green[0])
    assert lua.eval('borders[1].color[2]')==pytest.approx(green[1])
    # 默认门禁开启：第一次 Ctrl+左键关闭门禁，外框灰。
    lua.execute('ctrl=true; probe.scripts.OnMouseDown(probe,"LeftButton"); probe.scripts.OnUpdate(probe,0.06)')
    assert lua.eval('lab.RuntimeControls.snapshot().intent') is False
    assert lua.eval('lab.RuntimeControls.snapshot().gate')==0
    assert lua.eval('borders[1].color[1]')==pytest.approx(gray[0])
    # 再 Ctrl+左键启动，外框鲜绿。
    lua.execute('probe.scripts.OnMouseDown(probe,"LeftButton"); probe.scripts.OnUpdate(probe,0.06)')
    assert lua.eval('lab.RuntimeControls.snapshot().intent') is True
    assert lua.eval('lab.RuntimeControls.snapshot().gate')==1
    assert lua.eval('borders[1].color[2]')==pytest.approx(green[1])


def test_ap_bar_waiting_for_combat_uses_amber_and_ctrl_right_click_opens_runtime_settings():
    lua=_ap_bar_lua()
    lua.execute('lab.RuntimeControls.state.gate=2; probe.scripts.OnUpdate(probe,0.06)')
    assert lua.eval('borders[1].color[1]')==pytest.approx(1)
    assert lua.eval('borders[1].color[2]')==pytest.approx(0.65)
    assert lua.eval('borders[1].color[3]')==pytest.approx(0)
    lua.execute('ctrl=true; probe.scripts.OnMouseDown(probe,"RightButton")')
    assert lua.eval('opened')=='controls'
