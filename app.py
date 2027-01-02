import os, re, uuid, threading, subprocess, sys, json, time, random, string
from urllib.parse import urlparse, unquote, urljoin
import requests
from flask import Flask, request, jsonify, render_template_string

app = Flask(__name__)
DOWNLOAD_DIR = os.environ.get("DOWNLOAD_DIR", "/tmp/downloads")
os.makedirs(DOWNLOAD_DIR, exist_ok=True)
PASSWORD = os.environ.get("APP_PASSWORD", "")
PIXELDRAIN_KEY = os.environ.get("PIXELDRAIN_API_KEY", "")
jobs = {}

def set_progress(job_id, status, name="", done=0, total=0, speed=0, message=""):
    pct = int(done * 100 / total) if total else 0
    jobs[job_id] = {"status": status, "name": name, "percent": min(pct, 100),
                    "done_mb": round(done/1048576, 1), "total_mb": round(total/1048576, 1),
                    "speed_mb": round(speed/1048576, 1), "message": message}

HTML = """<!doctype html><html><head><meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1">
<title>Link to Direct DL</title>
<style>
*{box-sizing:border-box;font-family:system-ui,sans-serif}
body{background:radial-gradient(700px 320px at 50% -60px,#312e81,#0f0f12);color:#eee;max-width:960px;margin:26px auto;padding:18px}
.head{text-align:center;margin-bottom:16px}
.logo{font-size:36px;font-weight:900;background:linear-gradient(90deg,#38bdf8,#2563eb,#a855f7,#ec4899);-webkit-background-clip:text;background-clip:text;color:transparent}
.sub{color:#9ca3af;font-size:14px;margin-top:5px}
.line{width:90px;height:4px;border-radius:99px;margin:12px auto 0;background:linear-gradient(90deg,#38bdf8,#a855f7,#ec4899)}
input{width:100%;padding:13px;margin:6px 0;border-radius:10px;border:1px solid #333;background:#1b1b20;color:#eee}
.btn{width:100%;padding:14px;border:0;border-radius:10px;background:linear-gradient(90deg,#2563eb,#7c3aed);color:#fff;font-weight:700;font-size:16px;cursor:pointer;box-shadow:0 6px 24px rgba(124,58,237,.45);transition:transform .1s,opacity .2s}
.btn:active{transform:scale(.98)}
.btn:disabled{opacity:.65;cursor:wait}
.spin{display:inline-block;width:16px;height:16px;border:3px solid rgba(255,255,255,.35);border-top-color:#fff;border-radius:50%;animation:sp .7s linear infinite;vertical-align:-3px;margin-right:8px}
@keyframes sp{to{transform:rotate(360deg)}}
.cols{display:grid;grid-template-columns:1fr 1fr;gap:14px;margin-top:18px}
@media(max-width:680px){.cols{grid-template-columns:1fr}}
.panel{background:rgba(26,26,32,.88);border:1px solid #2c2c34;border-radius:14px;padding:14px}
.ptitle{font-weight:800;display:flex;justify-content:space-between;align-items:center}
.count{background:#2563eb;color:#fff;border-radius:99px;padding:2px 10px;font-size:12px}
.count.done{background:#16a34a}
.job{background:#141419;border:1px solid #26262e;border-radius:12px;padding:12px;margin-top:10px;word-break:break-all}
.row{display:flex;justify-content:space-between;gap:10px;align-items:center}
.name{font-weight:700;font-size:14px}
.badge{font-size:11px;padding:4px 9px;border-radius:99px;background:#1d4ed8;color:#fff;white-space:nowrap}
.badge.uploading{background:#7c3aed}.badge.done{background:#16a34a}.badge.error{background:#dc2626}
.bar{height:11px;background:#2a2a32;border-radius:99px;overflow:hidden;margin:9px 0 5px}
.fill{height:100%;border-radius:99px;background:linear-gradient(90deg,#2563eb,#38bdf8);transition:width .5s}
.fill.uploading{background:linear-gradient(90deg,#7c3aed,#e879f9)}
.fill.done{background:#22c55e}
.meta{display:flex;justify-content:space-between;color:#aaa;font-size:12px}
.job a{color:#60a5fa;font-size:13px}
.copy{margin-top:8px;padding:7px 14px;border:0;border-radius:8px;background:#2563eb;color:#fff;font-weight:600;cursor:pointer}
.empty{color:#777;text-align:center;padding:18px 0;font-size:13px}
.err{color:#fca5a5;font-size:13px;margin-top:6px}
</style></head>
<body>
<div class=head><div class=logo>Link to Direct DL</div>
<div class=sub>Jekono link dao, direct download link nao</div><div class=line></div></div>
<input id=url placeholder="Video page / direct link paste koro">
<input id=name placeholder="Custom name (optional) .mp4">
<button class=btn id=goBtn onclick=go()>Download + Direct Link Banao</button>
<div class=cols>
<div class=panel><div class=ptitle>In Progress <span class=count id=progCount>0</span></div><div id=prog></div></div>
<div class=panel><div class=ptitle>Complete <span class="count done" id=doneCount>0</span></div><div id=done></div></div>
</div>
<script>
let myJobs=JSON.parse(localStorage.getItem('jobs')||'[]');
async function go(){
 const url=document.getElementById('url').value.trim();
 if(!url) return;
 const btn=document.getElementById('goBtn');
 btn.disabled=true;
 btn.innerHTML='<span class=spin></span>Job shuru hocche...';
 try{
  const r=await fetch('/api/job',{method:'POST',headers:{'Content-Type':'application/json'},
   body:JSON.stringify({url:url,name:document.getElementById('name').value})});
  const j=await r.json();
  if(j.id){myJobs.unshift(j.id);localStorage.setItem('jobs',JSON.stringify(myJobs));}
  document.getElementById('url').value='';document.getElementById('name').value='';
  await refresh();
 }catch(e){}
 btn.disabled=false;
 btn.textContent='Download + Direct Link Banao';
}
function card(s){
 const label={downloading:'Downloading',uploading:'Uploading',done:'Done',error:'Error',queued:'Queued'}[s.status]||s.status;
 return '<div class=job><div class=row><div class=name>'+(s.name||'Processing...')+'</div>'
  +'<span class="badge '+s.status+'">'+label+'</span></div>'
  +'<div class=bar><div class="fill '+s.status+'" style="width:'+(s.percent||0)+'%"></div></div>'
  +'<div class=meta><span>'+(s.percent||0)+'%</span>'
  +'<span>'+(s.done_mb||0)+' MB / '+(s.total_mb||0)+' MB</span>'
  +'<span>'+(s.speed_mb||0)+' MB/s</span></div>'
  +(s.status=='error'?'<div class=err>'+(s.message||'')+'</div>':'')
  +(s.direct_url?'<div><a href="'+s.direct_url+'">'+s.direct_url+'</a></div>'
    +'<button class=copy data-copy="'+s.direct_url+'">Copy Link</button>':'')
  +'</div>';
}
async function refresh(){
 let prog='',done='',pc=0,dc=0,alive=[];
 for(const id of myJobs){
  try{
   const s=await (await fetch('/api/job/'+id)).json();
   if(s.message=='Job nai') continue;
   alive.push(id);
   if(s.status=='done'||s.status=='error'){done+=card(s);dc++;}
   else{prog+=card(s);pc++;}
  }catch(e){}
 }
 if(alive.length!=myJobs.length){myJobs=alive;localStorage.setItem('jobs',JSON.stringify(myJobs));}
 document.getElementById('prog').innerHTML=prog||'<div class=empty>Kono job cholche na</div>';
 document.getElementById('done').innerHTML=done||'<div class=empty>Complete job ekhane ashbe</div>';
 document.getElementById('progCount').textContent=pc;
 document.getElementById('doneCount').textContent=dc;
}
document.addEventListener('click',e=>{
 const b=e.target.closest('[data-copy]');
 if(b){navigator.clipboard.writeText(b.dataset.copy);b.textContent='Copied!';}
});
refresh();setInterval(refresh,2000);
</script></body></html>
"""

