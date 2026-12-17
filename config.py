import os
import configparser


class Config:
    def __init__(self, path: str = "config.ini"):
        # 相对路径在 cwd 找不到时，回退到本文件所在目录（ADC_function 等处用默认路径调用）
        if not os.path.exists(path) and not os.path.isabs(path):
            _alt = os.path.join(os.path.dirname(os.path.abspath(__file__)), path)
            if os.path.exists(_alt):
                path = _alt
        if os.path.exists(path):
            self.conf = configparser.ConfigParser()
            self.conf.read(path, encoding="utf-8")
            # 本机覆盖（凭据等不進版本库）：同目录 config.local.ini
            _local = os.path.join(os.path.dirname(os.path.abspath(path)), "config.local.ini")
            if os.path.exists(_local):
                self.conf.read(_local, encoding="utf-8")
        else:
            print("[-] Config file not found! Use the default settings")
            self.conf = self._default_config()

    def main_mode(self) -> str:
        try:
            return self.conf.getint("common", "main_mode")
        except ValueError:
            self._exit("common:main_mode")

    def failed_folder(self) -> str:
        return self.conf.get("common", "failed_output_folder")

    def success_folder(self) -> str:
        return self.conf.get("common", "success_output_folder")

    def soft_link(self) -> bool:
        return self.conf.getboolean("common", "soft_link")

    def proxy(self) -> [str, int, int]:
        try:
            sec = "proxy"
            proxy = self.conf.get(sec, "proxy")
            timeout = self.conf.getint(sec, "timeout")
            retry = self.conf.getint(sec, "retry")

            return proxy, timeout, retry
        except ValueError:
            self._exit("common")

    def naming_rule(self) -> str:
        return self.conf.get("Name_Rule", "naming_rule")

    def location_rule(self) -> str:
        return self.conf.get("Name_Rule", "location_rule")

    def update_check(self) -> bool:
        try:
            return self.conf.getboolean("update", "update_check")
        except ValueError:
            self._exit("update:update_check")

    def sources(self) -> str:
        return self.conf.get("priority", "website")

    def escape_literals(self) -> str:
        return self.conf.get("escape", "literals")

    def escape_folder(self) -> str:
        folders = self.conf.get("escape", "folders")
        # Infuse 树永远不当输入：里面是硬链接的视频，
        # 整理模式若扫到会把同一批片子重复处理一遍
        infuse_folder = self.infuse_output_folder()
        items = [item.strip() for item in folders.replace('，', ',').split(',') if item.strip()]
        if infuse_folder and infuse_folder not in items:
            items.append(infuse_folder)
        folders = ','.join(items)
        return folders

    def kodi_enable(self) -> bool:
        try:
            return self.conf.getboolean("kodi", "enable")
        except (ValueError, configparser.NoSectionError, configparser.NoOptionError):
            return True

    def infuse_enable(self) -> bool:
        try:
            return self.conf.getboolean("infuse", "enable")
        except (ValueError, configparser.NoSectionError, configparser.NoOptionError):
            return True

    def output_targets(self) -> tuple:
        """返回 (Kodi 输出, Infuse 输出) 两个开关。"""
        return self.kodi_enable(), self.infuse_enable()

    def check_output_targets(self) -> bool:
        """校验输出开关组合，非法时打印原因并返回 False。"""
        kodi_on, infuse_on = self.output_targets()
        if not kodi_on and not infuse_on:
            print('[-] 配置错误：[kodi] enable 与 [infuse] enable 不能同时为 0')
            print('[-] 至少要开启一种输出（Kodi 输出树 / Infuse 输出树）')
            return False
        return True

    def infuse_output_folder(self) -> str:
        try:
            return self.conf.get("infuse", "output_folder")
        except (configparser.NoSectionError, configparser.NoOptionError):
            return "JAV_output_infuse"

    def infuse_link_mode(self) -> str:
        try:
            return self.conf.get("infuse", "link_mode")
        except (configparser.NoSectionError, configparser.NoOptionError):
            return "hardlink"

    def infuse_subtitle(self) -> bool:
        try:
            return self.conf.getboolean("infuse", "subtitle")
        except (ValueError, configparser.NoSectionError, configparser.NoOptionError):
            return True

    def infuse_poster(self) -> bool:
        try:
            return self.conf.getboolean("infuse", "poster")
        except (ValueError, configparser.NoSectionError, configparser.NoOptionError):
            return True

    # ---------- 浏览器抓取（过反爬 / 年龄验证） ----------

    def browser_enable(self) -> bool:
        try:
            return self.conf.getboolean("browser", "enable")
        except (ValueError, configparser.NoSectionError, configparser.NoOptionError):
            return True

    def browser_headless(self) -> bool:
        try:
            return self.conf.getboolean("browser", "headless")
        except (ValueError, configparser.NoSectionError, configparser.NoOptionError):
            return True

    def browser_wait(self) -> int:
        try:
            return self.conf.getint("browser", "wait")
        except (ValueError, configparser.NoSectionError, configparser.NoOptionError):
            return 180

    def mapping_language(self) -> str:
        """名称映射表输出语言：[mapping] language = zh_cn / zh_tw / jp"""
        try:
            lang = (self.conf.get("mapping", "language") or "").strip()
        except (configparser.NoSectionError, configparser.NoOptionError):
            lang = ""
        if lang not in ("zh_cn", "zh_tw", "jp"):
            lang = "zh_cn"
        return lang

    def browser_javdb_credentials(self):
        """JavDB 账号（[browser] javdb_username / javdb_password），缺省为空。"""
        try:
            username = self.conf.get("browser", "javdb_username") or ""
        except configparser.NoSectionError:
            username = ""
        except configparser.NoOptionError:
            username = ""
        try:
            password = self.conf.get("browser", "javdb_password") or ""
        except configparser.NoSectionError:
            password = ""
        except configparser.NoOptionError:
            password = ""
        return username.strip(), password.strip()

    def debug(self) -> bool:
        return self.conf.getboolean("debug_mode", "switch")

    @staticmethod
    def _exit(sec: str) -> None:
        print("[-] Read config error! Please check the {} section in config.ini", sec)
        input("[-] Press ENTER key to exit.")
        exit()

    @staticmethod
    def _default_config() -> configparser.ConfigParser:
        conf = configparser.ConfigParser()

        sec1 = "common"
        conf.add_section(sec1)
        conf.set(sec1, "main_mode", "1")
        conf.set(sec1, "failed_output_folder", "failed")
        conf.set(sec1, "success_output_folder", "JAV_output")
        conf.set(sec1, "soft_link", "0")

        sec2 = "proxy"
        conf.add_section(sec2)
        conf.set(sec2, "proxy", "127.0.0.1:1080")
        conf.set(sec2, "timeout", "10")
        conf.set(sec2, "retry", "3")

        sec3 = "Name_Rule"
        conf.add_section(sec3)
        conf.set(sec3, "location_rule", "actor + '/' + number")
        conf.set(sec3, "naming_rule", "number + '-' + title")

        sec4 = "update"
        conf.add_section(sec4)
        conf.set(sec4, "update_check", "1")

        sec5 = "priority"
        conf.add_section(sec5)
        conf.set(sec5, "website", "javbus,javdb,fanza,xcity,mgstage,fc2,avsox,jav321,xcity")

        sec6 = "escape"
        conf.add_section(sec6)
        conf.set(sec6, "literals", "\()/")  # noqa
        conf.set(sec6, "folders", "failed, JAV_output")

        sec7 = "debug_mode"
        conf.add_section(sec7)
        conf.set(sec7, "switch", "0")

        sec8 = "kodi"
        conf.add_section(sec8)
        conf.set(sec8, "enable", "1")

        sec9 = "infuse"
        conf.add_section(sec9)
        conf.set(sec9, "enable", "1")
        conf.set(sec9, "output_folder", "JAV_output_infuse")
        conf.set(sec9, "link_mode", "hardlink")  # hardlink / copy / symlink
        conf.set(sec9, "subtitle", "1")  # 字幕与视频同名带进 Infuse 树
        conf.set(sec9, "poster", "1")  # 自己生成竖版真 JPEG 海报

        sec10 = "browser"
        conf.add_section(sec10)
        conf.set(sec10, "enable", "1")  # 反爬 / 年龄验证时用浏览器再抓一次
        conf.set(sec10, "headless", "1")  # 1 = 先无头（门禁过不去会切可见窗口）
        conf.set(sec10, "wait", "180")  # 等用户手动过验证的秒数（超时自动关闭窗口）
        conf.set(sec10, "javdb_username", "")  # JavDB 账号（可选，留空则手动登录）
        conf.set(sec10, "javdb_password", "")

        sec11 = "mapping"
        conf.add_section(sec11)
        conf.set(sec11, "language", "zh_cn")  # 映射表输出语言：zh_cn / zh_tw / jp

        return conf


if __name__ == "__main__":
    config = Config()
    print(config.main_mode())
    print(config.failed_folder())
    print(config.success_folder())
    print(config.soft_link())
    print(config.proxy())
    print(config.naming_rule())
    print(config.location_rule())
    print(config.update_check())
    print(config.sources())
    print(config.escape_literals())
    print(config.escape_folder())
    print(config.debug())
