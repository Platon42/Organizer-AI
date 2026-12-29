"""Keep stable legacy IDs in the database, translate only generated labels."""
from backend import db

NAMES = {
    "文档": ("Documents", "Документы"),
    "图片": ("Images", "Изображения"),
    "视频": ("Video", "Видео"),
    "音频": ("Audio", "Аудио"),
    "压缩包": ("Archives", "Архивы"),
    "安装包": ("Installers", "Установщики"),
    "代码": ("Code", "Код"),
    "数据": ("Data", "Данные"),
    "字体": ("Fonts", "Шрифты"),
    "其他": ("Other", "Прочее"),
    "快捷方式": ("Shortcuts", "Ярлыки"),
    "思维导图": ("Mind maps", "Карты мыслей"),
    "文本": ("Text", "Тексты"),
    "日志": ("Logs", "Журналы"),
    "电子书": ("E-books", "Электронные книги"),
    "笔记": ("Notes", "Заметки"),
    "配置": ("Settings", "Настройки"),
    "未知年份": ("Unknown year", "Год неизвестен"),
}


def language(explicit=None):
    if explicit is None:
        try:
            explicit = db.get_setting("ui_lang", "en")
        except Exception:
            explicit = "en"
    return "ru" if explicit == "ru" else "en"


def choose(en, ru):
    return ru if language() == "ru" else en


def label(value, lang):
    return NAMES[value][lang == "ru"] if value in NAMES else value
