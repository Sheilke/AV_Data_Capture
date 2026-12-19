import io
import json
import os.path
import re
import errno
import shutil
import platform
import configparser
import shlex
import subprocess
from urllib.parse import urlsplit

from PIL import Image
from ADC_function import *

# =========website========
import avmoo
import avsox
import fanza
import fc2fans_club
import jav321
import javbus
import javdb
import mgstage
import xcity
import javlib

import infuse_output
import name_map


def escape_path(path, escape_literals: str):  # Remove escape literals
    backslash = '\\'
    for literal in escape_literals:
        path = path.replace(backslash + literal, '')
    return path


def moveFailedFolder(filepath, failed_folder):
    print('[-]Move to Failed output folder')
    if not os.path.isabs(failed_folder):
        failed_folder = os.path.join(os.getcwd(), failed_folder)
    os.makedirs(failed_folder, exist_ok=True)
    shutil.move(filepath, os.path.join(failed_folder, os.path.basename(filepath)))
    return 


def CreatFailedFolder(failed_folder):
    if not os.path.exists(failed_folder + '/'):  # 新建failed文件夹
        try:
            os.makedirs(failed_folder + '/')
        except:
            print("[-]failed!can not be make Failed output folder\n[-](Please run as Administrator)")
            return 


def get_data_from_json(file_number, filepath, conf: config.Config):  # 从JSON返回元数据
    """
    iterate through all services and fetch the data
    """

    func_mapping = {
        "avmoo": avmoo.main,
        "avsox": avsox.main,
        "fc2": fc2fans_club.main,
        "fanza": fanza.main,
        "javdb": javdb.main,
        "javbus": javbus.main,
        "mgstage": mgstage.main,
        "jav321": jav321.main,
        "xcity": xcity.main,
        "javlib": javlib.main,
    }

    # default fetch order list, from the beginning to the end
    sources = conf.sources().split(',')

    # if the input file name matches certain rules,
    # move some web service to the beginning of the list
    if re.match(r"^\d{5,}", file_number) or (
        "HEYZO" in file_number or "heyzo" in file_number or "Heyzo" in file_number
    ):
        sources.insert(0, sources.pop(sources.index("avsox")))
    elif re.match(r"\d+\D+", file_number) or (
        "siro" in file_number or "SIRO" in file_number or "Siro" in file_number
    ):
        # fanza 已从 [priority] website 屏蔽；仅当其仍在列表时才提前
        if "fanza" in sources:
            sources.insert(0, sources.pop(sources.index("fanza")))
    elif "fc2" in file_number or "FC2" in file_number:
        sources.insert(0, sources.pop(sources.index("fc2")))

    json_data = {}
    poster_candidates = []
    for source in sources:
        try:
            data = json.loads(func_mapping[source](file_number))
        except Exception as source_err:
            print('[-] %s failed: %s' % (source, source_err))
            continue

        # 源站返回相对图片路径时（如 javbus 的 /pics/cover/xxx.jpg）按站点补全
        if data:
            parts = urlsplit(str(data.get('website', '')))
            if parts.scheme and parts.netloc:
                origin = parts.scheme + '://' + parts.netloc
                for key in ('cover', 'cover_small'):
                    value = data.get(key)
                    if not value:
                        continue
                    items = [origin + item if item.strip().startswith('/') else item
                             for item in str(value).split(',')]
                    data[key] = ','.join(items)

        if not get_data_state(data):
            continue

        # 第一个成功的源提供元数据
        if not json_data:
            json_data = data

        # 海报候选：收集所有源的原生竖图（cover_small），后面挑质量最高的
        for url in str(data.get('cover_small') or '').split(','):
            url = url.strip().strip('"').strip("'")
            if url and url not in poster_candidates:
                poster_candidates.append(url)

    if json_data:
        json_data['poster_candidates'] = poster_candidates

    # Return if data not found in all sources
    if not json_data:
        print('[-]Movie Data not found!')
        moveFailedFolder(filepath, conf.failed_folder())
        return

    # ================================================网站规则添加结束================================================

    title = json_data['title']
    actor_list = str(json_data['actor']).strip("[ ]").replace("'", '').split(',')  # 字符串转列表
    release = json_data['release']
    number = json_data['number']
    studio = json_data['studio']
    source = json_data['source']
    runtime = json_data['runtime']
    outline = json_data['outline']
    label = json_data['label']
    year = json_data['year']
    try:
        cover_small = json_data['cover_small']
    except:
        cover_small = ''
    imagecut = json_data['imagecut']
    tag = str(json_data['tag']).strip("[ ]").replace("'", '').replace(" ", '').split(',')  # 字符串转列表 @

    # 演员名 / 标签 / 厂商等按映射表转换（未命中保留原名）
    mapping_language = conf.mapping_language()
    actor_list = [name_map.map_actor(a.strip(), mapping_language) for a in actor_list if a.strip()]
    tag = [m for m in (name_map.map_info(t.strip(), mapping_language) for t in tag if t.strip()) if m]
    actor = str(actor_list).strip("[ ]").replace("'", '').replace(" ", '')

    if title == '' or number == '':
        print('[-]Movie Data not found!')
        moveFailedFolder(filepath, conf.failed_folder())
        return

    # if imagecut == '3':
    #     DownloadFileWithFilename()

    # ====================处理异常字符====================== #\/:*?"<>|
    title = title.replace('\\', '')
    title = title.replace('/', '')
    title = title.replace(':', '')
    title = title.replace('*', '')
    title = title.replace('?', '')
    title = title.replace('"', '')
    title = title.replace('<', '')
    title = title.replace('>', '')
    title = title.replace('|', '')
    release = release.replace('/', '-')
    tmpArr = cover_small.split(',')
    if len(tmpArr) > 0:
        cover_small = tmpArr[0].strip('\"').strip('\'')
    # ====================处理异常字符 END================== #\/:*?"<>|

    location_rule = eval(conf.location_rule())

    # Process only Windows.
    if platform.system() == "Windows":
        if 'actor' in conf.location_rule() and len(actor) > 100:
            print(conf.location_rule())
            location_rule = eval(conf.location_rule().replace("actor","'多人作品'"))
        if 'title' in conf.location_rule() and len(title) > 100:
            location_rule = eval(conf.location_rule().replace("title",'number'))

    # 返回处理后的json_data
    json_data['title'] = title
    json_data['actor'] = actor
    json_data['studio'] = name_map.map_info(studio, mapping_language)
    json_data['director'] = name_map.map_info(json_data.get('director', ''), mapping_language)
    json_data['release'] = release
    json_data['cover_small'] = cover_small
    json_data['tag'] = tag
    json_data['naming_rule'] = eval(conf.naming_rule())
    json_data['location_rule'] = location_rule
    json_data['year'] = year
    json_data['actor_list'] = actor_list
    return json_data


