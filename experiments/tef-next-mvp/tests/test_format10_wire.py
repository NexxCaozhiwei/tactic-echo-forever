import sys
from pathlib import Path
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tek_lab'))
from format10_wire import CELLS, WIDTH, HEIGHT, VISUAL_INDICES, PUBLIC_INDICES, encode_frame, decode_frame
from format10_palette import base_color

def test_frame_roundtrip_and_vision_not_public():
    payload=bytes(i%256 for i in range(CELLS))
    img=encode_frame(payload,123,456,7,visual={167:(72,182,85)},size=1)
    frame=decode_frame(img,1)
    assert (frame.session,frame.sequence,frame.revision,frame.mode)==(123,456,7,1)
    assert frame.public[200]==payload[200] and frame.public[167]==0
    assert dict(frame.visual)[167]==(72,182,85)
    assert len(PUBLIC_INDICES)+len(VISUAL_INDICES)+4==CELLS

def test_public_corruption_and_wrong_geometry_fail_closed():
    img=encode_frame(bytes(CELLS),1,3,4,size=1)
    img.putpixel((30,0),base_color(5))
    with pytest.raises(ValueError,match='校验'): decode_frame(img,1)
    with pytest.raises(ValueError,match='尺寸'): decode_frame(img.crop((0,0,WIDTH,HEIGHT-1)),1)

def test_visual_change_cannot_be_treated_as_verified_public():
    img=encode_frame(bytes(CELLS),1,1,1,size=1)
    img.putpixel((167%WIDTH,167//WIDTH),(255,0,255))
    frame=decode_frame(img,1)
    assert frame.public[167]==0 and dict(frame.visual)[167]==(255,0,255)

def test_invalid_identities_or_wrong_format_rejected():
    with pytest.raises(ValueError): encode_frame(bytes(CELLS),0,1,1,size=1)
    with pytest.raises(ValueError): encode_frame(bytes(CELLS),1,1,0,size=1)
    img=encode_frame(bytes(CELLS),1,1,1,size=1); img.putpixel((3,0),base_color(9))
    with pytest.raises(ValueError): decode_frame(img,1)

def test_lua_sender_matches_python_frame():
    import shutil, subprocess
    lua=shutil.which('lua')
    if not lua: pytest.skip('未安装 Lua')
    source=Path(__file__).resolve().parents[1]/'format10_lab'/'Format10Codec.lua'
    code='local m=dofile(arg[1]); local p={}; for i=1,2560 do p[i]=(i-1)%256 end; local a=assert(m.encode(p,123,456,7,1,1)); print(table.concat(a,","))'
    result=subprocess.run([lua,'-',str(source)],input=code,capture_output=True,text=True,check=True)
    lua_bytes=bytes(int(x) for x in result.stdout.strip().split(','))
    frame=decode_frame(encode_frame(bytes(i%256 for i in range(CELLS)),123,456,7,size=1),1)
    assert lua_bytes==frame.public
