"""Ground science in source excerpts. This is evidence, not an AI truth oracle."""
import re
from html import unescape
from urllib.parse import urlparse
from .api import ServiceError
from .network import fetch

REFERENCE_HOSTS = {'science.nasa.gov', 'www.nasa.gov', 'spaceplace.nasa.gov',
                   'soho.nascom.nasa.gov', 'imagine.gsfc.nasa.gov', 'www.esa.int',
                   'www.noaa.gov', 'oceanservice.noaa.gov', 'www.nist.gov', 'www.who.int'}

# Manually reviewed paraphrases, not copyrighted source passages. Never present
# a physically impossible disappearance of the Sun as an actual prediction.
SOLAR = [
    {'id': 'S1', 'url': 'https://soho.nascom.nasa.gov/explore/faq.html',
     'title': 'NASA SOHO FAQ', 'evidence': 'Sunlight takes about 500 seconds, a little over eight minutes, to reach Earth.'},
    {'id': 'S2', 'url': 'https://spaceplace.nasa.gov/what-is-gravity/en/',
     'title': 'NASA: What is gravity?', 'evidence': 'Gravity keeps planets in orbit around the Sun. Without the Sun’s pull, Earth would no longer follow its current solar orbit. This is an idealized thought experiment, not a physically possible sudden disappearance.'},
    {'id': 'S3', 'url': 'https://science.nasa.gov/sun/facts/',
     'title': 'NASA: Sun facts', 'evidence': 'The Sun supplies the light and heat needed for life on Earth. Removing sunlight would stop ordinary photosynthesis and Earth would gradually cool. Do not invent exact survival times, temperature timelines, or claim instantaneous freezing.'}
]


def plain_text(value):
    value = re.sub(r'<(script|style|nav|header|footer)\b[^>]*>.*?</\1>', ' ', value, flags=re.S | re.I)
    return re.sub(r'\s+', ' ', unescape(re.sub(r'<[^>]+>', ' ', value))).strip()


def reference_pack(job, settings):
    topic = job['topic'].lower()
    sources = list(SOLAR) if any(t in topic for t in ('mặt trời', 'sun', 'hệ mặt trời')) else []
    for url in settings['reference_urls']:
        parsed = urlparse(url)
        if parsed.scheme != 'https' or parsed.hostname not in REFERENCE_HOSTS or parsed.query or parsed.fragment:
            raise ServiceError('Tài liệu phải là bài HTTPS từ NASA, ESA, NOAA, NIST hoặc WHO, không có query.', False)
        text = plain_text(fetch(url, limit=1_000_000).decode('utf-8', errors='replace'))
        if len(text) < 300:
            raise ServiceError('Không đọc được nội dung tài liệu tham khảo.', False)
        sources.append({'id': f'R{len(sources)+1}', 'url': url, 'title': parsed.hostname, 'evidence': text[:10000]})
    return sources
