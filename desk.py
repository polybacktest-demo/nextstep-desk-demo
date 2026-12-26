"""NextStep Desk: read-only personal backlog triage with explicit provenance."""
import argparse, datetime as dt, hashlib, html, json, os, re, subprocess, tempfile, urllib.request, urllib.error
from pathlib import Path
from urllib.parse import urlsplit

UTC=dt.timezone.utc
DEMO_REPO="polybacktest-demo/nextstep-desk-demo"
REPO=re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
# Deliberately no shell, write API, token, model API, or following external links.
def collect(repo):
    if repo != DEMO_REPO:
        raise ValueError("live collection limited to the isolated demonstration repository")
    raw=subprocess.run(["sprite-env","connectors","find","github"],capture_output=True,text=True,timeout=12,check=True)
    found=json.loads(raw.stdout)
    if found.get("match")!="connected": raise RuntimeError("GitHub connector unavailable or restricted")
    base=found["connector"]["gateway_base_url"].rstrip("/")
    parts=urlsplit(base)
    if parts.scheme != "http" or parts.hostname != "sprite.internal" or parts.port is not None or parts.username or parts.password or parts.query or parts.fragment or not re.fullmatch(r"/v1/gateway/github/[A-Za-z0-9_-]+", parts.path):
        raise ValueError("invalid SDK gateway")
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,*a,**kw): return None
    opener=urllib.request.build_opener(NoRedirect())
    url=f"{base}/repos/{repo}/issues?state=open&per_page=100"
    with opener.open(urllib.request.Request(url,headers={"Accept":"application/vnd.github+json"},method="GET"),timeout=10) as r:
        if r.headers.get("Link") and 'rel="next"' in r.headers.get("Link"): raise RuntimeError("incomplete backlog; narrow repo")
        content=r.read(2_000_001)
    if len(content)>2_000_000: raise RuntimeError("backlog response too large")
    rows=json.loads(content)
    if not isinstance(rows,list) or len(rows)>=100: raise RuntimeError("incomplete/invalid backlog")
    return {"mode":"sprite-github-connector","repo":repo,"observed_at":dt.datetime.now(UTC).isoformat(),"raw_sha256":hashlib.sha256(content).hexdigest(),"rows":rows}

def decide(snapshot, now=None):
    now=now or dt.datetime.now(UTC)
    mode=snapshot.get("mode")
    if mode not in ("fixture","sprite-github-connector"): raise ValueError("unknown provenance")
    repo=snapshot["repo"]
    if not REPO.fullmatch(repo) or (mode == "sprite-github-connector" and repo != DEMO_REPO): raise ValueError("bad repo")
    observed=dt.datetime.fromisoformat(snapshot["observed_at"])
    if observed.utcoffset() is None or not 0 <= (now-observed).total_seconds() <= 300:
        raise ValueError("snapshot expired or future")
    rows=snapshot["rows"]
    if not isinstance(rows,list) or len(rows)>=100: raise ValueError("invalid or incomplete input")
    seen=set(); active=[]; deferred=[]
    for row in rows:
        n=row["number"]
        if type(n) is not int or n<=0 or n in seen: raise ValueError("invalid or duplicated issue")
        seen.add(n)
        title=row["title"]
        if not isinstance(title,str): raise ValueError("invalid title")
        expected=f"https://github.com/{repo}/issues/{n}"
        labels={x["name"].strip().casefold() for x in row["labels"]}
        closed=row.get("state")!="open"
        # Pull requests are a separate workflow. Titles and bodies are untrusted data only.
        if row.get("pull_request") is not None: continue
        if closed or row.get("html_url")!=expected: raise ValueError("issue identity/state mismatch")
        updated=dt.datetime.fromisoformat(row["updated_at"].replace("Z","+00:00"))
        if updated.utcoffset() is None or updated>now: raise ValueError("invalid issue timestamp")
        days=(now-updated).total_seconds()/86400
        if labels & {"blocked","waiting","needs approval","security","needs-decision"}:
            deferred.append({"number":n,"title":title,"url":expected,"reason":"Waiting for a decision or review; no action taken."}); continue
        score=100 if labels & {"priority: high","p0","urgent"} else 40 if labels & {"bug","priority: medium","p1"} else 10
        # Prefer a small, verifiable next step when equally important.
        if labels & {"good first issue","small","quick win"}: score+=8
        score+=min(int(days),7)
        active.append({"number":n,"title":title,"url":expected,"score":score,"reason":"High priority" if score>=100 else "Bug or medium priority" if score>=40 else "Open backlog item","age_days":round(days,1)})
    active.sort(key=lambda x:(-x["score"],x["number"]))
    result={"mode":mode,"repo":repo,"observed_at":snapshot["observed_at"],"raw_sha256":snapshot["raw_sha256"],"next":active[0] if active else None,"queue":active[1:],"deferred":deferred,"remote_writes":0,"reason":"Owner reviews recommendation before taking action"}
    return result

