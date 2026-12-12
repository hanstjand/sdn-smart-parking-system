#!/usr/bin/env python3
"""Server failover also when the GPU behind a server is offline (not only when the server is down in Mininet).

cloud_forwarder.py : every 2 s checks <url>/health; while it answers, touches /tmp/backend_<srv>.ok
image_receiver.py  : if /tmp/backend_<srv>.ok is missing or older than 6 s, answers uploads with
                     503 {"ok": false, "backend": "down"}  -> unity_relay.py counts a failed upload and,
                     after 2, moves the camera to a working server; it probes its own server every 15 s
                     and moves back once the GPU answers again.
start_unity.py     : starts the receivers with --backend-stale 6 (plain image_receiver.py runs, e.g. the
                     network experiments, keep the old behaviour: default 0 = no check)
Run once in the folder with the two files:  python3 patch_backend_health.py   (backups: *.bak_health)
"""
import os, shutil, sys

def patch(fn, pairs):
    s = open(fn).read()
    if 'BACKEND' in s:
        print(fn, 'already patched'); return
    shutil.copy(fn, fn + '.bak_health')
    for old, new in pairs:
        if s.count(old) != 1:
            sys.exit('%s: expected text not found once: %r' % (fn, old[:60]))
        s = s.replace(old, new)
    open(fn, 'w').write(s)
    print(fn, 'patched')

patch('cloud_forwarder.py', [
("""    cams = {}
    say('watching %s for camera folders""",
"""    # BACKEND health beacon: while the inference server answers /health, touch /tmp/backend_<srv>.ok
    # for every server folder in --rx. image_receiver.py reports the server down when it gets stale.
    import threading
    def backend_beacon():
        while True:
            try:
                r = urllib.request.Request(a.url + '/health', headers={'User-Agent': 'amn-parking-forwarder/1.0'})
                urllib.request.urlopen(r, timeout=3, context=ctx).read()
                for d in os.listdir(a.rx):
                    if d.startswith('srv'):
                        with open('/tmp/backend_%s.ok' % d, 'w') as f:
                            f.write('%.3f' % time.time())
            except Exception:
                pass
            time.sleep(2)
    threading.Thread(target=backend_beacon, daemon=True).start()

    cams = {}
    say('watching %s for camera folders"""),
])

patch('unity_relay.py', [
("""        self.stats = {'ok': 0, 'hash_mismatch': 0, 'error': 0, 'skipped': 0}""",
"""        self.stats = {'ok': 0, 'hash_mismatch': 0, 'error': 0, 'skipped': 0, 'backend_down': 0}  # BACKEND"""),
("""            rec['status'] = 'ok' if ans.get('sha256') == sha and ans.get('ok') else 'hash_mismatch'""",
"""            rec['status'] = ('backend_down' if ans.get('backend') == 'down' else  # BACKEND: GPU offline
                             'ok' if ans.get('sha256') == sha and ans.get('ok') else 'hash_mismatch')"""),
])

patch('image_receiver.py', [
("""        reply = json.dumps({'ok': ok, 'sha256': h, 'bytes': got}).encode()
        self.send_response(200 if ok else 422)""",
"""        # BACKEND: the GPU behind this server stopped answering -> tell the relay this server is down
        beacon = '/tmp/backend_%s.ok' % A.name
        backend_down = A.backend_stale > 0 and (not os.path.exists(beacon) or
                                                time.time() - os.path.getmtime(beacon) > A.backend_stale)
        if backend_down:
            reply = json.dumps({'ok': False, 'backend': 'down', 'sha256': h, 'bytes': got}).encode()
            self.send_response(503)
        else:
            reply = json.dumps({'ok': ok, 'sha256': h, 'bytes': got}).encode()
            self.send_response(200 if ok else 422)"""),
("""    ap.add_argument('--t0', type=float, default=0.0, help='epoch printed as t=0 (optional)')""",
"""    ap.add_argument('--t0', type=float, default=0.0, help='epoch printed as t=0 (optional)')
    ap.add_argument('--backend-stale', type=float, default=0.0,
                    help='seconds without a GPU health beacon (from cloud_forwarder.py) before this server '
                         'reports itself down; no forwarder running = down. 0 = never check')"""),
])

patch('start_unity.py', [
("""                            '--name', srv, '--outdir', os.path.join(rx_root, srv),""",
"""                            '--name', srv, '--outdir', os.path.join(rx_root, srv),
                            '--backend-stale', '6',   # BACKEND: no GPU behind srv -> report down -> failover""",
),
])