def get_info(json_data):  # 返回json里的数据
    title = json_data['title']
    studio = json_data['studio']
    year = json_data['year']
    outline = json_data['outline']
    runtime = json_data['runtime']
    director = json_data['director']
    actor_photo = json_data['actor_photo']
    release = json_data['release']
    number = json_data['number']
    cover = json_data['cover']
    website = json_data['website']
    return title, studio, year, outline, runtime, director, actor_photo, release, number, cover, website


def small_cover_check(path, number, cover_small, c_word, conf: config.Config, filepath, failed_folder):
    download_file_with_filename(cover_small, number + c_word + '-poster.jpg', path, conf, filepath, failed_folder)
    print('[+]Image Downloaded! ' + path + '/' + number + c_word + '-poster.jpg')


def _poster_bytes(url, conf: config.Config):
    """下载一个图片候选的字节；失败返回 None（静默，不算错误）。"""
    proxy, timeout, _retry = conf.proxy()
    parts = urlsplit(str(url))
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/68.0.3440.106 Safari/537.36'}
    if parts.scheme and parts.netloc:
        headers['Referer'] = parts.scheme + '://' + parts.netloc + '/'
    try:
        if proxy:
            proxies = {"http": "http://" + str(proxy), "https": "http://" + str(proxy)}
            result = requests.get(url, headers=headers, timeout=timeout, proxies=proxies)
        else:
            result = requests.get(url, headers=headers, timeout=timeout)
        if result.status_code == 200 and result.content:
            return result.content
    except Exception:
        pass
    return None


