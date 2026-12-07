"""Public media only. Exact hosts, DNS/global-IP checks, bounded bodies/redirects.

Never pass these URLs or HTTP exception strings into application logs.
"""
import ipaddress
import json
import socket
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, build_opener, HTTPRedirectHandler
from .api import ServiceError

HOSTS = {'images-api.nasa.gov', 'images-assets.nasa.gov', 'commons.wikimedia.org',
         'upload.wikimedia.org', 'thumb.wikimedia.org', 'api.pexels.com', 'images.pexels.com',
         'videos.pexels.com', 'player.vimeo.com', 'pixabay.com', 'cdn.pixabay.com',
         'science.nasa.gov', 'www.nasa.gov', 'spaceplace.nasa.gov', 'soho.nascom.nasa.gov',
         'imagine.gsfc.nasa.gov', 'www.esa.int', 'www.noaa.gov', 'oceanservice.noaa.gov',
         'www.nist.gov', 'www.who.int'}
UA = 'TikTokContentStudio/4.0 (licensed-media video editor; github.com/thang100104/tiktok-content-studio-v3)'


def check_url(url):
    p = urlparse(url)
    if p.scheme != 'https' or p.hostname not in HOSTS or p.username or p.password or p.port not in (None, 443):
        raise ServiceError('Nguồn tài nguyên không nằm trong danh sách HTTPS cho phép.', False)
    try:
        addresses = socket.getaddrinfo(p.hostname, 443, type=socket.SOCK_STREAM)
        if not addresses or any(not ipaddress.ip_address(a[4][0]).is_global for a in addresses):
            raise ServiceError('Từ chối địa chỉ mạng nội bộ.', False)
    except socket.gaierror:
        raise ServiceError('Không phân giải được nguồn tài nguyên.') from None
    return url


class Redirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        check_url(newurl)
        # Do not forward a provider API key to a CDN or another provider.
        redirect = super().redirect_request(req, fp, code, msg, headers, newurl)
        for name in ('Authorization', 'X-api-key'):
            redirect.remove_header(name)
        return redirect


def fetch(url, *, headers=None, limit=2_000_000, destination=None, timeout=25):
    check_url(url)
    for attempt in range(2):
        try:
            started = time.monotonic()
            with build_opener(Redirects()).open(Request(url, headers={'User-Agent': UA, **(headers or {})}), timeout=timeout) as response:
                check_url(response.url)
                if int(response.headers.get('Content-Length', '0')) > limit:
                    raise ServiceError('Tài nguyên vượt giới hạn tải xuống.', False)
                chunks, total = [], 0
                target = Path(destination).open('wb') if destination else None
                try:
                    while True:
                        if time.monotonic()-started > timeout*2:
                            raise TimeoutError()
                        chunk = response.read(min(65536, limit + 1 - total))
                        if not chunk:
                            break
                        total += len(chunk)
                        if total > limit:
                            raise ServiceError('Tài nguyên vượt giới hạn tải xuống.', False)
                        if target:
                            target.write(chunk)
                        else:
                            chunks.append(chunk)
                finally:
                    if target:
                        target.close()
                return total if destination else b''.join(chunks)
        except HTTPError as exc:
            if exc.code < 500 and exc.code != 408:
                raise ServiceError('Nguồn media từ chối hoặc đã hết hạn mức.', False) from None
        except (URLError, TimeoutError, OSError):
            pass
        if attempt == 0:
            time.sleep(.4)
    raise ServiceError('Nguồn media tạm gián đoạn; thử lại sau.')


def get_json(url, **kwargs):
    try:
        return json.loads(fetch(url, **kwargs))
    except (ValueError, TypeError):
        raise ServiceError('Nguồn media trả dữ liệu không hợp lệ.') from None
