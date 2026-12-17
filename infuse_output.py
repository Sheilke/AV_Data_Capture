# -*- coding: utf-8 -*-
"""独立 Infuse 输出。

在不动现有 Kodi/Jellyfin 产物（JAV_output 树）的前提下，额外生成一棵 Infuse 专用目录树：

    <infuse_root>/<相对目录>/<basename>.mp4      硬链接（回退 复制 -> 符号链接）
    <infuse_root>/<相对目录>/<basename>.nfo      Infuse 风格 NFO，与视频严格同名
    <infuse_root>/<相对目录>/<basename>.srt      外挂字幕（Infuse 要求与视频严格同名）
    <infuse_root>/<相对目录>/<basename>.jpg      Infuse 海报（自己生成的竖版真 JPEG）
    <infuse_root>/<相对目录>/<basename>-fanart.jpg  Infuse 背景（与视频同名 + -fanart）

Infuse 的约定见：
- https://support.firecore.com/hc/en-us/articles/4405042929559-Overriding-Artwork-and-Metadata
- https://files.firecore.com/samples/sample-movie.nfo
图片走文件名约定而不是 NFO 标签；NFO 只写官方样例里出现过的标签。
"""
import os
import re
import shutil

from PIL import Image
from xml.sax.saxutils import escape

# Infuse 官方 sample-movie.nfo 里出现过的标签，本模块只输出这些。
SUPPORTED_TAGS = (
    'title',
    'sorttitle',
    'plot',
    'genre',
    'premiered',
    'director',
    'writer',
    'actor',
)

# Infuse 海报：竖版 2:3，只缩不放，避免小图被放大成糊图
POSTER_WIDTH = 1000
POSTER_QUALITY = 90
POSTER_RATIO = 2.0 / 3.0
# 两个候选的比例差小于这个值时，认为竖版程度相当，改比分辨率
POSTER_RATIO_TOLERANCE = 0.02

# Infuse 外挂字幕：必须与视频严格同名，按常见程度依次查找
SUBTITLE_EXTENSIONS = ('.srt', '.ass', '.ssa', '.vtt', '.sub', '.smi')

# Pillow 10 起 Resampling 才是正式入口
try:
    RESAMPLE_LANCZOS = Image.Resampling.LANCZOS
except AttributeError:
    RESAMPLE_LANCZOS = Image.LANCZOS

# XML 1.0 不允许的控制字符，刮削数据里可能混进来，先剔除。
_ILLEGAL_XML_CHARS = re.compile(
    u'[^\x09\x0A\x0D\x20-\uD7FF\uE000-\uFFFD\U00010000-\U0010FFFF]')


def clean_text(value) -> str:
    """去空白、去 XML 非法字符。"""
    if value is None:
        return ''
    if not isinstance(value, str):
        value = str(value)
    value = value.replace(u'\ufeff', '').strip()
    return _ILLEGAL_XML_CHARS.sub('', value)


def escape_xml(value) -> str:
    """XML 文本节点转义（& < > 以及引号）。"""
    return escape(clean_text(value), {'"': '&quot;', "'": '&apos;'})


def normalize_date(value) -> str:
    """把各站点五花八门的发行日期归一成 YYYY-MM-DD，失败返回空串。"""
    text = clean_text(value)
    if not text:
        return ''

    match = re.search(r'(\d{4})\s*[-/.年]\s*(\d{1,2})\s*[-/.月]\s*(\d{1,2})', text)
    if match:
        year, month, day = int(match.group(1)), int(match.group(2)), int(match.group(3))
        if 1 <= month <= 12 and 1 <= day <= 31:
            return '{:04d}-{:02d}-{:02d}'.format(year, month, day)

    match = re.search(r'(\d{4})\s*[-/.年]\s*(\d{1,2})(?!\d)', text)
    if match:
        year, month = int(match.group(1)), int(match.group(2))
        if 1 <= month <= 12:
            return '{:04d}-{:02d}-01'.format(year, month)

    match = re.search(r'(\d{4})', text)
    if match:
        return '{:04d}-01-01'.format(int(match.group(1)))

    return ''


