import sys
from pathlib import Path

from PIL import Image

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'tek_next'),str(ROOT/'tek_lab')]
from qt_prototype import casc_resources


def test_filedata_id_list_is_exact_deduplicated_and_rejects_bad_values(tmp_path):
    path=tmp_path/'requests.csv'
    result=casc_resources.write_file_id_list(path,[135735,135735,0,-1,'2',2_147_483_648,135812])
    assert result==[135735,135812]
    assert path.read_text(encoding='ascii')=='135735;blp/135735.blp\n135812;blp/135812.blp\n'


def test_resource_index_isolated_by_product_and_build(tmp_path):
    cache=tmp_path/'wowf'/'71309'; cache.mkdir(parents=True)
    mapping={135735:'a'*64,135812:'b'*64}
    casc_resources._write_resource_index(cache,('wowf','71309'),mapping)
    assert casc_resources.read_resource_index(cache,('wowf','71309'))==mapping
    assert casc_resources.read_resource_index(cache,('wowf','71310'))=={}
    assert casc_resources.cache_png_path(cache,135735,mapping)==cache/'objects'/('a'*64+'.png')


def test_identical_converted_textures_share_one_content_object(tmp_path,monkeypatch):
    cache=tmp_path/'cache'; cache.mkdir()
    source_a=tmp_path/'a.blp'; source_b=tmp_path/'b.blp'; source_a.write_bytes(b'a'); source_b.write_bytes(b'b')
    def fake_convert(source,destination,file_id):
        image=Image.new('RGBA',(4,4),(50,100,150,255))
        image.save(Path(destination)/f'{file_id}.png',format='PNG'); image.close()
        return Path(destination)/f'{file_id}.png'
    monkeypatch.setattr(casc_resources,'convert_blp',fake_convert)
    digest_a=casc_resources._convert_deduplicated(source_a,cache,1)
    digest_b=casc_resources._convert_deduplicated(source_b,cache,2)
    assert digest_a==digest_b
    assert list((cache/'objects').glob('*.png'))==[cache/'objects'/f'{digest_a}.png']
    assert not (cache/'1.png').exists() and not (cache/'2.png').exists()