def choose_portrait_poster(candidates, conf: config.Config):
    """在多个源的 cover_small 里挑分辨率最高的原生竖图（高 > 宽）。

    返回 (bytes, url)；一个竖图都没有时返回 (None, '') —— 调用方回退到裁 fanart。
    """
    best = None
    for url in candidates:
        data = _poster_bytes(url, conf)
        if not data:
            continue
        try:
            with Image.open(io.BytesIO(data)) as img:
                width, height = img.size
        except Exception:
            continue
        if height <= width:
            continue
        score = width * height
        if best is None or score > best[0]:
            best = (score, data, url)
    if best is None:
        return None, ''
    return best[1], best[2]


def create_folder(success_folder, location_rule, json_data, conf: config.Config):  # 创建文件夹
    title, studio, year, outline, runtime, director, actor_photo, release, number, cover, website= get_info(json_data)
    if len(location_rule) > 240:  # 新建成功输出文件夹
        path = success_folder + '/' + location_rule.replace("'actor'", "'manypeople'", 3).replace("actor","'manypeople'",3)  # path为影片+元数据所在目录
    else:
        path = success_folder + '/' + location_rule
    if not os.path.exists(path):
        path = escape_path(path, conf.escape_literals())
        try:
            os.makedirs(path)
        except:
            path = success_folder + '/' + location_rule.replace('/[' + number + ']-' + title, "/number")
            path = escape_path(path, conf.escape_literals())

            os.makedirs(path)
    return path


# =====================资源下载部分===========================

# path = examle:photo , video.in the Project Folder!
def download_file_with_filename(url, filename, path, conf: config.Config, filepath, failed_folder):
    proxy, timeout, retry_count = conf.proxy()

    # 图片站（如 javbus）直链会校验 Referer，缺省会返回 403
    parts = urlsplit(str(url))
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/68.0.3440.106 Safari/537.36'}
    if parts.scheme and parts.netloc:
        headers['Referer'] = parts.scheme + '://' + parts.netloc + '/'

    for i in range(retry_count):
        try:
            if not proxy == '':
                if not os.path.exists(path):
                    os.makedirs(path)
                r = requests.get(url, headers=headers, timeout=timeout,
                                 proxies={"http": "http://" + str(proxy), "https": "http://" + str(proxy)})
                if r == '':
                    print('[-]Movie Data not found!')
                    return 
                with open(str(path) + "/" + filename, "wb") as code:
                    code.write(r.content)
                return
            else:
                if not os.path.exists(path):
                    os.makedirs(path)
                r = requests.get(url, timeout=timeout, headers=headers)
                if r == '':
                    print('[-]Movie Data not found!')
                    return 
                with open(str(path) + "/" + filename, "wb") as code:
                    code.write(r.content)
                return
        except requests.exceptions.RequestException:
            i += 1
            print('[-]Image Download :  Connect retry ' + str(i) + '/' + str(retry_count))
        except requests.exceptions.ConnectionError:
            i += 1
            print('[-]Image Download :  Connect retry ' + str(i) + '/' + str(retry_count))
        except requests.exceptions.ProxyError:
            i += 1
            print('[-]Image Download :  Connect retry ' + str(i) + '/' + str(retry_count))
        except requests.exceptions.ConnectTimeout:
            i += 1
            print('[-]Image Download :  Connect retry ' + str(i) + '/' + str(retry_count))
    print('[-]Connect Failed! Please check your Proxy or Network!')
    moveFailedFolder(filepath, failed_folder)
    return


