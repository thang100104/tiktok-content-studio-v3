"""Bounded stock search with per-asset license provenance. No TikTok scraping."""
import os
import re
import time
from dataclasses import dataclass, asdict
from pathlib import Path
from urllib.parse import urlencode
from urllib.parse import urlparse, urlunparse
from .api import ServiceError
from .network import get_json, fetch
from .research import plain_text


@dataclass
class Asset:
    provider: str
    kind: str
    url: str
    source_url: str
    author: str
    license: str
    license_url: str
    title: str
    path: str = ''
    trim_top_fraction: float = 1.0
    start_seconds: float = 0.0

    def credit(self):
        value = asdict(self)
        # API-key-bearing query strings and local temporary paths never persist.
        value.pop('path')
        value.pop('url')
        value.pop('trim_top_fraction')
        value.pop('start_seconds')
        for key in ('source_url','license_url'):
            parsed=urlparse(value[key])
            value[key]=urlunparse((parsed.scheme,parsed.netloc,parsed.path,'','','')) if parsed.scheme=='https' and not parsed.username and not parsed.password else ''
        value['modifications'] = 'Cropped 9:16, edited, colour adjusted, subtitled; original audio removed.'
        return value


# These NASA-origin assets were manually reviewed against NASA media guidelines.
# Unknown/third-party rights from arbitrary search results are NOT presumed free.
NASA_REVIEWED = {
    'GSFC_20150914_SDO_m11993_transit': 'NASA/SDO — Genna Duberstein, William D. Pesnell, Sarah Frazier',
    'GSFC_20160624_SDO_m12292_DoubleEclipse': 'NASA/SDO — Goddard Space Flight Center',
    'GSFC_20170211_SDO_m12500_Year7': 'NASA/SDO — Scott Wiessinger, Tom Bridgman',
}


def nasa(query, kind='video'):
    data = get_json('https://images-api.nasa.gov/search?' + urlencode({'q': query, 'media_type': kind, 'page_size': 8}))
    assets = []
    for item in data.get('collection', {}).get('items', []):
        d = item.get('data', [{}])[0]
        ident = d.get('nasa_id', '')
        author = NASA_REVIEWED.get(ident)
        if not author:
            continue
        entries = get_json(item['href'].replace('http://', 'https://', 1))
        suffix = '~medium.mp4' if kind == 'video' else '~medium.jpg'
        candidates = [x.replace('http://', 'https://', 1) for x in entries if x.endswith(suffix)]
        if candidates:
            assets.append(Asset('NASA', kind, candidates[0], 'https://images.nasa.gov/details/' + ident,
                                author, 'NASA media usage guidelines (NASA-origin media)',
                                'https://www.nasa.gov/nasa-brand-center/images-and-media/', d.get('title', 'NASA'),
                                trim_top_fraction=.74, start_seconds=10))
    return assets


def commons(query, kind='image'):
    data = get_json('https://commons.wikimedia.org/w/api.php?' + urlencode({
        'action': 'query', 'format': 'json', 'generator': 'search', 'gsrnamespace': 6,
        'gsrsearch': query + (' filetype:video' if kind == 'video' else ' filetype:bitmap'),
        'gsrlimit': 6, 'prop': 'imageinfo', 'iiprop': 'url|extmetadata|mime|size', 'iiurlwidth': 1600}))
    result = []
    for page in data.get('query', {}).get('pages', {}).values():
        info = page.get('imageinfo', [{}])[0]
        meta = info.get('extmetadata', {})
        val = lambda key: plain_text(str(meta.get(key, {}).get('value', '')))
        license_name = val('LicenseShortName')
        # Exclude NC, ND and SA; the output need not inherit a share-alike license.
        allowed = ('CC0', 'Public domain', 'CC BY 4.0', 'CC BY 3.0', 'CC BY 2.0', 'CC BY 2.5')
        if license_name not in allowed or not val('Artist'):
            continue
        if kind == 'video' and not info.get('mime', '').startswith('video/'):
            continue
        if kind == 'image' and info.get('mime') not in ('image/jpeg', 'image/png'):
            continue
        if info.get('width', 0) < 640:
            continue
        title=page.get('title','').lower()
        if re.search(r'timeline|diagram|chart|poster|collage|montage|graph|expansion|map\b',title):
            continue
        subjects={'earth':r'earth|blue.?marble|\biss\b','sun':r'sun|solar|sdo|corona',
                  'moon':r'moon|lunar','forest':r'forest|woodland','ocean':r'ocean|sea|underwater'}
        if any(word in query.lower().split() and not re.search(pattern,title) for word,pattern in subjects.items()):
            continue
        url = info.get('thumburl', info.get('url', '')) if kind == 'image' else info.get('url', '')
        result.append(Asset('Wikimedia Commons', kind, url, info.get('descriptionurl', ''), val('Artist')[:500],
                            license_name, val('LicenseUrl') or ('https://creativecommons.org/publicdomain/mark/1.0/' if license_name=='Public domain' else 'https://creativecommons.org/publicdomain/zero/1.0/'),
                            page.get('title', '')[:200]))
    return result


