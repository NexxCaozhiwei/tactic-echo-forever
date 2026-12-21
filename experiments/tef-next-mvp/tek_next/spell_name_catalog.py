"""持久化的 spellID → 技能名历史目录（运行时技能等级解析的名字来源）。

原版 TEF 用游戏内 API C_Spell.GetSpellInfo(旧ID) 反查技能名，再按同名/同族
在动作栏找当前精确等级。Qt 侧观察帧只能拿到"当前挂在动作栏上的技能"的名字，
旧等级 ID 一旦被替换就再也观察不到。本模块把观察帧里见过的 spellID→名字
持久化为本地目录，使旧 ID 在消失后仍可反查到技能名，作为运行时解析与手动
校准的共同名字来源。

设计约束：
- 只记录明确公开观察、非"名称未知"的 spellID→名字，不猜测、不覆盖既有确定名。
- 常驻内存单例，读时惰性加载、写时合并落盘；原子替换避免半写。
- 纯数据模块，不读写策略/方案，不访问 Qt，不触发输入。
"""
import json
import os
import tempfile
import threading

_FILENAME = 'spell-name-catalog.json'
_UNSET = '名称未知'
_lock = threading.RLock()
_instance = None


def _default_path():
    base = os.environ.get('LOCALAPPDATA') or os.path.expanduser('~')
    return os.path.join(base, 'TEKNextQtWorkspace', _FILENAME)


class SpellNameCatalog:
    """线程安全的 spellID→name 持久目录；observe 累积，name_of 反查。"""

    def __init__(self, path=None):
        self.path = path or _default_path()
        self.names = {}
        self._dirty = False
        self._load()

    def _load(self):
        try:
            with open(self.path, 'r', encoding='utf-8') as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return
        if not isinstance(data, dict):
            return
        rows = data.get('names')
        if not isinstance(rows, dict):
            return
        for key, value in rows.items():
            try:
                sid = int(key)
            except (TypeError, ValueError):
                continue
            if sid > 0 and isinstance(value, str) and value and value != _UNSET:
                self.names[sid] = value

    def observe_fields(self, fields):
        """从一帧 fields 的『动作目录』累积 spellID→名字，返回是否有新增。"""
        if not isinstance(fields, dict):
            return False
        actions = fields.get('动作目录')
        if not isinstance(actions, list):
            return False
        return self.observe_actions(actions)

    def observe_names(self, pairs):
        """累积任意来源的 (spellID, name) 对；已有确定名不被覆盖。"""
        changed = False
        with _lock:
            for sid, name in pairs:
                if (type(sid) is not int or sid <= 0 or not isinstance(name, str)
                        or not name or name == _UNSET):
                    continue
                if sid not in self.names:
                    self.names[sid] = name
                    changed = True
                # 已有确定名不被后续帧覆盖，避免轮询分批拼名时把全名退回片段。
            if changed:
                self._dirty = True
        return changed

    def observe_actions(self, actions):
        safe = actions if isinstance(actions, list) else ()
        pairs = ((action.get('id'), action.get('name')) for action in safe
                 if isinstance(action, dict) and action.get('kind') in ('spell', 'macro'))
        return self.observe_names(pairs)

    def observe_spellbook(self, rows):
        """从法术书快照的公开行累积 spellID→名字，扩大可反查的 ID 覆盖面。"""
        safe = rows if isinstance(rows, list) else ()
        pairs = ((row.get('spellID'), row.get('name')) for row in safe
                 if isinstance(row, dict))
        return self.observe_names(pairs)

    def name_of(self, spell_id):
        if type(spell_id) is not int or spell_id <= 0:
            return None
        with _lock:
            return self.names.get(spell_id)

    def names_of(self, name):
        """返回所有同名 spellID（升序），用于同名候选收集。"""
        if not isinstance(name, str) or not name:
            return []
        with _lock:
            return sorted(sid for sid, value in self.names.items() if value == name)

    def save(self, force=False):
        with _lock:
            if not self._dirty and not force:
                return False
            payload = {'names': {str(sid): self.names[sid] for sid in sorted(self.names)}}
            directory = os.path.dirname(self.path)
            try:
                if directory:
                    os.makedirs(directory, exist_ok=True)
                handle = tempfile.NamedTemporaryFile('w', encoding='utf-8', dir=directory or '.',
                                                     prefix='.spell-name-', suffix='.tmp', delete=False)
                try:
                    json.dump(payload, handle, ensure_ascii=False, sort_keys=True)
                    handle.flush()
                    os.fsync(handle.fileno())
                finally:
                    handle.close()
                os.replace(handle.name, self.path)
                self._dirty = False
                return True
            except OSError:
                try:
                    os.unlink(handle.name)
                except (OSError, NameError):
                    pass
                return False

    def snapshot(self):
        with _lock:
            return dict(self.names)


def get_catalog(path=None):
    """返回常驻单例；显式 path 仅用于测试隔离重建。"""
    global _instance
    with _lock:
        if _instance is None or path is not None:
            _instance = SpellNameCatalog(path)
        return _instance
