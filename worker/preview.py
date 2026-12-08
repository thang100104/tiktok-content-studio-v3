"""Isolated, single-run cloud acceptance test. Never claims the production queue.

Uses a disposable Auth/workspace namespace only to verify private Storage after
rendering. It never edits the user's channels, videos, cron, Vault or schema.
"""
import json
import logging
from pathlib import Path
import tempfile
import threading
import time
import uuid
from .api import Supabase, ServiceError, generate_script, request, validate_script
from .research import SOLAR
from .renderer import render_video

STATE = {'status': 'idle', 'percent': 0}
GUARD = threading.Lock()
DIRECTORY = None
log = logging.getLogger('studio')


def storage_check(db, script, video):
    if db.rpc('storage_bytes') + 20_000_000 > 750_000_000:
        raise ServiceError('Kho gần đầy; không tải video thử lên.', False)
    user_id = workspace = account = job = None
    path = None
    try:
        user = request(db.url+'/auth/v1/admin/users',key=db.key,
                       payload={'email': f'studio-v4-smoke-{uuid.uuid4().hex}@example.invalid', 'email_confirm': True,
                                'user_metadata': {'studio_v4_disposable_test': True}})
        user_id = user['id']
        workspace, account, job, token = (str(uuid.uuid4()) for _ in range(4))
        rest = lambda table, payload: request(db.url+'/rest/v1/'+table,key=db.key,payload=payload)
        rest('workspaces', {'id': workspace, 'owner_id': user_id, 'name': 'V4 disposable acceptance test'})
        rest('memberships', {'workspace_id': workspace, 'user_id': user_id, 'role': 'owner'})
        rest('accounts', {'id': account, 'workspace_id': workspace, 'handle': 'bianmoingay.vn', 'niche': 'Khoa học — namespace thử riêng'})
        # Added only after rendering; does not occupy a global production lease.
        from datetime import datetime, timezone, timedelta
        rest('jobs', {'id': job, 'workspace_id': workspace, 'account_id': account,
                      'topic': 'Điều gì xảy ra nếu Mặt Trời đột nhiên biến mất?', 'style': 'V4 isolated preview',
                      'duration': 45, 'voice': True, 'script': script, 'status': 'uploading',
                      'lease_token': token, 'lease_until': (datetime.now(timezone.utc)+timedelta(minutes=3)).isoformat()})
        path = f'{workspace}/{job}/{token}.mp4'
        db.upload(path, video.read_bytes())
        if not db.rpc('complete_job',j=job,token=token,object_path=path,file_bytes=video.stat().st_size,actual_duration=45):
            raise ServiceError('Không xác nhận được file thử trong Storage.', False)
        rows = request(db.url+f'/rest/v1/videos?job_id=eq.{job}&select=bytes', key=db.key,method='GET')
        if len(rows) != 1 or rows[0]['bytes'] != video.stat().st_size:
            raise ServiceError('Metadata Storage thử không khớp.', False)
        return {'private_storage_upload': True, 'metadata_committed': True, 'disposable_namespace': True}
    finally:
        # Known disposable IDs only; never delete by user email or channel handle.
        errors = []
        if path:
            try: db.remove(path)
            except Exception: errors.append('storage')
        if workspace:
            for table in ('job_attempts','videos','jobs','schedules','accounts','memberships','workspaces'):
                field = 'id' if table == 'workspaces' else 'workspace_id'
                try: request(db.url+f'/rest/v1/{table}?{field}=eq.{workspace}',key=db.key,method='DELETE')
                except Exception: errors.append(table)
        if user_id:
            try: request(db.url+'/auth/v1/admin/users/'+user_id,key=db.key,method='DELETE')
            except Exception: errors.append('auth_user')
        STATE['cleanup_complete'] = not errors
        if errors:
            STATE['cleanup_ids'] = {'user': user_id, 'workspace': workspace}
            STATE['cleanup_errors'] = errors


