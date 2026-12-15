"""Accept an episode overlay only. No scripts run at this stage."""
import base64, io, json, os, pathlib, re, stat, sys, zipfile

ALLOWED = {'episode/naskah.txt','episode/fakta.md','episode/posting.md','episode/beats.json','assets/episode/model.js','assets/episode/state.js','draft.json','project-notes.json','manifest.json','README.txt'}
REQUIRED = {'episode/naskah.txt','episode/beats.json','assets/episode/model.js','assets/episode/state.js','manifest.json'}
def unpack(encoded, target):
    if not 1 <= len(encoded) <= 60000:
        raise ValueError('Invalid payload size')
    with zipfile.ZipFile(io.BytesIO(base64.b64decode(encoded, validate=True))) as z:
        infos=z.infolist(); names={i.filename for i in infos}
        if len(infos)!=len(names) or not REQUIRED <= names <= ALLOWED or sum(i.file_size for i in infos)>1024*1024:
            raise ValueError('Invalid overlay files')
        for i in infos:
            if i.is_dir() or stat.S_ISLNK(i.external_attr >> 16): raise ValueError('Invalid entry')
        m=json.loads(z.read('manifest.json'))
        if m.get('schema')!=1 or m.get('skill') not in ('bedah-klasik','bedah-tubuh-klasik'): raise ValueError('Unsupported skill')
        script=z.read('episode/naskah.txt').decode('utf-8')
        if not 20<=len(script.split())<=200 or len(script)>8000: raise ValueError('Invalid narration length')
        beats=json.loads(z.read('episode/beats.json'))
        if not isinstance(beats,dict): raise ValueError('Invalid beats')
        # Constrain external asset paths; preview code is still untrusted and must be sandboxed.
        beats['vo']={'file':'assets/vo.mp3','vol':1}
        beats.pop('music',None)
        beats.pop('musik',None)
        beats['pixelRatio']=1
        for sfx in beats.get('sfx',[]):
            if not re.fullmatch(r'[A-Za-z0-9_.-]+\.(wav|mp3)',str(sfx.get('file',''))): raise ValueError('Invalid SFX path')
        target.mkdir(parents=True,exist_ok=True)
        for name in names & (REQUIRED|{'episode/fakta.md','episode/posting.md'}):
            path=target/name;path.parent.mkdir(parents=True,exist_ok=True)
            path.write_bytes(json.dumps(beats,ensure_ascii=False).encode() if name=='episode/beats.json' else z.read(name))
if __name__=='__main__':
    unpack(os.environ['EPISODE_B64'],pathlib.Path(sys.argv[1]))
