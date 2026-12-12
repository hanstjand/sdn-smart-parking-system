#!/usr/bin/env python3
"""Forward the frames received by srv1..srv4 to the cloud inference server (Kaggle / Colab).

srv1/srv2 are Mininet hosts without an Internet route, so this forwarder runs in the
VM's main namespace (it has Internet via the VirtualBox NAT adapter) and acts as the
servers' uplink to the cloud:

  Unity -> h1..h16 -> SDN (sdn_router) -> srv1..srv4 --(saved frames)--> cloud_forwarder --HTTPS--> cloud YOLO11n

Run one forwarder per server with --rx pointing at a folder that holds only that server's
folder (e.g. ~/rx_srv3 containing the link srv3 -> <repo>/sdn/unity_rx/srv3). Every srv*
folder found under --rx is forwarded.
                                                                            <-- cars per camera --

For every camera it sends only the NEWEST received frame (live-camera semantics), so the
results stay current even if the cloud round trip is slower than the camera rate.

    python3 cloud_forwarder.py https://xxxx.trycloudflare.com
    python3 cloud_forwarder.py https://xxxx.trycloudflare.com --insecure   # if the old VM rejects the HTTPS certificate

Outputs:
  /tmp/cloud_results.jsonl            one line per inference (camera, server, cars, rtt, infer_ms)
  ./cloud_results/latest.json         newest result per camera (for later use, e.g. an app)
Python 3.5 compatible (Ubuntu 16.04 VM).
"""
import argparse
import json
import os
import ssl
import sys
import threading
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
PRINT_LOCK = threading.Lock()
LOG = None
LATEST = {}


def say(msg):
    with PRINT_LOCK:
        print('[%s] %s' % (time.strftime('%H:%M:%S'), msg))
        sys.stdout.flush()


def newest_frame(cam_dir):
    """(seq, path) of the newest complete JPEG in a camera folder, or (None, None)."""
    best = []
    try:
        for e in os.scandir(cam_dir):
            name = e.name
            if not name.endswith('.jpg'):
                continue
            head = name.split('_', 1)[0]
            if head.isdigit():
                best.append((int(head), e.path))
    except OSError:
        return None, None
    best.sort(reverse=True)
    for seq, path in best[:3]:            # newest file may still be being written
        try:
            with open(path, 'rb') as f:
                data = f.read()
        except OSError:
            continue
        if len(data) > 4 and data[-2:] == b'\xff\xd9':
            return seq, path
    return None, None


class Camera(threading.Thread):
    def __init__(self, server, host, cam_dir, a, ctx):
        threading.Thread.__init__(self)
        self.daemon = True
        self.server, self.host, self.dir, self.a, self.ctx = server, host, cam_dir, a, ctx
        self.last_seq = 0                  # skip seq 0: first Unity frame can be half-black
        self.ok = self.err = 0
        self.rtt_sum = 0.0
        self.last = None

    def run(self):
        min_gap = 1.0 / self.a.max_fps if self.a.max_fps > 0 else 0
        while True:
            seq, path = newest_frame(self.dir)
            if seq is None or seq <= self.last_seq:
                time.sleep(0.05)
                continue
            self.last_seq = seq
            t_start = time.time()
            self.send(seq, path)
            spent = time.time() - t_start
            if spent < min_gap:
                time.sleep(min_gap - spent)

    def send(self, seq, path):
        with open(path, 'rb') as f:
            jpg = f.read()
        unity_cam = os.path.basename(path)[:-4].split('_', 1)[1] if '_' in os.path.basename(path) else self.host
        req = urllib.request.Request(self.a.url + '/infer', data=jpg, method='POST', headers={
            'Content-Type': 'image/jpeg', 'User-Agent': 'amn-parking-forwarder/1.0',
            'X-Camera': unity_cam, 'X-Server': self.server, 'X-Host': self.host,
            'X-Seq': str(seq), 'X-Sent-At': '%.3f' % time.time()})
        t1 = time.time()
        rec = {'camera': unity_cam, 'server': self.server, 'host': self.host, 'seq': seq,
               'bytes': len(jpg), 't_send': t1}
        try:
            raw = urllib.request.urlopen(req, timeout=self.a.timeout, context=self.ctx).read()
            res = json.loads(raw.decode())
            rec.update({'status': 'ok', 'count': res.get('count'), 'cars': res.get('cars'),
                        'infer_ms': res.get('infer_ms'), 'device': res.get('device')})
            self.ok += 1
        except ssl.SSLError as e:
            rec.update({'status': 'error', 'err': 'SSL: %s' % e})
            self.err += 1
            say('%s: HTTPS certificate problem (%s). Retry with --insecure' % (unity_cam, e))
        except urllib.error.HTTPError as e:
            rec.update({'status': 'error', 'err': 'HTTP %d' % e.code})
            self.err += 1
        except Exception as e:
            rec.update({'status': 'error', 'err': '%s: %s' % (type(e).__name__, e)})
            self.err += 1
        rec['rtt'] = round(time.time() - t1, 3)
        if rec['status'] == 'ok':
            self.rtt_sum += rec['rtt']
            self.last = rec
            with PRINT_LOCK:
                LATEST[unity_cam] = {k: rec[k] for k in ('server', 'host', 'seq', 'count', 'cars', 'rtt', 'infer_ms')}
                LATEST[unity_cam]['time'] = time.strftime('%Y-%m-%d %H:%M:%S')
        elif self.err <= 3 or self.err % 20 == 0:
            say('%s: %s' % (unity_cam, rec.get('err')))
        if LOG:
            with PRINT_LOCK:
                LOG.write(json.dumps(rec) + '\n')
                LOG.flush()


