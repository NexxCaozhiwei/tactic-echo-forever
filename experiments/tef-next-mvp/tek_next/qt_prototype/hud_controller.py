"""HUD本地控制及只读游戏状态适配；不控制游戏门禁，不新增发键。"""
from PySide6.QtCore import QObject
from hud_visual_state import game_dot_state

class HudController(QObject):
    def __init__(self,workbench):
        super().__init__(workbench);self.w=workbench;h=workbench.hud;s=workbench.settings
        # 旧版locked同时含穿透；新键不存在时保留旧体验。
        legacy=s.value('hud/locked',False,type=bool)
        h.set_locked(legacy);h.set_mouse_passthrough(s.value('hud/mouse_passthrough',legacy,type=bool))
        h.set_visual_options(binding=s.value('hud/show_binding',True,type=bool),glow=s.value('hud/command_glow',True,type=bool),press=s.value('hud/command_press',True,type=bool))
        h.control_requested.connect(self.command);h.position_changed.connect(self.save)
    def command(self,action):
        w=self.w;active=w.priority_active or w.maintenance_active
        if action=='front':w.bring_to_front()
        elif action=='gate':w.open_hud_gate_round()
        elif action=='close_or_single':w.close_or_single_hud()
        elif action=='start' and not active:w.toggle_dispatch(True)
        elif action=='pause' and active:w.toggle_dispatch(False)
        elif action=='toggle':w.toggle_dispatch(not active)
        w.sync_dispatch_toggle()
    def sync(self,fields,fresh):
        self.w.hud.set_control_state(game_dot_state(fields.get('游戏派发控制') if isinstance(fields,dict) else None,fresh),self.w.priority_active or self.w.maintenance_active)
    def save(self):
        h=self.w.hud;s=self.w.settings
        for key,value in {'locked':h.locked,'mouse_passthrough':h.passthrough,'show_binding':h.show_binding,'command_glow':h.command_glow,'command_press':h.command_press,'position':h.pos()}.items():s.setValue('hud/'+key,value)
        s.sync()
    def apply_dialog(self,dialog):
        h=self.w.hud;h.set_locked(dialog.hud_locked.isChecked());h.set_mouse_passthrough(dialog.hud_passthrough.isChecked())
        h.set_visual_options(binding=dialog.hud_binding.isChecked(),glow=dialog.hud_glow.isChecked(),press=dialog.hud_press.isChecked());self.save()
