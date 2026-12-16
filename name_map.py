"""演员名 / 标签 / 厂商等名称映射表。

数据文件取自 mdcx 项目（https://github.com/sqzw-x/mdcx）的
resources/mapping_table/mapping_actor.xml 与 mapping_info.xml，
匹配规则沿用 mdcx：
- 每条记录的 keyword 是逗号分隔的别名列表，查询时用 ",名称," 做整词匹配，
  避免「深田」误命中「深田咏美」；
- 匹配前统一转大写、全角转半角、・→·，即大小写与全半角不敏感；
- 未命中时原样返回输入名称。
"""

import os
import xml.etree.ElementTree as ET

_BASE_DIR = os.path.dirname(os.path.abspath(__file__))
_MAPPING_DIR = os.path.join(_BASE_DIR, 'resources', 'mapping_table')
_ACTOR_XML = os.path.join(_MAPPING_DIR, 'mapping_actor.xml')
_INFO_XML = os.path.join(_MAPPING_DIR, 'mapping_info.xml')

_LANGUAGES = ('zh_cn', 'zh_tw', 'jp')

# 全角 -> 半角（取自 mdcx ManualConfig.FULL_HALF_CHAR）
_FULL_HALF_CHAR = [
    ("・", "·"), ("．", "."), ("，", ","), ("！", "!"), ("？", "?"),
    ("”", '"'), ("’", "'"), ("‘", "`"), ("＠", "@"), ("＿", "_"),
    ("：", ":"), ("；", ";"), ("＃", "#"), ("＄", "$"), ("％", "%"),
    ("＆", "&"), ("（", "("), ("）", ")"), ("‐", "-"), ("＝", "="),
    ("＊", "*"), ("＋", "+"), ("－", "-"), ("／", "/"), ("＜", "<"),
    ("＞", ">"), ("［", "["), ("￥", "\\"), ("］", "]"), ("＾", "^"),
    ("｛", "{"), ("｜", "|"), ("｝", "}"), ("～", "~"),
    ("ａ", "a"), ("ｂ", "b"), ("ｃ", "c"), ("ｄ", "d"), ("ｅ", "e"),
    ("ｆ", "f"), ("ｇ", "g"), ("ｈ", "h"), ("ｉ", "i"), ("ｊ", "j"),
    ("ｋ", "k"), ("ｌ", "l"), ("ｍ", "m"), ("ｎ", "n"), ("ｏ", "o"),
    ("ｐ", "p"), ("ｑ", "q"), ("ｒ", "r"), ("ｓ", "s"), ("ｔ", "t"),
    ("ｕ", "u"), ("ｖ", "v"), ("ｗ", "w"), ("ｘ", "x"), ("ｙ", "y"),
    ("ｚ", "z"),
    ("Ａ", "A"), ("Ｂ", "B"), ("Ｃ", "C"), ("Ｄ", "D"), ("Ｅ", "E"),
    ("Ｆ", "F"), ("Ｇ", "G"), ("Ｈ", "H"), ("Ｉ", "I"), ("Ｊ", "J"),
    ("Ｋ", "K"), ("Ｌ", "L"), ("Ｍ", "M"), ("Ｎ", "N"), ("Ｏ", "O"),
    ("Ｐ", "P"), ("Ｑ", "Q"), ("Ｒ", "R"), ("Ｓ", "S"), ("Ｔ", "T"),
    ("Ｕ", "U"), ("Ｖ", "V"), ("Ｗ", "W"), ("Ｘ", "X"), ("Ｙ", "Y"),
    ("Ｚ", "Z"),
    ("０", "0"), ("１", "1"), ("２", "2"), ("３", "3"), ("４", "4"),
    ("５", "5"), ("６", "6"), ("７", "7"), ("８", "8"), ("９", "9"),
    ("　", " "),
]


def _normalize(name):
    if not name:
        return ''
    name = str(name).strip().upper()
    for full, half in _FULL_HALF_CHAR:
        name = name.replace(full, half)
    return name


def _load(path, strip_delete=False):
    table = {}
    try:
        root = ET.parse(path).getroot()
    except Exception as e:
        print('[-] 映射表加载失败: {0} ({1})'.format(path, e))
        return table
    for node in root:
        if node.tag != 'a':
            continue
        attr = node.attrib
        data = {
            'zh_cn': attr.get('zh_cn', ''),
            'zh_tw': attr.get('zh_tw', ''),
            'jp': attr.get('jp', ''),
            'keyword': [kw.strip() for kw in attr.get('keyword', '').split(',') if kw.strip()],
            'href': attr.get('href', ''),
            'has_name': True,
        }
        if strip_delete:
            for lang in _LANGUAGES:
                data[lang] = data[lang].replace('删除', '')
        keys = list(data['keyword'])
        for lang in _LANGUAGES:
            if data[lang]:
                keys.append(data[lang])
        for key in keys:
            norm = _normalize(key)
            if norm and norm not in table:
                table[norm] = data
    return table


_actor_table = None
_info_table = None


def _get_actor_table():
    global _actor_table
    if _actor_table is None:
        _actor_table = _load(_ACTOR_XML)
    return _actor_table


def _get_info_table():
    global _info_table
    if _info_table is None:
        _info_table = _load(_INFO_XML, strip_delete=True)
    return _info_table


def get_actor_data(actor):
    """返回演员映射数据；未命中时 zh_cn/zh_tw/jp 均为原名。"""
    data = {
        'zh_cn': actor,
        'zh_tw': actor,
        'jp': actor,
        'keyword': [actor],
        'href': '',
        'has_name': False,
    }
    found = _get_actor_table().get(_normalize(actor))
    if found:
        data.update(found)
    return data


def get_info_data(info):
    """返回标签/导演/厂商等映射数据；未命中时 zh_cn/zh_tw/jp 均为原名。"""
    data = {
        'zh_cn': info,
        'zh_tw': info,
        'jp': info,
        'keyword': [info],
        'has_name': False,
    }
    found = _get_info_table().get(_normalize(info))
    if found:
        data.update(found)
    return data


def map_actor(actor, language='zh_cn'):
    """按语言映射演员名；未命中返回原名。language: zh_cn / zh_tw / jp"""
    if not actor:
        return actor
    mapped = get_actor_data(actor).get(language)
    return mapped or actor


def map_info(info, language='zh_cn'):
    """按语言映射标签/厂商/导演等名称；未命中返回原名，标记「删除」的返回空串。"""
    if not info:
        return info
    found = get_info_data(info)
    if not found.get('has_name'):
        return info
    return found.get(language) or ''


if __name__ == "__main__":
    for name in ('深田咏美', '深田えいみ', '深田詠美', '三上悠亚'):
        data = get_actor_data(name)
        print(name, '->', map_actor(name, 'zh_cn'), '|', map_actor(name, 'zh_tw'), '|', map_actor(name, 'jp'), '| matched:', data['has_name'])
    print('未命中:', map_actor('不存在的人'))
