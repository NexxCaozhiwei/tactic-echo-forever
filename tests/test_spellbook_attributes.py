import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tactic_echo_console'))
from spellbook_attributes import attribute_catalog,skill_attribute_status
from qualification_policy import passive_qualification_passes

def entry(rows,build=71346,cls='PALADIN'):
    return {'modified':10,'snapshot':{'class':cls,'status':'PUBLIC','client':{'product':'wowf','build':build},'rows':rows}}
def row(passive=False):return {'spellID':20116,'source':'C_SpellBook','passive':passive}
def test_catalog_reasons_and_unknown_non_veto():
    for value in (None,False):assert passive_qualification_passes(value)
    assert not passive_qualification_passes(True)
    for catalogs,code in [([], 'NO_CATALOG'),([entry([],71309)],'BUILD_MISMATCH'),
                          ([entry([],cls='MAGE')],'CLASS_MISMATCH'),([entry([])],'EMPTY_CATALOG')]:
        values,report=attribute_catalog(('wowf','71346'),'PALADIN',catalogs)
        assert not values and report['status']==code
    values,report=attribute_catalog(('wowf','71346'),'PALADIN',[entry([row(None)])])
    assert values[20116]['passive'] is None
    assert skill_attribute_status(report,20116)=='ATTRIBUTE_UNKNOWN'
    assert skill_attribute_status(report,2495)=='SPELL_NOT_CATALOGUED'
def test_conflict_sticky_even_when_third_row_repeats_first():
    values,report=attribute_catalog(('wowf','71346'),'PALADIN',[entry([row(False),row(True),row(False)])])
    assert 20116 not in values and skill_attribute_status(report,20116)=='IDENTITY_CONFLICT'
    values,report=attribute_catalog(('wowf','71346'),'PALADIN',[entry([row(False)]),entry([row(True)])])
    assert not values and skill_attribute_status(report,20116)=='IDENTITY_CONFLICT'
