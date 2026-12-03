"""Windows 只读观察控制台和文字叠加层。"""
import argparse
import ctypes
from ctypes import wintypes
import json
import os
import platform
import statistics
import sys
import time
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog
from pathlib import Path
import win32api
import win32con
import win32gui
import win32process
from PIL import ImageGrab
from protocol import decode, describe_cast_only, describe_aura_only, effective_auras
from state_store import StateStore
from diagnostics import SessionLog
from environment_state import EnvironmentState
from aura_catalog import AURAS, NATIVE_CONDITIONS
from visual_colors import condition_states
from locator import locate_matrix
from layout import apply_fixed_layout
from batch_catalog import BatchCatalog, describe_bindings
from name_catalog import NameCatalog
from asset_manifest import read_manifest
from blp_poc import convert_blp


HUD_FONT_DEFAULT = 12
HUD_FONT_MIN = 10
HUD_FONT_MAX = 24

SLOT_KEYS = {1:'Q',2:'E',3:'R',4:'F',5:'1',6:'2',7:'3',8:'4',9:'5',10:'Z',11:'X',12:'C',13:'V',14:'T',15:'G',16:'F1',17:'F2',18:'F3',19:'F4',20:'`',24:'6',25:'7',26:'8',27:'9',28:'0',29:'-',30:'='}

