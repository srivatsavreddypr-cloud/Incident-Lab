import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

class AuditStore:
    def __init__(self,path):
        self.path=Path(path)
        self.path.parent.mkdir(parents=True,exist_ok=True)
        with self.connect() as db:
            db.execute('CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY, timestamp TEXT, incident_id TEXT, kind TEXT, payload TEXT)')
    def connect(self):
        return sqlite3.connect(self.path, timeout=15)
    def append(self,incident_id,kind,payload):
        with self.connect() as db:
            db.execute('INSERT INTO events(timestamp,incident_id,kind,payload) VALUES (?,?,?,?)',
                (datetime.now(timezone.utc).isoformat(),incident_id,kind,json.dumps(payload)))
    def list(self,incident_id=None):
        with self.connect() as db:
            if incident_id:
                rows=db.execute('SELECT * FROM events WHERE incident_id=? ORDER BY id DESC LIMIT 100',(incident_id,)).fetchall()
            else:
                rows=db.execute('SELECT * FROM events ORDER BY id DESC LIMIT 100').fetchall()
        return [{'id':r[0],'timestamp':r[1],'incident_id':r[2],'kind':r[3],'payload':json.loads(r[4])} for r in rows]
