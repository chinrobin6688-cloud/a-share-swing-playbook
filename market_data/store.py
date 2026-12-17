import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from .core import stamp, now
from datetime import timedelta
from statistics import median

SCHEMA="""
CREATE TABLE IF NOT EXISTS snapshots(
 id INTEGER PRIMARY KEY, observed_at TEXT NOT NULL, source TEXT NOT NULL,
 quality TEXT NOT NULL, payload TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS snapshots_time ON snapshots(observed_at);
CREATE TABLE IF NOT EXISTS quotes(
 snapshot_id INTEGER NOT NULL REFERENCES snapshots(id), code TEXT NOT NULL,
 payload TEXT NOT NULL, PRIMARY KEY(snapshot_id,code));
CREATE TABLE IF NOT EXISTS bars(
 code TEXT NOT NULL, period TEXT NOT NULL, adjustment TEXT NOT NULL, ts TEXT NOT NULL,
 source TEXT NOT NULL, retrieved_at TEXT NOT NULL, payload TEXT NOT NULL,
 PRIMARY KEY(code,period,adjustment,ts,source,retrieved_at));
CREATE INDEX IF NOT EXISTS bars_lookup ON bars(code,period,adjustment,ts);
CREATE TABLE IF NOT EXISTS attempts(
 id INTEGER PRIMARY KEY, at TEXT NOT NULL, operation TEXT NOT NULL, source TEXT NOT NULL,
 ok INTEGER NOT NULL, elapsed REAL NOT NULL, detail TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS checkpoints(
 job TEXT PRIMARY KEY, payload TEXT NOT NULL, updated_at TEXT NOT NULL);
"""
def dump(x): return json.dumps(x,ensure_ascii=False,allow_nan=False,separators=(",",":"))
class Store:
    def __init__(self,path,readonly=False):
        self.path=Path(path).resolve(); self.readonly=readonly
        if not readonly:
            self.path.parent.mkdir(parents=True,exist_ok=True)
            with self.connect() as db:
                db.execute("PRAGMA journal_mode=WAL")
                db.executescript(SCHEMA)
    @contextmanager
    def connect(self):
        db=sqlite3.connect(self.path.as_uri()+"?mode=ro",uri=True,timeout=10) if self.readonly else sqlite3.connect(self.path,timeout=10)
        db.row_factory=sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        try:
            with db: yield db
        finally: db.close()
    def snapshot(self,payload,rows):
        with self.connect() as db:
            cur=db.execute("INSERT INTO snapshots(observed_at,source,quality,payload) VALUES(?,?,?,?)",
                           (payload["observed_at"],payload["provider"],payload["audit"]["quality"],dump(payload)))
            i=cur.lastrowid
            counts={}
            for q in rows: counts[q["code"]]=counts.get(q["code"],0)+1
            db.executemany("INSERT INTO quotes VALUES(?,?,?)",[(i,q["code"],dump(q)) for q in rows if counts[q["code"]]==1])
            return i
    def get_snapshot(self,i=None,at=None):
        with self.connect() as db:
            if i is not None: row=db.execute("SELECT * FROM snapshots WHERE id=?",(i,)).fetchone()
            elif at: row=db.execute("SELECT * FROM snapshots WHERE observed_at<=? ORDER BY observed_at DESC,id DESC LIMIT 1",(at,)).fetchone()
            else: row=db.execute("SELECT * FROM snapshots ORDER BY observed_at DESC,id DESC LIMIT 1").fetchone()
            if row is None: return None
            return {"id":row["id"],**json.loads(row["payload"])}
    def quotes(self,i,codes=None,limit=500,offset=0):
        with self.connect() as db:
            args=[i]; sql="SELECT payload FROM quotes WHERE snapshot_id=?"
            if codes:
                sql+=" AND code IN ("+",".join("?" for _ in codes)+")"; args.extend(codes)
            sql+=" ORDER BY code LIMIT ? OFFSET ?"; args.extend([limit,offset])
            return [json.loads(r[0]) for r in db.execute(sql,args)]
    def bars(self,rows):
        with self.connect() as db:
            db.executemany("INSERT OR IGNORE INTO bars VALUES(?,?,?,?,?,?,?)",
                           [(b["code"],b["period"],b["adjustment"],b["ts"],b["source"],b["retrieved_at"],dump(b)) for b in rows])
    def history(self,c,period,adjustment,start,end,source,limit=10000,as_of=None):
        # one source, no silent cross-vendor splice; versioned revisions preserved
        with self.connect() as db:
            sql="""SELECT payload FROM (SELECT payload,ts,ROW_NUMBER() OVER(PARTITION BY ts ORDER BY retrieved_at DESC) rn
                 FROM bars WHERE code=? AND period=? AND adjustment=? AND ts>=? AND ts<=? AND source=?"""
            args=[c,period,adjustment,start,end+"T23:59:59",source]
            if as_of: sql+=" AND retrieved_at<=?"; args.append(as_of)
            sql+=") WHERE rn=1 ORDER BY ts LIMIT ?"; args.append(limit)
            return [json.loads(r[0]) for r in db.execute(sql,args)]
    def attempt(self,operation,source,ok,elapsed,detail):
        with self.connect() as db: db.execute("INSERT INTO attempts(at,operation,source,ok,elapsed,detail) VALUES(?,?,?,?,?,?)",(stamp(),operation,source,int(ok),elapsed,str(detail)[:400]))
    def sources(self,limit=100):
        with self.connect() as db:
            return [dict(r) for r in db.execute("SELECT * FROM attempts ORDER BY id DESC LIMIT ?",(limit,))]
    def stability(self,days=5):
        since=stamp(now()-timedelta(days=days))
        with self.connect() as db:
            attempts=[dict(r) for r in db.execute("SELECT * FROM attempts WHERE at>=? ORDER BY id",(since,))]
            snapshots=[json.loads(r[0]) for r in db.execute("SELECT payload FROM snapshots WHERE observed_at>=?",(since,))]
        by={}
        for a in attempts:
            k=(a["operation"],a["source"])
            by.setdefault(k,[]).append(a)
        metrics=[]
        for (op,source),rows in sorted(by.items()):
            times=sorted(x["elapsed"] for x in rows)
            good=sum(x["ok"] for x in rows)
            metrics.append({"operation":op,"source":source,"attempts":len(rows),"responses":good,
                            "response_rate":good/len(rows),"median_seconds":median(times),
                            "max_seconds":max(times)})
        coverage=[x["audit"]["coverage"] for x in snapshots if x["audit"]["coverage"] is not None]
        comparable=sum((s.get("comparison") or {}).get("comparable",0) for s in snapshots)
        disagreements=sum(len((s.get("comparison") or {}).get("disagreements",[])) for s in snapshots)
        return {"since":since,"attempts_by_source":metrics,"saved_snapshots":len(snapshots),
                "complete_snapshots":sum(s["audit"]["quality"]=="complete" for s in snapshots),
                "known_coverage_samples":len(coverage),"median_coverage":median(coverage) if coverage else None,
                "comparable_quotes":comparable,"quote_agreement":1-disagreements/comparable if comparable else None,
                "scheduled_success_rate":None,"note":"response rate is not data completeness; calendar days, not 5 trading days; planned slots and true quote latency require separate deployment acceptance"}
    def checkpoint(self,job,payload=None):
        with self.connect() as db:
            if payload is None:
                r=db.execute("SELECT payload FROM checkpoints WHERE job=?",(job,)).fetchone()
                return json.loads(r[0]) if r else None
            db.execute("INSERT INTO checkpoints VALUES(?,?,?) ON CONFLICT(job) DO UPDATE SET payload=excluded.payload,updated_at=excluded.updated_at",(job,dump(payload),stamp()))
