from pathlib import Path
import pytest
lupa=pytest.importorskip('lupa.lua51')

def test_probe_is_hidden_by_default_and_refuses_simultaneous_source():
    lua=lupa.LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''
      lab={}; shown=false; prints={}; SlashCmdList={}; UIParent={}
      function issecretvalue(v) return false end
      C_AddOns={IsAddOnLoaded=function() return true end}
      function CreateFrame() return {SetFrameStrata=function() end,EnableMouse=function() end,
        Hide=function() shown=false end,Show=function() shown=true end,SetScript=function() end,RegisterEvent=function() end} end
      function print(v) prints[#prints+1]=v end
    ''')
    root=Path(__file__).resolve().parents[1]/'format10_lab'
    for name in ('Format10Codec.lua','Probe.lua'):
        lua.execute('assert(loadstring(...))("TEF_Format10_Probe",lab)',(root/name).read_text(encoding='utf-8'))
    assert lua.globals().shown is False
    lua.execute('SlashCmdList.TEFFORMAT10PROBE("start")')
    assert lua.globals().shown is False
    assert '旧实验插件' in lua.globals().prints[1]

def test_probe_emits_only_simulated_frame_and_stops_when_legacy_appears():
    import sys
    from PIL import Image
    root=Path(__file__).resolve().parents[1]
    sys.path.insert(0,str(root/'tek_lab'))
    from format10_wire import decode_frame
    lua=lupa.LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''
      lab={}; shown=false; legacy=false; colors={}; SlashCmdList={}
      UIParent={GetEffectiveScale=function() return 1 end}; PixelUtil={GetPixelToUIUnitFactor=function() return 1 end}
      function issecretvalue(v) return false end
      C_AddOns={IsAddOnLoaded=function() return legacy end}; function print(v) end
      function CreateFrame() local f={scripts={}}
        function f:SetFrameStrata() end; function f:EnableMouse() end; function f:Hide() shown=false end
        function f:Show() shown=true end; function f:SetScript(k,v) self.scripts[k]=v end; function f:RegisterEvent() end
        function f:ClearAllPoints() end; function f:SetPoint() end; function f:SetSize() end
        function f:CreateTexture() local index=#colors+1; colors[index]={0,0,0}; local t={}
          function t:ClearAllPoints() end; function t:SetPoint() end; function t:SetSize() end
          function t:SetColorTexture(r,g,b) colors[index]={r,g,b} end
          return t end
        probe=f; return f end
    ''')
    for name in ('Format10Codec.lua','Probe.lua'):
        lua.execute('assert(loadstring(...))("TEF_Format10_Probe",lab)',(root/'format10_lab'/name).read_text(encoding='utf-8'))
    lua.execute('SlashCmdList.TEFFORMAT10PROBE("start"); probe.scripts.OnUpdate(probe,0.06)')
    image=Image.new('RGB',(160,16)); colors=lua.globals().colors
    for i in range(2560): image.putpixel((i%160,i//160),tuple(round(colors[i+1][c]*255) for c in (1,2,3)))
    # 发送端声明格宽为3，按3×3复制测试颜色而不改变语义。
    image=image.resize((480,48),Image.Resampling.NEAREST)
    frame=decode_frame(image,3)
    assert frame.mode==0 and frame.sequence==1
    lua.execute('legacy=true; probe.scripts.OnUpdate(probe,0.06)')
    assert lua.globals().shown is False
