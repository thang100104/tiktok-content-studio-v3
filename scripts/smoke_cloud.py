"""Opt-in end-to-end cloud test. Uses two temporary users; never sends email.

Requires SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY, SUPABASE_PUBLISHABLE_KEY.
Run only after confirming Gemini Free, a healthy worker, and enabling cloud cron.
Credentials stay in process memory. Generated MP4/report go to ignored artifacts/.
"""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import time
import uuid
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen


class CloudError(Exception):
    def __init__(self, label, status=None):
        super().__init__(f'{label}: HTTP {status}' if status else label)
        self.status = status


class Client:
    def __init__(self, base, key, token=None):
        self.base, self.key, self.token = base, key, token

    def call(self, path, method='GET', payload=None, label='Cloud request', binary=False):
        headers = {'apikey': self.key, 'Content-Type': 'application/json',
                   'Prefer': 'return=representation'}
        if self.token:
            headers['Authorization'] = 'Bearer ' + self.token
        elif not self.key.startswith(('sb_secret_', 'sb_publishable_')):
            headers['Authorization'] = 'Bearer ' + self.key
        body = None if payload is None else json.dumps(payload).encode()
        try:
            with urlopen(Request(self.base + path, data=body, headers=headers, method=method), timeout=45) as response:
                data = response.read(20_000_001)
                if len(data) > 20_000_000:
                    raise CloudError('Response exceeds video size cap')
                return data if binary else (json.loads(data) if data else None)
        except HTTPError as exc:
            # Never print request headers, signed URLs, tokens or upstream bodies.
            raise CloudError(label, exc.code) from None
        except (URLError, TimeoutError, OSError):
            raise CloudError(label + ': connection failed') from None
        except json.JSONDecodeError:
            raise CloudError(label + ': invalid JSON response') from None


