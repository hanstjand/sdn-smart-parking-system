#!/usr/bin/env python3
"""
ParkSmart inference servers on your own computers (Windows / Linux, NVIDIA GPU or CPU).

Each computer runs the SDN servers you give it, e.g.
    python local_inference.py srv1              (laptop)
    python local_inference.py srv2 srv3         (lab computer)
    python local_inference.py srv4              (other computer)

All servers on one computer share ONE port (default 9000) under /srv1 ... /srv4, and each writes its own
cameras' slot status + heartbeats to Firestore (lots/ntust-main, ntust-lot-2, ntust-lot-3).
The script prints the exact VM forwarder command for each server.

Reaching the computer from the VM:
  --mode direct      (default) http://<this computer's IP>:9000/srvN  -- same network / campus network
  --mode cloudflare  one free trycloudflare tunnel for this computer    -- if the VM cannot reach it directly
Files next to this script: best.pt and serviceAccount.json (the Firebase key).
"""
import argparse, os, sys, socket, subprocess, re, shutil, platform, urllib.request, json
"""Four cloud inference servers in one RunPod pod, each on its own GPU (cuda:0..3)."""
import threading, time
import uvicorn
from urllib.parse import quote
import cv2, numpy as np, torch
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, HTMLResponse, Response
from ultralytics import YOLO

N_GPUS = torch.cuda.device_count()
LIVE_SECONDS = 10      # a camera counts as handled by a server if it sent a frame in the last 10 s
# home server of every Mininet camera host (same plan as sdn/unity_relay.py)
HOME_SERVER = {'h%d' % (i + 1): s for i, s in enumerate(['srv1'] * 3 + ['srv2'] * 3 + ['srv1', 'srv2', 'srv3', 'srv4']
                                                         + ['srv3'] * 3 + ['srv4'] * 3)}
CONF = 0.25


class InferenceServer:
    """One independent inference server: its own YOLO model, state and log."""

    def __init__(self, name, heartbeat_doc, port, gpu):
        self.name, self.heartbeat_doc, self.port = name, heartbeat_doc, port
        # own GPU if there are enough, otherwise share GPU 0, otherwise CPU
        self.device = (gpu if gpu < N_GPUS else 0) if N_GPUS else 'cpu'
        self.device_name = 'cuda:%d' % self.device if N_GPUS else 'cpu'
        if N_GPUS:
            torch.cuda.set_device(self.device)
        self.model = YOLO('best.pt')
        self.model.to(self.device_name)
        self.lock = threading.Lock()
        self.state = {}       # camera -> {'result', 'jpg', 'n', 't'}
        self.log = []         # every result
        self.started = time.time()
        self.app = self._make_app()

    def _make_app(self):
        app, srv = FastAPI(), self

        @app.get('/health')
        def health():
            return {'ok': True, 'server': srv.name, 'device': srv.device_name, 'gpu_name': torch.cuda.get_device_name(srv.device) if N_GPUS else 'cpu', 'model': 'best.pt (YOLO11n, car)'}

        @app.post('/infer')
        async def infer(request: Request):
            body = await request.body()
            h = request.headers
            cam, host = h.get('x-camera', 'unknown'), h.get('x-host', '')
            seq = int(h.get('x-seq', '-1'))
            img = cv2.imdecode(np.frombuffer(body, np.uint8), cv2.IMREAD_COLOR)
            if img is None:
                return JSONResponse({'ok': False, 'error': 'not a JPEG'}, status_code=400)
            t0 = time.time()
            r = srv.model.predict(img, conf=CONF, device=srv.device, verbose=False)[0]
            infer_ms = (time.time() - t0) * 1000
            cars = [{'x1': round(float(b[0]), 1), 'y1': round(float(b[1]), 1),
                     'x2': round(float(b[2]), 1), 'y2': round(float(b[3]), 1), 'conf': round(float(c), 3)}
                    for b, c in zip(r.boxes.xyxy.tolist(), r.boxes.conf.tolist())]
            res = {'ok': True, 'camera': cam, 'server': srv.name, 'sent_by': h.get('x-server', ''),
                   'host': host, 'seq': seq, 'count': len(cars), 'cars': cars,
                   'infer_ms': round(infer_ms, 1), 'device': srv.device_name, 'image_wh': [img.shape[1], img.shape[0]]}
            ok, jpg = cv2.imencode('.jpg', r.plot(), [cv2.IMWRITE_JPEG_QUALITY, 70])
            with srv.lock:
                n = srv.state.get(cam, {}).get('n', 0) + 1
                srv.state[cam] = {'result': res, 'jpg': jpg.tobytes(), 'n': n, 't': time.time()}
                srv.log.append(dict(res, t=time.time()))
            return res

        @app.get('/latest')
        def latest():
            with srv.lock:
                return {cam: dict(s['result'], frames=s['n'], age_s=round(time.time() - s['t'], 1))
                        for cam, s in sorted(srv.state.items())}

        @app.get('/frame/{cam}')
        def frame(cam: str):
            with srv.lock:
                s = srv.state.get(cam)
            return Response(s['jpg'], media_type='image/jpeg') if s else JSONResponse({'error': 'no frame'}, 404)

        @app.get('/', response_class=HTMLResponse)
        def page(request: Request):
            base = request.scope.get('root_path', '').rstrip('/') + '/'   # /<key>/srvN/ behind the gateway
            now = time.time()
            with srv.lock:
                cams = [(c, s['result'].get('host', ''), now - s['t']) for c, s in sorted(srv.state.items())
                        if now - s['t'] < LIVE_SECONDS]                       # only cameras it handles now
            tiles = ''
            for c, host, age in cams:
                home = HOME_SERVER.get(host, '')
                tag = ('own camera' if home == srv.name else
                       '<b style="color:#c0392b">taken over from %s</b>' % home if home else '')
                tiles += ('<div style="display:inline-block;margin:4px;text-align:center">'
                          '<img src="frame/%s?%d" width="480"><br>%s &middot; %s &middot; %s</div>'
                          % (quote(c), now, c, host, tag))
            return ('<html><head><base href="%s"><meta http-equiv="refresh" content="2"><title>%s inference</title></head>'
                    '<body style="font-family:sans-serif"><h3>%s inference (YOLO11n): %d camera%s now</h3>%s</body></html>'
                    % (base, srv.name, srv.name, len(cams), '' if len(cams) == 1 else 's',
                       tiles or 'no camera is sending to this server right now'))
        return app