# 封面是否下载成功，否则移动到failed
def image_download(cover, number, c_word, path, conf: config.Config, filepath, failed_folder):
    if download_file_with_filename(cover, number + c_word + '-fanart.jpg', path, conf, filepath, failed_folder) == 'failed':
        moveFailedFolder(filepath, failed_folder)
        return

    _proxy, _timeout, retry = conf.proxy()
    for i in range(retry):
        if os.path.getsize(path + '/' + number + c_word + '-fanart.jpg') == 0:
            print('[!]Image Download Failed! Trying again. [{}/3]', i + 1)
            download_file_with_filename(cover, number + c_word + '-fanart.jpg', path, conf, filepath, failed_folder)
            continue
        else:
            break
    if os.path.getsize(path + '/' + number + c_word + '-fanart.jpg') == 0:
        return
    print('[+]Image Downloaded!', path + '/' + number + c_word + '-fanart.jpg')
    shutil.copyfile(path + '/' + number + c_word + '-fanart.jpg',path + '/' + number + c_word + '-thumb.jpg')


def print_files(path, c_word, naming_rule, part, cn_sub, json_data, filepath, failed_folder, tag, actor_list, liuchu):
    title, studio, year, outline, runtime, director, actor_photo, release, number, cover, website = get_info(json_data)

    try:
        if not os.path.exists(path):
            os.makedirs(path)
        with open(path + "/" + number + part + c_word + ".nfo", "wt", encoding='UTF-8') as code:
            print('<?xml version="1.0" encoding="UTF-8" ?>', file=code)
            print("<movie>", file=code)
            print(" <title>" + naming_rule + "</title>", file=code)
            print("  <set>", file=code)
            print("  </set>", file=code)
            print("  <studio>" + studio + "+</studio>", file=code)
            print("  <year>" + year + "</year>", file=code)
            print("  <outline>" + outline + "</outline>", file=code)
            print("  <plot>" + outline + "</plot>", file=code)
            print("  <runtime>" + str(runtime).replace(" ", "") + "</runtime>", file=code)
            print("  <director>" + director + "</director>", file=code)
            print("  <poster>" + number + c_word + "-poster.jpg</poster>", file=code)
            print("  <thumb>" + number + c_word + "-thumb.jpg</thumb>", file=code)
            print("  <fanart>" + number + c_word + '-fanart.jpg' + "</fanart>", file=code)
            try:
                for key in actor_list:
                    print("  <actor>", file=code)
                    print("   <name>" + key + "</name>", file=code)
                    print("  </actor>", file=code)
            except:
                aaaa = ''
            print("  <maker>" + studio + "</maker>", file=code)
            print("  <label>", file=code)
            print("  </label>", file=code)
            if cn_sub == '1':
                print("  <tag>中文字幕</tag>", file=code)
            if liuchu == '流出':
                print("  <tag>流出</tag>", file=code)
            try:
                for i in tag:
                    print("  <tag>" + i + "</tag>", file=code)
            except:
                aaaaa = ''
            try:
                for i in tag:
                    print("  <genre>" + i + "</genre>", file=code)
            except:
                aaaaaaaa = ''
            if cn_sub == '1':
                print("  <genre>中文字幕</genre>", file=code)
            print("  <num>" + number + "</num>", file=code)
            print("  <premiered>" + release + "</premiered>", file=code)
            print("  <cover>" + cover + "</cover>", file=code)
            print("  <website>" + website + "</website>", file=code)
            print("</movie>", file=code)
            print("[+]Wrote!            " + path + "/" + number + part + c_word + ".nfo")
    except IOError as e:
        print("[-]Write Failed!")
        print(e)
        moveFailedFolder(filepath, failed_folder)
        return
    except Exception as e1:
        print(e1)
        print("[-]Write Failed!")
        moveFailedFolder(filepath, failed_folder)
        return


def cutImage(imagecut, path, number, c_word):
    if imagecut == 1:
        try:
            img = Image.open(path + '/' + number + c_word + '-fanart.jpg')
            imgSize = img.size
            w = img.width
            h = img.height
            img2 = img.crop((w / 1.9, 0, w, h))
            img2.save(path + '/' + number + c_word + '-poster.jpg')
            print('[+]Image Cutted!     ' + path + '/' + number + c_word + '-poster.jpg')
        except:
            print('[-]Cover cut failed!')
    elif imagecut == 0:
        shutil.copyfile(path + '/' + number + c_word + '-fanart.jpg',path + '/' + number + c_word + '-poster.jpg')
        print('[+]Image Copyed!     ' + path + '/' + number + c_word + '-poster.jpg')


