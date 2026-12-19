"""浏览器抓取：用 Playwright 持久化会话通过反爬与年龄验证。

页面抓取原本全部走 ADC_function.get_html（requests）。遇到 requests 过不去的门禁
（Cloudflare 挑战 / 403、FANZA 与 JavBus 的年龄确认）时，本模块用真浏览器再抓一次：

- 能自动过的自动过：FANZA「はい」（与 `age_check` 链接）、JavBus 首道年龄确认勾选。
- 要人工的（JavBus 交规题、Cloudflare 交互式挑战、JavDB 登录）→ 换可见窗口，
  由用户在窗口里手动完成，脚本轮询页面，门禁消失后自动继续。
- 私密模式（incognito）：浏览器上下文只在内存，不落盘、不读旧 profile，关掉即丢弃；
  同一个站点本次运行里记住「需要浏览器」，后续请求直接走浏览器，不再先试 requests。
"""

import atexit
import os
import time
from urllib.parse import urlparse

# 验证码桥：程序把验证码图片写到 SOLVE_IMG，轮询 SOLVE_TXT，读到答案（有效字符）后自动填入并提交
SOLVE_DIR = os.path.expanduser("~/.adc_captcha")
SOLVE_IMG = os.path.join(SOLVE_DIR, "captcha.png")
SOLVE_TXT = os.path.join(SOLVE_DIR, "answer.txt")

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

# 门禁 / 挑战页特征（对 HTML 小写匹配）
_GATE_MARKERS = (
    # Cloudflare / 人机挑战
    "just a moment",
    "checking your browser",
    "cf-challenge",
    "cf_chl_opt",
    "challenge-platform",
    "attention required",
    "cf-turnstile",
    "verify you are human",
    # 年龄确认
    "age verification",
    "年齢認証",
    "年龄验证",
    "年龄确认",
    "年齡驗證",
    "所在地區年齡檢測",
    "driver-verify",
    "age_check",
)

# 页面上的「我已成年」确认按钮文案（JavDB 这类弹窗）
_CONFIRM_TEXTS = (
    "是,我已滿18歲",
    "是，我已滿18歲",
    "我已滿18歲",
    "我已满18岁",
    "我已年滿18歲",
)

_LOGIN_PATHS = ("/login", "/signin", "/sign_in", "/sign-in", "/account/login")


def is_login_url(url) -> bool:
    """跳到了登录页：当作门禁（由用户在可见窗口里登录，本次运行内 Cookie 留在会话里）。"""
    try:
        path = urlparse(str(url)).path.lower()
    except Exception:
        return False
    return any(seg in path for seg in _LOGIN_PATHS)


def looks_gated(html, status: int = 200) -> bool:
    """页面是否还停在门禁 / 挑战页。"""
    if status in (403, 429, 503):
        return True
    if not html:
        return True
    low = html.lower()
    return any(marker in low for marker in _GATE_MARKERS)


def _host(url) -> str:
    try:
        return urlparse(str(url)).netloc
    except Exception:
        return ""


