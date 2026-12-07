"""One bounded contract, shared templates with the browser. No paid providers."""
import json
from pathlib import Path
from .api import ServiceError

TEMPLATES = {t['id']: t for t in json.loads((Path(__file__).parents[1] / 'shared/templates.json').read_text())}
DEFAULTS = {'template': 'cosmos', 'resolution': 'auto', 'media_source': 'auto',
            'voice_id': 'female', 'speed': 1.0, 'narrative': 'documentary',
            'music': True, 'subtitles': True, 'auto_idea': False, 'reference_urls': []}


def options(value=None):
    if value is None:
        value = {}
    if not isinstance(value, dict) or set(value) - set(DEFAULTS):
        raise ServiceError('Cấu hình video không hợp lệ.', False)
    result = DEFAULTS | value
    allowed = {'template': TEMPLATES, 'resolution': ('auto', '1080', '720'),
               'media_source': ('auto', 'nasa', 'commons', 'pexels', 'pixabay'),
               'voice_id': ('female', 'male', 'espeak'),
               'narrative': ('documentary', 'mystery', 'story', 'knowledge')}
    for key, values in allowed.items():
        if not isinstance(result[key], str) or result[key] not in values:
            raise ServiceError(f'Lựa chọn {key} không hợp lệ.', False)
    if type(result['speed']) not in (int, float) or not .8 <= result['speed'] <= 1.2:
        raise ServiceError('Tốc độ giọng đọc cần từ 0,8 đến 1,2.', False)
    if any(type(result[key]) is not bool for key in ('music', 'subtitles', 'auto_idea')):
        raise ServiceError('Cấu hình bật/tắt không hợp lệ.', False)
    urls = result['reference_urls']
    if not isinstance(urls, list) or len(urls) > 3 or any(not isinstance(u, str) or len(u) > 500 for u in urls):
        raise ServiceError('Nhập tối đa 3 URL tài liệu tham khảo.', False)
    return result