_nas_cfg_cache = None


def _nas_cfg():
    """读取 config.local.ini 的 [nas] 配置；未启用返回 {}。"""
    global _nas_cfg_cache
    if _nas_cfg_cache is not None:
        return _nas_cfg_cache
    _nas_cfg_cache = {}
    try:
        cp = configparser.ConfigParser()
        cp.read(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'config.local.ini'), encoding='utf-8')
        if cp.has_section('nas') and cp.getboolean('nas', 'enable', fallback=False):
            entries = []
            for item in cp.get('nas', 'map', fallback='').split(';'):
                if ':' in item:
                    lp, rp = [x.strip() for x in item.split(':', 1)]
                    if not lp.endswith('/'):
                        lp += '/'
                    if not rp.endswith('/'):
                        rp += '/'
                    if lp and rp != '/':
                        entries.append((lp, rp))
            entries.sort(key=lambda x: -len(x[0]))
            if entries:
                _nas_cfg_cache = {
                    'host': cp.get('nas', 'host'),
                    'port': cp.get('nas', 'port', fallback='22'),
                    'user': cp.get('nas', 'user'),
                    'key': cp.get('nas', 'key'),
                    'map': entries,
                }
    except Exception as exc:
        print('[!]NAS move config error: %s' % exc)
    return _nas_cfg_cache


_REMOTE_MOVE_PY = r"""
import os, sys, shutil, unicodedata
def the(p):
    if os.path.exists(p): return p
    d, b = os.path.split(p)
    if not d or d == p: return p
    d = the(d)
    try: entries = os.listdir(d)
    except OSError: return p
    nb = unicodedata.normalize('NFC', b)
    for e in entries:
        if unicodedata.normalize('NFC', e) == nb:
            return os.path.join(d, e)
    return os.path.join(d, b) if d != os.path.dirname(p) else p
s = the(sys.argv[1])
d = the(sys.argv[2])
if not os.path.exists(s):
    sys.stderr.write('SRC_NOT_FOUND %s\n' % sys.argv[1]); sys.exit(2)
if os.path.isdir(d):
    d = os.path.join(d, os.path.basename(s))
shutil.move(s, d)
print('MOVED', d)
"""


def _nas_move(src, dst):
    """源与目标都在 NAS 上时，经 SSH 在 NAS 本机 mv（跨共享卷由 NAS 内部拷贝），避开 SMB 两趟中转。
    成功返回 True；不可用/失败返回 False，由调用方回退原逻辑。
    远端路径用 NFC 归一化逐段匹配，解决 macOS(NFD/SMB) 与 NAS 卷上文件名编码不一致导致 stat 失败。"""
    cfg = _nas_cfg()
    if not cfg:
        return False
    rs = rd = None
    for lp, rp in cfg['map']:
        if rs is None and src.startswith(lp):
            rs = rp + src[len(lp):]
        if rd is None and dst.startswith(lp):
            rd = rp + dst[len(lp):]
    if rs is None or rd is None:
        return False
    remote = 'python3 -c %s %s %s' % (shlex.quote(_REMOTE_MOVE_PY), shlex.quote(rs), shlex.quote(rd))
    cmd = ['ssh', '-i', cfg['key'], '-o', 'IdentityAgent=none', '-o', 'BatchMode=yes',
           '-o', 'StrictHostKeyChecking=accept-new', '-o', 'ConnectTimeout=15',
           '-p', cfg['port'], '%s@%s' % (cfg['user'], cfg['host']), remote]
    try:
        r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=7200)
    except Exception as exc:
        print('[!]NAS move error: %s' % exc)
        return False
    if r.returncode == 0:
        print('[+]NAS internal move done! ' + dst)
        return True
    print('[!]NAS move failed rc=%s: %s' % (r.returncode, r.stderr.decode('utf-8', 'replace').strip()[-300:]))
    return False


def move_file(src, dst):
    """移动文件：①同 NAS 走 SSH 内部 mv；②同卷 os.rename；③跨卷退回 shutil.move。"""
    if _nas_move(src, dst):
        return
    try:
        os.rename(src, dst)
    except OSError as exc:
        if exc.errno != errno.EXDEV:
            raise
        shutil.move(src, dst)