def pexels(query, kind='video'):
    key = os.environ.get('PEXELS_API_KEY')
    if not key:
        return []
    route = 'v1/videos/search' if kind == 'video' else 'v1/search'
    data = get_json('https://api.pexels.com/' + route + '?' + urlencode({'query': query, 'per_page': 5, 'orientation': 'portrait'}),
                    headers={'Authorization': key})
    result = []
    for d in data.get('videos' if kind == 'video' else 'photos', []):
        if kind == 'video':
            files = [v for v in d.get('video_files', []) if v.get('file_type') == 'video/mp4' and
                     640 <= (v.get('height') or 0) <= 1920 and (v.get('width') or 0) <= 1920]
            if not files:
                continue
            url = min(files, key=lambda f: abs((f.get('height') or 0) - 1280))['link']
        else:
            url = d.get('src', {}).get('large2x', '')
        result.append(Asset('Pexels', kind, url, d['url'],
                            d.get('user', {}).get('name', '') if kind == 'video' else d.get('photographer', ''),
                            'Pexels License', 'https://www.pexels.com/license/', 'Footage: ' + query))
    return result


def pixabay(query, kind='video'):
    key = os.environ.get('PIXABAY_API_KEY')
    if not key:
        return []
    data = get_json('https://pixabay.com/api/' + ('videos/' if kind == 'video' else '') + '?' +
                    urlencode({'key': key, 'q': query, 'per_page': 5, 'safesearch': 'true'}))
    result = []
    for d in data.get('hits', []):
        if kind == 'video':
            url = d.get('videos', {}).get('medium', {}).get('url', '')
        else:
            url = d.get('largeImageURL', '')
        if url:
            result.append(Asset('Pixabay', kind, url, d['pageURL'], d.get('user', ''), 'Pixabay Content License',
                                'https://pixabay.com/service/license-summary/', d.get('tags', '')[:200]))
    return result


PROVIDERS = {'nasa': nasa, 'commons': commons, 'pexels': pexels, 'pixabay': pixabay}


class MediaLibrary:
    def __init__(self, directory, source='auto'):
        self.directory, self.source = Path(directory), source
        self.search_cache, self.download_cache, self.used = {}, {}, set()
        self.bytes = 0
        self.deadline = time.monotonic()+180

    def select(self, scene, index):
        query = scene.get('visual_query') or scene['headline']
        if not isinstance(query, str) or len(query) > 120:
            raise ServiceError('Truy vấn media không hợp lệ.', False)
        providers = (['pexels'] if os.environ.get('PEXELS_API_KEY') else []) + (['pixabay'] if os.environ.get('PIXABAY_API_KEY') else []) + ['nasa','commons'] if self.source == 'auto' else [self.source]
        # Always exhaust videos before stills. At most 8 bounded API searches/scene.
        for kind in ('video', 'image'):
            for provider in providers:
                if time.monotonic() > self.deadline or len(self.search_cache) >= 28:
                    return None
                cache_key = provider, query, kind
                try:
                    if cache_key not in self.search_cache:
                        self.search_cache[cache_key] = PROVIDERS[provider](query, kind)
                    candidates = sorted(self.search_cache[cache_key], key=lambda a: a.url in self.used)
                    for asset in candidates[:2]:
                        if asset.url not in self.download_cache:
                            if self.bytes >= 140_000_000:
                                return None
                            suffix = '.mp4' if kind == 'video' else '.jpg'
                            path = self.directory / f'media-{len(self.download_cache)}{suffix}'
                            amount = fetch(asset.url, destination=path, limit=25_000_000)
                            self.bytes += amount
                            self.download_cache[asset.url] = str(path)
                        asset.path = self.download_cache[asset.url]
                        self.used.add(asset.url)
                        return asset
                except (ServiceError, KeyError, TypeError, ValueError):
                    continue
        return None
