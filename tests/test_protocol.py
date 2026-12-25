import random
import sys
from pathlib import Path
import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tek_lab"))
from protocol import checksum, decode, describe, skill_blockers
from display_colors import decode_pixels, display_color, palette


def test_skill_blockers_only_report_verified_negative_conditions():
    assert skill_blockers(1,1,0,1,0,1)==("资源不足","目标超出技能范围")
    assert skill_blockers(1,1,0,0,255,1)==("技能接口报告不可用",)
    assert skill_blockers(1,1,1,0,0,255)==()
    assert skill_blockers(1,255,0,1,0,1)==()
    assert skill_blockers(1,1,1,0,1,1)==()


def packet():
    data = [84, 83, 76, 9, 1, 2, 0, 8, 60, 1, 1, 0, 1, 1, 1, 1, 1, 1, 1] + [0] * 45 + [100, 72, 2, 2, 2] + [0] * 57
    for i in range(3): data[82+i*6:88+i*6] = [2,2,5,5,0,5]
    for i in range(3): data[100+i*2:102+i*2] = [2,5]
    for i in range(10): data[106+i*2:108+i*2] = [255,8]
    data[19:22]=[0,11,1]
    return data + list(checksum(data))


def image_for(values, size=3):
    image = Image.new("RGB", (32*size, 32*size))
    for i, value in enumerate(values):
        for x in range(size):
            for y in range(size):
                image.putpixel(((i%32)*size+x, (i//32)*size+y), (value, 255-value, value%16*17))
    return image


@pytest.mark.parametrize("size", [1, 2, 3, 4])
def test_simulation_and_sizes(size):
    obs = decode(image_for(packet(), size), size)
    assert obs.mode == 0 and not obs.layout_complete and "法师／60" in describe(obs) and "战斗：是" in describe(obs)


def test_layout_completeness_is_distinct_from_base_checksum():
    data=packet()
    short=image_for(data,1)
    complete=Image.new("RGB",(32,35))
    complete.paste(short)
    assert not decode(short,1).layout_complete
    assert decode(complete,1).layout_complete
    from state_store import StateStore
    store=StateStore()
    assert store.accept(decode(short,1),0)=="WAITING"
    data[5]+=1
    data[126:]=checksum(data[:126])
    assert store.accept(decode(image_for(data,1),1),0.2)=="VALID"
    assert store.layout_complete is False
    store.invalidate("DISCONNECTED","失焦")
    assert store.layout_complete is None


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


@pytest.mark.parametrize("size", [1, 2, 3, 4])
@pytest.mark.parametrize("gamma", [1.0, 1.2])
def test_display_gamma_keeps_full_packet_validation(size, gamma):
    original = image_for(packet(), size)
    transformed = Image.new("RGB", original.size)
    transformed.putdata([display_color(original.getpixel((x, y)), gamma)
                         for y in range(original.height) for x in range(original.width)])
    assert decode(transformed, size) == decode(original, size)
    # 换成另一个合法编码色仍必须因校验失败而被拒绝。
    transformed.putpixel((16*size+size//2, size//2), palette(gamma)[17])
    with pytest.raises(ValueError):
        decode(transformed, size)


def test_gamma_recovers_all_public_bytes_without_ambiguity():
    values = [84, 83, 76, 9] + list(range(256))
    assert decode_pixels([palette(1.2)[v] for v in values]) == values
