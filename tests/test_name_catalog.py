from dataclasses import replace
from pathlib import Path
import sys
from PIL import Image
from lupa.lua51 import LuaRuntime

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tek_lab'))
from name_catalog import NameCatalog
from protocol import checksum, decode
from test_protocol import packet

def frame(item,object_id,part,text):
    data=packet(); data[6]=1; data[43:50]=[1,7,1,1,4,0,0]; data[69:72]=[0,0,133]; data[126:]=checksum(data[:126])
    values=data+[0]*(1120-len(data)); fields=[0]*384
    fields[:4]=[object_id//65536,(object_id//256)%256,object_id%256,17]
    for i in range(96):
        for j in range(4):
            logical=i*8+j; pos=160+logical if logical<720 else 1024+logical-720
            values[pos]=fields[i*4+j]
    if item: values[1088]=1
    values[1072:1076]=[184,7,*checksum(fields+values[1076:1100])]
    raw=text.encode('utf-8'); head=[202 if item else 201,object_id//65536,(object_id//256)%256,object_id%256,part,len(raw)]
    payload=list(raw[part*12:(part+1)*12].ljust(12,b'\0'))
    values[1100:1118]=head+payload
    values[1118:1120]=checksum(values[1100:1118]+[data[4],data[5]])
    image=Image.new('RGB',(32,35))
    for i,v in enumerate(values): image.putpixel((i%32,i//32),(v,255-v,v%16*17))
    return image

def test_names_decode_by_identity_kind_and_persist_across_revision():
    item='大红色治疗药水'; spell='寒冰箭'
    catalog=NameCatalog()
    a=decode(frame(True,133,0,item),1); b=decode(frame(True,133,1,item),1)
    catalog.accept(a); assert catalog.get(True,133) is None
    catalog.accept(b); assert catalog.get(True,133)==item
    catalog.accept(decode(frame(False,133,0,spell),1))
    assert catalog.get(False,133)==spell and catalog.get(True,133)==item
    catalog.accept(replace(a,session=2,name_fragment=()))
    assert catalog.get(True,133)==item

def test_name_fragment_rejects_corruption_and_wrong_identity():
    image=frame(True,123,0,'物品')
    obs=decode(image,1); assert obs.name_fragment[:2]==(True,123)
    image.putpixel((1106%32,1106//32),(44,211,204))
    assert decode(image,1).name_fragment==()

def test_frame_and_extension_quality_are_separate_and_invalidate():
    from state_store import StateStore
    image=frame(True,123,0,'物品')
    for height in (32,34):
        obs=decode(image.crop((0,0,32,height)),1)
        assert not obs.layout_complete and obs.action_quality=='TRUNCATED' and obs.name_quality=='TRUNCATED'
    good=decode(image,1)
    assert good.layout_complete and good.action_quality=='VALID' and good.name_quality=='VALID'
    broken=image.copy(); broken.putpixel((1074%32,1074//32),(1,254,17))
    invalid=decode(broken,1)
    assert invalid.layout_complete and invalid.action_quality=='INVALID' and invalid.name_quality=='BLOCKED' and not invalid.action_buttons
    broken=image.copy(); broken.putpixel((1106%32,1106//32),(44,211,204))
    invalid_name=decode(broken,1)
    assert invalid_name.action_quality=='VALID' and invalid_name.name_quality=='INVALID'
    conflict=image.copy()
    def read(index): return conflict.getpixel((index%32,index//32))[0]
    def put(index,value): conflict.putpixel((index%32,index//32),(value,255-value,value%16*17))
    put(1076,1)
    def pos(i): return 160+i if i<720 else 1024+i-720
    raw=[read(pos(i*8+j)) for i in range(96) for j in range(4)]+[read(i) for i in range(1076,1100)]
    a,b=checksum(raw); put(1074,a); put(1075,b)
    assert decode(conflict,1).action_quality=='INVALID'
    store=StateStore(); store.accept(good,0); store.accept(replace(good,tick=(good.tick+1)%256),0.2)
    assert store.extension_quality['动作扩展']=='VALID'
    store.invalidate('DISCONNECTED','测试')
    assert not store.extension_quality
    image=frame(True,123,0,'物品')
    # 改变名称分片身份后重算名称校验，但与动作栏身份不符。
    pixels=list(image.getdata()); vals=[pixels[i][0] for i in range(1100,1120)]
    vals[3]=124; vals[18:20]=checksum(vals[:18]+[1,2])
    for n,v in enumerate(vals): image.putpixel(((1100+n)%32,(1100+n)//32),(v,255-v,v%16*17))
    assert decode(image,1).name_fragment==()

def test_item_load_request_and_failure_are_bounded():
    lua=LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''
      lab={}; function issecretvalue() return false end
      count=0; ready=false
      C_Item={GetItemNameByID=function(id) if ready then return "药水" end end,
        RequestLoadItemDataByID=function(id) count=count+1 end}
      function GetActionInfo(slot) if slot==1 then return 'item',123 end end
      ActionButton1={GetAttribute=function() return 1 end}
    ''')
    source=Path(__file__).resolve().parents[1]/'archive/tef-next-mvp-history/TEF_State_Lab'/'ActionCatalog.lua'
    lua.execute('assert(loadstring(...))("TEF_State_Lab",lab); lab.ActionCatalog.refresh(); lab.ActionCatalog.refresh()',source.read_text(encoding='utf8'))
    assert lua.globals().count==1 and len(lua.globals().lab.ActionCatalog.nameRows)==0
    lua.execute('ready=true; lab.ActionCatalog.itemDataLoaded(123,true); lab.ActionCatalog.refresh()')
    assert lua.globals().lab.ActionCatalog.nameRows[1].name=='药水'

def test_sender_and_decoder_emit_item_name_end_to_end():
    from test_runtime import runtime
    lua=runtime()
    lua.execute('''
      C_Item={GetItemNameByID=function(id) return "药水" end}
      function GetActionInfo(slot) if slot==1 then return 'item',123 end end
      ActionButton1={GetAttribute=function() return 1 end}
      lab.ActionCatalog.dirty=true
      frames[1].scripts.OnUpdate(frames[1],1)
    ''')
    image=Image.new('RGB',(32,35))
    for i in range(1120):
        v=lua.globals().colors[i+1]
        image.putpixel((i%32,i//32),(v,255-v,v%16*17))
    obs=decode(image,1)
    catalog=NameCatalog(); catalog.accept(obs)
    assert obs.action_buttons[0][0]==123 and obs.action_buttons[0][4]
    assert catalog.get(True,123)=='药水'
