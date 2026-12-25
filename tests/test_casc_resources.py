import sys
from pathlib import Path

from PIL import Image

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'tactic_echo_console'),str(ROOT/'tek_lab')]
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


def _write_valid_png(path,color):
    path.parent.mkdir(parents=True,exist_ok=True)
    Image.new('RGBA',(4,4),color).save(path,format='PNG')


def test_new_build_inherits_real_pngs_from_sibling_build(tmp_path):
    """新 build 首次使用时从旧 build 复用真实 PNG，并写入当前 build 的索引。"""
    wowf=tmp_path/'wowf'
    old=wowf/'71346'; old.mkdir(parents=True)
    digest_a='a'*64; digest_b='b'*64
    _write_valid_png(old/'objects'/f'{digest_a}.png',(50,100,150,255))
    _write_valid_png(old/'objects'/f'{digest_b}.png',(200,30,40,255))
    casc_resources._write_resource_index(old,('wowf','71346'),{135735:digest_a,135812:digest_b})
    new=wowf/'71542'; new.mkdir()
    inherited=casc_resources.inherit_hashes_from_sibling_builds(new,('wowf','71542'))
    assert inherited=={135735:digest_a,135812:digest_b}
    # PNG 已复制到新 build 的 objects，索引也以当前 build 身份写入。
    assert casc_resources._valid_png(new/'objects'/f'{digest_a}.png')
    assert casc_resources._valid_png(new/'objects'/f'{digest_b}.png')
    assert casc_resources.read_resource_index(new,('wowf','71542'))==inherited
    assert casc_resources.read_resource_index(new,('wowf','71346'))=={}


def test_inherit_ignores_missing_objects_and_corrupt_sibling_index(tmp_path):
    """只复用真实存在的 PNG；损坏索引或缺失 PNG 的条目不继承。"""
    wowf=tmp_path/'wowf'
    old=wowf/'71346'; old.mkdir(parents=True)
    digest_ok='c'*64; digest_missing='d'*64
    _write_valid_png(old/'objects'/f'{digest_ok}.png',(1,2,3,255))
    casc_resources._write_resource_index(old,('wowf','71346'),{1:digest_ok,2:digest_missing})
    # 损坏索引的兄弟目录不得参与继承
    broken=wowf/'71427'; broken.mkdir()
    (broken/'resource-index.json').write_text('{bad',encoding='utf8')
    new=wowf/'71542'; new.mkdir()
    inherited=casc_resources.inherit_hashes_from_sibling_builds(new,('wowf','71542'))
    assert inherited=={1:digest_ok}


def test_inherit_does_not_overwrite_existing_current_index(tmp_path):
    """当前 build 已有索引时不继承，避免覆盖本 build 的真实映射。"""
    wowf=tmp_path/'wowf'
    old=wowf/'71346'; old.mkdir(parents=True)
    digest='e'*64
    _write_valid_png(old/'objects'/f'{digest}.png',(9,9,9,255))
    casc_resources._write_resource_index(old,('wowf','71346'),{1:digest})
    new=wowf/'71542'; new.mkdir()
    own={2:'f'*64}
    casc_resources._write_resource_index(new,('wowf','71542'),own)
    assert casc_resources.inherit_hashes_from_sibling_builds(new,('wowf','71542'))=={}
    assert casc_resources.read_resource_index(new,('wowf','71542'))==own


def test_inherit_from_bundled_extra_source(tmp_path):
    """随构建内置的图标包（extra_sources）也能作为继承源。"""
    wowf=tmp_path/'wowf'; new=wowf/'71542'; new.mkdir(parents=True)
    bundled=tmp_path/'bundled'/'wowf'/'71346'; bundled.mkdir(parents=True)
    digest='1'*64
    _write_valid_png(bundled/'objects'/f'{digest}.png',(7,8,9,255))
    casc_resources._write_resource_index(bundled,('wowf','71346'),{135735:digest})
    inherited=casc_resources.inherit_hashes_from_sibling_builds(
        new,('wowf','71542'),[tmp_path/'bundled'/'wowf'])
    assert inherited=={135735:digest}
    assert casc_resources._valid_png(new/'objects'/f'{digest}.png')


def test_icon_mappings_inherit_only_public_entries_with_real_png(tmp_path):
    """映射继承只保留哈希中真实存在 PNG 的 PUBLIC 条目，client 重写为当前 build。"""
    import json
    wowf=tmp_path/'wowf'; old=wowf/'71346'; old.mkdir(parents=True); new=wowf/'71542'; new.mkdir()
    digest='a'*64
    _write_valid_png(old/'objects'/f'{digest}.png',(50,100,150,255))
    casc_resources.write_icon_mappings(old,('wowf','71346'),[
        {'quality':'PUBLIC','category':'spell','objectID':1,'fileDataID':10},
        {'quality':'PUBLIC','category':'spell','objectID':2,'fileDataID':20},  # 无哈希，剔除
        {'quality':'UNKNOWN','category':'spell','objectID':3,'fileDataID':10},  # 非 PUBLIC，剔除
    ])
    inherited={10:digest}
    got=casc_resources.inherit_icon_mappings_from_sibling_builds(new,('wowf','71542'),inherited)
    assert len(got)==1 and got[0]['objectID']==1
    saved=json.loads((new/'icon-mappings.json').read_text(encoding='utf8'))
    assert saved['client']==['wowf','71542'] and saved['entries']==got
    assert casc_resources.read_icon_mappings(new,('wowf','71542'))==got
    assert casc_resources.read_icon_mappings(new,('wowf','71346'))==[]  # 身份隔离


def test_icon_mappings_inherit_never_overwrites_existing(tmp_path):
    """当前 build 已有映射时不覆盖，避免抹掉本 build 同步写入的真实映射。"""
    wowf=tmp_path/'wowf'; old=wowf/'71346'; old.mkdir(parents=True); new=wowf/'71542'; new.mkdir()
    digest='b'*64
    casc_resources.write_icon_mappings(old,('wowf','71346'),[
        {'quality':'PUBLIC','category':'spell','objectID':1,'fileDataID':10}])
    own=[{'quality':'PUBLIC','category':'spell','objectID':9,'fileDataID':99}]
    casc_resources.write_icon_mappings(new,('wowf','71542'),own)
    assert casc_resources.inherit_icon_mappings_from_sibling_builds(new,('wowf','71542'),{10:digest})==[]
    assert casc_resources.read_icon_mappings(new,('wowf','71542'))==own
