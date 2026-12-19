import os
import re


def get_number(filepath: str) -> str:
    """
    >>> from number_parser import get_number
    >>> get_number("/Users/Guest/AV_Data_Capture/snis-829.mp4")
    'snis-829'
    >>> get_number("/Users/Guest/AV_Data_Capture/snis-829-C.mp4")
    'snis-829'
    >>> get_number("C:¥Users¥Guest¥snis-829.mp4")
    'snis-829'
    >>> get_number("C:¥Users¥Guest¥snis-829-C.mp4")
    'snis-829'
    >>> get_number("./snis-829.mp4")
    'snis-829'
    >>> get_number("./snis-829-C.mp4")
    'snis-829'
    >>> get_number(".¥snis-829.mp4")
    'snis-829'
    >>> get_number(".¥snis-829-C.mp4")
    'snis-829'
    >>> get_number("snis-829.mp4")
    'snis-829'
    >>> get_number("snis-829-C.mp4")
    'snis-829'
    >>> get_number("Sample-snis-829.mp4")
    'snis-829'
    >>> get_number("2024-01-01 snis-829.mp4")
    'snis-829'
    >>> get_number("fc2ppv-1234567.mp4")
    'FC2-1234567'
    """
    filepath = os.path.basename(filepath)
    # 去掉 [4K]/【4K】/(无码) 这类标签，避免把标签内容当番号
    stem, ext = os.path.splitext(filepath)
    stem = re.sub(r'[\[\(【（][^\]\)】）]*[\]\)】）]', '', stem).strip(' ._-')
    filepath = stem + ext
    # 无分隔符的紧凑写法：PRED465 -> PRED-465
    m = re.search(r'^([A-Za-z]{2,8}?)(\d{2,5})$', stem)
    if m and not re.search(r'\d.*\d{3,}', m.group(1)):
        return m.group(1) + '-' + m.group(2)

    if '-' in filepath or '_' in filepath:  # 普通提取番号 主要处理包含减号-和_的番号
        filepath = filepath.replace("_", "-")
        filepath.strip('22-sht.me').strip('-HD').strip('-hd')
        filename = str(re.sub("\[\d{4}-\d{1,2}-\d{1,2}\] - ", "", filepath))  # 去除文件名中时间
        if 'fc2' in filename.lower():
            # FC2 番号统一成 FC2-<数字>（原来的链式 replace 会把连字符吃掉）
            filename = re.sub(r'(?i)fc2[-_\s]*ppv[-_\s]*', 'FC2-', filename)
            filename = re.sub(r'(?i)^fc2[-_\s]*(?=\d)', 'FC2-', filename)
        # 优先「纯字母-数字」的番号，避开 Sample-midv / 2024-01 这类前缀干扰
        match = re.search(r'(?<![A-Za-z0-9])[A-Za-z]+-\d+', filename, re.A) or re.search(r'\w+-\w+', filename, re.A)
        if match:
            return match.group()
        return os.path.splitext(filepath)[0]
    else:  # 提取不含减号-的番号，FANZA CID
        try:
            return str(re.findall(r'(.+?)\.', str(re.search('([^<>/\\\\|:""\\*\\?]+)\\.\\w+$', filepath).group()))).strip("['']").replace('_', '-')
        except:
            return re.search(r'(.+?)\.', filepath)[0]


if __name__ == "__main__":
    import doctest
    doctest.testmod(raise_on_error=True)