def safe_name(name, ext="mp4"):
    name = unquote(str(name or "video")).strip()
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', ' ', name)
    name = re.sub(r'\s+', ' ', name).strip(' .') or 'video'
    if not name.lower().endswith('.' + ext):
        name = re.sub(r'\.[A-Za-z0-9]{2,5}$', '', name) + '.' + ext
    return name[:180]

def resolve_pornmz(url):
    """pornmz page -> real mp4 (referer lage, naile promo file dey)."""
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36"}
    page = requests.get(url, headers=headers, timeout=30).text
    m = re.search(r'<title>([^<]+)</title>', page)
    title = m.group(1).replace("&ndash;", "-") if m else "video"
    title = re.sub(r'\s*-\s*Free Porn Video.*$', '', title).strip()
    title = title.replace("[Brazzers] ", "")
    src = re.findall(r'https?://[^"\']+\.mp4[^"\']*', page)
    if not src:
        return None
    return src[0], title, url



def resolve_hubdrive(url):
    """hubdrive.blog/file/<id> page theke direct download link ber kore."""
    m = re.search(r"/file/(\d+)", url)
    if not m:
        return None
    file_id = m.group(1)
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36"}
    sess = requests.Session()
    sess.get(url, headers=headers, timeout=30)
    r = sess.post("https://hubdrive.blog/ajax.php?ajax=direct-download",
                  data={"id": file_id},
                  headers={**headers, "Referer": url,
                           "X-Requested-With": "XMLHttpRequest", "X-Tz": "+6.00"},
                  timeout=30)
    data = r.json()
    if data.get("code") == "200" and data.get("data", {}).get("gd"):
        return data["data"]["gd"], data["data"].get("n") or "video", url
    return None


_UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36"}

def _page_title(page):
    m = re.search(r'property="og:title" content="([^"]+)"', page) or re.search(r'<title>([^<]+)</title>', page)
    title = m.group(1).strip() if m else "video"
    return re.sub(r'\s*[-|]\s*[^\-|]{2,40}$', '', title).strip() or "video"

def resolve_streamtape(url):
    """Streamtape /v/ ba /e/ page theke get_video direct link."""
    page = requests.get(url, headers=_UA, timeout=30).text
    m = re.search(r"get_video\?id=([\w-]+)&(?:amp;)?expires=(\d+)&(?:amp;)?ip=([\w.]+)&(?:amp;)?token=([\w-]+)", page)
    if not m:
        m2 = re.search(r"(//\S*get_video\?\S+)", page)
        if not m2:
            return None
        direct = "https:" + m2.group(1).replace("&amp;", "&")
    else:
        host = urlparse(url).netloc
        direct = (f"https://{host}/get_video?id={m.group(1)}&expires={m.group(2)}"
                  f"&ip={m.group(3)}&token={m.group(4)}&stream=1")
    return direct, _page_title(page), url

