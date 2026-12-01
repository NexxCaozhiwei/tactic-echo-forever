from pathlib import Path
import sys
import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tek_lab"))
from visual_colors import PALETTE, decode_colors, describe_colors


def draw(values, size):
    im = Image.new("RGB", (12*size, size))
    for i, c in enumerate(values):
        for x in range(i*size, (i+1)*size):
            for y in range(size): im.putpixel((x,y), c)
    return im


@pytest.mark.parametrize("size", [1, 2, 3, 4, 8])
def test_color_classification_and_markers(size):
    values = [PALETTE["header"], PALETTE["green"]] + [PALETTE["background"]]*8 + [(200, 200, 0), PALETTE["footer"]]
    states = decode_colors(draw(values, size), size)
    assert states == ("GREEN",) + ("BACKGROUND",)*8 + ("UNKNOWN",)
    assert "底色不表示不存在" in describe_colors(states)
    values[0] = (0, 0, 0)
    with pytest.raises(ValueError): decode_colors(draw(values, size), size)
