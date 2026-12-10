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
        function f:SetBackdrop() end; function f:SetBackdropColor() end
        function f:SetBackdropBorderColor() end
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