def denied(client, path, method='GET', payload=None):
    try:
        client.call(path, method, payload, label='Access isolation')
    except CloudError as exc:
        if exc.status in (400, 401, 403, 404):
            return
        raise
    raise CloudError('Forbidden access was allowed')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', action='store_true', help='Create one real cloud test video')
    parser.add_argument('--wait-seconds', type=int, default=900)
    args = parser.parse_args()
    if not args.run:
        parser.print_help()
        return 0
    if not 60 <= args.wait_seconds <= 1800:
        parser.error('--wait-seconds must be between 60 and 1800')
    base = os.environ.get('SUPABASE_URL', '').rstrip('/')
    if base != 'https://qtwgpgmaphiyearlhkbc.supabase.co':
        raise SystemExit('This verification is restricted to the Studio project.')
    service_key = os.environ.get('SUPABASE_SERVICE_ROLE_KEY')
    public_key = os.environ.get('SUPABASE_PUBLISHABLE_KEY')
    if not service_key or not public_key:
        raise SystemExit('Missing server/public Supabase environment variables.')
    ffmpeg = os.environ.get('FFMPEG_BIN') or shutil.which('ffmpeg')
    if not ffmpeg:
        raise SystemExit('Set FFMPEG_BIN to an installed FFmpeg binary first.')
    admin, anonymous = Client(base, service_key), Client(base, public_key)
    users, workspaces, clients, storage_paths = [], [], [], []
    job_id, result = None, 1
    output = Path('artifacts')
    output.mkdir(exist_ok=True)
    report = {'started_at': datetime.now(timezone.utc).isoformat(), 'passed': False,
              'cleanup_complete': False, 'checks': [], 'cleanup_errors': []}
    try:
        for _ in range(2):
            email = f'studio-smoke-{uuid.uuid4().hex}@example.invalid'
            password = secrets.token_urlsafe(36)
            user = admin.call('/auth/v1/admin/users', 'POST', {
                'email': email, 'password': password, 'email_confirm': True,
                'user_metadata': {'studio_cloud_smoke': True}}, label='Create temporary user')
            users.append(user['id'])
            session = anonymous.call('/auth/v1/token?grant_type=password', 'POST',
                                     {'email': email, 'password': password}, label='Password authentication')
            client = Client(base, public_key, session['access_token'])
            clients.append(client)
            workspaces.append(client.call('/rest/v1/rpc/bootstrap_workspace', 'POST', {}, label='Bootstrap workspace'))
        a, b = clients
        accounts = a.call('/rest/v1/accounts', 'POST', [
            {'workspace_id': workspaces[0], 'handle': f'smoke_channel_{n}', 'niche': 'Kiến thức'}
            for n in range(1, 26)], label='Import 25 accounts')
        if len(accounts) != 25 or b.call('/rest/v1/accounts?select=id') != []:
            raise CloudError('Account count or user isolation failed')
        denied(b, '/rest/v1/accounts', 'POST', {'workspace_id': workspaces[0], 'handle': 'foreign_write'})
        denied(a, '/rest/v1/rpc/claim_job', 'POST', {})
        report['checks'] += ['password_authentication', '25_accounts', 'cross_user_isolation', 'worker_rpc_denied']
        count = a.call('/rest/v1/rpc/enqueue_jobs', 'POST', {
            'w': workspaces[0], 'account_ids': [accounts[0]['id']],
            'topic_text': 'Ba mẹo sắp xếp bàn học gọn gàng', 'seconds': 15,
            'with_voice': True}, label='Enqueue real video')
        if count != 1:
            raise CloudError('Expected one queued job')
        job_id = a.call('/rest/v1/jobs?select=id')[0]['id']
        report['job_id'] = job_id
        print('Real 15-second job queued; waiting for cloud cron (no direct worker tick).', flush=True)
        deadline, last_status, last_log = time.monotonic() + args.wait_seconds, None, 0
        while time.monotonic() < deadline:
            job = a.call(f'/rest/v1/jobs?id=eq.{job_id}&select=status,attempts,error')[0]
            now = time.monotonic()
            if job['status'] != last_status or now - last_log >= 30:
                print(json.dumps({'status': job['status'], 'attempts': job['attempts']}), flush=True)
                last_status, last_log = job['status'], now
            if job['status'] == 'completed':
                break
            if job['status'] in ('failed', 'cancelled'):
                report['worker_error'] = job.get('error')
                raise CloudError('Cloud job failed: ' + (job.get('error') or job['status']))
            time.sleep(10)
        else:
            raise CloudError('Timed out waiting for cloud production')
        videos = a.call(f'/rest/v1/videos?job_id=eq.{job_id}&select=*')
        if len(videos) != 1 or b.call('/rest/v1/videos?select=id') != []:
            raise CloudError('Video persistence or isolation failed')
        video = videos[0]
        path = video['storage_path']
        if not path.startswith(workspaces[0] + '/' + job_id + '/'):
            raise CloudError('Unexpected storage namespace')
        storage_paths.append(path)
        signed = a.call('/storage/v1/object/sign/studio-videos/' + path, 'POST', {'expiresIn': 60}, label='Create signed URL')
        denied(b, '/storage/v1/object/sign/studio-videos/' + path, 'POST', {'expiresIn': 60})
        denied(anonymous, '/storage/v1/object/public/studio-videos/' + path)
        signed_url = signed['signedURL']
        if signed_url.startswith('/object/'):
            signed_url = base + '/storage/v1' + signed_url
        parsed = urlparse(signed_url)
        if parsed.netloc != urlparse(base).netloc or not parsed.path.startswith('/storage/v1/object/sign/studio-videos/'):
            raise CloudError('Unexpected signed URL destination')
        relative = parsed.path + '?' + parsed.query
        data = a.call(relative, label='Download private MP4', binary=True)
        if len(data) != video['bytes'] or len(data) < 1000:
            raise CloudError('Video size mismatch')
        destination = output / 'cloud-smoke.mp4'
        destination.write_bytes(data)
        decoded = subprocess.run([ffmpeg, '-hide_banner', '-i', str(destination), '-f', 'null', '-'],
                                 capture_output=True, text=True, timeout=120)
        if decoded.returncode or '720x1280' not in decoded.stderr or 'Audio: aac' not in decoded.stderr:
            raise CloudError('MP4 decode, dimensions or audio check failed')
        report['checks'] += ['cron_to_gemini_to_ffmpeg', 'private_signed_url', 'cross_user_storage_denied', 'full_mp4_decode_720x1280_aac']
        report.update(passed=True, video_bytes=len(data), video_seconds=float(video['duration']))
        print(f'Cloud MP4 downloaded and fully decoded: {destination} ({len(data)} bytes)', flush=True)
        result = 0
    except CloudError as exc:
        print(str(exc), flush=True)
        report['error'] = str(exc)
    except Exception as exc:
        report['error'] = type(exc).__name__
        print('Cloud verification stopped:', type(exc).__name__, flush=True)
    finally:
        if job_id and clients:
            try:
                rows = clients[0].call(f'/rest/v1/jobs?id=eq.{job_id}&select=status')
                if rows and rows[0]['status'] in ('queued', 'generating', 'rendering', 'uploading'):
                    clients[0].call('/rest/v1/rpc/control_job', 'POST', {'j': job_id, 'action': 'cancel'})
                for video in admin.call(f'/rest/v1/videos?job_id=eq.{job_id}&select=storage_path'):
                    if video['storage_path'] not in storage_paths:
                        storage_paths.append(video['storage_path'])
            except CloudError:
                report['cleanup_errors'].append('cancel_or_find_test_video')
        if storage_paths:
            try:
                admin.call('/storage/v1/object/studio-videos', 'DELETE', {'prefixes': storage_paths})
            except CloudError:
                report['cleanup_errors'].append('test_storage')
        for workspace in workspaces:
            for table in ('job_attempts', 'videos', 'jobs', 'schedules', 'accounts', 'memberships', 'workspaces'):
                field = 'id' if table == 'workspaces' else 'workspace_id'
                try:
                    admin.call(f'/rest/v1/{table}?{field}=eq.{workspace}', 'DELETE')
                except CloudError:
                    report['cleanup_errors'].append(table + ':' + workspace)
        for user_id in users:
            try:
                admin.call('/auth/v1/admin/users/' + user_id, 'DELETE')
            except CloudError:
                report['cleanup_errors'].append('test_user:' + user_id)
        report['cleanup_complete'] = not report['cleanup_errors']
        report['test_user_ids'], report['test_workspace_ids'] = users, workspaces
        report['finished_at'] = datetime.now(timezone.utc).isoformat()
        (output / 'cloud-smoke-report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2))
        print('Temporary cloud data cleanup:', 'complete' if report['cleanup_complete'] else 'needs review', flush=True)
    return result if report['cleanup_complete'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
