#!/usr/bin/env python3
import http.client, json, os, signal, subprocess, sys, threading, time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse
SERVE=os.environ.get('SERVE_DIR',os.path.expanduser('~/serve'))
PORT=int(sys.argv[1]) if len(sys.argv)>1 else 8080
OSMO_DIR=os.path.expanduser(os.environ.get('OSMO_DIR','~/osmo-live-trial'))
OSMO_DEVICE=os.environ.get('OSMO_DEVICE','')  # BLE address; empty = first device found
RTMP_URL=os.environ.get('RTMP_URL','rtmp://192.168.1.10:1935/action3')  # set to this host's LAN IP
PAGE="""<!doctype html><html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Pi / ATOM / Action 3 camera</title><style>body{margin:0;background:#111;color:#eee;font-family:sans-serif;text-align:center}video{width:100%;height:auto;display:block;background:#000}button{font-size:16px;padding:10px 18px;margin:8px 4px;border-radius:8px;border:1px solid #555;background:#222;color:#eee}button.on{background:#2563eb;border-color:#2563eb}button:disabled{opacity:.4}#astat{font-size:14px;color:#aaa;margin-left:6px}</style></head><body><div><button id="b-cam" class="on">Piカメラ</button><button id="b-atom">ATOM Cam</button><button id="b-action3">Action 3</button></div><div><button id="b-start">Action 3 開始</button><button id="b-stop">停止</button><span id="astat"></span></div><video id="v" controls autoplay muted playsinline></video><p id="label">Pi camera 1280x720 / 15fps</p><script>const v=document.getElementById('v'),label=document.getElementById('label');const streams={cam:{src:'/cam/index.m3u8',label:'Pi camera 1280x720 / 15fps'},atom:{src:'/atom/index.m3u8',label:'ATOM Cam'},action3:{src:'/action3/index.m3u8',label:'Osmo Action 3 (RTMP)'}};let cur='cam',wantView=false;function show(name,user){if(user){v.muted=false;v.volume=1}cur=name;document.getElementById('b-cam').className=name==='cam'?'on':'';document.getElementById('b-atom').className=name==='atom'?'on':'';document.getElementById('b-action3').className=name==='action3'?'on':'';label.textContent=streams[name].label;v.removeAttribute('src');v.load();v.src=streams[name].src+'?t='+Date.now();v.load();v.play().catch(()=>{})}document.getElementById('b-cam').onclick=()=>show('cam',true);document.getElementById('b-atom').onclick=()=>show('atom',true);document.getElementById('b-action3').onclick=()=>show('action3',true);const astat=document.getElementById('astat'),bStart=document.getElementById('b-start'),bStop=document.getElementById('b-stop');async function poll(){try{const r=await fetch('/action3ctl/status');const s=await r.json();astat.textContent=(s.busy?(s.busy==='starting'?'開始中…':'停止中…'):(s.streaming?'配信中':'停止中'))+(s.msg?' / '+s.msg:'');bStart.disabled=!!s.busy||s.streaming;bStop.disabled=!!s.busy||!s.streaming;if(wantView&&s.streaming&&!s.busy){wantView=false;show('action3',true)}}catch(e){astat.textContent='状態取得エラー'}}bStart.onclick=async()=>{if(!confirm('Action 3の配信を開始しますか？'))return;wantView=true;await fetch('/action3ctl/start',{method:'POST'});poll()};bStop.onclick=async()=>{if(!confirm('Action 3の配信を停止しますか？'))return;await fetch('/action3ctl/stop',{method:'POST'});poll()};poll();setInterval(poll,3000);v.addEventListener('error',()=>setTimeout(()=>show(cur),2000));show('cam');</script></body></html>""".encode()

_ctl={'busy':None,'msg':''}
_ctl_lock=threading.Lock()

def rtmp_connected():
    # ESTAB (state 01) connection to local port 1935 (0x078F) = RTMP publisher
    for fn in ('/proc/net/tcp','/proc/net/tcp6'):
        try:
            with open(fn) as f:
                next(f)
                for line in f:
                    p=line.split()
                    if p[3]=='01' and p[1].rsplit(':',1)[1]=='078F':
                        return True
        except Exception:
            pass
    return False

def osmo_cmd(extra):
    with open(os.path.join(OSMO_DIR,'wifi.txt')) as f:
        lines=[l.rstrip('\n') for l in f]
    cmd=[os.path.join(OSMO_DIR,'osmo-live')]
    if OSMO_DEVICE:
        cmd+=['-device',OSMO_DEVICE]
    cmd+=['-ssid',lines[0],'-password',lines[1],
          '-rtmp',RTMP_URL,
          '-res',os.environ.get('OSMO_RES','720'),
          '-fps',os.environ.get('OSMO_FPS','30'),
          '-bitrate',os.environ.get('OSMO_BITRATE','4000')]+extra
    return cmd

def _log():
    return open(os.path.join(OSMO_DIR,'control.log'),'ab')