def collect_genres(json_data, cn_sub: str, liuchu: str):
    """标签 + 字幕/流出标记（片商不落 genre，Infuse 不认 studio 标签，改放 director 栏）。"""
    genres = []

    def add(value):
        value = clean_text(value)
        if value and value not in genres:
            genres.append(value)

    for item in json_data.get('tag') or []:
        add(item)
    if cn_sub == '1':
        add('中文字幕')
    if liuchu == '流出':
        add('流出')
    return genres


def collect_directors(json_data) -> list:
    """真实导演；与片商相同时不重复（片商已放到 writer 栏）。"""
    director = clean_text(json_data.get('director'))
    studio = clean_text(json_data.get('studio'))
    if not director or director == studio:
        return []
    return [director]


def build_infuse_nfo(json_data, cn_sub: str, liuchu: str) -> str:
    """生成 Infuse 风格 NFO 文本（保证是合法 XML）。"""
    lines = ['<?xml version="1.0" encoding="UTF-8" standalone="yes" ?>', '    <movie>']

    def tag(name, value):
        value = clean_text(value)
        if value:
            lines.append('    <{0}>{1}</{0}>'.format(name, escape_xml(value)))

    tag('title', json_data.get('naming_rule') or json_data.get('number'))
    tag('sorttitle', json_data.get('number'))
    tag('plot', json_data.get('outline'))
    for genre in collect_genres(json_data, cn_sub, liuchu):
        tag('genre', genre)
    tag('premiered', normalize_date(json_data.get('release')))
    for value in collect_directors(json_data):
        tag('director', value)
    # Infuse 不认 <studio>，片商借 writer 栏（制片厂署名），保持 director 栏干净
    tag('writer', json_data.get('studio'))

    for actor in json_data.get('actor_list') or []:
        actor = clean_text(actor)
        if not actor:
            continue
        lines.append('    <actor>')
        lines.append('        <name>{0}</name>'.format(escape_xml(actor)))
        lines.append('    </actor>')

    lines.append('</movie>')
    return '\n'.join(lines) + '\n'


def link_video(source: str, target: str, mode: str) -> str:
    """把视频放进 Infuse 树。hardlink 优先，失败回退 copy，再失败回退 symlink。"""
    if mode == 'symlink':
        os.symlink(os.path.abspath(source), target)
        return 'symlink'
    if mode == 'copy':
        shutil.copy2(source, target)
        return 'copy'

    try:
        os.link(os.path.realpath(source), target)
        return 'hardlink'
    except (OSError, AttributeError, NotImplementedError):
        try:
            shutil.copy2(source, target)
            return 'copy'
        except OSError:
            os.symlink(os.path.abspath(source), target)
            return 'symlink'


def poster_candidates(source_dir: str, basename: str) -> list:
    """海报候选源：Kodi 的竖图（站点小封面或上游裁图），以及大图 fanart。"""
    return [
        os.path.join(source_dir, basename + '-poster.jpg'),
        os.path.join(source_dir, basename + '-fanart.jpg'),
    ]


def select_poster_source(candidates: list) -> str:
    """挑原生比例最接近竖图（2:3）的候选；竖版程度相当时取分辨率高的。

    站点自带的竖图（javdb/avsox 的 cover_small）原生就是竖版，
    比从横图里机器裁一刀更贴近真海报；
    只有在所有候选都是横图时，才让裁图胜出。
    """
    best_path = ''
    best_distance = 0.0
    best_pixels = 0
    for path in candidates:
        if not path or not os.path.exists(path):
            continue
        try:
            with Image.open(path) as img:
                width, height = img.size
        except Exception:  # noqa: BLE001 - 读不了的图直接跳过
            continue
        if width <= 0 or height <= 0:
            continue
        distance = abs(width / float(height) - POSTER_RATIO)
        pixels = width * height
        if (not best_path
                or distance < best_distance - POSTER_RATIO_TOLERANCE
                or (abs(distance - best_distance) <= POSTER_RATIO_TOLERANCE
                    and pixels > best_pixels)):
            best_path = path
            best_distance = distance
            best_pixels = pixels
    return best_path


