import logging
import json
from pathlib import Path
import tempfile
from .api import Supabase, ServiceError, generate_script, validate_script
from .renderer import render_video
from .legacy_renderer import render_video as legacy_render_video
from .legacy_api import generate_script as legacy_generate_script

log = logging.getLogger('studio')


def process_one(db=None):
    db = db or Supabase()
    job = db.rpc('claim_job')
    if not job:
        return False
    job_id, token = job['id'], job['lease_token']
    uploaded_path = None
    completed = False
    completion_attempted = False
    phase = 'Viết kịch bản'

    v4 = job.get('pipeline_version') == 4
    percent = 5
    def progress(state, detail, content=None):
        nonlocal percent
        if state == 'uploading': percent = 95
        elif content is not None: percent = 18
        elif 'Tổng hợp' in detail:
            percent = min(44, percent+3)
        elif 'Tìm hình ảnh' in detail:
            percent = min(85, max(45,percent)+max(1,40//len(script['scenes'])))
        elif 'Ghép phim' in detail: percent = 88
        elif 'FFprobe' in detail: percent = 92
        payload = dict(j=job_id,token=token,state=state,detail=detail,content=content)
        if v4: payload['percent'] = percent
        if not db.rpc('worker_progress_v4' if v4 else 'worker_progress',**payload):
            raise ServiceError('Tác vụ đã bị hủy hoặc worker khác đã nhận lại.', False)

    try:
        script=validate_script(job['script']) if job.get('script') else (generate_script(job,lambda detail:progress('generating',detail)) if v4 else legacy_generate_script(job))
        phase = 'Lưu kịch bản'
        progress('rendering','Đã viết xong kịch bản',script)
        phase = 'Dựng video'
        with tempfile.TemporaryDirectory(prefix='studio-') as directory:
            if v4:
                result=render_video(script,job['duration'],job['voice'],directory,progress,settings=job.get('options'))
                metadata=json.loads((Path(directory)/'render-report.json').read_text())
            else:
                result=legacy_render_video(script,job['duration'],job['voice'],directory,progress)
                metadata={}
            phase = 'Chuẩn bị lưu video'
            progress('uploading','Đang lưu video vào kho riêng tư')
            path=f"{job['workspace_id']}/{job_id}/{token}.mp4"
            phase = 'Tải MP4 lên kho'
            db.upload(path,result.read_bytes())
            uploaded_path=path
            completion_attempted=True
            phase = 'Hoàn tất tác vụ'
            payload=dict(j=job_id,token=token,object_path=path,file_bytes=result.stat().st_size,
                         actual_duration=metadata.get('duration',job['duration']))
            if v4: payload['metadata']=metadata
            completed=db.rpc('complete_job_v4' if v4 else 'complete_job',**payload)
            if not completed:
                raise ServiceError('Tác vụ đã bị hủy trước khi hoàn thành.', False)
        log.info('Job %s completed',job_id)
    except Exception as exc:
        if completion_attempted:
            try:
                completed=db.rpc('completion_receipt',j=job_id,token=token)
            except Exception:
                # Unknown outcome: retain the object. A read-only reconciliation can find orphans.
                uploaded_path=None
            if completed:
                log.info('Job %s committed; recovered lost acknowledgement',job_id)
                return True
        # Never include arbitrary exception text: upstream errors may contain secrets.
        reason=str(exc) if isinstance(exc,ServiceError) else 'Worker gặp lỗi nội bộ. Kiểm tra cấu hình và thử lại.'
        reason=f'{phase}: {reason}'
        try:
            if v4 and getattr(exc,'quota',False): db.rpc('worker_quota_pause',j=job_id,token=token)
            db.rpc('fail_job',j=job_id,token=token,reason=reason,retryable=getattr(exc,'retryable',True))
        except Exception:
            log.error('Could not mark job %s failed; lease recovery will retry',job_id)
        log.warning('Job %s interrupted (%s)',job_id,type(exc).__name__)
    finally:
        if uploaded_path and not completed:
            try:
                db.remove(uploaded_path)
            except Exception:
                log.error('Orphan object for job %s; run storage reconciliation',job_id)
    return True
