"""极简 meta.json 的契约：字段就这么多，多了/少了都算改契约。"""
import json

from config import ENABLED_INDICATORS
from core import registry
from core.meta import META_SCHEMA, build_meta

EXPECTED_ORDER = ['td', 'nw', 'rsi', 'macd', 'dpc', 'ft']


def test_schema_and_indicator_order():
    meta = build_meta()
    assert meta['schema'] == META_SCHEMA == 2
    assert [i['id'] for i in meta['indicators']] == EXPECTED_ORDER
    assert [i['id'] for i in meta['indicators']] == [i.id for i in registry.all_indicators()]


def test_each_entry_has_exactly_the_minimal_fields():
    for item in build_meta()['indicators']:
        assert set(item) == {'id', 'label', 'panel', 'default', 'renderer', 'filters'}


def test_panels_and_defaults():
    items = build_meta()['indicators']
    assert {i['id']: i['panel'] for i in items} == {
        'td': 'main', 'nw': 'main', 'dpc': 'main', 'rsi': 'sub', 'macd': 'sub', 'ft': 'sub'}
    assert {i['id']: i['default'] for i in items} == {
        'td': False, 'nw': True, 'dpc': True, 'rsi': True, 'macd': False, 'ft': True}
    assert {i['id']: i['renderer'] for i in items} == {
        'td': 'td', 'nw': 'generic', 'dpc': 'dpc', 'rsi': 'generic', 'macd': 'generic', 'ft': 'generic'}


def test_filters_are_flattened_to_id_label_pairs():
    filters = {i['id']: i['filters'] for i in build_meta()['indicators']}
    assert filters['nw'] == [{'id': 'nw', 'label': 'NW 日线突破周线带'}]
    assert [f['id'] for f in filters['ft']] == ['ft_os', 'ft_ob']
    assert filters['rsi'][0]['id'] == 'rsi'
    assert filters['dpc'] == [] and filters['macd'] == []


def test_meta_is_json_serializable_and_carries_no_series_details():
    meta = build_meta()
    assert json.loads(json.dumps(meta, ensure_ascii=False)) == meta
    text = json.dumps(meta, ensure_ascii=False)
    # 颜色/线宽这些「等前端真按 meta 渲染时再补」的字段现在不发布
    assert 'series' not in text and '#' not in text


def test_disabled_indicator_is_dropped():
    ids = [i for i in EXPECTED_ORDER if i != 'ft']
    meta = build_meta(indicators=registry.all_indicators(ids))
    assert [i['id'] for i in meta['indicators']] == ids


def test_enabled_default_matches_registry_all():
    assert build_meta(ENABLED_INDICATORS) == build_meta()
