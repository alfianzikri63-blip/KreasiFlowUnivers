import os, json, re, uuid, base64, io, zipfile, threading, time, hmac, mimetypes
from pathlib import Path
from urllib.request import Request, urlopen, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError
from urllib.parse import urlsplit, quote
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from datetime import datetime, timezone
from skill.prepare import unpack
ROOT=Path(__file__).resolve().parent
DATA=Path(os.getenv('KFU_DATA',str(ROOT/'data'))); DATA.mkdir(parents=True,exist_ok=True)
LOCK=threading.RLock(); ACTIVE=set()
REPO=os.getenv('GITHUB_REPO','alfianzikri63-blip/BedahKlasik'); REF=os.getenv('GITHUB_REF','main'); WF=os.getenv('GITHUB_WORKFLOW','kfu-cloud-render.yml')
MODEL=os.getenv('GEMINI_MODEL','gemini-2.5-flash')
SKILL=ROOT/'skill'

def now(): return datetime.now(timezone.utc).isoformat()
def path(id): return DATA/(str(uuid.UUID(id))+'.json')
def load(id): return json.loads(path(id).read_text())
def save(j):
    with LOCK:
        p=path(j['id']); tmp=p.with_suffix('.tmp'); j['updated']=now(); tmp.write_text(json.dumps(j,ensure_ascii=False)); tmp.replace(p)
    return j

def jobs():
    with LOCK: return sorted([json.loads(p.read_text()) for p in DATA.glob('*.json')],key=lambda j:j['created'],reverse=True)
def public(j): return {k:v for k,v in j.items() if k!='episode_b64'}
def request(url,headers,body=None,timeout=120,raw=False,limit=8*1024*1024):
    req=Request(url, data=json.dumps(body).encode() if body is not None else None, headers={**headers,**({'Content-Type':'application/json'} if body is not None else {})})
    try:
        with urlopen(req,timeout=timeout) as r:
            data=r.read(limit+1)
            if len(data)>limit: raise ValueError('Respons terlalu besar')
            return data if raw else (json.loads(data) if data else {})
    except HTTPError as e:
        # Do not print URLs, headers or secret-bearing responses.
        raise RuntimeError(f'Layanan eksternal HTTP {e.code}; periksa akses, model, kuota dan konfigurasi.') from None

def gemini(prompt):
    key=os.environ.get('GEMINI_API_KEY');
    if not key: raise ValueError('GEMINI_API_KEY belum diatur')
    if not re.fullmatch(r'[A-Za-z0-9._-]+',MODEL): raise ValueError('Model Gemini tidak valid')
    r=request(f'https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent',{'x-goog-api-key':key},{'contents':[{'parts':[{'text':prompt}]}],'generationConfig':{'responseMimeType':'application/json'}},timeout=180)
    try: return json.loads(''.join(p.get('text','') for p in r['candidates'][0]['content']['parts'] if not p.get('thought')))
    except (KeyError,IndexError,ValueError): raise ValueError('Gemini tidak mengembalikan JSON lengkap') from None

def gh(route,body=None):
    token=os.getenv('GITHUB_TOKEN');
    if not token: raise ValueError('GITHUB_TOKEN belum diatur')
    if not re.fullmatch(r'[\w.-]+/[\w.-]+',REPO): raise ValueError('Repository tidak valid')
    return request('https://api.github.com/repos/'+REPO+route,{'Authorization':'Bearer '+token,'Accept':'application/vnd.github+json','X-GitHub-Api-Version':'2022-11-28','User-Agent':'KFU-PWA'},body)

def create(topic=''):
    j={'id':str(uuid.uuid4()),'skill':'bedah-klasik','topic':topic.strip()[:500],'title':'','script':'','facts':'','stage':'new','created':now(),'error':None,'run_id':None,'artifact_id':None}
    return save(j)