def validate_checkpoint(value):
    validate_script(value)
    verification=value.get('verification')
    if (value.get('references') != SOLAR or not isinstance(verification,dict) or
        verification.get('method') not in ('evidence_check','manual_evidence_check') or
        verification.get('human_review_required') is not True):
        raise ServiceError('Checkpoint cần tài liệu NASA và thông tin đã đối chiếu.',False)
    return value


def start(checkpoint=None):
    global DIRECTORY
    if checkpoint is not None:validate_checkpoint(checkpoint)
    with GUARD:
        if STATE['status'] != 'idle':
            return False
        STATE.update(status='generating', percent=5, detail='Chuẩn bị kịch bản nghiệm thu',
                     script_origin='operator_checkpoint' if checkpoint is not None else 'cloud_gemini')
    DIRECTORY = tempfile.TemporaryDirectory(prefix='studio-v4-acceptance-')
    threading.Thread(target=run, args=(checkpoint,), daemon=True).start()
    return True


def run(checkpoint=None):
    started = time.monotonic()
    try:
        db=Supabase()
        accounts=request(db.url+'/rest/v1/accounts?handle=eq.bianmoingay.vn&select=id,niche&limit=2',key=db.key,method='GET')
        if len(accounts)!=1:
            raise ServiceError('Cần đúng một kênh bianmoingay.vn hiện có để lấy ngữ cảnh nghiệm thu; không tự tạo/sửa kênh thật.',False)
        account=accounts[0]
        recent=request(db.url+f"/rest/v1/videos?account_id=eq.{account['id']}&select=title&order=created_at.desc&limit=40",key=db.key,method='GET')
        job = {'topic': 'Điều gì xảy ra nếu Mặt Trời đột nhiên biến mất?', 'style': 'Phim tài liệu khoa học',
               'niche': account['niche'], 'recent_titles':[v['title'] for v in recent], 'duration': 45, 'options': {'template':'cosmos','resolution':'auto',
               'media_source':'auto','voice_id':'female','music':True,'subtitles':True,'auto_idea':False}}
        STATE['source_channel']={'handle':'bianmoingay.vn','existing_channel_verified':True,
                                 'history_titles_loaded':len(recent),'history_titles_considered':0 if checkpoint else len(recent)}
        script = checkpoint if checkpoint is not None else generate_script(job,lambda detail:STATE.update(detail=detail))
        STATE.update(status='rendering', percent=18, script=script)
        def progress(state, detail):
            STATE.update(detail=detail, percent=min(90, STATE['percent']+3))
        video = render_video(script,45,True,DIRECTORY.name,progress,settings=job['options'])
        report = json.loads((Path(DIRECTORY.name)/'render-report.json').read_text())
        STATE.update(status='uploading', percent=95, detail='Kiểm tra private Storage bằng namespace thử riêng')
        checks = storage_check(db,script,video)
        if not STATE.get('cleanup_complete'):
            raise ServiceError('Đã dựng video nhưng dọn namespace thử chưa xong; cần kiểm tra trước khi nghiệm thu.',False)
        STATE.update(status='completed', percent=100, detail='Video thử đã dựng và kiểm tra Storage',
                     report=report, script=script, checks=checks, elapsed_seconds=round(time.monotonic()-started,1))
    except Exception as exc:
        reason = str(exc) if isinstance(exc,ServiceError) else 'Pipeline thử gặp lỗi nội bộ; xem kiểm thử và cấu hình worker.'
        STATE.update(status='failed', detail=reason, elapsed_seconds=round(time.monotonic()-started,1))
        diagnostic=Path(DIRECTORY.name)/'ffprobe-diagnostic.json'
        if diagnostic.is_file():STATE['stream_diagnostic']=json.loads(diagnostic.read_text())
        log.warning('V4 isolated preview interrupted (%s)',type(exc).__name__)


def video_path():
    path=Path(DIRECTORY.name)/'video.mp4' if DIRECTORY else None
    # Authenticated operator download can inspect a rejected candidate, too.
    return path if path and path.is_file() and STATE['status'] in ('completed','failed') else None
