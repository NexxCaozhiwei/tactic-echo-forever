import sys
from pathlib import Path
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tek_lab'))
from format10_palette import HEADER, GAMMAS, TOLERANCE, base_color, palette, decode_pixels, VISUAL, display_color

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

def test_palette_is_green_family_and_visual_colors_distinct():
    assert all(base_color(v)[1]>=base_color(v)[0] for v in range(256))
    for gamma in GAMMAS:
        colors=[display_color(x,gamma) for x in VISUAL.values()]
        assert min(max(abs(a-b) for a,b in zip(x,y)) for i,x in enumerate(colors) for y in colors[i+1:])>20

@pytest.mark.parametrize('gamma',GAMMAS)
def test_consistent_small_capture_noise_keeps_exact_values(gamma):
    colors=palette(gamma)
    for delta in (-2,2):
        changed=[tuple(c+delta for c in colors[v]) for v in HEADER+tuple(range(256))]
        assert decode_pixels(changed)==HEADER+tuple(range(256))
