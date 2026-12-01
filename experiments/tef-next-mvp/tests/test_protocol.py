import random
import sys
from pathlib import Path
import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tek_lab"))
from protocol import checksum, decode, describe


def packet():
    data = [84, 83, 76, 4, 1, 2, 0, 8, 60, 1, 1, 0, 1, 1, 1, 1, 1, 1, 1] + [0] * 45 + [100, 72, 2, 2, 2] + [0] * 57
    for i in range(3): data[82+i*6:88+i*6] = [2,2,5,5,0,5]
    for i in range(3): data[100+i*2:102+i*2] = [2,5]
    for i in range(10): data[106+i*2:108+i*2] = [255,8]
    return data + list(checksum(data))


def image_for(values, size=3):
    image = Image.new("RGB", (32*size, 4*size))
    for i, value in enumerate(values):
        for x in range(size):
            for y in range(size):
                image.putpixel(((i%32)*size+x, (i//32)*size+y), (value, 255-value, value%16*17))
    return image


@pytest.mark.parametrize("size", [1, 2, 3, 4])
def test_simulation_and_sizes(size):
    obs = decode(image_for(packet(), size), size)
    assert obs.mode == 0 and "法师／60" in describe(obs) and "战斗：是" in describe(obs)


def test_unknown_and_semantically_invalid():
    values = packet()
    values[7] = 255
    values[64] = 255
    values[126:] = checksum(values[:126])
    assert "未知" in describe(decode(image_for(values)))
    values[10] = 3
    values[126:] = checksum(values[:126])
    with pytest.raises(ValueError): decode(image_for(values))


def test_single_byte_corruption():
    rng = random.Random(8)
    for _ in range(10000):
        values = packet()
        i = rng.randrange(126)
        values[i] = (values[i] + rng.randrange(1, 256)) % 256
        with pytest.raises(ValueError): decode(image_for(values, 1), 1)


def test_color_corruption():
    image = image_for(packet())
    image.putpixel((1, 1), (84, 1, 1))
    with pytest.raises(ValueError): decode(image)