SERVERS = {}   # 'srv1'..'srv4' -> InferenceServer 


# ====================== Firestore writer ======================
import firebase_admin
from firebase_admin import credentials, firestore
_here = os.path.dirname(os.path.abspath(__file__))
_key = os.path.join(_here, 'serviceAccount.json')
db = None
if os.path.exists(_key):
    if not firebase_admin._apps:
        firebase_admin.initialize_app(credentials.Certificate(_key))
    db = firestore.client()
# ===== ParkSmart writer: per-slot status + heartbeats -> Firestore, 3 lots =====
# Reads the four inference servers. Heartbeat doc = the server that inferred the
# frame (srv1 -> inference-1 ... srv4 -> inference-4), written into the lot of the camera.
# Contract: sdn-smart-parking-system/docs/INTEGRATION.md. Run after cell 4 (servers running).
# Runs in the background. Uses serviceAccount.json from cell 2.


# Unity lot -> (Firestore lot id, zones in camera order). Same as web/scripts/layout-config.ts:
# cameras are numbered zone by zone, 2 per zone (5 slots each): cam-01 = first zone 01-05, ...
LOTS = {
    'Lot1': ('ntust-main', ['A', 'B', 'C']),     # Unity cameras "CAM-A1 A01-A05" ... "CAM-C2 C06-C10"
    'Lot2': ('ntust-lot-2', ['A', 'B']),         # "Lot2 A1 A01-A05" ... "Lot2 B2 B06-B10"
    'Lot3': ('ntust-lot-3', ['A', 'B', 'C']),    # "Lot3 A1 A01-A05" ... "Lot3 C2 C06-C10"
}

