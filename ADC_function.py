import requests
from lxml import etree
import cloudscraper

import browser_fetch
import config


class _BrowserResponse:
    """浏览器抓取结果的最小响应对象（返回类型为 object 时用）。"""

    def __init__(self, html: str, url: str):
        self.text = html
        self.content = html.encode("utf-8")
        self.url = str(url)
        self.status_code = 200
        self.cookies = {}


def get_data_state(data: dict) -> bool:  # 元数据获取失败检测
    if "title" not in data or "number" not in data:
        return False

    if data["title"] is None or data["title"] == "" or data["title"] == "null":
        return False

    if data["number"] is None or data["number"] == "" or data["number"] == "null":
        return False

    return True


def getXpathSingle(htmlcode,xpath):
    html = etree.fromstring(htmlcode, etree.HTMLParser())
    result1 = str(html.xpath(xpath)).strip(" ['']")
    return result1


def get_proxy(proxy: str) -> dict:
    if proxy:
        proxies = {"http": "http://" + proxy, "https": "https://" + proxy}
    else:
        proxies = {}

    return proxies


# 网页请求核心
def get_html(url, cookies: dict = None, ua: str = None, return_type: str = None):
    proxy, timeout, retry_count = config.Config().proxy()
    proxies = get_proxy(proxy)

    # 已知被门禁拦过的站点：直接用浏览器抓，不再先试 requests
    if not cookies and browser_fetch.needs_browser(url):
        html = browser_fetch.fetch(url)
        if html:
            if return_type == "object":
                return _BrowserResponse(html, url)
            return html

    if ua is None:
        headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/60.0.3100.0 Safari/537.36"} # noqa
    else:
        headers = {"User-Agent": ua}

    for i in range(retry_count):
        try:
            if not proxy == '':
                result = requests.get(str(url), headers=headers, timeout=timeout, proxies=proxies, cookies=cookies)
            else:
                result = requests.get(str(url), headers=headers, timeout=timeout, cookies=cookies)

            result.encoding = "utf-8"

            # requests 抓回来的是门禁 / 挑战页 → 换浏览器再抓一次
            if browser_fetch.looks_gated(result.text, result.status_code):
                browser_html = browser_fetch.fetch(url)
                if browser_html:
                    if return_type == "object":
                        return _BrowserResponse(browser_html, url)
                    return browser_html

            if return_type == "object":
                return result
            else:
                return result.text

        except requests.exceptions.ProxyError:
            print("[-]Connect retry {}/{}".format(i + 1, retry_count))
    print('[-]Connect Failed! Please check your Proxy or Network!')
    input("Press ENTER to exit!")
    exit()


def post_html(url: str, query: dict) -> requests.Response:
    proxy, timeout, retry_count = config.Config().proxy()
    proxies = get_proxy(proxy)

    for i in range(retry_count):
        try:
            result = requests.post(url, data=query, proxies=proxies)

            if browser_fetch.looks_gated(result.text, result.status_code):
                browser_html = browser_fetch.fetch(url, form=query)
                if browser_html:
                    return _BrowserResponse(browser_html, url)

            return result
        except requests.exceptions.ProxyError:
            print("[-]Connect retry {}/{}".format(i+1, retry_count))
    print("[-]Connect Failed! Please check your Proxy or Network!")
    input("Press ENTER to exit!")
    exit()


def get_javlib_cookie() -> [dict, str]:
    proxy, timeout, retry_count = config.Config().proxy()
    proxies = get_proxy(proxy)

    raw_cookie = {}
    user_agent = ""

    # Get __cfduid/cf_clearance and user-agent
    for i in range(retry_count):
        try:
            raw_cookie, user_agent = cloudscraper.get_cookie_string(
                "http://www.m45e.com/",
                proxies=proxies
            )
        except requests.exceptions.ProxyError:
            print("[-] ProxyError, retry {}/{}".format(i+1, retry_count))
        except cloudscraper.exceptions.CloudflareIUAMError:
            print("[-] IUAMError, retry {}/{}".format(i+1, retry_count))

    # requests / cloudscraper 过不去时，用浏览器过掉 Cloudflare 再导出 Cookie
    if not raw_cookie:
        raw_cookie = browser_fetch.cookies_string("http://www.m45e.com/")
        if raw_cookie:
            user_agent = browser_fetch.UA

    return raw_cookie, user_agent
