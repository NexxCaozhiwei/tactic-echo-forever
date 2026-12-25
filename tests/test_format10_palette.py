import sys
from pathlib import Path
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tek_lab'))
from format10_palette import (HEADER, GAMMAS, TOLERANCE, FAMILIES, base_color, palette,
                              decode_pixels, VISUAL, CDM_VISUAL, RESOURCE_BANDS, display_color)

@pytest.mark.parametrize('gamma',GAMMAS)
def test_256_values_are_unique_with_tolerance(gamma):
    colors=palette(gamma)
    assert len(set(colors))==256
    assert min(max(abs(a-b) for a,b in zip(x,y)) for i,x in enumerate(colors) for y in colors[i+1:])>2*TOLERANCE
    assert decode_pixels([colors[v] for v in HEADER]+list(colors))==HEADER+tuple(range(256))

@pytest.mark.parametrize('gamma',GAMMAS)
def test_reject_ambiguous_or_corrupted_color(gamma):
    colors=palette(gamma); header=[colors[v] for v in HEADER]
    with pytest.raises(ValueError): decode_pixels(header+[(255,0,255)])
    with pytest.raises(ValueError): decode_pixels([(0,0,0)]+header[1:])

def test_palette_has_four_color_families_and_visual_colors_distinct():
    assert len(FAMILIES)==4
    assert len({base_color(i*64)[2] for i in range(4)})==4
    assert len({base_color(i*64)[0:2] for i in range(4)})==4
    for gamma in GAMMAS:
        table=palette(gamma)
        for name,colors in (('VISUAL',list(VISUAL.values())),('CDM_VISUAL',list(CDM_VISUAL.values()))):
            shown=[display_color(x,gamma) for x in colors]
            assert min(max(abs(a-b) for a,b in zip(x,y)) for i,x in enumerate(shown) for y in shown[i+1:])>20
            assert min(max(abs(a-b) for a,b in zip(x,y)) for x in shown for y in table)>12

@pytest.mark.parametrize('count',(5,10))
def test_resource_band_colors_are_distinct_and_decodable(count):
    colors=RESOURCE_BANDS[count]
    assert len(colors)==count
    assert all(len(c)==3 and all(0<=v<=255 for v in c) for c in colors)
    for gamma in GAMMAS:
        shown=[display_color(c,gamma) for c in colors]
        table=palette(gamma)
        assert min(max(abs(a-b) for a,b in zip(x,y)) for i,x in enumerate(shown) for y in shown[i+1:])>4
        assert min(max(abs(a-b) for a,b in zip(x,y)) for x in shown for y in table)>20

@pytest.mark.parametrize('gamma',GAMMAS)
def test_consistent_small_capture_noise_keeps_exact_values(gamma):
    colors=palette(gamma)
    for delta in (-2,2):
        changed=[tuple(c+delta for c in colors[v]) for v in HEADER+tuple(range(256))]
        assert decode_pixels(changed)==HEADER+tuple(range(256))
