import json
import re

from lxml import etree

import browser_fetch
from ADC_function import get_html

# tellme.pw/avsox 上列出的最新域名（页面里的 a.tm-link）
TELLME_URL = 'https://tellme.pw/avsox'
DEFAULT_BASE = 'https://avsox.shop'

_base_url = None


def _base():
    """从 tellme.pw 取 avsox 最新域名，取不到就用默认域名。"""
    global _base_url
    if _base_url:
        return _base_url
    base = ''
    try:
        html = get_html(TELLME_URL)
        hrefs = etree.HTML(html).xpath('//a[contains(@class,"tm-link")]/@href')
        if hrefs:
            base = hrefs[0].strip()
    except Exception:
        base = ''
    _base_url = (base or DEFAULT_BASE).rstrip('/')
    return _base_url


def _flat(node):
    return ' '.join(''.join(node.xpath('.//text()')).split())


def _clean(value):
    return '' if value.strip() in ('', '-') else value.strip()


def _detail_rows(html):
    """详情页 .detail-row => {label(去掉冒号): value}"""
    e = etree.HTML(html)
    rows = {}
    for row in e.xpath('//div[contains(@class,"detail-row")]'):
        labels = row.xpath('.//*[contains(@class,"detail-label")]')
        values = row.xpath('.//*[contains(@class,"detail-value")]')
        if not labels or not values:
            continue
        label = _flat(labels[0]).rstrip(':：').strip()
        rows[label] = _flat(values[0])
    return rows, e


def main(number):
    number = str(number).upper()
    try:
        base = _base()
        search = browser_fetch.fetch(base + '/cn/search/' + number, wait_selector='a.movie-card')
        if not search:
            raise ValueError('avsox 搜索页没抓到')

        e = etree.HTML(search)
        href = ''
        cover_small = ''
        for card in e.xpath('//a[contains(@class,"movie-card")]'):
            meta = [t.strip() for t in card.xpath('.//div[contains(@class,"movie-meta")]//span/text()')]
            num = meta[0].upper() if meta else ''
            if num == number:
                href = card.get('href', '')
                img = card.xpath('.//img/@src')
                cover_small = img[0].strip() if img else ''
                break
        if not href:
            raise ValueError('avsox 搜索结果里没有 ' + number)

        detail = browser_fetch.fetch(base + href, wait_selector='.detail-row')
        if not detail:
            raise ValueError('avsox 详情页没抓到')
        rows, de = _detail_rows(detail)

        title = _flat(de.xpath('//h1')[0]) if de.xpath('//h1') else ''
        if title.upper().startswith(number):
            title = title[len(number):].strip(' -')
        actors = [_flat(a) for a in de.xpath('//a[contains(@class,"actress-card")]')]
        actor_photos = {}
        for a in de.xpath('//a[contains(@class,"actress-card")]'):
            img = a.xpath('.//img/@src')
            actor_photos[_flat(a)] = img[0] if img else ''
        genres = [''.join(x.xpath('.//text()')).strip() for x in de.xpath('//a[contains(@href,"/genres/")]')]
        covers = de.xpath('//*[contains(@class,"poster-image")]//img/@src')
        release = rows.get('发行时间', '') or rows.get('發行時間', '')
        runtime = re.search(r'\d+', rows.get('长度', '') or rows.get('片長', '') or '')
        dic = {
            'actor': actors,
            'title': title,
            'studio': _clean(rows.get('制作商', '')),
            'outline': '',
            'runtime': runtime.group() if runtime else '',
            'director': _clean(rows.get('导演', '') or rows.get('導演', '')),
            'release': release,
            'number': rows.get('识别码', '') or rows.get('識別碼', ''),
            'cover': covers[0] if covers else '',
            'cover_small': cover_small,
            'imagecut': 3,
            'tag': genres,
            'label': _clean(rows.get('系列', '')),
            'year': release[:4] if re.match(r'\d{4}', release) else '',
            'actor_photo': actor_photos,
            'website': base + href,
            'source': 'avsox.py',
        }
    except Exception:
        dic = {"title": ""}
    return json.dumps(dic, ensure_ascii=False, sort_keys=True, indent=4, separators=(',', ':'), )