def parse_camera(name):
    """Unity camera name (spaces may be '_') -> (lot id, app camera id, its 5 slots left to right), or None."""
    t = name.replace('_', ' ').split()
    if not t:
        return None
    if t[0].startswith('CAM-'):
        lot, cam = 'Lot1', t[0][4:]
    elif t[0] in LOTS and len(t) > 1:
        lot, cam = t[0], t[1]
    else:
        return None
    lot_id, zones = LOTS[lot]
    if len(cam) != 2 or cam[0] not in zones or cam[1] not in '12':
        return None
    zone, k = cam[0], int(cam[1])
    cam_id = 'cam-%02d' % (zones.index(zone) * 2 + k)
    return lot_id, cam_id, ['%s%02d' % (zone, (k - 1) * 5 + i) for i in range(1, 6)]

assert parse_camera('CAM-B2_B06-B10') == ('ntust-main', 'cam-04', ['B06', 'B07', 'B08', 'B09', 'B10'])
assert parse_camera('Lot2_B1_B01-B05') == ('ntust-lot-2', 'cam-03', ['B01', 'B02', 'B03', 'B04', 'B05'])
assert parse_camera('Lot3_C2_C06-C10') == ('ntust-lot-3', 'cam-06', ['C06', 'C07', 'C08', 'C09', 'C10'])

# Ground footprint of the 5 bays in every camera image, as fractions of width/height
# (all 16 cameras have the same pose relative to their bays). Projected from the Unity scene
# (SmartParkingSceneBuilder: camera FOV 36, bays 5 m x 8.8 m, aspect 16:4.5) and checked
# against the YOLO training labels (car centres at x = 0.11 / 0.30 / 0.50 / 0.69 / 0.89).
BAY_POLYS = [
    [(-0.053, 1.084), (0.168, 1.084), (0.276, 0.106), (0.127, 0.106)],
    [(0.168, 1.084), (0.389, 1.084), (0.425, 0.106), (0.276, 0.106)],
    [(0.389, 1.084), (0.611, 1.084), (0.575, 0.106), (0.425, 0.106)],
    [(0.611, 1.084), (0.832, 1.084), (0.724, 0.106), (0.575, 0.106)],
    [(0.832, 1.084), (1.053, 1.084), (0.873, 0.106), (0.724, 0.106)],
]
CONFIRM_FRAMES = 2      # a slot must read the same on 2 frames in a row before it is written
HEARTBEAT_EVERY = 5.0   # seconds, per server

def _inside(pt, poly):
    x, y = pt
    hit = False
    for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1]):
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            hit = not hit
    return hit

def bay_status(result):
    """5 x (status, confidence) for one YOLO result, left to right."""
    w, h = result['image_wh']
    best = [0.0] * 5
    for c in result['cars']:
        cx = (c['x1'] + c['x2']) / 2 / w
        cy = min(max((c['y1'] + c['y2']) / 2 / h, 0.12), 1.07)
        for i, poly in enumerate(BAY_POLYS):
            if _inside((cx, cy), poly):
                best[i] = max(best[i], c['conf'])
                break
    return [('occupied', round(b, 3)) if b > 0 else ('empty', 1.0) for b in best]

SLOT_STATS = {'frames': 0, 'slot_writes': 0, 'heartbeats': 0, 'errors': 0, 'last_error': None}
_written, _pending, _seen_n = {}, {}, {}  # keys (lot id, slot id)
_alive = {}                              # (lot id, heartbeat doc) -> cameras with new frames since last beat
_last_beat = {}

