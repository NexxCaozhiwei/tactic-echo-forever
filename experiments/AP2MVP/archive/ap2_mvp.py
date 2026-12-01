"""第二排四格实验，默认启用，可用 TEF_AP2_MVP=0 关闭。"""
import time
from dataclasses import replace
from tek.src.action_catalog import RETRIBUTION_V2

from tek.src.binding_tokens import decode_binding_token
from tek.src.screen_sampler import CaptureBounds, PillowScreenSampler
from tek.src.visual_decoder import RGB, decode_rgb_blocks, protocol_colour, SUPPORTED_DISPLAY_GAMMAS


TOKENS = (69, 6, 17, 18)


def read_candidates(image, size):
    def pixel(index):
        return image.getpixel((index * size + size // 2, size + size // 2))[:3]
    # 未知只跳过本格，损坏的编码仍拒绝整批。
    def matches(rgb, value, gamma):
        expected = protocol_colour(value, gamma)
        return all(abs(a-b) <= 2 for a,b in zip(rgb, (expected.red, expected.green, expected.blue)))
    gamma = next((g for g in SUPPORTED_DISPLAY_GAMMAS if matches(pixel(19),223,g)), None)
    if gamma is None:
        raise ValueError("AP2 MVP marker missing")
    values = []
    for i in range(4):
        rgb = pixel(i)
        if matches(rgb,0,gamma):
            values.append(0)
        elif matches(rgb,TOKENS[i],gamma):
            values.append(TOKENS[i])
        elif max(rgb)-min(rgb)<=3 and 110<=sum(rgb)/3<=160:
            values.append(None)
        else:
            raise ValueError(f"AP2 MVP slot {i+1} invalid RGB={rgb}")
    return tuple(values)


class AP2MVPSource:
    def __init__(self, source):
        self.source = source
        self.sampler = PillowScreenSampler()
        self.previous = None
        self.identity = None
        self.sequence = 0
        self.last_freshness = None
        self.sampled_at = None
        self.last_ap2 = {}

    def diagnostics(self):
        getter = getattr(self.source, "diagnostics", None)
        return {**(getter() if callable(getter) else {}), "ap2_mvp": self.last_ap2}

    def __getattr__(self, name):
        return getattr(self.source, name)

    def read(self):
        self.source.read()
        layout = self.source._last_verified_layout
        if layout is None or layout.block_gap != 0:
            raise ValueError("AP2 MVP requires verified contiguous layout")
        bounds = CaptureBounds(layout.x, layout.y, layout.x+20*layout.block_size, layout.y+2*layout.block_size)
        image, _, _ = self.sampler.capture_region(bounds)
        size = layout.block_size
        top = [RGB(*image.getpixel((i*size+size//2, size//2))[:3]) for i in range(20)]
        current = decode_rgb_blocks(top)
        def marker_value(index, expected):
            pixel = image.getpixel((index*size+size//2,size+size//2))[:3]
            return any(all(abs(a-b)<=2 for a,b in zip(pixel,vars(protocol_colour(expected,g)).values()))
                       for g in SUPPORTED_DISPLAY_GAMMAS)
        self.last_ap2 = {
            "rgb": [image.getpixel((i*size+size//2,size+size//2))[:3] for i in range(4)],
            "session": current.session_epoch, "freshness": current.frame_freshness_counter,
        }
        if not marker_value(17, current.raw_fields[8]):
            raise ValueError("AP2 MVP freshness mismatch")
        if marker_value(18,211):
            gate_open=True
        elif marker_value(18,0):
            gate_open=False
        else:
            raise ValueError("AP2 MVP gate invalid")
        # 使用同一次截图中的两排，完整校验第一排 CRC。
        values = read_candidates(image, size)
        self.last_ap2.update(gate_open=gate_open, candidates=values)
        now = time.monotonic()
        stable = (self.previous == (current.session_epoch, values)
                  and self.sampled_at is not None and 0 <= now-self.sampled_at < .75
                  and self.last_freshness != current.frame_freshness_counter)
        self.previous = (current.session_epoch, values)
        self.sampled_at = now
        self.last_freshness = current.frame_freshness_counter
        if not gate_open or current.action_code == 255:
            self.identity = None
            return replace(current,state="paused",binding_token=0) if not gate_open else current
        if not stable:
            raise ValueError("AP2 MVP waiting for two fresh matching samples")
        token = next((value for value in values if value), 0)
        if not token:
            self.identity = None
            return current
        decode_binding_token(token)
        self.last_ap2["selected_binding"]=decode_binding_token(token).binding
        identity = (current.session_epoch, token)
        if identity != self.identity:
            self.sequence = current.sequence
            self.identity = identity
        catalog_version = current.catalog_version if current.semi_auto_key else RETRIBUTION_V2.version
        fingerprint = current.catalog_fingerprint if current.semi_auto_key else RETRIBUTION_V2.fingerprint16
        return replace(current, state="armed", observation_only=False,
                       sequence=self.sequence, binding_token=token, action_code=0,
                       catalog_version=catalog_version,catalog_fingerprint=fingerprint,
                       dispatch_origin="reaction",reaction_dispatch=True,burst_dispatch=False)