def resolve_doodstream(url):
    """Doodstream sob mirror: /e/<id> page -> pass_md5 -> direct mp4."""
    host = urlparse(url).netloc
    m = re.search(r"/[ed]/([A-Za-z0-9]+)", url)
    if m:
        url = f"https://{host}/e/{m.group(1)}"
    sess = requests.Session()
    page = sess.get(url, headers=_UA, timeout=30).text
    pm = re.search(r"(/pass_md5/[^'\"]+)", page)
    tm = re.search(r"[?&]token=([A-Za-z0-9]+)", page)
    if not pm or not tm:
        return None
    base_url = sess.get(f"https://{host}{pm.group(1)}",
                        headers={**_UA, "Referer": url}, timeout=30).text.strip()
    if not base_url.startswith("http"):
        return None
    rand = "".join(random.choice(string.ascii_letters + string.digits) for _ in range(10))
    direct = f"{base_url}{rand}?token={tm.group(1)}&expiry={int(time.time()*1000)}"
    return direct, _page_title(page), url

_STREAMTAPE_HOSTS = ("streamtape.", "streamta.pe", "stape.", "streamtapeadblock", "tpead.", "tapead", "tapecontent.")
_DOOD_HOSTS = ("dood.", "doodstream.", "d000d.", "d0000d.", "doodstream", "ds2play.", "doodplay.", "dsvplay.", "playmogo.", "my3cloud.", "seen.st", "lulustream.", "luluvids.")


def resolve_vidara(url):
    """vidaraa.cc/e/<filecode> -> /api/stream theke m3u8 direct link."""
    host = urlparse(url).netloc
    filecode = urlparse(url).path.rstrip("/").split("/")[-1]
    r = requests.post(f"https://{host}/api/stream",
                      json={"filecode": filecode, "device": "desktop", "codecs": []},
                      headers={**_UA, "Referer": url}, timeout=30)
    data = r.json()
    if data.get("streaming_url"):
        return data["streaming_url"], data.get("title") or "video", url
    return None


def resolve_brazz(url):
    """brazz.org page -> iframe player -> relative m3u8 stream."""
    page = requests.get(url, headers=_UA, timeout=30).text
    m = re.search(r'<iframe[^>]+src="([^"]+)"', page)
    if not m:
        return None
    player_url = m.group(1).replace("&amp;", "&")
    player = requests.get(player_url, headers={**_UA, "Referer": url}, timeout=30).text
    sm = re.search(r'src:\s*["\']([^"\']+\.m3u8[^"\']*)["\']', player)
    if not sm:
        return None
    tm = re.search(r'<title>([^<]+)</title>', page)
    title = tm.group(1).strip() if tm else _page_title(page)
    title = re.sub(r'^Brazz\.Org\s*[-|]\s*', '', title, flags=re.I).strip()
    return urljoin(player_url, sm.group(1)), title or "video", player_url


def resolve_xdl(url):
    """xdl.my.id download.php page -> Direct Download POST -> final file URL + real name."""
    sess = requests.Session()
    sess.headers.update(_UA)
    page = sess.get(url, timeout=30).text
    nm = re.search(r'Download Ready.*?>\s*([^<]+\.(?:mp4|mkv|webm|mp3|zip))', page, re.S | re.I)
    name = nm.group(1).strip() if nm else None
    r = sess.post(url, data={"download": "1"}, headers={"Referer": url},
                  stream=True, timeout=60)
    final = r.url
    disp = r.headers.get("Content-Disposition", "")
    fm = re.search(r'filename\*?=(?:UTF-8\'\')?"?([^";]+)"?', disp)
    if fm:
        name = unquote(fm.group(1)).strip()
    ok = "video" in r.headers.get("Content-Type", "") or bool(fm)
    r.close()
    if not ok or final == url:
        return None
    return final, name, url


def resolve_howblogs(url):
    """howblogs.xyz link page -> vitore thaka supported mirror (Vidara/Streamtape/Dood) resolve."""
    page = requests.get(url, headers=_UA, timeout=30).text
    links = [l.strip() for l in re.findall(r'href="(https?://[^"]+)"', page)]
    # real name: megaup/multiup link-e file name thake
    name = None
    for link in links:
        m = re.search(r'/([^/]+\.(?:mp4|mkv|webm))$', urlparse(link).path, re.I)
        if m:
            name = unquote(m.group(1)); break
    for link in links:
        host = urlparse(link).netloc.lower()
        try:
            if "vidara" in host:
                r = resolve_vidara(link)
            elif any(h in host for h in _STREAMTAPE_HOSTS):
                r = resolve_streamtape(link)
            elif any(h in host for h in _DOOD_HOSTS):
                r = resolve_doodstream(link)
            else:
                continue
        except Exception:
            continue
        if r:
            stream, title, referer = r
            return stream, name or title, referer
    return None


