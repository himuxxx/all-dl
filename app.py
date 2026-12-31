import os, re, uuid, threading, subprocess, sys, json, time
from urllib.parse import urlparse, unquote
import requests
from flask import Flask, request, jsonify, render_template_string

app = Flask(__name__)
DOWNLOAD_DIR = os.environ.get("DOWNLOAD_DIR", "/tmp/downloads")
os.makedirs(DOWNLOAD_DIR, exist_ok=True)
PASSWORD = os.environ.get("APP_PASSWORD", "")
PIXELDRAIN_KEY = os.environ.get("PIXELDRAIN_API_KEY", "")
jobs = {}

HTML = """<!doctype html><html><head><meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1">
<title>Link to Direct DL</title>
<style>
body{font-family:sans-serif;background:#111;color:#eee;max-width:760px;margin:30px auto;padding:16px}
input,button{width:100%;padding:12px;margin:6px 0;border-radius:8px;border:1px solid #444;background:#222;color:#eee;box-sizing:border-box}
button{background:#2563eb;border:0;font-weight:bold;cursor:pointer}
.job{background:#1a1a1a;border:1px solid #333;padding:12px;border-radius:8px;margin:10px 0;word-break:break-all}
.job .st{font-weight:bold}.job a{color:#60a5fa}
.job button{width:auto;padding:6px 14px;margin-top:8px}
</style></head>
<body><h2>Link to Direct DL</h2>
<input id=url placeholder="Video page / direct link paste koro">
<input id=name placeholder="Custom name (optional) .mp4">
<button onclick=go()>Download + Direct Link Banao</button>
<div id=jobs></div>
<script>
let myJobs=JSON.parse(localStorage.getItem('jobs')||'[]');
async function go(){
 const url=document.getElementById('url').value.trim();
 if(!url) return;
 const r=await fetch('/api/job',{method:'POST',headers:{'Content-Type':'application/json'},
  body:JSON.stringify({url:url,name:document.getElementById('name').value})});
 const j=await r.json();
 if(j.id){myJobs.unshift(j.id);localStorage.setItem('jobs',JSON.stringify(myJobs));}
 document.getElementById('url').value='';document.getElementById('name').value='';
 refresh();
}
async function refresh(){
 const box=document.getElementById('jobs');let html='';
 for(const id of myJobs){
  try{
   const s=await (await fetch('/api/job/'+id)).json();
   html+='<div class=job><div class=st>'+s.status+'</div>'
    +(s.message?'<div>'+s.message+'</div>':'')
    +(s.direct_url?'<div><a href="'+s.direct_url+'">'+s.direct_url+'</a></div>'
      +'<button data-copy="'+s.direct_url+'">Copy Link</button>':'')
    +'</div>';
  }catch(e){}
 }
 box.innerHTML=html;
}
document.addEventListener('click',e=>{
 const b=e.target.closest('[data-copy]');
 if(b) navigator.clipboard.writeText(b.dataset.copy);
});
refresh();setInterval(refresh,3000);
</script></body></html>"""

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


def resolve_generic_page(url):
    """Jekono video page: HTML theke og:video / video src / mp4 / m3u8
    source ber kore, referer shoho download-er jonno."""
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36"}
    page = requests.get(url, headers=headers, timeout=30).text
    m = re.search(r'<title>([^<]+)</title>', page)
    title = m.group(1).strip() if m else "video"
    title = re.sub(r'\s*[-|]\s*[^\-|]{2,40}$', '', title).strip() or "video"
    patterns = [
        r'property="og:video(?::url)?" content="([^"]+)"',
        r'<video[^>]+src="([^"]+)"',
        r'<source[^>]+src="([^"]+)"',
        r'https?://[^"\']+\.m3u8[^"\']*',
        r'https?://[^"\']+\.mp4[^"\']*',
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

def download_stream(url, out_path, referer=None):
    # Age yt-dlp + browser impersonation diye try (Cloudflare/referer check
    # bypass-e kaj kore), fail korle direct requests.
    cmd = [sys.executable, "-m", "yt_dlp", "--no-warnings", "--no-playlist",
           "--impersonate", "chrome", "-o", out_path, url]
    if referer:
        cmd += ["--add-header", f"Referer:{referer}"]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=3600)
    if result.returncode == 0 and _is_real_media(out_path):
        return out_path
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36"}
    if referer:
        headers["Referer"] = referer
    with requests.get(url, headers=headers, stream=True, timeout=60) as r:
        r.raise_for_status()
        if "text/html" in r.headers.get("Content-Type", ""):
            raise RuntimeError("Site video na diye HTML page dicche (block/referer check)")
        with open(out_path, "wb") as f:
            for chunk in r.iter_content(1024 * 1024):
                f.write(chunk)
    if not _is_real_media(out_path):
        raise RuntimeError("Download howa file asol video na (HTML/block page)")
    return out_path

