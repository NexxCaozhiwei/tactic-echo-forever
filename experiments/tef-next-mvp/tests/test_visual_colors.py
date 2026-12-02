from pathlib import Path
import sys
import pytest
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tek_lab"))
from visual_colors import PALETTE,decode_colors
from display_colors import display_color
from protocol import checksum,decode,describe,effective_auras
from state_store import StateStore
from test_protocol import packet,image_for


def matrix(size=3,ready=1):
    values=packet();values[6]=1;values[19]=ready;values[126:]=checksum(values[:126])
    im=image_for(values,size)
    for i in range(11):
        im.paste(PALETTE["unmatched"],(i*size,4*size,(i+1)*size,5*size))
    for i in (0,2,10):
        im.paste(PALETTE["green"],(i*size,4*size,(i+1)*size,5*size))
    return im


@pytest.mark.parametrize("size",[1,2,3,4])
@pytest.mark.parametrize("gamma",[1.0,1.2])
def test_same_matrix_carries_all_states(size,gamma):
    im=matrix(size)
    im.putdata([display_color(im.getpixel((x,y)),gamma) for y in range(im.height) for x in range(im.width)])
    obs=decode(im,size)
    assert obs.native_states[0]==obs.native_states[2]==obs.native_states[10]=="MATCHED"
    assert obs.native_states[1]=="UNMATCHED"
    assert "达到3层" in describe(obs)
    assert "不存在" in describe(obs)
    records=effective_auras(obs)
    assert records[0]["spell_id"]==10157 and records[0]["value"] is True
    assert records[2]["spell_id"]==22783 and records[2]["value"] is True
    assert records[10]["spell_id"]==400625 and records[10]["minimum"]==3


@pytest.mark.parametrize("ready",[0,3])
def test_not_initialized_or_failed_never_means_absent(ready):
    obs=decode(matrix(3,ready),3)
    assert set(obs.native_states)=={"UNKNOWN"}
    assert all(r["value"] is None for r in effective_auras(obs))


def test_unrecognized_cell_is_unknown_and_not_false():
    im=matrix()
    im.paste((0,0,255),(0,12,3,15))
    obs=decode(im,3)
    assert obs.native_states[0]=="UNKNOWN"
    assert obs.native_states[2]=="MATCHED"


def test_public_combat_unknown_is_replaced_by_decoded_same_matrix_state():
    im=matrix();store=StateStore()
    obs=decode(im,3);store.accept(obs,0)
    from dataclasses import replace
    assert store.accept(replace(obs,tick=obs.tick+1),0.2)=="VALID"
    assert obs.auras[0][0]==255
    assert store.fields["光环10157"].value is True
    assert store.fields["光环10157"].quality=="NATIVE_VISUAL"
    assert store.fields["光环10220"].value is False
    assert store.fields["光环400625>=3"].value is True
    store.invalidate("DISCONNECTED","lost")
    assert not store.fields and not store.native_conditions


def test_full_matrix_required_and_old_version_rejected():
    im=matrix()
    with pytest.raises(ValueError):decode(im.crop((0,0,96,12)),3)
    values=packet();values[3]=4;values[126:]=checksum(values[:126])
    with pytest.raises(ValueError):decode(image_for(values),3)
def test_arcane_probe_decodes_reserved_cells_without_assuming_unknown_is_false():
    from visual_colors import decode_arcane_probe
    from test_protocol import packet, image_for
    image=image_for(packet(),3)
    colors=[(40,255,40),(255,40,40),(128,128,128)]*3+[(40,255,40)]
    for i,color in enumerate(colors):
        index=880+i
        for x in range(3):
            for y in range(3): image.putpixel(((index%32)*3+x,(index//32)*3+y),color)
    assert decode_arcane_probe(image,3)==("MATCHED","UNMATCHED","UNKNOWN")*3+("MATCHED",)
    assert decode_arcane_probe(image,3,False)==("UNKNOWN",)*10