def resolve_jalsha(url):
    """jalshamoviez server/file page -> Server 1 direct mp4 + real name."""
    m = re.search(r'/(?:server|file|download)/(\d+)', url)
    if not m:
        return None
    fid = m.group(1)
    sess = requests.Session()
    sess.headers.update(_UA)
    page = sess.get(url, timeout=30).text
    tm = re.search(r'<title>([^<]+)</title>', page)
    name = tm.group(1).strip() if tm else None
    host = urlparse(url).netloc
    dl = f"https://{host}/download/{fid}/server_1"
    r = sess.get(dl, headers={"Referer": url}, stream=True, timeout=60)
    final = r.url
    ok = "video" in r.headers.get("Content-Type", "")
    r.close()
    if not ok:
        return None
    return final, name, url


def resolve_uplinks(url):
    """uplinks24 view page -> Unlock POST -> vitore supported mirror resolve."""
    sess = requests.Session()
    sess.headers.update(_UA)
    page = sess.get(url, timeout=30).text
    m = re.search(r'name="(_csrf_token_[^"]+)" value="([^"]+)"', page)
    if m:
        page = sess.post(url, data={m.group(1): m.group(2)},
                         headers={"Referer": url}, timeout=30).text
    links = [l.strip() for l in re.findall(r'href="(https?://[^"]+)"', page)]
    name = None
    for link in links:
        fm = re.search(r'/([^/]+\.(?:mp4|mkv|webm))$', urlparse(link).path, re.I)
        if fm:
            name = unquote(fm.group(1)); break
    for link in links:
        host = urlparse(link).netloc.lower()
        try:
            if "vidara" in host:
                r = resolve_vidara(link)
            elif any(h in host for h in _STREAMTAPE_HOSTS):
                r = resolve_streamtape(link)
            elif any(h in host for h in _DOOD_HOSTS):
                r = resolve_doodstream(link)
            else:
                continue
        except Exception:
            continue
        if r:
            stream, title, referer = r
            return stream, name or title, referer
    return None


def resolve_gdxshare(url):
    """gdxshare file page -> R2 mirror -> Turbo Download direct file + real name."""
    sess = requests.Session()
    sess.headers.update(_UA)
    page = sess.get(url, timeout=30).text
    tm = re.search(r'<title>([^<]+)</title>', page)
    name = re.sub(r'\s*\|.*$', '', tm.group(1)).strip() if tm else None
    m = re.search(r'href="(https://[^"]+/file/r2/[^"]+)"', page)
    if not m:
        return None
    r2page = sess.get(m.group(1), headers={"Referer": url}, timeout=30).text
    dm = re.search(r'href="(https://[^"]+/download\?[^"]+)"', r2page)
    if not dm:
        return None
    r = sess.get(dm.group(1), headers={"Referer": m.group(1)}, stream=True, timeout=60)
    final = r.url
    ok = "video" in r.headers.get("Content-Type", "") or "octet" in r.headers.get("Content-Type", "")
    r.close()
    if not ok:
        return None
    return final, name, url

def resolve_techzed(url):
    """techzed view page -> vitore thaka gdxshare mirror resolve."""
    page = requests.get(url, headers=_UA, timeout=30).text
    links = [l.strip() for l in re.findall(r'href="(https?://[^"]+)"', page)]
    links += [l.strip() for l in re.findall(r'(https?://[^\s<"]+)', re.sub(r'<[^>]+>', ' ', page))]
    for link in links:
        if "gdxshare" in urlparse(link).netloc.lower():
            try:
                r = resolve_gdxshare(link)
            except Exception:
                continue
            if r:
                return r
    return None


def resolve_kvs(url):
    """KVS player page (xozilla type): video_url/video_alt_url theke 720p ba tar niche best."""
    page = requests.get(url, headers=_UA, timeout=30).text
    opts = []
    for key in ("video_url", "video_alt_url", "video_alt_url2", "video_alt_url3"):
        m = re.search(key + r":\s*'([^']+)'", page)
        tm = re.search(key + r"_text:\s*'(\d+)p", page)
        if m:
            opts.append((int(tm.group(1)) if tm else 0, m.group(1).replace("&amp;", "&")))
    if not opts:
        return None
    under = [o for o in opts if o[0] <= 720]
    quality, stream = max(under or opts)
    tm = re.search(r'<title>([^<]+)</title>', page)
    name = re.sub(r'\s*/\s*\S+\.(?:com|net|org)\s*$', '', tm.group(1)).strip() if tm else None
    return stream, name, url