def make_poster(source_image: str, target_image: str) -> str:
    """把源图做成竖版 JPEG 海报，成功返回 'poster'，失败返回 'failed'。

    Kodi 侧的 -poster.jpg 不一定是竖版（imagecut=0 时只是 fanart 的副本），
    也不一定是真 JPEG（imagecut=0/3 时原样下载，可能是改了扩展名的 WebP/PNG），
    所以这里统一用 PIL 重新编码一次。

    竖图（高 > 宽）保持原生比例，只重编码不裁；只有方图/横图才需要裁成 2:3。
    """
    try:
        with Image.open(source_image) as opened:
            img = opened.convert('RGB')
            width, height = img.size
            if width <= 0 or height <= 0:
                return 'failed'

            if width >= height:
                # 宽图：按上游 cutImage 的习惯取右侧竖条
                if width / float(height) >= 1.2:
                    left_edge = min(int(width / 1.9), width - 1)
                    img = img.crop((left_edge, 0, width, height))

                # 居中裁到 2:3
                width, height = img.size
                if width / float(height) > POSTER_RATIO:
                    new_width = int(height * POSTER_RATIO)
                    left = (width - new_width) // 2
                    img = img.crop((left, 0, left + new_width, height))
                else:
                    new_height = int(width / POSTER_RATIO)
                    top = (height - new_height) // 2
                    img = img.crop((0, top, width, top + new_height))

            if img.width > POSTER_WIDTH:
                ratio = POSTER_WIDTH / float(img.width)
                img = img.resize((POSTER_WIDTH, max(1, int(img.height * ratio))), RESAMPLE_LANCZOS)

            img.save(target_image, 'JPEG', quality=POSTER_QUALITY)
            print('[+]Infuse: poster made!      ' + target_image
                  + ' (%dx%d)' % (img.width, img.height))
        return 'poster'
    except Exception as e:  # noqa: BLE001 - 任何图片问题都退回原样复制
        print('[-]Infuse: poster cut failed! ' + str(e))
        return 'failed'


def copy_image(source_image: str, target_image: str) -> bool:
    """原样复制图片，失败返回 False。"""
    try:
        shutil.copyfile(source_image, target_image)
        return True
    except OSError as e:
        print('[-]Infuse: copy image failed! ' + str(e))
        return False


def export_subtitles(source_dir: str, target_dir: str, basename: str, mode: str) -> int:
    """把与视频同名的外挂字幕带进 Infuse 树，返回带入的个数。

    Infuse 要求外挂字幕与视频严格同名（Movie.mkv -> Movie.srt）。
    已经就地存在的字幕（源目录就是目标目录）会自动跳过。
    """
    count = 0
    for extension in SUBTITLE_EXTENSIONS:
        source = os.path.join(source_dir, basename + extension)
        if not os.path.exists(source):
            continue
        target = os.path.join(target_dir, basename + extension)
        if os.path.exists(target):
            continue
        try:
            used = link_video(source, target, mode)
            print('[+]Infuse: subtitle linked!  ' + target + ' (' + used + ')')
            count += 1
        except OSError as e:
            print('[-]Infuse: link subtitle failed! ' + str(e))
    return count


def cleanup_kodi_images(target_dir: str, basename: str) -> None:
    """就地输出时清掉 Infuse 树里的 Kodi 风格图片（Infuse 只认 <basename>.jpg / -fanart.jpg）。"""
    for suffix in ('-poster.jpg', '-thumb.jpg'):
        leftover = os.path.join(target_dir, basename + suffix)
        try:
            if os.path.exists(leftover):
                os.remove(leftover)
                print('[+]Infuse: kodi image removed! ' + leftover)
        except OSError as e:
            print('[-]Infuse: remove image failed! ' + str(e))


