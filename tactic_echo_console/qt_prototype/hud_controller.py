"""HUD本地控制及只读游戏状态适配；不控制游戏门禁，不新增发键。"""
from PySide6.QtCore import QObject
from hud_visual_state import game_dot_state,hud_lamp_state

class HudController(QObject):
    def __init__(self,workbench):
        super().__init__(workbench);self.w=workbench;h=workbench.hud;s=workbench.settings
        # 旧版locked同时含穿透；新键不存在时保留旧体验。
        legacy=s.value('hud/locked',False,type=bool)
        h.set_locked(legacy);h.set_mouse_passthrough(s.value('hud/mouse_passthrough',legacy,type=bool))
        h.set_visual_options(binding=s.value('hud/show_binding',True,type=bool),glow=s.value('hud/command_glow',True,type=bool),press=s.value('hud/command_press',True,type=bool))
        try:
            h.set_keycap_options(font_size=s.value('hud/keycap_font_size',11,type=int),
                                 position=s.value('hud/keycap_position','top_left'))
        except ValueError:
            h.set_keycap_options(font_size=h.KEYCAP_FONT_SIZE,position='top_left')
        h.control_requested.connect(self.command);h.position_changed.connect(self.save)
    def command(self,action):
        w=self.w;active=w.priority_active or w.maintenance_active
        if action=='front':w.bring_to_front()
        elif action=='left_advance':w.hud_left_advance()
        elif action=='hard_stop':w.hud_hard_stop()
        elif action=='start' and not active:w.toggle_dispatch(True)
        elif action=='pause' and active:w.toggle_dispatch(False)
        elif action=='toggle':w.hud_toggle_dispatch()
        w.sync_dispatch_toggle()
        fields=getattr(w,'latest_fields',None)
        self.sync(fields if isinstance(fields,dict) else {},getattr(w,'observation_status',None) in ('VALID','OBSERVING'))
    def sync(self,fields,fresh):
        # 本地三档状态机是点色唯一来源：Stop 硬停止=红，派发中=绿，意图开启未派发=蓝。
        # 游戏门禁读数只写入只读诊断字段，不再决定蓝/绿，避免过期或 quality 非 VALID 吞掉蓝灯。
        intent_stopped=bool(getattr(self.w,'hud_intent_stopped',False))
        dispatching=bool(self.w.priority_active or self.w.maintenance_active)
        # 运行意图：显式锁存、正在派发、或存在暂停配置（auto 脱战暂停仍属待命蓝灯）。
        # arm_* 原语不经过 toggle_dispatch，可能不置 hud_run_intent，故并入暂停配置判断。
        run_intent=bool(getattr(self.w,'hud_run_intent',False) or dispatching
                        or getattr(self.w,'priority_paused_config',None) is not None
                        or getattr(self.w,'sequence_paused_config',None) is not None)
        lamp=hud_lamp_state(intent_stopped,dispatching,run_intent)
        game=game_dot_state(fields.get('游戏派发控制') if isinstance(fields,dict) else None,fresh)
        self.w.hud.set_control_state(game,run_intent,lamp)
    def save(self):
        h=self.w.hud;s=self.w.settings
        for key,value in {'locked':h.locked,'mouse_passthrough':h.passthrough,'show_binding':h.show_binding,'command_glow':h.command_glow,'command_press':h.command_press,'keycap_font_size':h.keycap_font_size,'keycap_position':h.keycap_position,'position':h.pos()}.items():s.setValue('hud/'+key,value)
        s.sync()
    def apply_dialog(self,dialog):
        h=self.w.hud;h.set_locked(dialog.hud_locked.isChecked());h.set_mouse_passthrough(dialog.hud_passthrough.isChecked())
        h.set_visual_options(binding=dialog.hud_binding.isChecked(),glow=dialog.hud_glow.isChecked(),press=dialog.hud_press.isChecked())
        h.set_keycap_options(font_size=dialog.hud_keycap_size.value(),position=dialog.hud_keycap_position.currentData());self.save()
