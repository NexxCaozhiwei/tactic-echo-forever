from pathlib import Path
from lupa.lua51 import LuaRuntime

def test_action_catalog_exact_ids_deduplicate_and_secret_remains_unknown():
    lua=LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''
      secret={}; lab={}; function issecretvalue(v) return v==secret end
      function GetActionInfo(slot)
        if slot==1 or slot==2 then return "spell",133 end
        if slot==3 then return "macro",12 end
        if slot==4 then return "spell",secret end
        if slot==5 then return secret end
        if slot==6 then return "spell",116 end
      end
      C_Spell={GetSpellInfo=function(id) return {spellID=id,name=id==133 and "火球术" or secret} end}
      function IsPlayerSpell(id) if id==133 then return true else return secret end end
    ''')
    source=Path(__file__).resolve().parents[1]/"archive/tef-next-mvp-history/TEF_State_Lab"/"ActionCatalog.lua"
    lua.execute('assert(loadstring(...))("TEF_State_Lab",lab)',source.read_text(encoding="utf-8"))
    lua.execute('lab.ActionCatalog.refresh()')
    catalog=lua.globals().lab.ActionCatalog
    assert len(catalog.rows)==2 and catalog.rows[1].id==133 and catalog.rows[1].name=="火球术"
    assert catalog.rows[2].id==116 and catalog.rows[2].name is None and catalog.rows[2].learned is None
    assert catalog.unknown==2 and catalog.macros==1 and not catalog.complete

def test_bindings_require_current_exact_slot_and_effective_action():
    lua=LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''
      lab={}; function issecretvalue(v) return false end
      function GetActionInfo(slot) if slot==13 or slot==42 then return 'spell',133 end end
      ActionButton1={GetAttribute=function() return 13 end}
      MultiBarBottomLeftButton2={GetAttribute=function() return 42 end}
      function GetBindingKey(cmd)
        if cmd=='ACTIONBUTTON1' then return 'SHIFT-1',';' end
        if cmd=='MULTIACTIONBAR1BUTTON2' then return 'F2' end
      end
      override=false
      function GetBindingAction(key,include)
        assert(include==true)
        if key=='SHIFT-1' then return override and 'OTHER' or 'ACTIONBUTTON1' end
        if key==';' then return 'ACTIONBUTTON1' end
        if key=='F2' then return 'MULTIACTIONBAR1BUTTON2' end
      end
    ''')
    source=Path(__file__).resolve().parents[1]/'archive/tef-next-mvp-history/TEF_State_Lab'/'ActionCatalog.lua'
    lua.execute('assert(loadstring(...))("TEF_State_Lab",lab); lab.ActionCatalog.refresh()',source.read_text(encoding='utf8'))
    g=lua.globals(); row=g.lab.ActionCatalog.rows[1]
    assert row.bindings=='13:53484946542D31;13:3B;42:4632'
    assert g.lab.ActionCatalog.slotTokens[13]==197 and g.lab.ActionCatalog.slotTokens[42]==17
    revision=g.lab.ActionCatalog.revision
    lua.execute('override=true; lab.ActionCatalog.refresh()')
    assert g.lab.ActionCatalog.revision!=revision
    assert g.lab.ActionCatalog.rows[1].bindings=='13:3B;42:4632'
    assert g.lab.ActionCatalog.slotTokens[13] is None

def test_fixed_slot_cells_and_checksum():
    import sys
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tek_lab'))
    from protocol import decode, checksum
    from test_protocol import packet, image_for
    data=packet(); data[6]=1; data[43:50]=[1,7,1,1,4,0,0]; data[69:72]=[0,0,133]; data[126:]=checksum(data[:126])
    from PIL import Image
    values=data+[0]*(1120-len(data)); fields=[0]*384; fields[:4]=[0,0,133,17]; fields[-4:]=[0,0,116,197]
    def pos(i): return 160+i if i<720 else 1024+i-720
    for i in range(96):
        for j in range(4): values[pos(i*8+j)]=fields[i*4+j]
    values[1076]=1
    values[1099]=128
    values[1072:1076]=[184,7,*checksum(fields+values[1076:1100])]
    def make():
        image=Image.new('RGB',(32,35))
        for i,value in enumerate(values): image.putpixel((i%32,i//32),(value,255-value,value%16*17))
        return image
    obs=decode(make(),1)
    assert obs.action_buttons[0][:2]==(133,17) and obs.action_buttons[95][:2]==(116,197)
    assert obs.action_buttons[0][3] and not obs.action_buttons[95][3]
    assert not obs.action_buttons[0][4] and obs.action_buttons[95][4]
    values[pos(0)]=19
    assert decode(make(),1).action_buttons==()

def test_binding_fragments_reassemble_and_stay_separate_from_names():
    import sys
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tek_lab'))
    from dataclasses import replace
    from batch_catalog import BatchCatalog, describe_bindings
    from protocol import decode, checksum
    from test_protocol import packet, image_for
    data=packet();data[6]=1;data[43:50]=[1,1,1,1,4,0,0];data[69:72]=[0,0,133];data[126:]=checksum(data[:126])
    obs=decode(image_for(data,3)); catalog=BatchCatalog()
    text=b'13:53484946542D31;42:4632'
    for part in (0,1,2):
        batch=list(obs.batch);batch[3]=1;batch[4]=128+part;batch[5]=len(text);batch[6]=text[part*12:(part+1)*12].ljust(12,b'\0')
        catalog.accept(replace(obs,batch=tuple(batch),tick=part+1),part)
    row=catalog.rows[1]
    assert row.name is None and describe_bindings(row.bindings)=='SHIFT-1（槽13）、F2（槽42）'
    assert describe_bindings('?').startswith('未知')

def test_decoder_accepts_binding_fragment_but_rejects_corruption():
    import sys
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tek_lab'))
    from protocol import decode, checksum
    from test_protocol import packet, image_for
    import pytest
    data=packet();data[6]=1;data[43:50]=[1,1,1,1,5,128,5];data[69:72]=[0,0,133]
    data[50:62]=(b'1:4631'+bytes(6));data[49]=6
    data[126:]=checksum(data[:126])
    assert decode(image_for(data,3)).batch[4]==128
    data[48]=129;data[126:]=checksum(data[:126])
    with pytest.raises(ValueError): decode(image_for(data,3))

def test_item_identity_and_replacement_are_independent_of_spell_id():
    lua=LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''
      lab={}; secret={}; function issecretvalue(v) return v==secret end
      kind="item"; objectID=12345
      function GetActionInfo(slot) if slot==1 then return kind,objectID end end
      ActionButton1={GetAttribute=function() return 1 end}
      function GetBindingKey() return "F2" end
      function GetBindingAction() return "ACTIONBUTTON1" end
    ''')
    source=Path(__file__).resolve().parents[1]/'archive/tef-next-mvp-history/TEF_State_Lab'/'ActionCatalog.lua'
    lua.execute('assert(loadstring(...))("TEF_State_Lab",lab); lab.ActionCatalog.refresh()',source.read_text(encoding='utf8'))
    cat=lua.globals().lab.ActionCatalog
    assert cat.buttons[1].id==12345 and cat.buttons[1].item and cat.buttons[1].token==17
    revision=cat.revision
    lua.execute('kind="spell"; lab.ActionCatalog.refresh()')
    assert cat.buttons[1].id==12345 and not cat.buttons[1].item and cat.revision!=revision
    lua.execute('kind="item"; objectID=secret; lab.ActionCatalog.refresh()')
    assert cat.buttons[1].id is None and not cat.buttons[1].item
