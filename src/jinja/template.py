from jinja2 import Environment, FileSystemLoader
from pathlib import Path
env = Environment()


def format_number(num):
    if isinstance(num, int):
        return "{:,}".format(num)
    elif isinstance(num, float):
        return "{:,.1f}".format(num)
    return ""


BASE_DIR = Path(__file__).resolve().parent
env = Environment(loader=FileSystemLoader(Path(BASE_DIR, 'templates')))


def to_fixed(num, digits=1):
    try:
        return "{:,.{digits}f}".format(float(num), digits=int(digits))
    except (TypeError, ValueError):
        return ""


env.filters['format_number'] = format_number
env.filters['toFixed'] = to_fixed