def paste_file_to_folder(filepath, path, number, c_word, conf: config.Config):  # 文件路径，番号，后缀，要移动至的位置
    houzhui = str(re.search('[.](AVI|RMVB|WMV|MOV|MP4|MKV|FLV|TS|WEBM|avi|rmvb|wmv|mov|mp4|mkv|flv|ts|webm)$', filepath).group())
    destination = path + '/' + number + c_word + houzhui

    try:
        # 如果soft_link=1 使用软链接
        if conf.soft_link():
            os.symlink(filepath, destination)
        else:
            move_file(filepath, destination)
        if os.path.exists(os.getcwd() + '/' + number + c_word + '.srt'):  # 字幕移动
            move_file(os.getcwd() + '/' + number + c_word + '.srt', path + '/' + number + c_word + '.srt')
            print('[+]Sub moved!')
        elif os.path.exists(os.getcwd() + '/' + number + c_word + '.ssa'):
            move_file(os.getcwd() + '/' + number + c_word + '.ssa', path + '/' + number + c_word + '.ssa')
            print('[+]Sub moved!')
        elif os.path.exists(os.getcwd() + '/' + number + c_word + '.sub'):
            move_file(os.getcwd() + '/' + number + c_word + '.sub', path + '/' + number + c_word + '.sub')
            print('[+]Sub moved!')
        return destination
    except FileExistsError:
        print('[-]File Exists! Please check your movie!')
        print('[-]move to the root folder of the program.')
        return 
    except PermissionError:
        print('[-]Error! Please run as administrator!')
        return 


def paste_file_to_folder_mode2(filepath, path, multi_part, number, part, c_word, conf):  # 文件路径，番号，后缀，要移动至的位置
    if multi_part == 1:
        number += part  # 这时number会被附加上CD1后缀
    houzhui = str(re.search('[.](AVI|RMVB|WMV|MOV|MP4|MKV|FLV|TS|WEBM|avi|rmvb|wmv|mov|mp4|mkv|flv|ts|webm)$', filepath).group())

    try:
        if conf.soft_link():
            os.symlink(filepath, path + '/' + number + part + c_word + houzhui)
        else:
            move_file(filepath, path + '/' + number + part + c_word + houzhui)
        if os.path.exists(number + '.srt'):  # 字幕移动
            os.rename(number + part + c_word + '.srt', path + '/' + number + part + c_word + '.srt')
            print('[+]Sub moved!')
        elif os.path.exists(number + part + c_word + '.ass'):
            os.rename(number + part + c_word + '.ass', path + '/' + number + part + c_word + '.ass')
            print('[+]Sub moved!')
        elif os.path.exists(number + part + c_word + '.sub'):
            os.rename(number + part + c_word + '.sub', path + '/' + number + part + c_word + '.sub')
            print('[+]Sub moved!')
        print('[!]Success')
    except FileExistsError:
        print('[-]File Exists! Please check your movie!')
        print('[-]move to the root folder of the program.')
        return 
    except PermissionError:
        print('[-]Error! Please run as administrator!')
        return

def get_part(filepath, failed_folder):
    try:
        if re.search('-CD\d+', filepath):
            return re.findall('-CD\d+', filepath)[0]
        if re.search('-cd\d+', filepath):
            return re.findall('-cd\d+', filepath)[0]
    except:
        print("[-]failed!Please rename the filename again!")
        moveFailedFolder(filepath, failed_folder)
        return


def debug_print(data: json):
    try:
        print("[+] ---Debug info---")
        for i, v in data.items():
            if i == "outline":
                print("[+]  -", i, "    :", len(v), "characters")
                continue
            if i == "actor_photo" or i == "year":
                continue
            print("[+]  -", "%-11s" % i, ":", v)
        print("[+] ---Debug info---")
    except:
        pass