def script(j):
    history=[x['title'] for x in jobs() if x['title'] and x['id']!=j['id']][:50]
    out=gemini('Buat video Bedah Klasik Indonesia, mekanisme benda sehari-hari, 95–130 kata, hook paradoks, "Kita bedah.", 10 beat, tanpa timecode. Pilih topik dengan gerak mekanis nyata. Hindari judul terdahulu. Jangan mengarang angka/sumber; tandai klaim perlu verifikasi. Output JSON {title,script,facts} string. Fakta bukan riset web terverifikasi. Topik opsional: '+json.dumps(j['topic'],ensure_ascii=False)+'; Riwayat: '+json.dumps(history,ensure_ascii=False))
    if not isinstance(out,dict) or any(not isinstance(out.get(k),str) for k in ('title','script','facts')): raise ValueError('Struktur naskah salah')
    validate_script(out['title'],out['script']); j.update(title=out['title'],script=out['script'],facts=out['facts'][:8000],stage='script_ready'); save(j)

def validate_script(title,text):
    if not 1<=len(title)<=200 or not 20<=len(text.split())<=200 or len(text)>8000: raise ValueError('Judul 1–200 karakter; naskah 20–200 kata, maksimum 8000 karakter')

def pack(j,out):
    if not isinstance(out,dict) or not isinstance(out.get('beats'),dict): raise ValueError('beats harus JSON object')
    for k,need in [('model','export function build'),('state','export function init')]:
        if not isinstance(out.get(k),str) or need not in out[k] or len(out[k])>50000: raise ValueError('Kontrak '+k+' tidak lengkap')
    if 'export function hud' not in out['state']: raise ValueError('Kontrak HUD tidak lengkap')
    beats=out['beats']; beats.pop('musik',None); beats.pop('music',None); beats['pixelRatio']=1
    # No arbitrary HTML cards; generated JS remains untrusted and is executed only by the existing cloud sandbox.
    beats.pop('kartu',None)
    files={'manifest.json':json.dumps({'schema':1,'skill':'bedah-klasik'}),'episode/naskah.txt':j['script'],'episode/fakta.md':j['facts'],'episode/beats.json':json.dumps(beats,ensure_ascii=False),'assets/episode/model.js':out['model'],'assets/episode/state.js':out['state']}
    b=io.BytesIO()
    with zipfile.ZipFile(b,'w',zipfile.ZIP_DEFLATED) as z:
        for n,v in files.items(): z.writestr(n,v)
    encoded=base64.b64encode(b.getvalue()).decode()
    import tempfile
    with tempfile.TemporaryDirectory() as d: unpack(encoded,Path(d))
    return encoded

def episode(j):
    refs='\n\n'.join(p.name+'\n'+p.read_text() for p in SKILL.iterdir() if p.suffix in {'.md','.js','.json'})
    out=gemini('Anda membuat episode baru memakai kit asli Bedah Klasik. Jangan menulis renderer atau HTML. Kode JS murni deterministik, import hanya ../kit/* dan ./state.js, tanpa network, storage, eval atau akses sistem. Wajib objek 3D sesuai narasi, state HUD sinkron, model benar-benar bergerak. Gunakan anchor kata dari naskah persis, tidak boleh mengubah naskah. Jangan tambahkan musik atau kartu HTML. Output JSON {"beats":object,"model":string,"state":string}. Kontrak dan template berikut:\n'+refs+'\nJudul: '+j['title']+'\nNarasi: '+j['script']+'\nFakta yang belum tentu terverifikasi: '+j['facts'])
    j['episode_b64']=pack(j,out); j['stage']='episode_ready'; save(j)

def dispatch(j):
    # Persist before dispatch. An ambiguous network failure is not automatically retried.
    j['stage']='dispatching'; save(j)
    r=gh('/actions/workflows/'+quote(WF,safe='')+'/dispatches',{'ref':REF,'inputs':{'job_id':j['id'],'episode_b64':j['episode_b64'],'audio_options':'{}'}})
    j['run_id']=r.get('workflow_run_id') or r.get('run_id'); j['stage']='submitted'; save(j)