def slot_key(token):
    base = SLOT_KEYS.get(token % 64)
    return (('', 'ALT-', 'CTRL-', 'SHIFT-')[token // 64] + base) if base and 0 <= token < 256 else None


def create_hud_text(parent, font_size=HUD_FONT_DEFAULT):
    """使用物理像素字号，窗口缩小时仍可滚动查看全部状态。"""
    container = tk.Frame(parent, bg="#102030")
    container.pack(fill="both", expand=True)
    scrollbar = tk.Scrollbar(container, orient="vertical")
    scrollbar.pack(side="right", fill="y")
    text = tk.Text(container, font=("Microsoft YaHei", -font_size), wrap="word",
                   fg="white", bg="#102030", padx=12, pady=10,
                   borderwidth=0, highlightthickness=0, cursor="arrow",
                   yscrollcommand=scrollbar.set, state="disabled", takefocus=False)
    text.pack(side="left", fill="both", expand=True)
    scrollbar.config(command=text.yview)
    def scroll_wheel(event):
        steps = int(event.delta / 120) if event.delta else 0
        if not steps and event.delta:
            steps = 1 if event.delta > 0 else -1
        if steps:
            text.yview_scroll(-3 * steps, "units")
        return "break"
    text.bind("<MouseWheel>", scroll_wheel)
    scrollbar.bind("<MouseWheel>", scroll_wheel)
    return text


def edit_preview_text(last_valid_text):
    if not last_valid_text:
        return "查看／编辑 HUD：观察已暂停；暂无可查看的有效快照。"
    return "查看／编辑 HUD：观察已暂停；以下为上次有效快照，不代表当前状态。\n\n" + last_valid_text


def set_hud_text(widget, content):
    """刷新时保留滚动位置，避免每次采样把用户带回顶部。"""
    position = widget.index("@0,0")
    at_bottom = widget.yview()[0] > 0 and widget.yview()[1] >= 0.999
    widget.config(state="normal")
    widget.delete("1.0", "end")
    widget.insert("1.0", content)
    widget.config(state="disabled")
    widget.update_idletasks()
    if at_bottom:
        widget.see("end")
    else:
        widget.yview(position)


def set_hud_font_size(widget, size):
    """调整字号并保留浏览位置。"""
    position = widget.index("@0,0")
    at_bottom = widget.yview()[0] > 0 and widget.yview()[1] >= 0.999
    widget.configure(font=("Microsoft YaHei", -size))
    widget.update_idletasks()
    if at_bottom:
        widget.see("end")
    else:
        widget.yview(position)


def log_directory():
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent / "tef-next-mvp-data" / "logs"
    return Path(__file__).resolve().parents[1] / "logs"


def diagnostics_path():
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent / "tef-next-mvp-data" / "diagnostics.json"
    return Path(__file__).with_name("diagnostics.json")


def hud_settings_path():
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent / "tef-next-mvp-data" / "hud-settings.json"
    return Path(__file__).with_name("hud-settings.json")


def load_hud_font_size(path):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        value = data.get("font_size") if isinstance(data, dict) else None
        if type(value) is int and HUD_FONT_MIN <= value <= HUD_FONT_MAX:
            return value, ""
        return HUD_FONT_DEFAULT, "字号设置无效，已使用默认值"
    except FileNotFoundError:
        return HUD_FONT_DEFAULT, ""
    except (OSError, UnicodeError, ValueError):
        return HUD_FONT_DEFAULT, "字号设置读取失败，已使用默认值"


def save_hud_font_size(path, size):
    if type(size) is not int or not HUD_FONT_MIN <= size <= HUD_FONT_MAX:
        raise ValueError("字号必须是 10～24 的整数")
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".tmp")
    temp.write_text(json.dumps({"font_size": size}, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(temp, path)

try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except (AttributeError, OSError):
    pass

query_process_path = ctypes.windll.kernel32.QueryFullProcessImageNameW
query_process_path.argtypes = (wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD))
query_process_path.restype = wintypes.BOOL


def game_window():
    """只接纳前台 WoW 可执行程序的顶层窗口。"""
    hwnd = win32gui.GetForegroundWindow()
    if not hwnd or not win32gui.IsWindowVisible(hwnd) or win32gui.IsIconic(hwnd):
        return None
    try:
        _, pid = win32process.GetWindowThreadProcessId(hwnd)
        process = win32api.OpenProcess(win32con.PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        try:
            buf = ctypes.create_unicode_buffer(32768)
            length = wintypes.DWORD(len(buf))
            if not query_process_path(int(process), 0, buf, ctypes.byref(length)):
                return None
            if Path(buf.value).name.lower() not in ("wow.exe", "wowb.exe", "wowclassic.exe", "wowclassicb.exe"):
                return None
        finally:
            process.Close()
        left, top = win32gui.ClientToScreen(hwnd, (0, 0))
        rect = win32gui.GetClientRect(hwnd)
        if rect[2] <= 0 or rect[3] <= 0:
            return None
        return left, top, left + rect[2], top + rect[3]
    except Exception:
        return None


def overlaps(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


class Freshness:
    def __init__(self):
        self.identity = None
        self.changed = 0.0
        self.confirmed = False

    def update(self, obs, now):
        identity = obs.session, obs.tick
        if self.identity is None or self.identity[0] != obs.session:
            self.identity, self.changed, self.confirmed = identity, now, False
        elif identity != self.identity:
            self.identity, self.changed, self.confirmed = identity, now, True
        if now - self.changed >= 1.5:
            self.confirmed = False
            return "STALE"
        return "有效" if self.confirmed else "等待新心跳"

    def reset(self):
        self.identity, self.changed, self.confirmed = None, 0.0, False


class Monitor:
    def __init__(self, args):
        apply_fixed_layout(args)
        self.args = args
        self.root = tk.Tk()
        self.root.title("TEF 状态实验控制台")
        self.root.geometry("720x540")
        self.root.minsize(660,400)
        self.root.configure(bg="#102030")
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.hud = tk.Toplevel(self.root)
        self.hud.withdraw()
        self.hud.overrideredirect(True)
        self.hud.attributes("-topmost", True)
        self.hud.attributes("-alpha", 0.9)
        self.hud.configure(bg="#102030")
        font_size, font_message = load_hud_font_size(hud_settings_path())
        self.label = create_hud_text(self.hud, font_size)
        set_hud_text(self.label, "等待观察")
        self.visual_label = tk.Label(self.hud, text="", bg="#102030", fg="#ffe28a", anchor="w")
        self.visual_label.pack(fill="x", padx=12, pady=(0, 8))
        self.visual_photo = None
        self.label.bind("<ButtonPress-1>", self.drag_start)
        self.label.bind("<B1-Motion>", self.drag_move)
        self.label.bind("<ButtonPress-3>", self.resize_start)
        self.label.bind("<B3-Motion>", self.resize_move)
        self.status = tk.StringVar(value="等待游戏窗口")
        self.location_status = tk.StringVar(value="固定读取：同一AP矩阵(16,128)，32×35格，每格3×3像素")
        self.position = (160, 60)
        self.dimensions = (800, 620)
        self.editing = False
        self.visible = False
        self.last_game_rect = None
        self.latest = "等待观察"
        self.last_valid_text = ""
        self.last_valid_obs = None
        self.shown_text = ""
        self.fresh = Freshness()
        self.store = StateStore()
        self.batch_catalog = BatchCatalog()
        self.name_catalog = NameCatalog()
        self.environment = EnvironmentState()
        self.samples = {"capture": [], "decode": [], "render": []}
        self.good = self.invalid = self.errors = 0
        self.capture_attempts = 0
        self.log = SessionLog(log_directory())
        self.log_state = None
        self.log_snapshot = None
        self.color_snapshot = None
        self.locate_requested = False
        self.next_locate_at = 0.0
        self.log_time = time.monotonic()
        self.root.report_callback_exception = self.callback_error
        self.started = time.monotonic()
        self.cpu_started = time.process_time()
        self.x = tk.StringVar(value=str(args.x))
        self.y = tk.StringVar(value=str(args.y))
        self.size = tk.StringVar(value=str(args.size))
        tk.Label(self.root, text="固定采样区域，插件与桌面端统一；不需要输入坐标", bg="#102030", fg="white",
                 font=("Microsoft YaHei", 11)).pack(anchor="w", padx=16, pady=(12, 4))
        row = tk.Frame(self.root, bg="#102030"); row.pack(anchor="w", padx=16)
        for name, var in (("横坐标", self.x), ("纵坐标", self.y), ("每格像素", self.size)):
            tk.Label(row, text=name, bg="#102030", fg="white").pack(side="left")
            tk.Entry(row, width=6, textvariable=var, state="readonly").pack(side="left", padx=(4, 12))
        buttons = tk.Frame(self.root, bg="#102030"); buttons.pack(anchor="w", padx=16, pady=10)
        tk.Button(buttons, text="定位诊断", command=self.request_location).pack(side="left", padx=(0, 8))
        self.edit_button = tk.Button(buttons, text="查看／编辑 HUD", command=self.toggle_edit)
        self.edit_button.pack(side="left", padx=(0, 8))
        tk.Button(buttons, text="查看奥冲对照", command=self.show_arcane_probe).pack(side="left", padx=(0, 8))
        tk.Button(buttons, text="关闭实验", command=self.close).pack(side="left")
        font_row = tk.Frame(self.root, bg="#102030"); font_row.pack(anchor="w", padx=16, pady=(0, 8))
        tk.Label(font_row, text="HUD 字号（像素，10～24）", bg="#102030", fg="white").pack(side="left")
        self.font_size = tk.StringVar(value=str(font_size))
        font_entry = tk.Spinbox(font_row, from_=HUD_FONT_MIN, to=HUD_FONT_MAX, width=5, textvariable=self.font_size)
        font_entry.pack(side="left", padx=8)
        font_entry.bind("<Return>", lambda event: self.apply_font_size())
        tk.Button(font_row, text="应用字号", command=self.apply_font_size).pack(side="left")
        tk.Label(font_row, text="  测试技能 ID", bg="#102030", fg="white").pack(side="left")
        self.expected_spell=tk.StringVar(value="")
        tk.Entry(font_row, width=10, textvariable=self.expected_spell).pack(side="left", padx=6)
        view_row=tk.Frame(self.root,bg="#102030"); view_row.pack(anchor="w",padx=16,pady=(0,4))
        tk.Label(view_row,text="HUD 内容",bg="#102030",fg="white").pack(side="left")
        self.hud_view=tk.StringVar(value="动作与按键")
        tk.OptionMenu(view_row,self.hud_view,"动作与按键","目标与人数","施法","光环").pack(side="left",padx=6)
        tk.Button(view_row,text="查看公开资源清单",command=self.open_asset_manifest).pack(side="left",padx=8)
        self.font_status = tk.StringVar(value=font_message)
        tk.Label(self.root, textvariable=self.font_status, bg="#102030", fg="#ffe28a", anchor="w").pack(fill="x", padx=16)
        tk.Label(self.root, textvariable=self.location_status, bg="#102030", fg="#7de3ce", anchor="w",
                 justify="left", wraplength=660).pack(fill="x", padx=16, pady=(0,8))
        tk.Label(self.root, textvariable=self.status, bg="#102030", fg="#ffe28a", anchor="w",
                 justify="left", wraplength=660).pack(fill="x", padx=16)
        self.log_status = tk.StringVar(value="日志：" + (self.log.path.name if self.log.path else "创建失败"))
        tk.Label(self.root, textvariable=self.log_status, bg="#102030", fg="white", anchor="w",
                 justify="left", wraplength=660).pack(fill="x", padx=16)
        tk.Label(self.root, text="点击“查看／编辑 HUD”后可拖动右侧滚动条或滚动鼠标滚轮，左键拖动、右键调整大小；完成后点击锁定。\n查看时显示上次有效快照；锁定后恢复鼠标穿透和实时观察。", justify="left",
                 bg="#102030", fg="white", anchor="w", wraplength=660).pack(fill="x", padx=16, pady=8)
        if args.debug:
            self.status.set("调试常显：不代表游戏在线")
        self.log.write("start", protocol=9, debug=args.debug, cell_size=args.size, x=args.x, y=args.y,
                       system=platform.system(), release=platform.release(), python=platform.python_version())
        self.root.after(0, self.sample)
        self.root.after(100, self.render)

    def apply_font_size(self):
        try:
            value = int(self.font_size.get().strip())
            if not HUD_FONT_MIN <= value <= HUD_FONT_MAX:
                raise ValueError()
        except ValueError:
            self.font_status.set("字号必须是 10～24 的整数")
            return
        set_hud_font_size(self.label, value)
        try:
            save_hud_font_size(hud_settings_path(), value)
        except OSError:
            self.font_status.set("字号已应用，但保存失败；下次启动可能恢复默认值")
            return
        self.font_status.set(f"HUD 字号已保存：{value} 像素")

    def request_location(self):
        if self.editing:
            self.editing = False
            self.edit_button.config(text="查看／编辑 HUD")
            self.native_style()
        self.locate_requested = True
        self.next_locate_at = 0.0
        self.fresh.reset()
        self.store.invalidate("DISCONNECTED", "请求自动定位")
        self.location_status.set("定位诊断已排队，切回游戏后检查；正常读取始终使用固定位置")
        self.log.write("matrix_search_requested", source="button")

    def callback_error(self, exc_type, exc_value, tb):
        self.errors += 1
        self.store.invalidate("INVALID", "界面回调异常")
        self.visible = False
        self.log.write("callback_error", error_type=exc_type.__name__)
        self.status.set("界面回调异常：" + exc_type.__name__)

    def note(self, status, reason=""):
        if status != "VALID": self.log_snapshot = None; self.color_snapshot = None; self.batch_catalog.clear(); self.environment.clear()
        state = (status, reason)
        if state != self.log_state:
            self.log.write("frame_state", status=status, reason=reason)
            self.log_state = state
        if self.log.error:
            self.log_status.set("日志写入停止：" + self.log.error)

    def record_observation(self, obs):
        fixed=[]
        if obs.batch:
            first=(obs.batch[-1]-1)*30+1
            fixed=[{"index":r.index,"spell_id":r.spell_id,"states":self.batch_catalog.signals(r.index,time.monotonic())}
                   for r in self.batch_catalog.ordered() if first<=r.index<first+30]
        summary = {"mode": obs.mode, "session": obs.session, "layout_complete": obs.layout_complete, "action_quality":obs.action_quality,"name_quality":obs.name_quality,"environment_quality":obs.environment_quality,"spell_event_quality":obs.spell_event_quality,"spell_event":obs.spell_event,"spell_queue_quality":obs.spell_queue_quality,"spell_event_queue":obs.spell_event_queue, "values": obs.values,
                   "resource_reasons": obs.resource_reasons, "skill_ids": obs.spells,
                   "skills": obs.skill_details, "public_aura_diagnostics": tuple((item[0], *v) for item, v in zip(AURAS, obs.auras)),
                   "native_status":obs.native_status, "aura_states":effective_auras(obs), "arcane_probe":obs.arcane_probe, "arcane_cdm":obs.arcane_cdm,
                   "resource_color_status":obs.resource_status, "resource_bands":obs.resource_bands, "power_type":obs.power_type, "target_health_band":obs.target_health_band, "cast_signals":obs.cast_signals,
                   "skill_context":obs.skill_context, "cooldown_visual_status":obs.cooldown_visual_status,
                   "cooldown_visual":obs.cooldown_visual,
                   "action_batch":obs.batch[:6]+obs.batch[7:] if obs.batch else None,
                   "fixed_skill_observations":fixed, "target_revision":obs.target_revision, "environment_page":obs.environment_page, "environment_pages":self.environment.values(time.monotonic()), "action_buttons":obs.action_buttons, "object_names":{f'{"item" if item else "spell"}:{id_}':name for (item,id_),name in self.name_catalog.names.items()}, "slot_keys":{str(i+1):slot_key(t) for i,t in enumerate(obs.slot_tokens) if slot_key(t)}, "binding_catalog":[{"spell_id":r.spell_id,"name":r.name,"bindings":r.bindings} for r in self.batch_catalog.ordered()]}
        if summary != self.log_snapshot:
            self.log.write("observation", **summary)
            self.log_snapshot = summary

    def native_style(self):
        self.hud.update_idletasks()
        hwnd = win32gui.GetParent(self.hud.winfo_id()) or self.hud.winfo_id()
        style = win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE)
        if self.editing:
            style &= ~(win32con.WS_EX_TRANSPARENT | 0x08000000)
        else:
            style |= win32con.WS_EX_TRANSPARENT | 0x08000000 | win32con.WS_EX_TOOLWINDOW
        win32gui.SetWindowLong(hwnd, win32con.GWL_EXSTYLE, style)
        win32gui.SetWindowPos(hwnd, win32con.HWND_TOPMOST, 0, 0, 0, 0,
                              win32con.SWP_NOMOVE | win32con.SWP_NOSIZE | win32con.SWP_NOACTIVATE | win32con.SWP_FRAMECHANGED)

    def binding_text(self,now):
        rows=self.batch_catalog.ordered()
        tokens=self.store.observation.slot_tokens if self.store.observation else ()
        current=self.environment.values(now).get(14)
        if current==0: current_text="空闲"
        elif current==254: current_text="当前技能不在已确认动作栏目录"
        elif current is None or current==4095: current_text="未知"
        else:
            row=self.batch_catalog.rows.get(current)
            current_text=(f"{self.name_catalog.get(False,row.spell_id) or row.name or '名称未知'}（ID {row.spell_id}）：{describe_bindings(row.bindings)}" if row else "等待技能身份")
        value=self.expected_spell.get().strip()
        if not value: expected="未输入测试技能 ID"
        elif not value.isascii() or not value.isdigit() or not 1<=int(value)<=16777215: expected="技能 ID 无效"
        else:
            spell=int(value); row=next((r for r in rows if r.spell_id==spell),None)
            expected=f"{self.name_catalog.get(False,spell) or row.name or '名称未知'}（ID {spell}）：{describe_bindings(row.bindings)}" if row else "未确认该精确 ID 的动作栏身份"
        lines=['TEF 状态观察｜动作与按键',f'当前施法：{current_text}',f'测试技能：{expected}',f'动作栏目录：{len(rows)}/{self.batch_catalog.total}（宏未解析 {self.batch_catalog.macros}）']
        if tokens:
            lines.append('动作按钮：技能 ID / 按键（? 为未确认）：')
            for i,(spell,key,states,is_macro,is_item) in enumerate(self.store.observation.action_buttons):
                if spell or key:
                    row=next((r for r in rows if r.spell_id==spell),None) if not is_item else None
                    name=self.name_catalog.get(is_item,spell) or (row.name if row and row.name else ('物品名称加载中' if is_item else '名称待同步'))
                    def flag(v,yes,no): return yes if v is True else no if v is False else '?'
                    cd,usable,shortage,rng=states
                    prefix=('物品·' if is_item else ('宏·' if is_macro else '技能·')) if spell else ''
                    lines.append(f'栏{i//12+1}-{i%12+1}：{prefix}{name if spell else "动作未知"} ID {spell or "?"} / {slot_key(key) or "?"}　{flag(cd,"冷却中","冷却结束")} {flag(usable,"可用","不可用")} {flag(shortage,"资源不足","资源足够")} {flag(rng,"范围内","范围外")}')
        else:
            lines.append('槽位按键：等待完整校验；请更新实验插件并重新加载')
        lines.append('技能身份及对应按键（分片接收）：')
        lines += [f'{self.name_catalog.get(False,r.spell_id) or r.name or "名称未知"}｜ID {r.spell_id}｜{describe_bindings(r.bindings)}' for r in rows]
        return '\n'.join(lines)

    def view_text(self,obs,now):
        view=self.hud_view.get()
        if view=="目标与人数": return self.environment.describe(now)
        if view=="施法": return describe_cast_only(obs)
        if view=="光环": return describe_aura_only(obs)
        return self.binding_text(now)

    def toggle_edit(self):
        if not self.editing and self.last_game_rect is None and not self.args.debug:
            self.status.set("请先切换到游戏，检测到窗口后再编辑 HUD")
            return
        self.editing = not self.editing
        self.edit_button.config(text="锁定 HUD" if self.editing else "查看／编辑 HUD")
        self.native_style()

    def drag_start(self, event):
        if self.editing:
            self.anchor = (event.x_root, event.y_root, *self.position)
            return "break"

    def drag_move(self, event):
        if self.editing and hasattr(self, "anchor"):
            x, y, ox, oy = self.anchor
            self.position = (ox + event.x_root-x, oy + event.y_root-y)
            if self.last_game_rect is not None:
                left=self.last_game_rect[0]+self.position[0]
                top=self.last_game_rect[1]+self.position[1]
                self.hud_rect=(left,top,left+self.dimensions[0],top+self.dimensions[1])
            return "break"

    def show_arcane_probe(self):
        self.hud_view.set("光环")
        if not self.editing:
            self.toggle_edit()
        if not self.editing:
            return
        snapshot=describe_aura_only(self.last_valid_obs) if self.last_valid_obs is not None else ""
        self.last_valid_text=snapshot
        self.latest=edit_preview_text(snapshot)
        set_hud_text(self.label,self.latest); self.shown_text=self.latest
        index=self.label.search("奥冲对照", "1.0", stopindex="end")
        if index:
            self.label.see(index)
        else:
            self.status.set("上次有效快照中没有奥冲对照，请先将游戏切到前台。")

    def open_asset_manifest(self):
        path=filedialog.askopenfilename(parent=self.root,title="选择实验插件 SavedVariables",filetypes=[("Lua 文件","*.lua")])
        if not path:
            return
        try:
            manifest=read_manifest(path)
        except (OSError,UnicodeError,ValueError,RecursionError) as exc:
            messagebox.showerror("资源清单不可读取",str(exc),parent=self.root)
            return
        window=tk.Toplevel(self.root)
        window.title("公开资源元数据（不包含图片）")
        window.geometry("720x480")
        heading="条目：{}　状态：{}".format(len(manifest["entries"]),"部分／未知" if manifest["partial"] else "已读取")
        tk.Label(window,text=heading,anchor="w").pack(fill="x",padx=12,pady=8)
        def convert_local():
            resource_id=simpledialog.askinteger("转换本地 BLP","请输入对应的 FileDataID：",parent=window,minvalue=1,maxvalue=2_147_483_647)
            if resource_id is None:
                return
            source=filedialog.askopenfilename(parent=window,title="选择已提取的 BLP 文件",filetypes=[("BLP 图像","*.blp")])
            if not source:
                return
            base=(Path(sys.executable).resolve().parent/"tef-next-mvp-data") if getattr(sys,"frozen",False) else Path(__file__).resolve().parents[1]/"logs"
            try:
                target=convert_blp(source,base/"resource-cache",resource_id)
            except (OSError,ValueError) as exc:
                messagebox.showerror("转换失败",str(exc),parent=window)
                return
            messagebox.showinfo("已转换",f"已保存至实验缓存：\n{target}\n请自行核对资源身份。",parent=window)
        tk.Button(window,text="转换已提取的 BLP",command=convert_local).pack(anchor="w",padx=12,pady=(0,8))
        content=tk.Text(window,wrap="none")
        scrollbar=tk.Scrollbar(window,orient="vertical",command=content.yview)
        content.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right",fill="y")
        content.pack(fill="both",expand=True,padx=(12,0),pady=(0,12))
        for entry in manifest["entries"]:
            content.insert("end","{}  ID {}  图标 {}  来源 {}  质量 {}\n".format(
                entry["category"],entry["objectID"],entry.get("fileDataID","未知"),entry["source"],entry["quality"]))
        content.configure(state="disabled")

    def resize_start(self, event):
        if self.editing: self.anchor = (event.x_root, event.y_root, *self.dimensions)

    def resize_move(self, event):
        if self.editing and hasattr(self, "anchor"):
            x, y, w, h = self.anchor
            self.dimensions = (max(300, w+event.x_root-x), max(140, h+event.y_root-y))

    def sample(self):
        searching = False
        try:
            rect = game_window()
            if rect is not None:
                self.last_game_rect = rect
            if rect is None and self.editing and self.last_game_rect is not None:
                rect = self.last_game_rect
                self.fresh.reset()
                self.store.invalidate("DISCONNECTED", "编辑时暂停观察")
                self.note("DISCONNECTED", "编辑时暂停观察")
                self.visual_label.config(image="", text=""); self.visual_photo = None
                self.latest = edit_preview_text(self.last_valid_text)
                x, y = rect[0] + self.position[0], rect[1] + self.position[1]
                self.hud_rect = (x, y, x+self.dimensions[0], y+self.dimensions[1])
                self.visible = True
                self.status.set(self.latest)
                self.root.after(200, self.sample)
                return
            if rect is None and not self.args.debug:
                self.fresh.reset(); self.store.invalidate("DISCONNECTED", "游戏未处于前台"); self.visual_label.config(image="", text=""); self.visual_photo = None; self.latest = "DISCONNECTED：游戏未处于前台"; self.visible = False
                self.note("DISCONNECTED", "游戏未处于前台")
                self.status.set(self.latest)
            else:
                if rect is None:
                    rect = (0, 0, win32api.GetSystemMetrics(0), win32api.GetSystemMetrics(1))
                x, y = rect[0] + self.args.x, rect[1] + self.args.y
                s = self.args.size
                area = (x, y, x+32*s, y+37*s)
                searching = self.locate_requested and time.monotonic() >= self.next_locate_at
                if searching:
                    self.visible = False
                    self.hud.withdraw()
                    self.location_status.set("自动定位：正在扫描游戏客户区…")
                hx, hy = rect[0] + self.position[0], rect[1] + self.position[1]
                hudrect = (hx, hy, hx+self.dimensions[0], hy+self.dimensions[1])
                if not searching and (x < rect[0] or y < rect[1] or area[2] > rect[2] or area[3] > rect[3]):
                    raise ValueError("观察区越界")
                if not searching and overlaps(area, hudrect):
                    self.fresh.reset(); self.store.invalidate("DISCONNECTED", "HUD 与观察区重叠"); self.visible = False
                    self.note("DISCONNECTED", "HUD 与观察区重叠")
                    self.status.set("HUD 与观察区重叠，请进入编辑模式并移动 HUD")
                    self.root.after(200, self.sample)
                    return
                bounds = rect if searching else area
                start = time.perf_counter()
                self.capture_attempts += 1
                image = ImageGrab.grab(bbox=bounds, all_screens=True)
                middle = time.perf_counter()
                if searching:
                    self.next_locate_at = time.monotonic()+2.0
                    ax, ay, s, obs = locate_matrix(image)
                    if (ax,ay,s) != (self.args.x,self.args.y,self.args.size):
                        raise ValueError(f"发现旧位置({ax},{ay})、格宽{s}；请重载新版插件，固定位置应为(16,128)、3像素")
                    area = (rect[0]+ax,rect[1]+ay,rect[0]+ax+32*s,rect[1]+ay+37*s)
                    if overlaps(area,hudrect):
                        raise ValueError("实验矩阵被HUD覆盖，请移动HUD后重试")
                    self.args.x,self.args.y,self.args.size = ax,ay,s
                    self.x.set(str(ax)); self.y.set(str(ay)); self.size.set(str(s))
                    self.locate_requested = False
                    self.log.write("matrix_located",x=ax,y=ay,cell_size=s,session=obs.session)
                    self.location_status.set(f"最近定位：横坐标 {ax}，纵坐标 {ay}，每格 {s} 像素")
                else:
                    cropped = image.crop((area[0]-bounds[0], area[1]-bounds[1], area[2]-bounds[0], area[3]-bounds[1]))
                    obs = decode(cropped, s)
                end = time.perf_counter()
                self.samples["capture"].append((middle-start)*1000)
                self.samples["decode"].append((end-middle)*1000)
                quality = self.store.accept(obs, time.monotonic())
                self.note(quality)
                if quality == "VALID":
                    self.batch_catalog.accept(obs,time.monotonic())
                    self.name_catalog.accept(obs)
                    self.environment.accept(obs,time.monotonic())
                    self.record_observation(obs)
                self.latest = ("调试常显\n" if self.args.debug else "") + (self.view_text(self.store.observation,time.monotonic()) if quality == "VALID" else ("等待新心跳" if quality == "WAITING" else quality))
                if quality == "VALID": self.last_valid_text = self.latest; self.last_valid_obs=self.store.observation
                self.good += quality == "VALID"
                self.visible = True
                self.hud_rect = hudrect
                geometry = "（区域不足，扩展不可用）" if quality == "VALID" and not obs.layout_complete else ""
                states={"VALID":"有效","TRUNCATED":"区域不足","SIMULATED":"模拟","NOT_CONFIGURED":"未配置","INVALID":"校验失败或不可识别","EMPTY":"无名称片段","BLOCKED":"等待动作扩展","UNKNOWN":"未知"}
                extension=(f'；动作扩展：{states.get(obs.action_quality,"未知")}；名称：{states.get(obs.name_quality,"未知")}；环境：{states.get(obs.environment_quality,"未知")}' if quality=="VALID" else "")
                self.status.set(quality + geometry + extension + ("（调试）" if self.args.debug else ""))
        except Exception as exc:
            self.invalid += 1
            if not isinstance(exc, ValueError): self.errors += 1
            self.fresh.reset()
            self.store.invalidate("INVALID", type(exc).__name__)
            self.note("INVALID", str(exc) if isinstance(exc, ValueError) else type(exc).__name__)
            self.visual_label.config(image="", text=""); self.visual_photo = None
            self.latest = "UNKNOWN / DISCONNECTED：" + (str(exc) if isinstance(exc, ValueError) else type(exc).__name__)
            self.status.set(self.latest)
            if searching:
                self.location_status.set("定位诊断失败：" + str(exc))
                self.locate_requested = False
            self.visible = not self.locate_requested and (self.args.debug or game_window() is not None)
            if self.visible and not hasattr(self, "hud_rect"): self.hud_rect = (120, 40, 640, 270)
        self.root.after(200, self.sample)

    def render(self):
        start = time.perf_counter()
        self.log.maintain()
        if time.monotonic() - self.log_time >= 60:
            self.log.write("heartbeat", attempts=self.capture_attempts, decoded=self.store.frames,
                           valid=self.good, invalid=self.invalid, expired=self.store.expired)
            self.log_time = time.monotonic()
            if self.log.error: self.log_status.set("日志写入停止：" + self.log.error)
        if self.visible:
            x, y, _, _ = self.hud_rect
            w, h = self.dimensions
            self.hud.geometry(f"{w}x{h}{x:+d}{y:+d}")
            if self.latest != self.shown_text:
                set_hud_text(self.label, self.latest); self.shown_text = self.latest
            if self.hud.state() == "withdrawn":
                self.native_style()
                self.hud.deiconify()
                self.native_style()
        else:
            self.hud.withdraw()
        self.samples["render"].append((time.perf_counter()-start)*1000)
        for values in self.samples.values():
            if len(values) > 10000: del values[:5000]
        self.root.after(100, self.render)

    def close(self):
        def stats(values):
            if not values: return None
            values = sorted(values)
            return {"count": len(values), "p50_ms": round(statistics.median(values), 3),
                    "p95_ms": round(values[int((len(values)-1)*.95)], 3), "max_ms": round(values[-1], 3)}
        self.log.write("stop", attempts=self.capture_attempts, decoded=self.store.frames, valid=self.good,
                       invalid=self.invalid, expired=self.store.expired, exceptions=self.errors,
                       log_dropped=self.log.dropped)
        try:
            memory = win32process.GetProcessMemoryInfo(win32api.GetCurrentProcess()).get("WorkingSetSize")
            try:
                dpi = ctypes.windll.user32.GetDpiForSystem()
            except (OSError, AttributeError):
                dpi = None
            result = {"elapsed_seconds": round(time.monotonic()-self.started, 2), "cpu_seconds": round(time.process_time()-self.cpu_started, 2),
                      "working_set_bytes": memory, "valid": self.good, "invalid": self.invalid, "exceptions": self.errors,
                      "capture_attempts": self.capture_attempts, "decoded_frames": self.store.frames,
                      "decode_rate": self.store.frames / self.capture_attempts if self.capture_attempts else None,
                      "expired": self.store.expired,
                      "timings": {key: stats(value) for key, value in self.samples.items()}, "debug": self.args.debug,
                      "environment": {"system": platform.system(), "release": platform.release(), "python": platform.python_version(),
                                      "primary_screen": [win32api.GetSystemMetrics(0), win32api.GetSystemMetrics(1)],
                                      "dpi": dpi, "capture": "Pillow ImageGrab"}}
            path = diagnostics_path()
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:
            pass
        self.root.destroy()


def main():
    parser = argparse.ArgumentParser(description="TEF 只读观察实验")
    parser.add_argument("--x", type=int, default=16, help=argparse.SUPPRESS)
    parser.add_argument("--y", type=int, default=128, help=argparse.SUPPRESS)
    parser.add_argument("--size", type=int, choices=(1, 2, 3, 4), default=3)
    parser.add_argument("--debug", action="store_true", help="调试常显，不代表游戏在线")
    parser.add_argument("--visual-x", type=int, help=argparse.SUPPRESS)
    parser.add_argument("--visual-y", type=int, default=0)
    parser.add_argument("--visual-width", type=int, default=300, choices=range(1, 801))
    parser.add_argument("--visual-height", type=int, default=128, choices=range(1, 601))
    parser.add_argument("--color-x", type=int, default=16, help=argparse.SUPPRESS)
    parser.add_argument("--color-y", type=int, default=192)
    parser.add_argument("--color-size", type=int, default=8, choices=range(1, 33))
    parser.add_argument("--smoke-test", action="store_true", help="创建界面后自动退出，仅供构建检查")
    args = parser.parse_args()
    monitor = Monitor(args)
    if args.smoke_test:
        monitor.root.withdraw()
        monitor.root.after(150, monitor.close)
    monitor.root.mainloop()


if __name__ == "__main__":
    main()
