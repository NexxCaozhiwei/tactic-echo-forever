import sys
from pathlib import Path

import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tek_lab"))
from display_colors import display_color
from locator import locate_matrix
from test_protocol import image_for, packet


@pytest.mark.parametrize("size", [1, 2, 3, 4])
@pytest.mark.parametrize("gamma", [1.0, 1.2])
def test_finds_experimental_matrix_at_an_arbitrary_position(size, gamma):
    scene = Image.new("RGB", (420, 180), (53,39,32))
    signal = image_for(packet(), size)
    signal.putdata([display_color(signal.getpixel((x,y)),gamma)
                    for y in range(signal.height) for x in range(signal.width)])
    scene.paste(signal, (137,81))
    x,y,found,obs = locate_matrix(scene)
    assert (x,y,found)==(137,81,size)
    assert obs.session==1


def test_old_teap_and_background_cannot_be_accepted():
    scene = Image.new("RGB", (200,120), (53,39,32))
    for i,value in enumerate((84,69,3,1)):
        scene.paste((value,255-value,17),(40+i*3,40,43+i*3,43))
    with pytest.raises(ValueError,match="未找到完整实验矩阵"):
        locate_matrix(scene)


def test_matching_header_with_invalid_checksum_is_rejected():
    scene = Image.new("RGB", (200,120))
    values = packet();values[126] ^= 1
    scene.paste(image_for(values), (40,40))
    with pytest.raises(ValueError,match="未找到完整实验矩阵"):
        locate_matrix(scene)