def sync(j):
    if j['stage'] not in ('dispatching','submitted','queued','in_progress','completed','failed_render','artifact_pending'): return j
    if not j.get('run_id'):
        r=gh('/actions/workflows/'+quote(WF,safe='')+'/runs?event=workflow_dispatch&per_page=100'); matches=[x for x in r.get('workflow_runs',[]) if x.get('display_title')=='KFU '+j['id']]
        if not matches: return j
        j['run_id']=matches[0]['id']
    r=gh('/actions/runs/'+str(int(j['run_id']))); j['run_url']=r.get('html_url'); j['github_status']=r.get('status'); j['conclusion']=r.get('conclusion')
    if r.get('status')!='completed': j['stage']='in_progress' if r.get('status')=='in_progress' else 'queued'
    elif r.get('conclusion')!='success': j['stage']='failed_render'
    else:
        arts=gh('/actions/runs/'+str(int(j['run_id']))+'/artifacts').get('artifacts',[]); a=next((a for a in arts if a['name']=='kfu-'+j['id'] and not a.get('expired')),None)
        j['stage']='completed' if a else 'artifact_pending'; j['artifact_id']=a['id'] if a else None
    j['error']=None; return save(j)

def work(id,action):
    try:
        j=load(id); j['error']=None; save(j)
        if action in ('script','auto') and j['stage']=='new': script(j)
        if action in ('episode','auto') and j['stage']=='script_ready': episode(j)
        if action in ('render','auto') and j['stage']=='episode_ready': dispatch(j)
    except Exception as e:
        j=load(id); j['error']=str(e)[:500]; save(j)
    finally:
        with LOCK: ACTIVE.discard(id)

def start(id,action):
    with LOCK:
        if id in ACTIVE: raise ValueError('Proses sedang berjalan')
        j=load(id)
        allowed={'script':{'new'},'episode':{'script_ready'},'render':{'episode_ready'},'auto':{'new','script_ready','episode_ready'}}
        if j['stage'] not in allowed.get(action,set()): raise ValueError('Tahap tidak sesuai')
        ACTIVE.add(id); threading.Thread(target=work,args=(id,action),daemon=True).start()

def status(j): return {**public(j),'busy':j['id'] in ACTIVE}

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None

def download_artifact(id):
    j=sync(load(id)); a=j.get('artifact_id')
    if not a: raise ValueError('Artifact video belum tersedia atau kedaluwarsa')
    # Fetch temporary signed URL without forwarding the GitHub authorization header.
    req=Request(f'https://api.github.com/repos/{REPO}/actions/artifacts/{int(a)}/zip',headers={'Authorization':'Bearer '+os.environ['GITHUB_TOKEN'],'Accept':'application/vnd.github+json','User-Agent':'KFU-PWA'})
    try:
        r=build_opener(NoRedirect()).open(req,timeout=30); r.close(); raise ValueError('GitHub tidak mengembalikan URL unduhan')
    except HTTPError as e:
        if e.code not in (302,303,307,308): raise ValueError('Unduh artifact gagal HTTP '+str(e.code)) from None
        loc=e.headers.get('Location','')
    if urlsplit(loc).scheme!='https': raise ValueError('URL artifact tidak aman')
    data=request(loc,{},raw=True,timeout=180,limit=320*1024*1024)
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        matches=[x for x in z.infolist() if Path(x.filename).name=='video.mp4' and 0<x.file_size<=300*1024*1024]
        if len(matches)!=1: raise ValueError('MP4 tidak ditemukan atau ambigu')
        return z.read(matches[0])