def _slot_loop():
    while True:
        try:
            items = []
            for srv_obj in SERVERS.values():
                with srv_obj.lock:
                    items += [(srv_obj.heartbeat_doc, cam, s['n'], dict(s['result']))
                              for cam, s in srv_obj.state.items()]
            batch, n = db.batch(), 0
            for doc, cam_name, frames, r in items:
                info = parse_camera(cam_name)
                if info is None or _seen_n.get((doc, cam_name)) == frames:
                    continue                                   # unknown camera / no new frame
                _seen_n[(doc, cam_name)] = frames
                SLOT_STATS['frames'] += 1
                lot_id, cam_id, slot_ids = info
                lot = db.collection('lots').document(lot_id)
                _alive.setdefault((lot_id, doc), set()).add(cam_id)
                for slot_id, (status, conf) in zip(slot_ids, bay_status(r)):
                    key = (lot_id, slot_id)
                    if _written.get(key) == status:
                        _pending.pop(key, None)
                        continue
                    k = _pending.get(key)
                    k = (status, k[1] + 1) if k and k[0] == status else (status, 1)
                    _pending[key] = k
                    if k[1] >= CONFIRM_FRAMES or key not in _written:
                        batch.set(lot.collection('slots').document(slot_id),
                                  {'status': status, 'confidence': conf,
                                   'updatedAt': firestore.SERVER_TIMESTAMP})
                        _written[key] = status
                        _pending.pop(key, None)
                        n += 1
            now = time.time()
            for (lot_id, doc), cams in list(_alive.items()):
                if cams and now - _last_beat.get((lot_id, doc), 0) >= HEARTBEAT_EVERY:
                    batch.set(db.collection('lots').document(lot_id).collection('heartbeats').document(doc),
                              {'cameras': {c: firestore.SERVER_TIMESTAMP for c in cams},
                               'updatedAt': firestore.SERVER_TIMESTAMP}, merge=True)
                    _alive[(lot_id, doc)] = set()
                    _last_beat[(lot_id, doc)] = now
                    SLOT_STATS['heartbeats'] += 1
                    n += 1
            if n:
                batch.commit()
                SLOT_STATS['slot_writes'] += n
        except Exception as e:
            SLOT_STATS['errors'] += 1
            SLOT_STATS['last_error'] = repr(e)
        time.sleep(0.5)



# ====================== launcher ======================
def lan_ips():
    ips = set()
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(('8.8.8.8', 80))
        ips.add(s.getsockname()[0])
        s.close()
    except OSError:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ips.add(info[4][0])
    except OSError:
        pass
    return sorted(i for i in ips if not i.startswith('127.'))


def cloudflared_path():
    exe = 'cloudflared.exe' if os.name == 'nt' else 'cloudflared'
    found = shutil.which('cloudflared') or (os.path.abspath(exe) if os.path.exists(exe) else None)
    if found:
        return found
    url = ('https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe'
           if os.name == 'nt' else
           'https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64')
    print('downloading cloudflared ...')
    urllib.request.urlretrieve(url, exe)
    if os.name != 'nt':
        os.chmod(exe, 0o755)
    return os.path.abspath(exe)


def open_tunnel(port):
    proc = subprocess.Popen([cloudflared_path(), 'tunnel', '--url', 'http://localhost:%d' % port, '--no-autoupdate'],
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, text=True)
    box = {}
    def drain():
        for line in proc.stdout:
            m = re.search(r'https://[-a-z0-9]+\.trycloudflare\.com', line)
            if m and 'url' not in box:
                box['url'] = m.group(0)
            if '429' in line:
                box['err'] = 'Cloudflare rate limit (429): wait a while and try again'
    threading.Thread(target=drain, daemon=True).start()
    for _ in range(60):
        if 'url' in box or proc.poll() is not None:
            break
        time.sleep(1)
    if 'url' not in box:
        proc.kill()
        sys.exit('no tunnel: %s' % box.get('err', 'cloudflared did not print a URL'))
    return box['url'], proc