class _Browser:
    """一个惰性启动的 Chromium 持久化会话。"""

    def __init__(self) -> None:
        self._pw = None
        self._browser = None
        self._ctx = None
        self._page = None
        self._headless = None
        self._hosts = set()  # 已知需要浏览器的站点
        self._fill_hint_url = None
        self._solve_src = None

    # ---------- 会话管理 ----------

    def _conf(self):
        import config

        return config.Config()

    def _close_ctx(self) -> None:
        # 私密模式：不留任何磁盘痕迹，关掉即丢弃会话
        if self._ctx is not None:
            try:
                self._ctx.close()
            except Exception:
                pass
        if self._browser is not None:
            try:
                self._browser.close()
            except Exception:
                pass
        self._ctx = None
        self._browser = None
        self._page = None
        self._headless = None
        self._fill_hint_url = None
        self._solve_src = None

    def close(self) -> None:
        self._close_ctx()
        if self._pw is not None:
            try:
                self._pw.stop()
            except Exception:
                pass
        self._pw = None

    def _ensure(self, headless: bool):
        # 已经开着可见窗口时不再切回无头：切模式要先关掉旧浏览器，不关用户的窗口。
        if self._ctx is not None and (self._headless == headless or self._headless is False):
            return self._page
        # 切换 无头/可见 必须重开浏览器
        self._close_ctx()
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            print("[-] 未安装 playwright，无法用浏览器过验证：")
            print("[-]   pip install playwright && python -m playwright install chromium")
            return None
        if self._pw is None:
            self._pw = sync_playwright().start()
        conf = self._conf()
        proxy = conf.proxy()[0]
        launch_kwargs = {
            "headless": headless,
            "args": ["--incognito", "--disable-blink-features=AutomationControlled"],
        }
        if proxy:
            launch_kwargs["proxy"] = {"server": "http://" + proxy}
        # 私密模式（incognito）：不落盘、不读旧 profile，关掉即丢弃
        self._browser = self._pw.chromium.launch(**launch_kwargs)
        self._ctx = self._browser.new_context(
            user_agent=UA,
            locale="zh-CN",
            viewport={"width": 1440, "height": 900},
            ignore_https_errors=True,
        )
        # DMM/FANZA 年龄确认：直接带上已确认 Cookie，省掉门禁页
        try:
            self._ctx.add_cookies([
                {"name": "age_check_done", "value": "1", "domain": ".dmm.co.jp", "path": "/"},
            ])
        except Exception:
            pass
        self._page = self._ctx.new_page()
        self._headless = headless
        return self._page

    # ---------- 门禁处理 ----------

    def _creds(self):
        """[browser] javdb_username / javdb_password，缺省返回空串。"""
        try:
            return self._conf().browser_javdb_credentials()
        except Exception:
            return "", ""

    def _fill_login(self, page) -> bool:
        """登录页：把配置里的 JavDB 账号填进登录表单（图形验证码仍需人工输入）。

        只在可见窗口填：无头模式下填了也没法输验证码，直接交给用户自己登。
        """
        if self._headless is not False:
            return False
        if not is_login_url(page.url):
            return False
        username, password = self._creds()
        if not username or not password:
            return False
        try:
            form = page.query_selector('form[action="/auth/signin"]') or page.query_selector("form")
            if form is None:
                return False
            email = form.query_selector('input[name="email"]') or form.query_selector('input[type="text"]')
            pwd = form.query_selector('input[name="password"]')
            if email is None or pwd is None:
                return False
            filled = False
            if not email.input_value():
                email.fill(username)
                filled = True
            if not pwd.input_value():
                pwd.fill(password)
                filled = True
            remember = form.query_selector('input[name="remember"]')
            if remember is not None and not remember.is_checked():
                try:
                    remember.check()
                except Exception:
                    pass
            if filled:
                captcha = form.query_selector('input[name="_rucaptcha"]')
                if captcha is not None and self._fill_hint_url != page.url:
                    self._fill_hint_url = page.url
                    print("[!] 已填入 JavDB 账号，请在窗口里输入图形验证码并点「登入」。")
            return filled
        except Exception:
            return False

    def _auto_pass(self, page) -> bool:
        """尝试自动点掉能自动过的年龄确认。返回是否发生了点击。"""
        try:
            if self._fill_login(page):
                return True
        except Exception:
            pass
        try:
            # FANZA：年齢認証的「はい」链到 age_check
            link = page.query_selector('a[href*="age_check"]')
            if link is not None:
                link.click()
                page.wait_for_load_state("domcontentloaded")
                page.wait_for_timeout(1000)
                return True
            # JavDB 等：页面上「是,我已滿18歲」的确认弹窗
            for text in _CONFIRM_TEXTS:
                locator = page.get_by_text(text)
                if locator.count():
                    locator.first.click(timeout=2000)
                    page.wait_for_timeout(1000)
                    return True
            # JavBus 首道：勾选确认框 + 提交
            title = (page.title() or "").lower()
            box = page.query_selector('input[type="checkbox"]')
            submit = page.query_selector("#submit") or page.query_selector('input[type="submit"]')
            if box is not None and submit is not None and "age verification" in title:
                box.check()
                submit.click()
                page.wait_for_load_state("domcontentloaded")
                page.wait_for_timeout(1000)
                return True
        except Exception:
            pass
        return False

    def _solve_bridge(self, page) -> bool:
        """验证码桥：截图验证码到 SOLVE_IMG，外部把答案写入 SOLVE_TXT 后自动填入提交。"""
        try:
            img = page.query_selector('img[src*="captcha"]')
            form = page.query_selector('form[action="/auth/signin"]') or page.query_selector("form")
            if img is None or form is None:
                return False
            src = img.get_attribute("src") or ""
            now = time.time()
            if src and now >= getattr(self, "_solve_next", 0):
                # 等图片真正加载完再截图，否则可能截到空白图
                for _ in range(12):
                    try:
                        if img.evaluate("e => e.complete && e.naturalWidth > 0"):
                            break
                    except Exception:
                        break
                    page.wait_for_timeout(500)
                os.makedirs(SOLVE_DIR, exist_ok=True)
                img.screenshot(path=SOLVE_IMG)
                self._solve_src = src
                self._solve_next = time.time() + 3
                print("[!] 验证码已写到 {}，把答案写入 {} 即可自动填入。".format(SOLVE_IMG, SOLVE_TXT))
            if os.path.exists(SOLVE_TXT):
                with open(SOLVE_TXT, encoding="utf-8") as fh:
                    answer = fh.read().strip()
                try:
                    os.remove(SOLVE_TXT)
                except OSError:
                    pass
                if answer:
                    inp = form.query_selector('input[name="_rucaptcha"]')
                    if inp is None:
                        return False
                    inp.fill(answer)
                    btn = form.query_selector('button[type="submit"], input[type="submit"], button')
                    if btn is not None:
                        btn.click()
                    print("[+] 已填入验证码并提交。")
                    return True
        except Exception:
            pass
        return False

    def _wait_user(self, page, wait_seconds: int):
        """可见窗口：等用户手动过验证，通过后返回 HTML，超时关闭窗口并返回 None。"""
        if is_login_url(page.url):
            print("[!] 页面跳到了登录页，请在浏览器窗口里登录（本次运行内会一直用这个窗口的会话）：")
        else:
            print("[!] 页面被年龄验证 / 人机验证拦住，请在浏览器窗口里手动完成：")
        print("[!]   " + page.url)
        print("[!] 最多等待 {} 秒，验证通过后会自动继续…".format(wait_seconds))
        deadline = time.time() + wait_seconds
        while time.time() < deadline:
            try:
                page.wait_for_timeout(1000)
                self._auto_pass(page)
                self._solve_bridge(page)
                html = page.content()
            except Exception as exc:
                print("[-] 浏览器窗口已关闭或出错：{}".format(exc))
                return None
            if not looks_gated(html) and not is_login_url(page.url):
                print("[+] 验证通过。")
                return html
        print("[-] 等待超时，关闭浏览器窗口并放弃本次抓取。")
        self.close()
        return None

    # ---------- 对外入口 ----------

    def needs_browser(self, url) -> bool:
        return _host(url) in self._hosts

    def _settle(self, page, tries: int = 3):
        """等页面稳定：自动点掉能自动过的门禁，返回页面 HTML。"""
        page.wait_for_timeout(1500)
        self._auto_pass(page)
        html = page.content()
        for _ in range(tries):
            if not self._blocked(page, html):
                break
            page.wait_for_timeout(1500)
            self._auto_pass(page)
            html = page.content()
        return html

    def _blocked(self, page, html) -> bool:
        """页面还停在门禁 / 挑战 / 登录页。"""
        return looks_gated(html) or is_login_url(page.url)

    def fetch(self, url: str, form: dict = None, wait_seconds: int = 0, wait_selector: str = None):
        """用浏览器抓页面。

        form 为空：导航到 url；form 非空：先导航再用同一会话 POST 表单。
        wait_selector 非空时先等该元素出现（SPA 页面渲染），超时也继续。
        返回页面 HTML；失败返回 None。
        """
        url = str(url)
        conf = self._conf()
        if wait_seconds <= 0:
            wait_seconds = conf.browser_wait()

        known = self.needs_browser(url)
        headless_order = (False, True) if known else (True, False)
        if not conf.browser_headless() or self._headless is False:
            # 已经开着可见窗口（或配置直接要可见）就一直用这个窗口，不关也不重开
            headless_order = (False,)

        for headless in headless_order:
            page = self._ensure(headless)
            if page is None:
                return None
            try:
                page.goto(url, wait_until="domcontentloaded", timeout=60000)
                if wait_selector:
                    try:
                        page.wait_for_selector(wait_selector, timeout=15000)
                    except Exception:
                        pass
                html = self._settle(page)
                if self._blocked(page, html):
                    if headless:
                        print("[!] {} 有门禁，改用可见窗口重试。".format(_host(url)))
                        continue
                    html = self._wait_user(page, wait_seconds)
                    if html is None:
                        return None
                    # 认证 / 登录通过后回到原目标页再抓一次（登录后通常落在首页）
                    page.goto(url, wait_until="domcontentloaded", timeout=60000)
                    if wait_selector:
                        try:
                            page.wait_for_selector(wait_selector, timeout=15000)
                        except Exception:
                            pass
                    html = self._settle(page)
                    if self._blocked(page, html):
                        print("[-] {} 仍未通过验证，放弃。".format(_host(url)))
                        return None
                if form:
                    resp = page.request.post(url, form=form)
                    html = resp.text()
                self._hosts.add(_host(url))
                return html
            except Exception as exc:
                print("[-] 浏览器抓取失败：{}".format(exc))
                continue
        return None

    def cookies_string(self, url: str) -> str:
        """导出某站点在浏览器里的 Cookie，形如 `k=v; k2=v2`。"""
        page = self._ensure(False)
        if page is None:
            return ""
        try:
            page.goto(str(url), wait_until="domcontentloaded", timeout=60000)
            if looks_gated(self._settle(page)):
                self._wait_user(page, self._conf().browser_wait())
            items = self._ctx.cookies(str(url))
            return "; ".join("{}={}".format(c["name"], c["value"]) for c in items)
        except Exception as exc:
            print("[-] 导出浏览器 Cookie 失败：{}".format(exc))
            return ""


_browser = _Browser()


def fetch(url: str, form: dict = None, wait_seconds: int = 0, wait_selector: str = None):
    """模块级入口，见 _Browser.fetch。"""
    import config

    if not config.Config().browser_enable():
        return None
    return _browser.fetch(url, form=form, wait_seconds=wait_seconds, wait_selector=wait_selector)


def needs_browser(url) -> bool:
    return _browser.needs_browser(url)


def cookies_string(url: str) -> str:
    return _browser.cookies_string(url)


def close() -> None:
    _browser.close()


atexit.register(close)
