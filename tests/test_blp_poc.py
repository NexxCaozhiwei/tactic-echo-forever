from pathlib import Path
import sys
import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tek_lab"))
from blp_poc import convert_blp


def test_rejects_non_blp_and_does_not_replace_cached_output(tmp_path):
    source=tmp_path/"source.png"
    Image.new("RGBA",(2,2)).save(source)
    cache=tmp_path/"cache"
    cache.mkdir()
    target=cache/"123.png"
    target.write_bytes(b"existing")
    with pytest.raises(ValueError,match="BLP"):
        convert_blp(source,cache,123)
    assert target.read_bytes()==b"existing"


@pytest.mark.parametrize("value",[0,-1,True,2**32])
def test_rejects_invalid_resource_id(tmp_path,value):
    with pytest.raises(ValueError,match="FileDataID"):
        convert_blp(tmp_path/"missing",tmp_path/"cache",value)