def core_main(file_path, number_th, conf: config.Config):
    # 输出开关校验：[kodi] 与 [infuse] 不能同时关闭
    if not conf.check_output_targets():
        return

    # =======================================================================初始化所需变量
    multi_part = 0
    part = ''
    c_word = ''
    cn_sub = ''
    liuchu = ''

    filepath = file_path  # 影片的路径
    number = number_th
    json_data = get_data_from_json(number, filepath, conf)  # 定义番号

    # Return if blank dict returned (data not found)
    if not json_data:
        return

    if json_data["number"] != number:
        # fix issue #119
        # the root cause is we normalize the search id
        # print_files() will use the normalized id from website,
        # but paste_file_to_folder() still use the input raw search id
        # so the solution is: use the normalized search id
        number = json_data["number"]
    imagecut = json_data['imagecut']
    tag = json_data['tag']
    # =======================================================================判断-C,-CD后缀
    if '-CD' in filepath or '-cd' in filepath:
        multi_part = 1
        part = get_part(filepath, conf.failed_folder())
    if '-c.' in filepath or '-C.' in filepath or '中文' in filepath or '字幕' in filepath:
        cn_sub = '1'
        c_word = '-C'  # 中文字幕影片后缀
    if '流出' in filepath:
        liuchu = '流出'

    # 创建输出失败目录
    CreatFailedFolder(conf.failed_folder())

    # 调试模式检测
    if conf.debug():
        debug_print(json_data)

    # main_mode
    #  1: 刮削模式 / Scraping mode
    #  2: 整理模式 / Organizing mode
    kodi_on, infuse_on = conf.output_targets()
    if conf.main_mode() == 1:
        if multi_part == 1:
            number += part  # 这时number会被附加上CD1后缀

        # 干活目录：Kodi 关闭时直接在 Infuse 树里干活，省掉一次拷贝
        root = conf.success_folder() if kodi_on else conf.infuse_output_folder()
        path = create_folder(root, json_data['location_rule'], json_data, conf)

        # 海报：遍历所有可用源收集到的原生竖图（cover_small），取分辨率最高的；
        # 一个原生竖图都没有时，才从横版 fanart 裁。
        candidates = json_data.get('poster_candidates') or []
        poster_bytes, poster_url = choose_portrait_poster(candidates, conf)
        poster_file = path + '/' + number + c_word + '-poster.jpg'
        if poster_bytes:
            with open(poster_file, 'wb') as code:
                code.write(poster_bytes)
            print('[+]Image Downloaded! ' + poster_file + '  (竖图: ' + poster_url + ')')

        # 下载封面
        image_download(json_data['cover'], number, c_word, path, conf, filepath, conf.failed_folder())

        # 裁剪图（没有竖版小图时才裁）
        if not poster_bytes:
            cutImage(imagecut if imagecut in (0, 1) else 1, path, number, c_word)

        # Kodi 侧 NFO：只出 Infuse 时不写
        if kodi_on:
            print_files(path, c_word, json_data['naming_rule'], part, cn_sub, json_data, filepath, conf.failed_folder(), tag, json_data['actor_list'], liuchu)

        # 只出 Infuse：先就地写好 NFO/海报，视频最后才搬（move_file 只在刮削与产物都成功后执行）
        infuse_only = infuse_on and not kodi_on
        if infuse_only:
            infuse_output.export_infuse_output(
                json_data, path + '/' + number + c_word + '.mp4', path, conf,
                cn_sub, liuchu, in_place=True, video_pending=True)

        # 搬片 + 搬字幕（最后一步）
        video_path = paste_file_to_folder(filepath, path, number, c_word, conf)

        # 两棵树都在：另建 Infuse 目录，把影片链接过去
        if infuse_on and kodi_on and video_path and os.path.exists(video_path):
            infuse_dir = create_folder(conf.infuse_output_folder(), json_data['location_rule'], json_data, conf)
            infuse_output.export_infuse_output(json_data, video_path, infuse_dir, conf, cn_sub, liuchu)
    elif conf.main_mode() == 2:
        # 创建文件夹
        root = conf.success_folder() if kodi_on else conf.infuse_output_folder()
        path = create_folder(root, json_data['location_rule'], json_data, conf)
        # 移动文件
        paste_file_to_folder_mode2(filepath, path, multi_part, number, part, c_word, conf)
