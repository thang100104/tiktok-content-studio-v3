import logging
import tempfile
from .api import Supabase, ServiceError, generate_script, validate_script
from .renderer import render_video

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

    def progress(state, detail, content=None):
        if not db.rpc('worker_progress',j=job_id,token=token,state=state,detail=detail,content=content):
            raise ServiceError('Tác vụ đã bị hủy hoặc worker khác đã nhận lại.', False)

    try:
        script=validate_script(job['script']) if job.get('script') else generate_script(job)
        phase = 'Lưu kịch bản'
        progress('rendering','Đã viết xong kịch bản',script)
        phase = 'Dựng video'
        with tempfile.TemporaryDirectory(prefix='studio-') as directory:
            result=render_video(script,job['duration'],job['voice'],directory,progress)
            phase = 'Chuẩn bị lưu video'
            progress('uploading','Đang lưu video vào kho riêng tư')
            path=f"{job['workspace_id']}/{job_id}/{token}.mp4"
            phase = 'Tải MP4 lên kho'
            db.upload(path,result.read_bytes())
            uploaded_path=path
            completion_attempted=True
            phase = 'Hoàn tất tác vụ'
            completed=db.rpc('complete_job',j=job_id,token=token,object_path=path,
                             file_bytes=result.stat().st_size,actual_duration=job['duration'])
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