def resolve_generic_page(url):
    """Jekono video page: HTML theke og:video / video src / mp4 / m3u8
    source ber kore, referer shoho download-er jonno."""
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36"}
    page = requests.get(url, headers=headers, timeout=30).text
    m = re.search(r'<title>([^<]+)</title>', page)
    title = m.group(1).strip() if m else "video"
    # Pipe-er por site name thake, dash-er por asol title-o thakte pare —
    # dash suffix sudhu tokhoni kata hobe jokhon seta site name mone hoy
    title = re.sub(r'\s*\|\s*[^|]{2,40}$', '', title).strip() or "video"
    dm = re.search(r'\s*-\s*([^-]{2,40})$', title)
    if dm and ('.' in dm.group(1) or len(dm.group(1).split()) <= 2):
        title = title[:dm.start()].strip() or title
    title = re.sub(r'\s+\S+\.(?:com|net|org|xyz|top|in|mobi)$', '', title, flags=re.I).strip() or title
    # Page-e Vidara/Streamtape/Dood embed thakle seta resolve koro
    for embed in re.findall(r'<iframe[^>]+src="([^"]+)"', page):
        ehost = urlparse(embed).netloc.lower()
        try:
            if "vidara" in ehost:
                r = resolve_vidara(embed)
            elif any(h in ehost for h in _STREAMTAPE_HOSTS):
                r = resolve_streamtape(embed)
            elif any(h in ehost for h in _DOOD_HOSTS):
                r = resolve_doodstream(embed)
            else:
                continue
        except Exception:
            continue
        if r:
            stream, etitle, ereferer = r
            return stream, title if title != "video" else etitle, ereferer
    patterns = [
        r'property="og:video(?::url)?" content="([^"]+)"',
        r'<video[^>]+src="([^"]+)"',
        r'<source[^>]+src="([^"]+)"',
        r'https?://[^"\']+\.m3u8[^"\']*',
        r'https?://[^"\']+\.mp4[^"\']*',
        r'setVideoUrl(?:High|Low)?\(["\']([^"\']+)',
        r'file\s*:\s*["\'](https?://[^"\']+)',
        r'sources?\s*:\s*\[\{[^}]*["\']?(https?://[^"\'\s]+)',
        r'player\.src\(["\']([^"\']+)',
    ]
    for pat in patterns:
        m = re.search(pat, page, re.I)
        if m:
            src = m.group(1) if m.groups() else m.group(0)
            return src.replace("&amp;", "&"), title, url
    return None


def _is_real_media(path):
    try:
        if os.path.getsize(path) < 100000:
            return False
        with open(path, "rb") as f:
            head = f.read(512)
        if b"<html" in head.lower() or b"<!doctype" in head.lower():
            return False
        return True
    except Exception:
        return False

def download_stream(url, out_path, referer=None, job_id=None, name=''):
    # Age yt-dlp + browser impersonation diye try (Cloudflare/referer check
    # bypass-e kaj kore), fail korle direct requests.
    if not re.search(r'\.(aspx|php)(\?|$)', url, re.I):
        cmd = [sys.executable, "-m", "yt_dlp", "--no-warnings", "--no-playlist",
               "--no-check-certificate", "--impersonate", "chrome", "-o", out_path, url]
        if referer:
            cmd += ["--add-header", f"Referer:{referer}"]
        if _run_ytdlp(cmd, job_id, name) == 0 and _is_real_media(out_path):
            return out_path
    # curl_cffi browser impersonation try
    try:
        from curl_cffi import requests as cffi_requests
        headers = {"Accept": "*/*"}
        if referer:
            headers["Referer"] = referer
        with cffi_requests.get(url, headers=headers, cookies=_COOKIES.get(url),
                               impersonate="chrome", stream=True, timeout=60) as r:
            if r.status_code == 200 and "text/html" not in r.headers.get("Content-Type", ""):
                total = int(r.headers.get("Content-Length") or 0)
                done = 0; t0 = time.time()
                with open(out_path, "wb") as f:
                    for chunk in r.iter_content(1024 * 1024):
                        f.write(chunk); done += len(chunk)
                        if job_id:
                            set_progress(job_id, "downloading", name, done, total,
                                         done / max(time.time()-t0, 0.1))
                if _is_real_media(out_path):
                    return out_path
    except Exception:
        pass
    # Kichu host (filebin) browser UA-te HTML verification page dey,
    # curl UA-te asol file dey — tai 2 rokom UA diye try.
    for ua in ["Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36",
               "curl/8.5.0"]:
        headers = {"User-Agent": ua, "Accept": "*/*"}
        if referer:
            headers["Referer"] = referer
        with requests.get(url, headers=headers, cookies=_COOKIES.get(url), stream=True, timeout=60) as r:
            r.raise_for_status()
            if "text/html" in r.headers.get("Content-Type", ""):
                continue
            total = int(r.headers.get("Content-Length") or 0)
            done = 0; t0 = time.time()
            with open(out_path, "wb") as f:
                for chunk in r.iter_content(1024 * 1024):
                    f.write(chunk); done += len(chunk)
                    if job_id:
                        set_progress(job_id, "downloading", name, done, total,
                                     done / max(time.time()-t0, 0.1))
            break
    else:
        raise RuntimeError("Site video na diye HTML page dicche (block/referer check)")
    if not _is_real_media(out_path):
        raise RuntimeError("Download howa file asol video na (HTML/block page)")
    return out_path


def _run_ytdlp(cmd, job_id=None, name=""):
    """yt-dlp chaliye [download] x% line theke progress update kore."""
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, bufsize=1)
    last_err = []
    for line in proc.stdout:
        last_err.append(line)
        m = re.search(r"\[download\]\s+([\d.]+)% of\s+~?([\d.]+)(KiB|MiB|GiB).*?at\s+([\d.]+)(KiB|MiB|GiB)/s", line)
        if m and job_id:
            mult = {"KiB": 1024, "MiB": 1048576, "GiB": 1073741824}
            total = float(m.group(2)) * mult[m.group(3)]
            speed = float(m.group(4)) * mult[m.group(5)]
            set_progress(job_id, "downloading", name,
                         total * float(m.group(1)) / 100, total, speed)
    proc.wait()
    _run_ytdlp.last_output = "".join(last_err)
    return proc.returncode

_COOKIES = {}

