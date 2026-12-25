from test_protocol import packet, image_for
from protocol import checksum, decode
from resource_colors import COLORS
from display_colors import display_color
from state_store import StateStore
import pytest

@pytest.mark.parametrize("gamma", [1.0, 1.2])
def test_resource_bands_and_fail_closed(gamma):
    data=packet(); data[22:25]=[1,1,3]; data[25]=0; data[126:]=checksum(data[:126])
    image=image_for(data,3)
    for i,color in enumerate((COLORS[0],COLORS[4],COLORS[2])):
        for x in range(3):
            for y in range(3): image.putpixel(((11+i)*3+x,12+y),color)
    image.putdata([display_color(pixel,gamma) for pixel in image.getdata()])
    obs=decode(image)
    assert obs.resource_bands==(0,4,None)
    assert "法力染色：未知" in __import__("protocol").describe(obs)
    store=StateStore(); store.accept(obs,0); store.accept(__import__("dataclasses").replace(obs,tick=3),0.2)
    assert store.fields["生命染色"].quality=="SIMULATED"
    store.invalidate("DISCONNECTED","断开")
    assert not store.fields

def test_unrecognized_resource_color_is_unknown():
    data=packet(); data[22]=1; data[126:]=checksum(data[:126])
    image=image_for(data,3); image.putpixel((11*3+1,13),(128,128,128))
    assert decode(image).resource_bands[0] is None

@pytest.mark.parametrize("gamma", [1.0,1.2])
def test_target_health_ten_bands_and_missing_target(gamma):
    from resource_colors import TARGET_COLORS, decode_target_health
    for expected,color in enumerate(TARGET_COLORS):
        image=image_for(packet(),3)
        for x in range(3):
            for y in range(3): image.putpixel(((894%32)*3+x,(894//32)*3+y),color)
        image.putdata([display_color(pixel,gamma) for pixel in image.getdata()])
        assert decode_target_health(image,3,1)==expected
        assert decode_target_health(image,3,0) is None
