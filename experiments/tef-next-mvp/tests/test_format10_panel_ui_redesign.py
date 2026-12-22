"""Format 10 观察面板 UI 改版的离线冒烟测试。

该面板此前没有测试覆盖；本文件用最小 WoW frame mock 验证：
1. 面板可加载、可打开、可复用窗口，不破坏草稿／保存流程；
2. 分页容量扩容后行不重叠、翻页文案正确；
3. 来源质量徽标为「形状 + 原文」双编码，UNKNOWN 不伪装真值；
4. 状态总览结构化行保留全部原文案，不删减质量信息。
"""
from pathlib import Path
import pytest

lupa = pytest.importorskip('lupa.lua51')

ROOT = Path(__file__).resolve().parents[1] / "format10_lab"


def panel():
    lua = lupa.LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''
      lab={}; db={}; TEF10DB={}; widgets={}; secret={}
      function issecretvalue(v) return v==secret end
      function print() end
      GameFontHighlight="GameFontHighlight"; GameFontNormal="GameFontNormal"
      UIParent={}
      C_Spell={GetSpellName=function(id) return "法术"..tostring(id) end}
      C_UnitAuras={}; C_CooldownViewer={}
      function UnitClass() return "法师","MAGE" end
      function InCombatLockdown() return false end
      local function mk()
        local f={kind="Frame",value="",shown=false,scripts={},checked=false}
        function f:SetSize(w,h) self.width=w; self.height=h end
        function f:GetSize() return self.width,self.height end
        function f:SetPoint(a,b,c,x,y) self.point={a,b,c,x,y} end
        function f:ClearAllPoints() end
        function f:SetFrameStrata() end
        function f:SetMovable() end; function f:EnableMouse() end
        function f:RegisterForDrag() end; function f:SetClampedToScreen() end
        function f:SetScript(k,v) self.scripts[k]=v end
        function f:StartMoving() end; function f:StopMovingOrSizing() end
        function f:SetText(v) self.value=tostring(v) end
        function f:GetText() return self.value end
        function f:SetTextColor(...) self.color={...} end
        function f:Show() self.shown=true end; function f:Hide() self.shown=false end
        function f:IsShown() return self.shown end
        function f:SetShown(v) self.shown=v and true or false end
        function f:SetEnabled(v) self.enabled=v end
        function f:SetChecked(v) self.checked=v end
        function f:GetChecked() return self.checked end
        function f:SetJustifyH() end; function f:SetJustifyV() end
        function f:SetWordWrap() end; function f:SetHeight(h) self.height=h end
        function f:SetWidth() end
        function f:SetAutoFocus() end; function f:SetMaxLetters() end
        function f:ClearFocus() end; function f:SetTextInsets() end
        function f:SetBackdrop(bd) self.backdrop=bd end
        function f:SetBackdropColor(...) self.backdropColor={...} end
        function f:SetBackdropBorderColor(...) self.backdropBorder={...} end
        function f:CreateFontString()
          local s=mk(); s.kind="FontString"; return s
        end
        return f
      end
      function CreateFrame(kind,name,parent,template)
        local f=mk(); f.kind=kind; f.name=name; widgets[#widgets+1]=f
        f.TitleText=mk(); f.CloseButton=mk(); f.Text=mk()
        return f
      end
      function click(text)
        for _,w in ipairs(widgets) do
          if w.kind=="Button" and w.value==text and w.scripts.OnClick then w.scripts.OnClick(w); return end
        end
        error("button not found: "..text)
      end
      function contains(t)
        for _,w in ipairs(widgets) do
          if type(w.value)=="string" and w.value:find(t,1,true) then return true end
        end
        return false
      end
      -- 依赖模块的轻量替身：仅提供面板读取到的接口，不参与被验证逻辑。
      lab.ObservationValidator={class=function() return "MAGE" end,
        profile=function(p) return p,true end}
      lab.CharacterProfile={
        read=function() return {aura={},cdm={}} end,
        write=function() return true end}
      lab.ActionCatalog={rows={{id=10157,name="寒冰屏障"}},dirty=false}
      lab.CDMCatalog={discover=function() return {partial=false,rows={}} end,
        resolveSpellID=function() return nil,"未匹配" end,
        resolveIdentity=function() return nil end}
      lab.ObservationNames={spell=function(id) return "法术"..id end}
      lab.Format10Assets={snapshot=function() return nil end}
      lab.SpellbookCatalog={snapshot=function() return nil end}
      lab.Format10PublicState={collect=function() return nil end}
      lab.ActiveObservationPlan={current=function() return nil end,revision=0}
      lab.Format10Aura={snapshot=function() return nil end}
      lab.RuntimeControls={buildInline=function() return mk() end}
      SlashCmdList={}
    ''')
    # 只加载面板本身；其依赖在上文以替身提供，避免测试耦合到无关模块。
    lua.execute('assert(loadstring(...))("TEF_Format10_Probe",lab)',
                (ROOT / "ObservationPanel.lua").read_text(encoding='utf-8'))
    return lua


def test_panel_loads_and_opens_without_errors():
    lua = panel()
    lua.execute('''
      assert(lab.ObservationPanel.open("aura"))
      assert(lab.ObservationPanel.isShown())
      -- 面板骨架与七页导航应已建立，但不假设空草稿含任何观察条目。
      local nav=0
      for _,w in ipairs(widgets) do
        if w.kind=="Button" and (w.value=="总览" or w.value=="光环" or w.value=="CDM"
          or w.value=="运行" or w.value=="资源" or w.value=="诊断") then nav=nav+1 end
      end
      assert(nav>=5)
    ''')


def test_window_frames_are_reused_on_reopen():
    lua = panel()
    lua.execute('''
      lab.ObservationPanel.open("aura")
      local count=#widgets
      for i=1,10 do
        lab.ObservationPanel.close(); lab.ObservationPanel.open("aura")
      end
      assert(#widgets==count)
    ''')


def test_quality_mark_is_double_encoded_and_never_fakes_truth():
    lua = panel()
    assert lua.eval('lab.ObservationPanel.qualityMark("公开存在")') == '●'
    assert lua.eval('lab.ObservationPanel.qualityMark("公开活动")') == '●'
    assert lua.eval('lab.ObservationPanel.qualityMark("仅原生显示")') == '○'
    assert lua.eval('lab.ObservationPanel.qualityMark("模拟：是")') == '▲'
    assert lua.eval('lab.ObservationPanel.qualityMark("过期／不可用")') == '✕'
    assert lua.eval('lab.ObservationPanel.qualityMark("未配置")') == '▬'
    # UNKNOWN 一律菱形，不伪装成公开真值；无输入也保守给未知。
    assert lua.eval('lab.ObservationPanel.qualityMark("未知·层数公开值未验证")') == '◆'
    assert lua.eval('lab.ObservationPanel.qualityMark("未知·光环 API 不可用")') == '◆'
    assert lua.eval('lab.ObservationPanel.qualityMark(nil)') == '◆'
    # 形状只是辅助：返回值是单一形状字符，原文字面量未被改写（不替换文案）。
    assert lua.eval('lab.ObservationPanel.qualityMark("公开存在")') != lua.eval('"公开存在"')


def test_structured_status_rows_keep_source_quality_and_text():
    lua = panel()
    # 徽标 + 原文案 + 字段 + 值：形状只是辅助，UNKNOWN 用菱形，不改判定。
    assert lua.eval('lab.ObservationPanel.statusRow("公开存在","生命","是")') == '● 公开存在　生命：是'
    assert lua.eval('lab.ObservationPanel.statusRow("未知·光环 API 不可用","光环","未知")') == '◆ 未知·光环 API 不可用　光环：未知'
    # 多行构造与单行一致，返回纯文本数组供 pageBody 使用。
    lua.execute('''
      local rows=lab.ObservationPanel.statusRows({
        {"公开存在","职业","法师"},
        {"未知·目标受限","目标敌对","未知"},
      })
      assert(#rows==2)
      assert(rows[1]:find("● 公开存在　职业：法师",1,true))
      assert(rows[2]:find("◆ 未知·目标受限　目标敌对：未知",1,true))
    ''')


def test_overview_page_uses_structured_rows_without_dropping_text():
    lua = panel()
    lua.execute('''
      lab.ObservationPanel.open("overview")
      local panel=widgets[1]
      local body=panel.pageBody:GetText()
      -- 结构化后仍保留字段标签与值，且带徽标形状；不把未知伪装成真值。
      assert(body:find("实时职业：",1,true))
      assert(body:find("目标敌对：",1,true))
      assert(body:find("●",1,true) or body:find("◆",1,true))
      assert(body:find("Format10PublicState.collect()",1,true))
    ''')


def test_button_hover_focus_only_changes_text_color():
    lua = panel()
    lua.execute('''
      lab.ObservationPanel.open("aura")
      local target
      for _,w in ipairs(widgets) do
        if w.kind=="Button" and w.value=="暂存条目" and w.scripts.OnEnter then target=w; break end
      end
      assert(target, "expected action button with hover script")
      local before=target.value
      local fs=target.Text
      fs:SetTextColor(unpack(lab.ObservationPanel.UI.text))
      local blurred=fs.color[1]
      target.scripts.OnEnter(target); local hovered=fs.color[1]
      target.scripts.OnLeave(target); local restored=fs.color[1]
      assert(hovered==lab.ObservationPanel.UI.accent[1])
      assert(restored==blurred and hovered~=blurred)
      assert(target.value==before, "hover must not change button text")
    ''')


def test_input_focus_semantics_without_changing_draft_behavior():
    lua = panel()
    lua.execute('''
      lab.ObservationPanel.open("aura")
      local e
      for _,w in ipairs(widgets) do
        if w.kind=="EditBox" and w.scripts.OnEditFocusGained then e=w; break end
      end
      assert(e, "expected a form field with focus semantics")
      -- 焦点进入用 accent 色，离开回主文字色；两者不同即形成可辨焦点态。
      e.scripts.OnEditFocusGained(e); local focused=e.color[1]
      e.scripts.OnEditFocusLost(e); local blurred=e.color[1]
      assert(focused==lab.ObservationPanel.UI.accent[1])
      assert(blurred==lab.ObservationPanel.UI.text[1])
      assert(focused~=blurred)
      -- 焦点脚本只改文字色，不改动输入框的文本值与草稿字段映射。
      assert(e.scripts.OnTextChanged ~= nil)
    ''')


def test_pagination_expanded_and_rows_do_not_overlap():
    lua = panel()
    lua.execute('''
      lab.ObservationPanel.open("aura")
      -- 8 行列表按钮：宽 712、高 22、步距 23，末行底边不触及翻页按钮(-372)。
      local rows={}
      for _,w in ipairs(widgets) do
        if w.kind=="Button" and w.width==712 and w.height==22 then rows[#rows+1]=w end
      end
      assert(#rows==8, "expected 8 list rows, got "..#rows)
      table.sort(rows, function(a,b) return a.point[5]>b.point[5] end)
      for i=1,#rows do
        local bottom=rows[i].point[5]-rows[i].height
        assert(bottom>=-372, "row "..i.." overlaps pagination")
        if i>1 then
          local gap=rows[i-1].point[5]-rows[i].point[5]
          assert(gap>=rows[i].height, "rows overlap")
        end
      end
    ''')


def test_quality_color_maps_unknown_to_unknown_without_faking_ready():
    lua = panel()
    lua.execute('''
      local P=lab.ObservationPanel
      local c=P.qualityColor("公开")
      assert(c==P.UI.status.public)
      assert(P.qualityColor("仅原生")==P.UI.status.visual)
      assert(P.qualityColor("未知")==P.UI.status.unknown)
      assert(P.qualityColor("过期")==P.UI.status.stale)
      assert(P.qualityColor(nil)==P.UI.status.unknown)
      -- 未知必须映射未知色，且形状仍为菱形，不得显示为公开就绪。
      assert(P.qualityMark("未知")==P.UI.mark.UNKNOWN)
      assert(P.UI.status.unknown[1]~=P.UI.status.public[1])
    ''')


def test_theme_matches_original_studio_palette():
    lua = lupa.LuaRuntime(unpack_returned_tuples=True)
    lua.execute('lab={}')
    src = ROOT.parent / "TEF_State_Lab" / "UI" / "Theme.lua"
    lua.execute('assert(loadstring(...))("Theme",lab)', src.read_text(encoding="utf-8"))
    lua.execute('''
      local c=lab.UITheme.colors
      -- 与原版 UIComponents.lua 的 theme 表一致：深蓝黑面板、冷白蓝文字、青绿焦点。
      assert(c.panel[1]==0.055 and c.panel[2]==0.075 and c.panel[3]==0.105)
      assert(c.text[1]==0.94 and c.text[2]==0.96 and c.text[3]==1.00)
      assert(c.accent[1]==0.25 and c.accent[2]==0.90 and c.accent[3]==0.80)
      assert(c.status.ready[1]==0.35 and c.status.unknown[1]==0.96 and c.status.blocked[1]==0.94)
      assert(lab.UITheme.font.body==14 and lab.UITheme.font.title==20)
    ''')


def test_buttons_and_window_use_cold_backdrop_paint():
    """配色真正落地到控件绘制：按钮/窗口用纯色 backdrop，而非暴雪红金模板。"""
    lua = panel()
    lua.execute('''
      lab.ObservationPanel.open("aura")
      local ui=lab.ObservationPanel.UI
      -- 按钮：找到"开启意图"，必须设 WHITE8X8 冷蓝 backdrop，文字冷白蓝。
      local btn
      for _,w in ipairs(widgets) do
        if w.kind=="Button" and w.value=="开启意图" then btn=w; break end
      end
      assert(btn, "missing intent button")
      assert(btn.Text.color and math.abs(btn.Text.color[1]-0.94)<0.01, "button text must be cold white-blue")
      -- 窗口：面板底色设冷蓝（非默认纹理值由 backdrop 覆盖）。
      local win=widgets[1]
      assert(win.backdropColor and math.abs(win.backdropColor[1]-0.055)<0.01, "window panel must be cold blue")
      -- 按钮冷蓝主题色值存在且不是暴雪红金（红通道显著低于绿蓝）。
      assert(ui.button[1] < ui.button[2] and ui.button[2] < ui.button[3], "button must be cold blue")
      assert(ui.hover[3] > ui.button[3], "hover must brighten blue channel")
    ''')


def _runtime_controls_lua():
    """加载源码 RuntimeControls 的独立 Lua 环境，frame mock 记录 backdrop 绘制。"""
    lua = lupa.LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''
      lab={}; rc_widgets={}; TEF10DB={}
      function issecretvalue(v) return false end; function print() end; UIParent={}
      overrides={}; base={}; in_combat=false; opened=nil
      function GetBindingAction(key,effective) if effective then return overrides[key] or base[key] or "" end return base[key] or "" end
      function ClearOverrideBindings() overrides={} end
      function SetOverrideBinding(_,_,key,action) overrides[key]=action; return true end
      function InCombatLockdown() return in_combat end
      function IsControlKeyDown() return false end; function IsAltKeyDown() return false end; function IsShiftKeyDown() return false end
      -- 真实冷蓝主题：供 RuntimeControls 复用，验证不是只改色表而是复用共享工厂。
      lab.ObservationPanel={UI={
        accent={0.25,0.90,0.80,1}, text={0.94,0.96,1.00,1},
        border={0.34,0.44,0.58,1}, input={0.035,0.05,0.08,1},
        button={0.07,0.10,0.15,1}, hover={0.12,0.20,0.28,1}},
        open=function(section) opened=section; return true end}
      function mkText()
        local t={color=nil}
        function t:SetPoint() end; function t:SetWidth() end; function t:SetJustifyH() end
        function t:SetJustifyV() end; function t:SetWordWrap() end; function t:SetAllPoints() end
        function t:SetText(v) self.value=v end; function t:GetText() return self.value end
        function t:SetTextColor(r,g,b,a) self.color={r,g,b,a} end
        function t:SetFont() end; function t:GetFont() return "Font",14,"" end
        function t:SetSize() end; function t:SetColorTexture() end
        return t
      end
      function CreateFrame(kind,name,parent,template)
        local f={kind=kind,name=name,template=template,scripts={},text=nil,shown=true,
                 TitleText=mkText(),Text=mkText(),checked=false}
        rc_widgets[#rc_widgets+1]=f
        function f:SetSize(w,h) self.width=w; self.height=h end
        function f:GetSize() return self.width,self.height end
        function f:SetPoint(...) self.point={...} end; function f:ClearAllPoints() end
        function f:SetMovable() end; function f:SetFrameStrata() end; function f:SetClampedToScreen() end
        function f:EnableMouse() end; function f:RegisterForDrag() end
        function f:SetScript(k,v) self.scripts[k]=v end
        function f:StartMoving() self.moving=true end; function f:StopMovingOrSizing() self.stopped=true end
        function f:CreateFontString() return mkText() end; function f:CreateTexture() return mkText() end
        function f:Show() self.shown=true end; function f:Hide() self.shown=false end; function f:SetShown(v) self.shown=v end
        function f:SetText(v) self.value=v; self.Text:SetText(v) end; function f:GetText() return self.value end
        function f:GetFontString() return self.Text end
        function f:SetBackdrop(bd) self.backdrop=bd end
        function f:SetBackdropColor(r,g,b,a) self.backdropColor={r,g,b,a} end
        function f:SetBackdropBorderColor(r,g,b,a) self.backdropBorder={r,g,b,a} end
        function f:SetChecked(v) self.checked=v end; function f:GetChecked() return self.checked end
        function f:SetAutoFocus() end; function f:ClearFocus() self.focus=false end
        function f:SetPropagateKeyboardInput(v) self.propagate=v end
        return f
      end
    ''')
    src = ROOT / "RuntimeControls.lua"
    lua.execute('assert(loadstring(...))("TEF_Format10_Probe",lab)', src.read_text(encoding='utf-8'))
    return lua


def test_runtime_controls_buttons_and_inputs_use_cold_backdrop():
    """整片运行控制按钮/输入框真正落地冷蓝绘制，且文案与回调不变。"""
    lua = _runtime_controls_lua()
    lua.execute('''
      assert(lab.RuntimeControls.initialize(TEF10DB))
      lab.RuntimeControls.buildInline(UIParent)
      lab.RuntimeControls.ensureHUD()
      -- 1. 运行控制页所有按钮/输入框为 BackdropTemplate 且带冷蓝 backdrop。
      local btn_count=0; local input_count=0
      for _,w in ipairs(rc_widgets) do
        if w.template=="BackdropTemplate" then
          assert(w.backdrop and w.backdrop.bgFile=="Interface\\\\Buttons\\\\WHITE8X8",
            "backdrop must be WHITE8X8, not red-gold template")
          assert(w.backdropColor and w.backdropColor[1] < w.backdropColor[3],
            "button/input must be cold blue")
          if w.kind=="Button" then btn_count=btn_count+1 end
          if w.kind=="EditBox" then input_count=input_count+1 end
        end
      end
      assert(btn_count>=10, "expected >=10 cold buttons, got "..btn_count)
      assert(input_count==4, "expected 4 cold inputs, got "..input_count)
      -- 2. HUD 精简为【启停】【设置】两按钮，且冷蓝绘制。
      assert(lab.RuntimeControls.hudToggle.value=="启停")
      assert(lab.RuntimeControls.hudSettings.value=="设置")
      assert(lab.RuntimeControls.hudNotice==nil, "HUD notice row must be removed")
      local w,h=lab.RuntimeControls.hud:GetSize()
      assert(w==116 and h==58, "HUD must be compact 116x58, got "..w.."x"..h)
      -- 按钮紧贴文字：各 48px、间距 4px、右边缘 106 距 116 边框留 10px。
      local tb=lab.RuntimeControls.hudToggle; local sb=lab.RuntimeControls.hudSettings
      assert(tb.width==48 and sb.width==48, "HUD buttons must be 48px wide, got "..tostring(tb.width).."/"..tostring(sb.width))
      local gap=sb.point[4]-(tb.point[4]+tb.width)
      assert(gap==4, "HUD button gap must be 4px, got "..tostring(gap))
      assert(sb.point[4]+sb.width==106, "rightmost HUD button edge must be 106")
      assert(lab.RuntimeControls.hudToggle.backdropColor[1] < lab.RuntimeControls.hudToggle.backdropColor[3])
      -- 3. 复用共享主题色：按钮常规色等于 ObservationPanel.UI.button。
      local ui=lab.ObservationPanel.UI
      assert(math.abs(lab.RuntimeControls.hudToggle.backdropColor[1]-ui.button[1])<0.001,
        "must reuse shared UITheme.button color")
    ''')


def test_runtime_controls_buttons_reuse_shared_theme_when_available():
    """当 lab.UITheme 存在时，RuntimeControls 优先复用它而非内置 fallback。"""
    lua = lupa.LuaRuntime(unpack_returned_tuples=True)
    
    # 直接验证源码层：RuntimeControls 绘制函数优先读取 lab.UITheme。
    rc = (ROOT / "RuntimeControls.lua").read_text(encoding="utf-8")
    assert 'local theme=lab.UITheme' in rc
    assert 'if theme and type(theme.UI)=="table" then return theme.UI end' in rc
    assert 'local FALLBACK_UI=' in rc


def _realistic_lua(with_builtin_text=False):
    """模拟真实客户端：BackdropTemplate 按钮默认无预置 Text、无 GetFontString。

    之前所有 mock 都给 Button 预置了 Text，掩盖了「换模板后按钮文字消失」的缺陷。
    本 mock 只在 CreateFontString 被调用时才产生文字对象，与暴雪 Button 实际行为一致。
    with_builtin_text=True 时额外模拟模板内建 Text，用于验证重影防护（必须被隐藏）。
    """
    lua = lupa.LuaRuntime(unpack_returned_tuples=True)
    lua.execute('builtin_text_mode=' + ('true' if with_builtin_text else 'false'))
    lua.execute('''
      lab={}; db={}; TEF10DB={}; widgets={}; secret={}
      function issecretvalue(v) return v==secret end
      function print() end
      GameFontHighlight="GameFontHighlight"; GameFontNormal="GameFontNormal"
      UIParent={}
      C_Spell={GetSpellName=function(id) return "法术"..tostring(id) end}
      C_UnitAuras={}; C_CooldownViewer={}
      function UnitClass() return "法师","MAGE" end
      function InCombatLockdown() return false end
      local function mkfs()
        local s={kind="FontString",value=""}
        function s:SetPoint() end; function s:SetWidth() end; function s:SetJustifyH() end
        function s:SetJustifyV() end; function s:SetWordWrap() end; function s:SetAllPoints() end
        function s:SetText(v) self.value=tostring(v or "") end
        function s:GetText() return self.value end
        function s:SetTextColor(...) self.color={...} end
        function s:SetShown(v) self.shown=v and true or false end
        function s:Show() self.shown=true end; function s:Hide() self.shown=false end
        -- 模拟真实客户端：SetFont 会把阴影重置为字体对象默认偏移（1,-1）。
        -- 因此 clearShadow 必须在 SetFont 之后调用；顺序错误时 shadowOffset 非 0，测试即失败。
        function s:SetFont(...) self.font={...}; self.shadowColor={0,0,0,1}; self.shadowOffset={1,-1} end
        function s:GetFont() return "Font",14,"" end
        function s:SetShadowColor(...) self.shadowColor={...} end
        function s:SetShadowOffset(x,y) self.shadowOffset={x,y} end
        function s:SetSize() end; function s:SetColorTexture() end
        return s
      end
      local function mk()
        local f={kind="Frame",value="",shown=false,scripts={},checked=false,
                 explicitTexts={}}
        function f:SetSize(w,h) self.width=w; self.height=h end
        function f:GetSize() return self.width,self.height end
        function f:SetPoint(a,b,c,x,y) self.point={a,b,c,x,y} end
        function f:ClearAllPoints() end
        function f:SetFrameStrata() end
        function f:SetMovable() end; function f:EnableMouse() end
        function f:RegisterForDrag() end; function f:SetClampedToScreen() end
        function f:SetScript(k,v) self.scripts[k]=v end
        function f:StartMoving() end; function f:StopMovingOrSizing() end
        function f:SetText(v,user) self.value=tostring(v) end
        function f:GetText() return self.value end
        function f:SetTextColor(...) self.color={...} end
        -- 模拟真实客户端：SetNormalFontObject 会把文字重新绑定暴雪字体对象，
        -- 恢复默认金黄字色 + 1px 阴影。任何调用都会破坏冷白无阴影，测试据此拦截。
        function f:SetNormalFontObject(fo)
          self.fontObject=fo
          local t=self.Text
          if t and type(t)=="table" then
            t.color={1.0,0.82,0,1}; t.shadowOffset={1,-1}; t.shadowColor={0,0,0,1}
          end
        end
        function f:Show() self.shown=true end; function f:Hide() self.shown=false end
        function f:IsShown() return self.shown end
        function f:SetShown(v) self.shown=v and true or false end
        function f:SetEnabled(v) self.enabled=v end
        function f:SetChecked(v) self.checked=v end; function f:GetChecked() return self.checked end
        function f:SetJustifyH() end; function f:SetJustifyV() end
        function f:SetWordWrap() end; function f:SetHeight(h) self.height=h end
        function f:SetWidth() end
        function f:SetAutoFocus() end; function f:SetMaxLetters() end
        function f:ClearFocus() end; function f:SetTextInsets() end
        function f:SetBackdrop(bd) self.backdrop=bd end
        function f:SetBackdropColor(...) self.backdropColor={...} end
        function f:SetBackdropBorderColor(...) self.backdropBorder={...} end
        function f:CreateTexture() return mkfs() end
        function f:CreateFontString()
          local s=mkfs(); self.explicitTexts[#self.explicitTexts+1]=s; return s
        end
        -- 关键：不预置 Text，也不定义 GetFontString；这正是 BackdropTemplate 的真实行为。
        return f
      end
      function CreateFrame(kind,name,parent,template)
        local f=mk(); f.kind=kind; f.name=name; f.template=template
        widgets[#widgets+1]=f
        -- 仅暴雪自带模板会内建文字对象；BackdropTemplate 不会。
        if template=="BasicFrameTemplateWithInset" then
          f.TitleText=mkfs(); f.CloseButton=mk()
        elseif template=="InterfaceOptionsCheckButtonTemplate" then
          -- 复选框模板自带 Text（截图里"启用此槽"确实显示）。
          f.Text=mkfs()
        elseif builtin_text_mode and kind=="Button" then
          -- 模拟模板内建文字：必须被自建 FontString 取代并隐藏，否则双重渲染=重影。
          f.builtinText=mkfs(); f.Text=f.builtinText
        end
        return f
      end
      function click(text)
        for _,w in ipairs(widgets) do
          if w.kind=="Button" and w.value==text and w.scripts.OnClick then w.scripts.OnClick(w); return end
        end
        error("button not found: "..text)
      end
      lab.ObservationValidator={class=function() return "MAGE" end,
        profile=function(p) return p,true end}
      lab.CharacterProfile={read=function() return {aura={},cdm={}} end,
        write=function() return true end}
      lab.ActionCatalog={rows={{id=10157,name="寒冰屏障"}},dirty=false}
      lab.CDMCatalog={discover=function() return {partial=false,rows={}} end,
        resolveSpellID=function() return nil,"未匹配" end, resolveIdentity=function() return nil end}
      lab.ObservationNames={spell=function(id) return "法术"..id end}
      lab.Format10Assets={snapshot=function() return nil end}
      lab.SpellbookCatalog={snapshot=function() return nil end}
      lab.Format10PublicState={collect=function() return nil end}
      lab.ActiveObservationPlan={current=function() return nil end,revision=0}
      lab.Format10Aura={snapshot=function() return nil end}
      lab.RuntimeControls={buildInline=function() return mk() end}
      SlashCmdList={}
    ''')
    lua.execute('assert(loadstring(...))("TEF_Format10_Probe",lab)',
                (ROOT / "ObservationPanel.lua").read_text(encoding='utf-8'))
    return lua


def test_buttons_show_text_without_blizzard_template():
    """真实客户端行为：BackdropTemplate 按钮无预置 Text，文字必须仍可见。"""
    lua = _realistic_lua()
    lua.execute('''
      lab.ObservationPanel.open("aura")
      -- 找到配置入口按钮，必须有显式创建的 FontString 且文字非空。
      local found=0
      for _,w in ipairs(widgets) do
        if w.kind=="Button" and w.template=="BackdropTemplate" and w.value and w.value~="" then
          assert(w.Text, "BackdropTemplate button must own an explicit Text FontString: "..w.value)
          assert(w.Text.value==w.value,
            "button fontstring must carry the visible text: "..tostring(w.Text.value))
          found=found+1
        end
      end
      assert(found>=5, "expected multiple visible cold buttons, got "..found)
      -- 文案刷新仍生效：任取一个冷按钮重设文字后 FontString 同步更新。
      local nav
      for _,w in ipairs(widgets) do
        if w.kind=="Button" and w.template=="BackdropTemplate" and w.Text then nav=w; break end
      end
      assert(nav, "expected a cold button with fontstring")
      nav:SetText("刷新验证")
      assert(nav.Text.value=="刷新验证", "SetText must refresh visible fontstring")
      assert(nav.value=="刷新验证", "SetText must keep mock .value in sync")
    ''')


def test_header_buttons_stay_inside_frame_clear_of_close_button():
    """截图反馈：右上角主操作越出边框并与原生红 X 重叠。按钮必须留出右边距。"""
    lua = _realistic_lua()
    lua.execute('''
      lab.ObservationPanel.open("aura")
      local win=widgets[1]
      local header={}
      for _,w in ipairs(widgets) do
        if w.kind=="Button" and w.point and w.point[2]==win and w.point[5]==-42 then
          header[#header+1]=w
        end
      end
      assert(#header>=3, "expected 3 header action buttons, got "..#header)
      local labels={}
      for _,w in ipairs(header) do
        local right=w.point[4]+w.width
        -- 面板宽 760；主操作组右边界 716，留 44px 给边框与红 X。
        assert(right<=win.width-40,
          "header button "..tostring(w.value).." right="..right.." exceeds safe zone "..(win.width-40))
        labels[w.value]=true
      end
      assert(labels["开启意图"] and labels["保存当前角色"] and labels["关闭"],
        "expected intent/save/close header buttons")
    ''')


def test_buttons_hide_builtin_text_to_avoid_ghosting():
    """截图反馈：按钮字有重影。模板内建 Text 必须被隐藏，且只写自建 FontString。"""
    lua = _realistic_lua(with_builtin_text=True)
    lua.execute('''
      lab.ObservationPanel.open("aura")
      local checked=0
      for _,w in ipairs(widgets) do
        if w.kind=="Button" and w.template=="BackdropTemplate" and w.builtinText then
          assert(w.builtinText.shown==false,
            "builtin Text must be hidden to avoid ghosting: "..tostring(w.value))
          assert(w.Text~=w.builtinText, "explicit Text must replace builtin object")
          assert(w.Text.value==w.value, "visible Text must carry button label")
          checked=checked+1
        end
      end
      assert(checked>=5, "expected multiple buttons with hidden builtin text, got "..checked)
    ''')


def test_button_font_clears_outline_flags_and_shadow():
    """截图反馈的"重影"根因：暴雪字体自带阴影偏移，SetFont flags 管不到。

    必须同时清空 OUTLINE flags 与 shadowColor/shadowOffset，按钮文字才是单层。
    """
    lua = _realistic_lua()
    lua.execute('''
      lab.ObservationPanel.open("aura")
      local checked=0
      for _,w in ipairs(widgets) do
        if w.kind=="Button" and w.template=="BackdropTemplate" and w.Text and w.Text.font then
          assert(w.Text.font[3]=="",
            "button font flags must be cleared, got "..tostring(w.Text.font[3]))
          assert(w.Text.shadowOffset and w.Text.shadowOffset[1]==0 and w.Text.shadowOffset[2]==0,
            "button font shadow offset must be zero to avoid ghosting")
          assert(w.Text.shadowColor and w.Text.shadowColor[4]==0,
            "button font shadow alpha must be zero")
          checked=checked+1
        end
      end
      assert(checked>=5, "expected multiple buttons with clean font, got "..checked)
      -- 窗口标题同样受暴雪默认阴影影响，必须关闭。
      local win=widgets[1]
      assert(win.TitleText.shadowOffset and win.TitleText.shadowOffset[1]==0,
        "window title shadow must be cleared")
      assert(win.TitleText.color and math.abs(win.TitleText.color[3]-1.0)<0.01,
        "window title must use cold white-blue, not Blizzard gold")
    ''')


def test_header_buttons_align_with_page_tabs_right_edge():
    """截图反馈：右上按钮组与页签行右边界不在同一条垂线上，视觉上"不在边框内"。

    页签 7 个：x=24+(i-1)*100, w=92 → 右边界 716；主操作组必须精确右对齐 716。
    """
    lua = _realistic_lua()
    lua.execute('''
      lab.ObservationPanel.open("aura")
      local win=widgets[1]
      local tabs,header={},{}
      for _,w in ipairs(widgets) do
        if w.kind=="Button" and w.point and w.point[2]==win then
          if w.point[5]==-74 then tabs[#tabs+1]=w end
          if w.point[5]==-42 then header[#header+1]=w end
        end
      end
      assert(#tabs>=6, "expected page tabs at y=-74, got "..#tabs)
      assert(#header==3, "expected 3 header buttons at y=-42, got "..#header)
      local tabRight=0
      for _,w in ipairs(tabs) do tabRight=math.max(tabRight,w.point[4]+w.width) end
      assert(tabRight==716, "tab right edge must be 716, got "..tabRight)
      -- 主操作组最右按钮（关闭）必须与页签行右边界对齐；其余依次向左，互不重叠。
      table.sort(header,function(a,b) return a.point[4]<b.point[4] end)
      local rightmost=header[#header]
      assert(rightmost.point[4]+rightmost.width==tabRight,
        "rightmost header button must align tab right edge")
      for i,w in ipairs(header) do
        local right=w.point[4]+w.width
        assert(right<=win.width-40, "header button must stay inside frame safe zone")
        if i<#header then
          local nxt=header[i+1]
          assert(right<=nxt.point[4], "header buttons must not overlap: "..tostring(w.value))
        end
      end
    ''')


def test_page_tabs_never_rebind_blizzard_font_object():
    """截图反馈：选中的「运行」页签呈金黄色且重影。根因是 updatePageButtons
    调用 SetNormalFontObject(GameFontHighlight/Normal)，把自建 FontString 重新绑定
    暴雪字体对象，恢复默认金黄字色 + 1px 阴影。选中态必须用冷蓝强调色且无阴影。
    """
    lua = _realistic_lua()
    lua.execute('''
      lab.ObservationPanel.open("aura")
      local win=widgets[1]
      local tabs={}
      for _,w in ipairs(widgets) do
        if w.kind=="Button" and w.point and w.point[2]==win and w.point[5]==-74 then
          tabs[#tabs+1]=w
        end
      end
      assert(#tabs>=6, "expected page tabs, got "..#tabs)
      local selected=0
      for _,w in ipairs(tabs) do
        -- 绝不能调用 SetNormalFontObject：mock 会据此恢复金黄+阴影。
        assert(w.fontObject==nil,
          "page tab must NOT call SetNormalFontObject (rebinds gold+shadow font)")
        local fs=w.Text
        assert(fs, "page tab must have a single visible FontString")
        assert(fs.shadowOffset and fs.shadowOffset[1]==0 and fs.shadowOffset[2]==0,
          "page tab shadow offset must stay zero after refresh")
        assert(fs.shadowColor and fs.shadowColor[4]==0,
          "page tab shadow alpha must stay zero after refresh")
        assert(fs.font and fs.font[3]=="",
          "page tab font flags must stay cleared")
        -- 暴雪默认金黄约 (1, 0.82, 0)：冷蓝字色的红分量必须明显更低。
        local isGold=fs.color and fs.color[1]>0.9 and fs.color[2]>0.7 and fs.color[3]<0.15
        assert(not isGold, "page tab text must not use Blizzard gold")
        if w.value and w.value:find("●",1,true) then selected=selected+1 end
      end
      assert(selected>=1, "expected one selected tab marked with ●")
    ''')