def main():
    global LOG
    ap = argparse.ArgumentParser(description='Forward srv1..srv4 frames to the cloud inference server')
    ap.add_argument('url', help='Colab public URL, e.g. https://xxxx.trycloudflare.com')
    ap.add_argument('--rx', default=os.path.join(HERE, 'unity_rx'), help='receiver output folder')
    ap.add_argument('--insecure', action='store_true', help='do not verify the HTTPS certificate')
    ap.add_argument('--timeout', type=float, default=15)
    ap.add_argument('--max-fps', type=float, default=0, help='max frames/s per camera to the cloud (0 = no cap)')
    ap.add_argument('--log', default='/tmp/cloud_results.jsonl')
    ap.add_argument('--report', type=float, default=5, help='summary every N seconds')
    a = ap.parse_args()
    a.url = a.url.rstrip('/')

    ctx = ssl.create_default_context()
    if a.insecure:
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
    LOG = open(a.log, 'a') if a.log else None
    out_dir = os.path.join(HERE, 'cloud_results')
    if not os.path.isdir(out_dir):
        os.makedirs(out_dir)

    # health check
    try:
        req = urllib.request.Request(a.url + '/health', headers={'User-Agent': 'amn-parking-forwarder/1.0'})
        h = json.loads(urllib.request.urlopen(req, timeout=20, context=ctx).read().decode())
        say('cloud inference server OK: %s' % json.dumps(h))
    except ssl.SSLError as e:
        sys.exit('HTTPS certificate problem: %s\nRun again with --insecure' % e)
    except Exception as e:
        sys.exit('cannot reach %s/health (%s). Is the Colab cell running and the URL correct?' % (a.url, e))

    # BACKEND health beacon: while the inference server answers /health, touch /tmp/backend_<srv>.ok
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
    say('watching %s for camera folders (<srv>/<h1..h16>) ...' % a.rx)
    try:
        while True:
            try:
                servers = sorted(d for d in os.listdir(a.rx) if d.startswith('srv'))
            except OSError:
                servers = []
            for srv in servers:
                sdir = os.path.join(a.rx, srv)
                if not os.path.isdir(sdir):
                    continue
                for host in sorted(os.listdir(sdir)):
                    hdir = os.path.join(sdir, host)
                    if os.path.isdir(hdir) and hdir not in cams:
                        c = Camera(srv, host, hdir, a, ctx)
                        c.start()
                        cams[hdir] = c
                        say('forwarding %s/%s -> %s/infer' % (srv, host, a.url))
            time.sleep(a.report)
            parts = []
            for c in sorted(cams.values(), key=lambda c: c.host):
                if c.last:
                    parts.append('%s %s: %s cars (rtt %.2fs, %d ok%s)' % (
                        c.server, c.last['camera'].rsplit('_', 1)[0], c.last['count'], c.rtt_sum / max(c.ok, 1),
                        c.ok, ', %d err' % c.err if c.err else ''))
                elif c.err:
                    parts.append('%s %s: %d errors' % (c.server, c.host, c.err))
            if parts:
                say(' | '.join(parts))
            with PRINT_LOCK:
                snap = dict(LATEST)
            with open(os.path.join(out_dir, 'latest.json'), 'w') as f:
                json.dump(snap, f, indent=1)
    except KeyboardInterrupt:
        say('forwarder stopped')


if __name__ == '__main__':
    main()