def save_atomic(result,path):
    path=Path(path); path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile("w",dir=path.parent,delete=False,encoding="utf-8") as f:
        json.dump(result,f,ensure_ascii=False,indent=2); temp=f.name
    os.replace(temp,path)

def render(r):
    e=lambda x:html.escape(str(x),quote=True)
    card=r["next"]
    title=e(card["title"]) if card else "Nothing ready right now."
    link=f'<a href="{e(card["url"])}" rel="noopener noreferrer">Review issue #{card["number"]} →</a>' if card else ""
    why=e(card["reason"]) if card else "No unblocked issue in this snapshot."
    deferred="".join(f'<li><strong>#{x["number"]}</strong> {e(x["title"])}<small>{e(x["reason"])}</small></li>' for x in r["deferred"])
    queue="".join(f'<li><strong>#{x["number"]}</strong> {e(x["title"])}<small>{e(x["reason"])}</small></li>' for x in r["queue"])
    return f"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>NextStep Desk</title><style>
    *{{box-sizing:border-box}}body{{margin:0;background:#151d28;color:#e9f0f5;font:16px system-ui;line-height:1.5}}main{{max-width:760px;padding:32px 18px;margin:auto}}.tag{{font:600 12px system-ui;letter-spacing:.14em;text-transform:uppercase;color:#76d4ca}}h1{{font-size:clamp(36px,7vw,62px);line-height:.98;letter-spacing:-.05em;margin:18px 0}}.intro{{color:#b8c8d6;max-width:46ch}}.card{{background:#eaf3ee;color:#182c33;border-radius:20px;padding:24px;margin:28px 0;box-shadow:0 10px 32px #0003}}.card h2{{font-size:clamp(24px,5vw,42px);line-height:1.1;margin:12px 0}}.card .tag{{color:#2f736a}}a{{display:inline-block;color:#154b6b;font-weight:700;padding:8px 0}}.stats{{display:grid;grid-template-columns:repeat(3,1fr);gap:10px}}.stat{{padding:12px;background:#253344;border-radius:12px;color:#d8e4eb}}.stat b{{display:block;font-size:25px;color:#78d6c6}}details{{margin:18px 0;background:#243242;padding:14px;border-radius:12px}}summary{{cursor:pointer;font-weight:650}}li{{margin:12px 0}}small{{display:block;color:#a8bbc9}}footer{{font-size:12px;color:#b1c1cf;overflow-wrap:anywhere}}</style><main>
    <span class="tag">Your personal backlog agent · {e(r["mode"])}</span><h1>Less noise.<br>One clear next step.</h1><p class="intro">NextStep Desk reads your selected project, separates blocked work, and recommends one task. You keep the decision.</p>
    <section class="card"><span class="tag">Recommended for your attention</span><h2>{title}</h2><p>{why}</p>{link}</section>
    <div class="stats"><div class="stat"><b>{int(bool(card))+len(r["queue"])}</b>Ready</div><div class="stat"><b>{len(r["deferred"])}</b>Waiting</div><div class="stat"><b>0</b>Remote changes</div></div>
    <details><summary>Other ready tasks ({len(r["queue"])})</summary><ul>{queue}</ul></details><details><summary>Waiting for a decision ({len(r["deferred"])})</summary><ul>{deferred}</ul></details>
    <footer>Source: {e(r["repo"])} · {e(r["observed_at"])}<br>Input SHA-256: {e(r["raw_sha256"])}<br>Fixture mode is synthetic. Connector mode requires a successful gateway response. This is a recommendation, never an automatic external change.</footer>
    </main></html>"""

def demo():
    now=dt.datetime.now(UTC); repo="demo-owner/demo-repo"
    def row(n,title,labels,days):
        return {"number":n,"title":title,"labels":[{"name":x} for x in labels],"updated_at":(now-dt.timedelta(days=days)).isoformat(),"state":"open","html_url":f"https://github.com/{repo}/issues/{n}"}
    rows=[row(1,"Fix checkout validation",["bug","priority: high","small"],1),row(2,"Renew integration access",["needs approval","p0"],3),row(3,"Write a short setup guide",["good first issue"],4),row(4,"Verify a reported regression",["bug"],2)]
    return {"mode":"fixture","repo":repo,"observed_at":now.isoformat(),"raw_sha256":hashlib.sha256(json.dumps(rows,sort_keys=True).encode()).hexdigest(),"rows":rows}

if __name__=="__main__":
    p=argparse.ArgumentParser(); group=p.add_mutually_exclusive_group(required=True);group.add_argument("--demo",action="store_true");group.add_argument("--repo")
    p.add_argument("--output",default="out");a=p.parse_args()
    result=decide(demo() if a.demo else collect(a.repo))
    out=Path(a.output);save_atomic(result,out/"receipt.json")
    (out/"index.html").write_text(render(result),encoding="utf-8")
    print(json.dumps({"mode":result["mode"],"next":result["next"]["number"] if result["next"] else None,"deferred":len(result["deferred"]),"remote_writes":0}))
