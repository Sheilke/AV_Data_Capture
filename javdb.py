import re
from lxml import etree
import json
from ADC_function import *


def _parse(htmlcode):
    return etree.fromstring(htmlcode, etree.HTMLParser())


def _panel_value(htmlcode, label):
    """取详情页 .movie-panel-info 中某一行（strong 文字包含 label）的 span.value 文本。"""
    html = _parse(htmlcode)
    nodes = html.xpath(
        '//*[contains(@class,"movie-panel-info")]'
        '//*[contains(@class,"panel-block")]'
        '/strong[contains(text(),"%s")]'
        '/following-sibling::span[contains(@class,"value")]' % label)
    if not nodes:
        return ''
    return ' '.join(''.join(nodes[0].itertext()).split())


def _panel_links(htmlcode, label):
    """取详情页某一行里所有 <a> 的文本（演员、类别等多值字段）。"""
    html = _parse(htmlcode)
    nodes = html.xpath(
        '//*[contains(@class,"movie-panel-info")]'
        '//*[contains(@class,"panel-block")]'
        '/strong[contains(text(),"%s")]'
        '/following-sibling::span[contains(@class,"value")]/a/text()' % label)
    return [' '.join(n.split()) for n in nodes if n and n.strip()]


def _search_items(htmlcode):
    """解析搜索页的条目列表：[{url, number, title, cover_small}]。"""
    html = _parse(htmlcode)
    items = []
    for item in html.xpath('//div[contains(@class,"movie-list")]//div[contains(@class,"item")]'):
        link = item.xpath('.//a[contains(@class,"box")]')
        if not link:
            continue
        num = ''.join(item.xpath('.//div[contains(@class,"video-title")]//strong/text()')).strip()
        img = item.xpath('.//img/@src')
        cover_small = img[0].strip() if img else ''
        if cover_small.startswith('//'):
            cover_small = 'https:' + cover_small
        items.append({
            'url': link[0].get('href', ''),
            'number': num,
            'title': link[0].get('title', ''),
            'cover_small': cover_small,
        })
    return items


def getTitle(a):
    html = _parse(a)
    result = html.xpath('//h2[contains(@class,"title")]/strong[contains(@class,"current-title")]/text()')
    if not result:
        result = html.xpath('//h2[contains(@class,"title")]/strong/text()')
    return ' '.join(''.join(result).split())


def getActor(a):
    names = _panel_links(a, '演員')
    if not names:
        return _panel_value(a, '演員').replace(' ', '')
    return ', '.join(names)


def getActorPhoto(actor):
    a = actor.split(',')
    d = {}
    for i in a:
        p = {i: ''}
        d.update(p)
    return d


def getStudio(a):
    return _panel_value(a, '片商')


def getRuntime(a):
    v = _panel_value(a, '時長')
    m = re.search(r'\d+', v)
    return m.group() if m else v


def getLabel(a):
    v = _panel_value(a, '系列')
    if not v:
        v = ', '.join(_panel_links(a, '系列'))
    return v


def getYear(getRelease):
    try:
        return str(re.search(r'\d{4}', getRelease).group())
    except Exception:
        return getRelease


def getRelease(a):
    v = _panel_value(a, '日期')
    if not v:
        v = _panel_value(a, '時間')
    return v


def getTag(a):
    tags = _panel_links(a, '類別')
    if not tags:
        tags = _panel_links(a, '类别')
    if not tags:
        return _panel_value(a, '類別').replace(' ', '')
    return ', '.join(tags)


def getCover(htmlcode):
    html = _parse(htmlcode)
    result = html.xpath('//div[contains(@class,"column-video-cover")]//img/@src')
    if not result:
        result = html.xpath('//img[contains(@class,"video-cover")]/@src')
    return str(result[0]).strip() if result else ''


def getCover_small(a, index=0):
    items = _search_items(a)
    if index < len(items):
        return items[index]['cover_small']
    return ''


def getOutline(htmlcode):
    html = _parse(htmlcode)
    result = html.xpath('//*[@id="introduction"]//text()')
    return ' '.join(''.join(result).split())


def getDirector(a):
    return _panel_value(a, '導演')


def main(number):
    try:
        number = number.upper()
        query_result = get_html('https://javdb.com/search?q=' + number + '&f=all')
        items = _search_items(query_result)
        match = None
        for it in items:
            if it['number'].upper() == number:
                match = it
                break
        if match is None:
            raise ValueError('javdb 搜索结果里没有 ' + number)
        detail_page = get_html('https://javdb.com' + match['url'])
        actor = getActor(detail_page)
        release = getRelease(detail_page)
        dic = {
            'actor': actor,
            'title': getTitle(detail_page),
            'studio': getStudio(detail_page),
            'outline': getOutline(detail_page),
            'runtime': getRuntime(detail_page),
            'director': getDirector(detail_page),
            'release': release,
            'number': getNum(detail_page),
            'cover': getCover(detail_page),
            'cover_small': match['cover_small'],
            'imagecut': 3,
            'tag': getTag(detail_page),
            'label': getLabel(detail_page),
            'year': getYear(release),
            'actor_photo': getActorPhoto(actor),
            'website': 'https://javdb.com' + match['url'],
            'source': 'javdb.py',
        }
    except Exception:
        dic = {"title": ""}
    js = json.dumps(dic, ensure_ascii=False, sort_keys=True, indent=4, separators=(',', ':'), )
    return js


def getNum(a):
    return _panel_value(a, '番號').replace(' ', '')