def resolve_thepornbang(url):
    sess = requests.Session()
    r = sess.get(url, headers=_UA, timeout=30)
    page = r.text
    streams = re.findall(r'https?://[^"\' ]+/get_stream/[^"\' ]+-(\d+)\.mp4[^"\' ]*', page)
    links = re.findall(r'(https?://[^"\' ]+/get_stream/[^"\' ]+-(\d+)\.mp4[^"\' ]*)', page)
    if not links:
        return None
    links = [(u.replace("&amp;", "&"), int(q)) for u, q in links]
    under = [x for x in links if x[1] <= 720]
    best = max(under or links, key=lambda x: x[1])
    m = re.search(r"<title>([^<]+)</title>", page, re.I)
    title = m.group(1).strip() if m else "video"
    _COOKIES[best[0]] = sess.cookies.get_dict()
    return best[0], title, url

def resolve_pornone(url):
    r = requests.get(url, headers=_UA, timeout=30)
    page = r.text
    links = re.findall(r'(https?://[^"\' ]+/vid2/[^"\' ]+_(\d+)x(\d+)_[^"\' ]+\.mp4[^"\' ]*)', page)
    if not links:
        return None
    links = [(u.replace("&amp;", "&"), int(h)) for u, w, h in links]
    under = [x for x in links if x[1] <= 720]
    best = max(under or links, key=lambda x: x[1])
    m = re.search(r"<title>([^<]+)</title>", page, re.I)
    title = re.sub(r"\s*[\u2014-]\s*PornOne.*$", "", m.group(1)).strip() if m else "video"
    return best[0], title, url

def resolve_xfilesharing(url):
    sess = requests.Session()
    r = sess.get(url, headers=_UA, timeout=30)
    page = r.text
    m = re.search(r"<title>(?:Download )?([^<]+)</title>", page, re.I)
    title = m.group(1).strip() if m else "video"
    fid = urlparse(url).path.strip("/").split("/")[-1]
    for op in ("download2", "download1"):
        try:
            r2 = sess.post(r.url, data={"op": op, "id": fid, "rand": "",
                           "referer": "", "method_free": "Free Download"},
                           headers={**_UA, "Referer": r.url},
                           timeout=30, allow_redirects=False)
            loc = r2.headers.get("Location", "")
            if loc and ".mp4" in loc:
                return loc, title, url
            links = re.findall(r'href="([^"]+\.mp4[^"]*)"', r2.text)
            if links:
                return links[0].replace("&amp;", "&"), title, url
        except Exception:
            pass
    return None