def main():
    ap = argparse.ArgumentParser(description='Run some of srv1..srv4 on this computer')
    ap.add_argument('servers', nargs='+', help='which servers to run here: 1 2 3 4 or srv1 srv2 srv3 srv4')
    ap.add_argument('--port', type=int, default=9000)
    ap.add_argument('--mode', choices=['direct', 'cloudflare'], default='direct')
    ap.add_argument('--confirm', type=int, default=2, help='frames a slot must read the same before it is written (1 = fastest)')
    ap.add_argument('--no-firestore', action='store_true', help='inference only, do not write to Firestore')
    ap.add_argument('--vm-dir', default='~/amn_unity_v3')
    ap.add_argument('--new-key', action='store_true', help='make a new secret key (old VM commands stop working)')
    a = ap.parse_args()
    names = []
    for x in a.servers:
        for part in x.replace(',', ' ').split():
            name = part if part.startswith('srv') else 'srv' + part
            if name not in ('srv1', 'srv2', 'srv3', 'srv4'):
                ap.error('unknown server %r (use 1-4 or srv1-srv4)' % part)
            if name not in names:
                names.append(name)
    a.servers = names

    here = os.path.dirname(os.path.abspath(__file__))
    os.chdir(here)
    if not os.path.exists('best.pt'):
        sys.exit('best.pt not found next to this script (%s)' % here)
    global N_GPUS
    n = torch.cuda.device_count()
    print('GPUs:', [torch.cuda.get_device_name(i) for i in range(n)] or 'none (CPU)')
    if n:
        try:                                   # a listed GPU can still refuse work (busy, driver, power mode)
            (torch.ones(1, device='cuda:0') * 2).item()
        except Exception as e:
            print('!! GPU found but not usable (%s): running on the CPU instead.' % str(e).splitlines()[0])
            print('   Fixes: close other programs using the GPU, plug in the charger, set Windows/NVIDIA graphics')
            print('   preference for python.exe to "High performance", or restart the computer.')
            n = 0
    N_GPUS = n

    for i, name in enumerate(a.servers):
        k = int(name[3:])
        SERVERS[name] = InferenceServer(name, 'inference-%d' % k, a.port, i % n if n else 0)
        print('%s on %s' % (name, SERVERS[name].device_name))

    # Secret key: the servers only answer under /<key>/srvN, anything else gets 404.
    # Saved in secret.txt so the VM commands stay the same between runs.
    import secrets
    if a.new_key or not os.path.exists('secret.txt'):
        with open('secret.txt', 'w') as f:
            f.write(secrets.token_urlsafe(12))
    key = open('secret.txt').read().strip()
    gwapp = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    for name in a.servers:
        gwapp.mount('/%s/%s' % (key, name), SERVERS[name].app)
    threading.Thread(target=uvicorn.Server(uvicorn.Config(gwapp, host='0.0.0.0', port=a.port,
                                                          log_level='warning')).run, daemon=True).start()
    time.sleep(3)
    for name in a.servers:
        h = json.loads(urllib.request.urlopen('http://localhost:%d/%s/%s/health' % (a.port, key, name), timeout=10).read())
        print('  local check %s: %s %s' % (name, h['device'], h['gpu_name']))

    if not a.no_firestore:
        global CONFIRM_FRAMES
        if not os.path.exists('serviceAccount.json'):
            sys.exit('serviceAccount.json (Firebase key) not found next to this script, or run with --no-firestore')
        CONFIRM_FRAMES = a.confirm
        threading.Thread(target=_slot_loop, daemon=True).start()
        print('Firestore writer running -> project', db.project, '(confirm frames: %d)' % CONFIRM_FRAMES)

    if a.mode == 'cloudflare':
        base, _proc = open_tunnel(a.port)
        bases = [base]
    else:
        bases = ['http://%s:%d' % (ip, a.port) for ip in lan_ips()]
        print('\nThe VM must be allowed in: step2_open_firewall_for_direct\\open_firewall.bat (once), or "Allow access" on the Windows popup.')
        print('Test from the VM first:  curl %s/%s/%s/health' % (bases[0] if bases else 'http://<IP>:%d' % a.port, key, a.servers[0]))
        if len(bases) > 1:
            print('(this computer has several addresses; use the one the VM can reach)')
    print('\nIn the VM, one forwarder per server (one terminal tab each):')
    for name in a.servers:
        for b in bases:
            print('  %s: cd %s && python3 cloud_forwarder.py %s/%s/%s --rx ~/rx_%s --log /tmp/cloud_%s.jsonl --insecure --timeout 3'
                  % (name, a.vm_dir, b, key, name, name, name))
    print('(secret key in secret.txt; only these addresses work. New key: delete secret.txt or use --new-key)')
    print('\nRunning. Status every 10 s; Ctrl+C to stop.\n')
    try:
        while True:
            time.sleep(10)
            parts = []
            for name in a.servers:
                s = SERVERS[name]
                with s.lock:
                    ages = [time.time() - v['t'] for v in s.state.values()]
                    nlog = len(s.log)
                live = [x for x in ages if x < 10]                 # cameras that sent in the last 10 s
                parts.append('%s: %d frames, %d cams now (%d seen since start), slowest live cam %.1fs ago'
                             % (name, nlog, len(live), len(ages), max(live) if live else -1))
            print(time.strftime('%H:%M:%S'), ' | '.join(parts), '' if a.no_firestore else '| firestore %s' % SLOT_STATS)
    except KeyboardInterrupt:
        print('stopped')


if __name__ == '__main__':
    main()