def export_infuse_output(json_data, video_path: str, target_dir: str, conf,
                         cn_sub: str, liuchu: str, in_place: bool = False,
                         video_pending: bool = False) -> str:
    """导出单片到 Infuse 树，返回 Infuse 目录；失败返回空串。

    target_dir : Infuse 树里的目标目录（调用方按与 Kodi 树相同的规则创建）
    in_place   : True 表示目标目录就是干活的工作目录（Kodi 关闭时的情形），
                 视频、字幕、背景图已经在那儿了，只需补 NFO 与海报。
    """
    if video_pending:
        # 视频还没搬进来：先写好 NFO/海报，视频随后由 paste_file_to_folder 落位
        pass
    elif not video_path or not os.path.exists(video_path):
        return ''
    if not target_dir:
        return ''

    basename = os.path.splitext(os.path.basename(video_path))[0]
    source_dir = os.path.dirname(video_path)

    try:
        if not os.path.exists(target_dir):
            os.makedirs(target_dir)
    except OSError as e:
        print('[-]Infuse: create folder failed! ' + str(e))
        return ''

    # 视频
    target_video = os.path.join(target_dir, basename + os.path.splitext(video_path)[1])
    video_linked = ''
    if not video_pending and not os.path.exists(target_video):
        try:
            video_linked = link_video(video_path, target_video, conf.infuse_link_mode())
            print('[+]Infuse: video linked!    ' + target_video + ' (' + video_linked + ')')
        except OSError as e:
            print('[-]Infuse: link video failed! ' + str(e))
            return ''

    # NFO（与视频同名）
    target_nfo = os.path.join(target_dir, basename + '.nfo')
    try:
        with open(target_nfo, 'wt', encoding='UTF-8') as code:
            code.write(build_infuse_nfo(json_data, cn_sub, liuchu))
        print('[+]Infuse: NFO written!      ' + target_nfo)
    except IOError as e:
        print('[-]Infuse: write NFO failed! ' + str(e))
        return ''

    # 字幕：与视频严格同名，Infuse 才能识别
    if conf.infuse_subtitle() and not video_pending:
        export_subtitles(source_dir, target_dir, basename, conf.infuse_link_mode())

    # 背景图：Kodi 的 -fanart.jpg 原样带过去
    fanart_source = os.path.join(source_dir, basename + '-fanart.jpg')
    fanart_target = os.path.join(target_dir, basename + '-fanart.jpg')
    if os.path.exists(fanart_source) and not os.path.exists(fanart_target):
        if copy_image(fanart_source, fanart_target):
            print('[+]Infuse: image copied!     ' + fanart_target)

    # 海报：Infuse 用与视频同名的 .jpg。
    # 源按“原生比例最接近竖图”选：站点自带的竖封面（javdb/avsox 的 cover_small）
    # 原生就是竖版，优于从横图里机器裁一刀；实在没有竖图才用大图裁。
    # 无论用哪个源，都用 PIL 重新编码成真 JPEG（Kodi 侧可能是改了扩展名的 WebP/PNG）。
    poster_target = os.path.join(target_dir, basename + '.jpg')
    if not os.path.exists(poster_target):
        kodi_poster = os.path.join(source_dir, basename + '-poster.jpg')
        if conf.infuse_poster():
            poster_source = select_poster_source(poster_candidates(source_dir, basename))
            if not poster_source:
                poster_source = kodi_poster if os.path.exists(kodi_poster) else fanart_source
            if poster_source:
                print('[+]Infuse: poster source!     ' + poster_source)
                if make_poster(poster_source, poster_target) != 'poster':
                    if copy_image(poster_source, poster_target):
                        print('[+]Infuse: poster copied!    ' + poster_target)
        else:
            # poster=0：退回旧行为，原样复制 Kodi 的 -poster.jpg，不重编码
            source = kodi_poster if os.path.exists(kodi_poster) else fanart_source
            if os.path.exists(source) and copy_image(source, poster_target):
                print('[+]Infuse: image copied!     ' + poster_target)

    if in_place:
        cleanup_kodi_images(target_dir, basename)

    return target_dir