def download(url, custom_name, job_id=None):
    referer = None
    title = None
    direct = False
    if "pornmz." in urlparse(url).netloc:
        resolved = resolve_pornmz(url)
        if resolved:
            url, title, referer = resolved
            direct = True
    if "hubdrive." in urlparse(url).netloc:
        resolved = resolve_hubdrive(url)
        if resolved:
            url, title, referer = resolved
            direct = True
    host = urlparse(url).netloc.lower()
    if "xhcdn" in url and ".av1" in url:
        url = url.replace(".av1.mp4.m3u8", ".h264.mp4.m3u8")
    if "vkuser" in host or "okcdn" in host:
        direct = True
    if "frdl" in host or "flash-files" in host:
        resolved = resolve_xfilesharing(url)
        if resolved:
            url, title, referer = resolved; direct = True
    if "pornone" in host:
        resolved = resolve_pornone(url)
        if resolved:
            url, title, referer = resolved; direct = True
    if "thepornbang" in host:
        resolved = resolve_thepornbang(url)
        if resolved:
            url, title, referer = resolved; direct = True
    if any(h in host for h in _STREAMTAPE_HOSTS):
        resolved = resolve_streamtape(url)
        if resolved:
            url, title, referer = resolved
            direct = True
    if any(h in host for h in _DOOD_HOSTS):
        resolved = resolve_doodstream(url)
        if resolved:
            url, title, referer = resolved
            direct = True
    if "vidara" in host:
        resolved = resolve_vidara(url)
        if resolved:
            url, title, referer = resolved
            direct = True
    if "brazz." in host:
        resolved = resolve_brazz(url)
        if resolved:
            url, title, referer = resolved
            direct = True
    if "xdl." in host:
        resolved = resolve_xdl(url)
        if resolved:
            url, title, referer = resolved
            direct = True
    if "howblogs." in host:
        resolved = resolve_howblogs(url)
        if resolved:
            url, title, referer = resolved
            direct = True
    if "jalshamoviez" in host:
        resolved = resolve_jalsha(url)
        if resolved:
            url, title, referer = resolved
            direct = True
    if "uplinks" in host:
        resolved = resolve_uplinks(url)
        if resolved:
            url, title, referer = resolved
            direct = True
    if "gdxshare" in host:
        resolved = resolve_gdxshare(url)
        if resolved:
            url, title, referer = resolved
            direct = True
    if "xozilla" in host:
        resolved = resolve_kvs(url)
        if resolved:
            url, title, referer = resolved
            direct = True
    if "techzed" in host:
        resolved = resolve_techzed(url)
        if resolved:
            url, title, referer = resolved
            direct = True
    if re.search(r'\.(aspx|php)(\?|$)', url, re.I):
        try:
            with requests.get(url, headers=_UA, stream=True, timeout=30) as r:
                disp = r.headers.get("Content-Disposition", "")
                fm = re.search(r'filename\*?=(?:UTF-8\'\')?"?([^";]+)"?', disp)
                if fm and not title:
                    title = unquote(fm.group(1)).strip()
                if "video" in r.headers.get("Content-Type", "") or fm:
                    direct = True
        except Exception:
            pass
    ytdlp_format = None
    if "noodlemagazine" in host:
        ytdlp_format = "bv*[height<=720][vcodec^=avc1]+ba/b[height<=720][vcodec^=avc1]/bv*[height<=720]+ba/b[height<=720]/b"
    if "noodlemagazine" in host and not title:
        try:
            title = _page_title(requests.get(url, headers=_UA, timeout=30).text)
        except Exception:
            pass
    xhamster_urls = None
    if re.search(r'(xhamster\d*\.|xhms\.pro|xhday\.com|xhvid\.com)', host):
        ytdlp_format = "bv*[height<=720][vcodec^=avc1]+ba/b[height<=720][vcodec^=avc1]/bv*[height<=720]+ba/b[height<=720]/b"
        path = urlparse(url).path
        xhamster_urls = [f"https://{m}{path}" for m in
                         ("xhamster.desi", "xhms.pro", "xhvid.com",
                          "xhamster.com", "xhamster.one", "xhday.com")]
        if url not in xhamster_urls:
            xhamster_urls.insert(0, url)
        if not title:
            for mirror in xhamster_urls:
                try:
                    t = _page_title(requests.get(mirror, headers=_UA, timeout=20).text)
                    if t and t != "video":
                        title = t; break
                except Exception:
                    continue
        if not title:
            slug = re.sub(r'-[A-Za-z0-9]{6,}$', '', os.path.basename(path))
            title = slug.replace("-", " ").strip().title() or None
    if "neporn" in host:
        ytdlp_format = "bv*[height<=720][vcodec^=avc1]+ba/b[height<=720][vcodec^=avc1]/bv*[height<=720]+ba/b[height<=720]/b"
        if not title:
            try:
                t = _page_title(requests.get(url, headers=_UA, timeout=30).text)
                title = re.sub(r'^Video,\s*', '', t).strip() or t
            except Exception:
                pass
    if "wowxxx" in host:
        ytdlp_format = "bv*[height<=720][vcodec^=avc1]+ba/b[height<=720][vcodec^=avc1]/bv*[height<=720]+ba/b[height<=720]/b"
        try:
            page = requests.get(url, headers=_UA, timeout=30).text
            tm = re.search(r'<title>([^<]+)</title>', page)
            if tm and not title:
                title = re.sub(r'\s*\|.*$', '', tm.group(1)).strip()
        except Exception:
            pass
    name = safe_name(custom_name or title or os.path.basename(urlparse(url).path) or "video")
    out_path = os.path.join(DOWNLOAD_DIR, uuid.uuid4().hex[:8] + "-" + name)
    if direct or re.search(r'\.(mp4|mkv|webm|mp3|zip)(\?|$)', url, re.I):
        download_stream(url, out_path, referer, job_id, name)
    else:
        rc = 1
        for try_url in (xhamster_urls or [url]):
            cmd = [sys.executable, "-m", "yt_dlp", "--no-warnings", "--no-playlist",
                   "--no-check-certificate", "--impersonate", "chrome", "-o", out_path, try_url]
            if ytdlp_format:
                cmd[3:3] = ["-f", ytdlp_format]
            rc = _run_ytdlp(cmd, job_id, name)
            if rc == 0:
                break
            cmd.remove("--impersonate"); cmd.remove("chrome")
            rc = _run_ytdlp(cmd, job_id, name)
            if rc == 0:
                break
        if rc != 0:
            # yt-dlp fail korle page scrape kore stream ber korar try
            resolved = resolve_generic_page(url)
            if not resolved:
                raise RuntimeError(_run_ytdlp.last_output.strip()[-500:])
            stream_url, page_title, page_referer = resolved
            if not custom_name and not title:
                name = safe_name(page_title)
                out_path = os.path.join(DOWNLOAD_DIR, uuid.uuid4().hex[:8] + "-" + name)
            return download_stream(stream_url, out_path, page_referer, job_id, name), name
    if not os.path.isfile(out_path) or os.path.getsize(out_path) == 0:
        raise RuntimeError("Download fail: file pawa jay nai")
    return out_path, name

class _ProgressFile:
    def __init__(self, path, job_id, name):
        self.f = open(path, "rb"); self.total = os.path.getsize(path)
        self.done = 0; self.job_id = job_id; self.name = name; self.t0 = time.time()
    def read(self, size=-1):
        chunk = self.f.read(size)
        self.done += len(chunk)
        if self.job_id:
            set_progress(self.job_id, "uploading", self.name, self.done, self.total,
                         self.done / max(time.time()-self.t0, 0.1))
        return chunk
    def __len__(self):
        return self.total
    def close(self):
        self.f.close()

