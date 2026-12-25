import sys
from pathlib import Path
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tek_lab'))
from format10_wire import CELLS, WIDTH, HEIGHT, VISUAL_INDICES, PUBLIC_INDICES, encode_frame, decode_frame
from format10_palette import base_color, VISUAL

def test_frame_roundtrip_and_vision_not_public():
    payload=bytes(i%256 for i in range(CELLS))
    img=encode_frame(payload,123,456,7,visual={167:VISUAL['matched']},size=1)
    frame=decode_frame(img,1)
    assert (frame.session,frame.sequence,frame.revision,frame.mode)==(123,456,7,1)
    assert frame.public[200]==payload[200] and frame.public[167]==0
    assert dict(frame.visual)[167]==VISUAL['matched']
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
    lupa=pytest.importorskip('lupa.lua51')
    runtime=lupa.LuaRuntime(unpack_returned_tuples=True)
    runtime.execute('namespace={}; assert(loadstring(...))("TEF_Format10_Probe",namespace)',
                    (Path(__file__).resolve().parents[1]/'Tactic Echo Forever'/'Format10Codec.lua').read_text(encoding='utf-8'))
    codec=runtime.globals().namespace.Format10Codec
    payload=runtime.table()
    for index in range(CELLS): payload[index+1]=index%256
    lua_bytes=codec.encode(payload,123,456,7,1,1)
    lua_bytes=bytes(int(lua_bytes[index+1]) for index in range(CELLS))
    frame=decode_frame(encode_frame(bytes(i%256 for i in range(CELLS)),123,456,7,size=1),1)
    assert lua_bytes==frame.public
