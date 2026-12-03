"""Read-only orphan audit. No deletion, no credential logging."""
import datetime as dt
import os
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from worker.api import Supabase, request

def main():
    db=Supabase()
    tracked=set();offset=0
    while True:
        rows=request(f'{db.url}/rest/v1/videos?select=storage_path&limit=1000&offset={offset}',key=db.key,method='GET')
        tracked.update(row['storage_path'] for row in rows)
        if len(rows)<1000:break
        offset+=1000
    folders=[''];orphans=0
    while folders:
        prefix=folders.pop();offset=0
        while True:
            objects=request(f'{db.url}/storage/v1/object/list/studio-videos',key=db.key,payload={'prefix':prefix,'limit':100,'offset':offset,'sortBy':{'column':'name','order':'asc'}})
            for item in objects:
                path=f"{prefix}/{item['name']}".lstrip('/')
                if item.get('id') is None:
                    folders.append(path);continue
                created=dt.datetime.fromisoformat(item['created_at'].replace('Z','+00:00'))
                if path not in tracked and dt.datetime.now(dt.timezone.utc)-created>dt.timedelta(hours=24):
                    print(path);orphans+=1
            if len(objects)<100:break
            offset+=100
    print(f'{orphans} orphan candidate(s) older than 24 hours. Nothing deleted.')
if __name__=='__main__':main()