def upload_direct(path, name, job_id=None):
    if PIXELDRAIN_KEY:
        f = _ProgressFile(path, job_id, name)
        try:
            r = requests.put(f"https://pixeldrain.com/api/file/{name}",
                             auth=("", PIXELDRAIN_KEY), data=f, timeout=3600)
        finally:
            f.close()
        data = r.json()
        if data.get("id"):
            return f"https://pixeldrain.com/api/file/{data['id']}?download"
        raise RuntimeError(f"Pixeldrain upload fail: {data}")
    # Filebin: direct .mp4 link, bot diye dl hoy
    bin_name = "shakib" + uuid.uuid4().hex[:12]
    url = f"https://filebin.net/{bin_name}/{name}"
    f = _ProgressFile(path, job_id, name)
    try:
        r = requests.put(url, data=f, timeout=3600)
    finally:
        f.close()
    if r.status_code not in (200, 201):
        raise RuntimeError(f"Filebin upload fail: HTTP {r.status_code}")
    return url

def run_job(job_id, url, custom_name):
    try:
        set_progress(job_id, "downloading", "", 0, 0, 0, "Link theke download hocche...")
        path, name = download(url, custom_name, job_id)
        size_mb = os.path.getsize(path) / 1048576
        set_progress(job_id, "uploading", name, 0, os.path.getsize(path), 0)
        direct = upload_direct(path, name, job_id)
        os.remove(path)
        jobs[job_id] = {"status": "done", "name": name, "percent": 100,
                        "done_mb": round(size_mb, 1), "total_mb": round(size_mb, 1),
                        "speed_mb": 0, "message": f"{name} ({size_mb:.0f} MB) ready",
                        "direct_url": direct}
    except Exception as e:
        jobs[job_id] = {"status": "error", "name": "Error", "percent": 0, "message": str(e)[-300:]}

@app.route("/")
def index():
    return render_template_string(HTML)

@app.route("/api/job", methods=["POST"])
def create_job():
    data = request.get_json(force=True)
    url = (data.get("url") or "").strip()
    if not url.startswith("http"):
        return jsonify({"error": "Valid link dao"}), 400
    job_id = uuid.uuid4().hex
    jobs[job_id] = {"status": "queued"}
    threading.Thread(target=run_job, args=(job_id, url, data.get("name")), daemon=True).start()
    return jsonify({"id": job_id})

@app.route("/api/job/<job_id>")
def job_status(job_id):
    return jsonify(jobs.get(job_id, {"status": "error", "message": "Job nai"}))

@app.route("/health")
def health():
    return "ok"


# ---------- Telegram bot (same service theke web + bot control) ----------
# Env: sudhu BOT_TOKEN (BotFather). API_ID/API_HASH lage na,
# Bot API HTTP diye chole.
def _start_bot():
    token = os.environ.get("BOT_TOKEN", "")
    if not token:
        print("BOT_TOKEN nai, sudhu web cholbe")
        return
    api = f"https://api.telegram.org/bot{token}"

    def tg(method, **data):
        try:
            return requests.post(f"{api}/{method}", json=data, timeout=70).json()
        except Exception as e:
            print("telegram error:", e)
            return {}

    def bar(pct):
        filled = int(pct / 5)
        return "█" * filled + "░" * (20 - filled)

    def handle(chat_id, text):
        if text.startswith("/start"):
            tg("sendMessage", chat_id=chat_id,
               text="Link dao vai, Pixeldrain direct link baniye dibo.\n"
                    "Example: /pd https://example.com/video-page\n"
                    "Ba sudhu link pathalei hobe.")
            return
        m = re.search(r"https?://\S+", text)
        if not m:
            tg("sendMessage", chat_id=chat_id, text="Link dao vai: /pd <link>")
            return
        url = m.group(0)
        name = text[m.end():].strip() or None
        job_id = uuid.uuid4().hex
        jobs[job_id] = {"status": "queued"}
        threading.Thread(target=run_job, args=(job_id, url, name), daemon=True).start()
        sent = tg("sendMessage", chat_id=chat_id, text="⏳ Job shuru hocche...")
        msg_id = sent.get("result", {}).get("message_id")
        last = ""
        while True:
            time.sleep(3)
            st = jobs.get(job_id, {})
            status = st.get("status")
            if status == "done":
                tg("editMessageText", chat_id=chat_id, message_id=msg_id,
                   text=f"{st.get('direct_url')}\n{st.get('name','video')}")
                return
            if status == "error":
                tg("editMessageText", chat_id=chat_id, message_id=msg_id,
                   text=f"❌ Error: {st.get('message','unknown')}")
                return
            pct = st.get("percent") or 0
            label = "⬇️ Downloading" if status == "downloading" else "⬆️ Uploading"
            txt = (f"{label}\n{st.get('name') or 'Processing...'}\n"
                   f"{bar(pct)} {pct}%\n"
                   f"{st.get('done_mb',0)} MB / {st.get('total_mb',0)} MB • {st.get('speed_mb',0)} MB/s")
            if txt != last and msg_id:
                tg("editMessageText", chat_id=chat_id, message_id=msg_id, text=txt)
                last = txt

    print("Telegram bot starting (Bot API)...")
    offset = 0
    while True:
        try:
            data = tg("getUpdates", offset=offset, timeout=50)
            for upd in data.get("result", []):
                offset = upd["update_id"] + 1
                msg = upd.get("message") or {}
                chat_id = msg.get("chat", {}).get("id")
                text = msg.get("text") or ""
                if chat_id and text:
                    threading.Thread(target=handle, args=(chat_id, text), daemon=True).start()
        except Exception as e:
            print("bot poll error:", e)
            time.sleep(5)

threading.Thread(target=_start_bot, daemon=True).start()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 8080)))
