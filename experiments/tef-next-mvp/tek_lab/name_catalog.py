"""按类型和精确ID重组名称；仅名称可跨目录代次缓存。"""

class NameCatalog:
    def __init__(self):
        self.names={}
        self.parts={}
        self.identity=None

    def accept(self,obs):
        if not obs.batch or not obs.action_buttons:
            self.parts.clear(); self.identity=None
            return
        identity=(obs.session,obs.batch[0])
        if identity!=self.identity:
            self.parts.clear(); self.identity=identity
        if not obs.name_fragment:
            return
        item,object_id,part,length,payload=obs.name_fragment
        key=(item,object_id,length)
        parts=self.parts.setdefault(key,{})
        parts[part]=payload[:min(12,length-part*12)]
        count=(length+11)//12
        if all(i in parts for i in range(count)):
            try:
                text=b''.join(parts[i] for i in range(count)).decode('utf-8')
            except UnicodeDecodeError:
                self.parts.pop(key,None); return
            if text and not any(ord(ch)<32 or ord(ch)==127 for ch in text):
                self.names[(item,object_id)]=text
            self.parts.pop(key,None)

    def get(self,is_item,object_id):
        return self.names.get((is_item,object_id))