def download(url, custom_name):
    referer = None
    title = None
    if "pornmz." in urlparse(url).netloc:
        resolved = resolve_pornmz(url)
        if resolved:
            url, title, referer = resolved
    name = safe_name(custom_name or title or os.path.basename(urlparse(url).path) or "video")
    out_path = os.path.join(DOWNLOAD_DIR, uuid.uuid4().hex[:8] + "-" + name)
    if re.search(r'\.(mp4|mkv|webm|mp3|zip)(\?|$)', url, re.I):
        download_stream(url, out_path, referer)
    else:
        cmd = [sys.executable, "-m", "yt_dlp", "--no-warnings", "--no-playlist",
               "--impersonate", "chrome", "-o", out_path, url]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=3600)
        if result.returncode != 0:
            cmd.remove("--impersonate"); cmd.remove("chrome")
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=3600)
        if result.returncode != 0:
            # yt-dlp fail korle page scrape kore stream ber korar try
            resolved = resolve_generic_page(url)
            if not resolved:
                raise RuntimeError(result.stderr.strip()[-500:])
            stream_url, page_title, page_referer = resolved
            if not custom_name and not title:
                name = safe_name(page_title)
                out_path = os.path.join(DOWNLOAD_DIR, uuid.uuid4().hex[:8] + "-" + name)
            return download_stream(stream_url, out_path, page_referer), name
    if not os.path.isfile(out_path) or os.path.getsize(out_path) == 0:
        raise RuntimeError("Download fail: file pawa jay nai")
    return out_path, name

def upload_direct(path, name):
    if PIXELDRAIN_KEY:
        with open(path, "rb") as f:
            r = requests.put(f"https://pixeldrain.com/api/file/{name}",
                             auth=("", PIXELDRAIN_KEY), data=f, timeout=3600)
        data = r.json()
        if data.get("id"):
            return f"https://pixeldrain.com/api/file/{data['id']}?download"
        raise RuntimeError(f"Pixeldrain upload fail: {data}")
    # Filebin: direct .mp4 link, bot diye dl hoy
    bin_name = "shakib" + uuid.uuid4().hex[:12]
    url = f"https://filebin.net/{bin_name}/{name}"
    with open(path, "rb") as f:
        r = requests.put(url, data=f, timeout=3600)
    if r.status_code not in (200, 201):
        raise RuntimeError(f"Filebin upload fail: HTTP {r.status_code}")
    return url

def run_job(job_id, url, custom_name):
    try:
        jobs[job_id] = {"status": "downloading", "message": "Link theke download hocche..."}
        path, name = download(url, custom_name)
        size_mb = os.path.getsize(path) / 1048576
        jobs[job_id] = {"status": "uploading", "message": f"{name} ({size_mb:.0f} MB) upload hocche..."}
        direct = upload_direct(path, name)
        os.remove(path)
        jobs[job_id] = {"status": "done", "message": f"{name} ({size_mb:.0f} MB) ready",
                        "direct_url": direct}
    except Exception as e:
        jobs[job_id] = {"status": "error", "message": str(e)}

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

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 8080)))