class Handler(BaseHTTPRequestHandler):
    def reply(self,obj,code=200):
        b=json.dumps(obj,ensure_ascii=False).encode(); self.send_response(code); self.send_header('Content-Type','application/json; charset=utf-8'); self.send_header('Cache-Control','no-store'); self.send_header('Content-Length',str(len(b))); self.end_headers(); self.wfile.write(b)
    def auth(self):
        secret=os.getenv('KFU_ACCESS_TOKEN',''); token=self.headers.get('Authorization','')
        if not secret or not hmac.compare_digest(token,'Bearer '+secret): self.reply({'error':'Masukkan kode akses server'},401); return False
        return True
    def do_GET(self):
        p=urlsplit(self.path).path
        try:
            if p.startswith('/api/'):
                if not self.auth(): return
                if p=='/api/config': return self.reply({'repo':REPO,'ref':REF,'workflow':WF,'model':MODEL,'gemini':bool(os.getenv('GEMINI_API_KEY')),'github':bool(os.getenv('GITHUB_TOKEN'))})
                if p=='/api/jobs': return self.reply([status(j) for j in jobs()])
                m=re.fullmatch(r'/api/jobs/([a-f0-9-]+)(?:/(sync|video))?',p)
                if not m: return self.reply({'error':'Tidak ditemukan'},404)
                id,mode=m.groups()
                if mode=='video':
                    b=download_artifact(id); self.send_response(200); self.send_header('Content-Type','video/mp4'); self.send_header('Content-Disposition','attachment; filename="KFU-'+id+'.mp4"'); self.send_header('Content-Length',str(len(b))); self.send_header('Cache-Control','no-store'); self.end_headers(); self.wfile.write(b); return
                j=load(id)
                if mode=='sync' and id not in ACTIVE: j=sync(j)
                return self.reply(status(j))
            name={'/':'index.html','/app.js':'app.js','/style.css':'style.css','/manifest.webmanifest':'manifest.webmanifest','/sw.js':'sw.js','/icon.png':'icon.png'}.get(p)
            if not name: return self.reply({'error':'Tidak ditemukan'},404)
            b=(ROOT/'public'/name).read_bytes(); self.send_response(200); self.send_header('Content-Type',mimetypes.guess_type(name)[0] or 'application/octet-stream'); self.send_header('Content-Length',str(len(b))); self.send_header('Cache-Control','no-cache'); self.end_headers(); self.wfile.write(b)
        except Exception as e: self.reply({'error':str(e)[:500]},400)
    def do_POST(self):
        if not self.auth(): return
        try:
            n=int(self.headers.get('Content-Length','0'))
            if not 0<=n<=25000: raise ValueError('Request terlalu besar')
            d=json.loads(self.rfile.read(n) or b'{}'); p=urlsplit(self.path).path
            if p=='/api/jobs': return self.reply(status(create(str(d.get('topic','')))),201)
            m=re.fullmatch(r'/api/jobs/([a-f0-9-]+)/(script|episode|render|auto|edit)',p)
            if not m: return self.reply({'error':'Tidak ditemukan'},404)
            id,action=m.groups()
            if action=='edit':
                with LOCK:
                    j=load(id)
                    if id in ACTIVE or j['stage'] not in ('script_ready','episode_ready'): raise ValueError('Naskah tidak dapat diedit pada tahap ini')
                    title,text=str(d.get('title','')),str(d.get('script','')); validate_script(title,text)
                    j.update(title=title,script=text,stage='script_ready',error=None); j.pop('episode_b64',None); save(j)
            else: start(id,action)
            self.reply(status(load(id)),202)
        except Exception as e: self.reply({'error':str(e)[:500]},400)
    def log_message(self,fmt,*args): pass

if __name__=='__main__':
    if not os.getenv('KFU_ACCESS_TOKEN'): raise SystemExit('Set KFU_ACCESS_TOKEN sebelum menjalankan server')
    ThreadingHTTPServer((os.getenv('HOST','0.0.0.0'),int(os.getenv('PORT','8080'))),Handler).serve_forever()