def _start_worker():
    try:
        if rtmp_connected():
            _ctl['msg']='すでに配信中です'; return
        with _log() as log:
            proc=subprocess.Popen(osmo_cmd([]),stdout=log,stderr=subprocess.STDOUT,
                                  stdin=subprocess.DEVNULL,start_new_session=True)
        deadline=time.time()+75
        ok=False
        while time.time()<deadline:
            if rtmp_connected():
                ok=True; break
            if proc.poll() is not None:
                break
            time.sleep(2)
        if ok:
            time.sleep(3)
            _ctl['msg']='BLEから開始しました'
        else:
            _ctl['msg']='開始できませんでした（カメラの電源とBLE範囲を確認）'
        try:
            proc.send_signal(signal.SIGKILL)
        except Exception:
            pass
    except Exception as e:
        _ctl['msg']='開始エラー: %s'%e
    finally:
        _ctl['busy']=None

def _stop_worker():
    try:
        if not rtmp_connected():
            _ctl['msg']='配信していません'; return
        with _log() as log:
            proc=subprocess.Popen(osmo_cmd(['-connect-only']),stdout=log,stderr=subprocess.STDOUT,
                                  stdin=subprocess.PIPE,start_new_session=True)
        time.sleep(12)
        try:
            proc.stdin.write(b'stop\n'); proc.stdin.flush()
        except Exception:
            pass
        deadline=time.time()+20
        while time.time()<deadline and rtmp_connected():
            time.sleep(1)
        _ctl['msg']='BLEから停止しました' if not rtmp_connected() else '停止できませんでした（カメラ本体で停止してください）'
        try:
            proc.wait(timeout=5)
        except Exception:
            try: proc.send_signal(signal.SIGKILL)
            except Exception: pass
    except Exception as e:
        _ctl['msg']='停止エラー: %s'%e
    finally:
        _ctl['busy']=None

class H(SimpleHTTPRequestHandler):
    def __init__(self,*a,**kw): super().__init__(*a,directory=SERVE,**kw)
    def _json(self,code,obj):
        body=json.dumps(obj,ensure_ascii=False).encode()
        self.send_response(code); self.send_header('Content-Type','application/json; charset=utf-8')
        self.send_header('Content-Length',str(len(body))); self.send_header('Cache-Control','no-store')
        self.end_headers(); self.wfile.write(body)
    def do_GET(self):
        path=urlparse(self.path).path
        if path in ('/mediamtx','/mediamtx.html'):
            self.send_response(200); self.send_header('Content-Type','text/html; charset=utf-8'); self.send_header('Content-Length',str(len(PAGE))); self.send_header('Cache-Control','no-store'); self.end_headers(); self.wfile.write(PAGE); return
        if path=='/action3ctl/status':
            self._json(200,{'streaming':rtmp_connected(),'busy':_ctl['busy'],'msg':_ctl['msg']}); return
        if path.startswith('/cam/') or path.startswith('/atom/') or path.startswith('/action3/'):
            self.proxy(8888); return
        super().do_GET()
    def do_POST(self):
        path=urlparse(self.path).path
        if path in ('/action3ctl/start','/action3ctl/stop'):
            with _ctl_lock:
                if _ctl['busy']:
                    self._json(409,{'ok':False,'busy':_ctl['busy']}); return
                _ctl['busy']='starting' if path.endswith('start') else 'stopping'
                _ctl['msg']=''
            worker=_start_worker if path.endswith('start') else _stop_worker
            threading.Thread(target=worker,daemon=True).start()
            self._json(202,{'ok':True,'busy':_ctl['busy']}); return
        self._json(404,{'ok':False})
    def do_HEAD(self):
        path=urlparse(self.path).path
        if path.startswith('/cam/') or path.startswith('/atom/') or path.startswith('/action3/') or path in ('/mediamtx','/mediamtx.html'):
            self.do_GET(); return
        super().do_HEAD()
    def proxy(self,port):
        try:
            conn=http.client.HTTPConnection('127.0.0.1',port,timeout=10)
            conn.request('GET',self.path,headers={'Accept':self.headers.get('Accept','*/*')})
            resp=conn.getresponse()
        except Exception as e:
            body=('mediamtx not ready: %s\n'%e).encode()
            self.send_response(503); self.send_header('Content-Type','text/plain'); self.send_header('Content-Length',str(len(body))); self.end_headers(); self.wfile.write(body); return
        self.send_response(resp.status,resp.reason)
        for k,v in resp.getheaders():
            if k.lower() not in ('connection','transfer-encoding'):
                self.send_header(k,v)
        self.send_header('Cache-Control','no-store'); self.end_headers()
        try:
            while True:
                chunk=resp.read(16384)
                if not chunk: break
                self.wfile.write(chunk); self.wfile.flush()
        except (BrokenPipeError,ConnectionResetError): pass
        finally: conn.close()
    def log_message(self,fmt,*args): sys.stderr.write('%s %s\n'%(self.address_string(),fmt%args))
ThreadingHTTPServer.allow_reuse_address=True
ThreadingHTTPServer(('0.0.0.0',PORT),H).serve_forever()
