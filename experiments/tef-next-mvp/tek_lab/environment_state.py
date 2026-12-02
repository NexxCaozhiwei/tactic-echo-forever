"""分片环境观察：严格保留未知与过期状态。"""
class EnvironmentState:
    def __init__(self): self.clear()

    def clear(self):
        self.session=None; self.target_revision=None; self.tick=None; self.pages={}

    def accept(self,obs,now):
        if obs.session!=self.session:
            self.clear(); self.session=obs.session
        if self.target_revision is not None and self.target_revision!=obs.target_revision:
            for page in (0,1,2,11,12,13): self.pages.pop(page,None)
        self.target_revision=obs.target_revision
        if obs.tick==self.tick: return
        self.tick=obs.tick
        if obs.environment_page:
            page,value=obs.environment_page
            self.pages[page]=(value,now)

    def values(self,now):
        return {p:(value if now>=t and now-t<=(1.5 if p in (10,14) else 6.0) else None) for p,(value,t) in self.pages.items()}

    def describe(self,now):
        pages=self.values(now)
        target={0:'无目标',1:'自身',2:'可攻击',3:'可协助',4:'不可攻击且不可协助'}.get(pages.get(0),'未知')
        details=pages.get(1)
        ranks={0:'普通',1:'稀有',2:'精英',3:'稀有精英',4:'首领',5:'弱小',6:'低威胁'}
        kinds={1:'野兽',2:'龙类',3:'恶魔',4:'元素生物',5:'巨人',6:'亡灵',7:'人型生物',8:'小动物',9:'机械',10:'未指定',11:'图腾',12:'非战斗宠物',13:'气体云雾',14:'可畏之物'}
        if details is None or details==4095:
            meta='未知'
        else:
            rank=(details//256)%16; kind=(details//16)%16; player=(details//4)%4; dead=details%4
            meta=f"身份：{ {0:'NPC',1:'玩家'}.get(player,'未知')}｜分类：{ranks.get(rank,'未知')}｜生物：{kinds.get(kind,'未知')}｜状态：{ {0:'存活',1:'死亡'}.get(dead,'未知')}"
        def interval(page,unit=''):
            raw=pages.get(page)
            if raw is None or raw==4095: return '未知'
            a,b=divmod(raw,64)
            if a==63 or b==63 or (b!=62 and a>b): return '未知'
            if b==62: return f'>{a}{unit}'
            if page==2: return f'约{a}{unit}' if a==b else f'({a},{b}]{unit}'
            return f'{a}～{b}' if a!=b else str(a)
        controls=pages.get(10)
        if controls is None or controls==4095: parts=[2,2,2]
        else: parts=[(controls//16)%4,(controls//4)%4,controls%4]
        status=lambda n:{0:'否',1:'是'}.get(n,'未知')
        lines=['TEF 状态观察｜目标、距离与失控','分批观察：目标与人数最多保留6秒，失控最多保留1.5秒',f'目标关系：{target}',meta,f'目标距离：{interval(2,"码")}',f'可见敌人数：{interval(3)}']
        level=pages.get(11)
        lines.insert(3,f"目标等级：{'首领级' if level==255 else str(level) if level is not None and 1<=level<=254 else '未知'}")
        extra=pages.get(12)
        if extra is not None and extra!=4095:
            reaction=(extra//64)%16; controlled=(extra//16)%4; pvp=(extra//4)%4; tap=extra%4
            lines.insert(4,f"反应等级：{reaction if 1<=reaction<=8 else '未知'}｜玩家控制：{status(controlled)}｜PvP：{status(pvp)}｜归属受限：{status(tap)}")
        else: lines.insert(4,'反应等级／玩家控制／PvP／归属：未知')
        extra=pages.get(13)
        if extra is not None and extra!=4095:
            class_id=extra//16; otherpet=(extra//4)%4; wildpet=extra%4
            classes={1:'战士',2:'圣骑士',3:'猎人',4:'潜行者',5:'牧师',6:'死亡骑士',7:'萨满',8:'法师',9:'术士',10:'武僧',11:'德鲁伊',12:'恶魔猎手',13:'唤魔师'}
            lines.insert(5,f"职业：{classes.get(class_id,'未知')}｜其他玩家宠物：{status(otherpet)}｜野生宠物：{status(wildpet)}")
        else: lines.insert(5,'职业／其他玩家宠物／野生宠物：未知')
        for i,radius in enumerate((5,10,20,25,30,35),4): lines.append(f'{radius}码内可见敌人数：{interval(i)}')
        lines.append('自身失控：'+'  '.join(f'{name}：{status(v)}' for name,v in zip(('昏迷','迷惑','恐惧'),parts)))
        return '\n'.join(lines)
