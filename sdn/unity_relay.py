#!/usr/bin/env python3
"""Unity -> Mininet camera relay for Hans's parking topology (Python 3.5, run as root).

Unity's CameraStreamer.cs sends each slot camera to the VM on its own TCP port.
This relay hands every camera to its own Mininet camera host, and that host
uploads the frames to its inference server over HTTP, exactly like
experiments/scripts/camera_sender.py (POST /upload, X-Camera/X-Seq/X-Frame/X-SHA256,
one new TCP connection per image). So the images really travel
h_i -> lot switch s1/s2/s3 -> server switch s4-s7 -> srv, routed by sdn_router.py.

  Lot 1  Unity CAM-A1 .. CAM-C2   --5001..5006--> h1..h6   (h1-h3 -> srv1, h4-h6 -> srv2)
  Lot 2  Unity Lot2 A1 .. Lot2 B2 --5007..5010--> h7..h10  (h7 -> srv1, h8 -> srv2, h9 -> srv3, h10 -> srv4)
  Lot 3  Unity Lot3 A1 .. Lot3 C2 --5011..5016--> h11..h16 (h11-h13 -> srv3, h14-h16 -> srv4)
  servers srv1..srv4 = 10.0.0.101..104, port 8080 (sdn/parking_topo.py v2: 3 lots, 4 servers)

Server failover (rule 3 of the topology): if a camera cannot upload to its own
server --fail-after times in a row (no path left, server or its switch down), it
moves to the reachable server with the fewest cameras, and every --probe-every
seconds tries its own server again; once that works it moves back. A broken link
is NOT a reason to move: the SDN router finds a detour within ~0.1 s, so uploads
keep working and the camera stays on its own server.

Like a live camera it never queues old frames: if an upload is still running
when Unity delivers newer frames, only the newest is uploaded next and the
others are counted as `skipped`.

Unity wire format per frame: [4-byte big-endian length N][1-byte name length L][name][JPEG]

    sudo python3 unity_relay.py --log /tmp/unity_relay.jsonl
"""
import argparse
import ctypes
import hashlib
import http.client
import json
import os
import socket
import struct
import subprocess
import sys
import threading
import time

CLONE_NEWNET = 0x40000000
libc = ctypes.CDLL('libc.so.6', use_errno=True)

# Default server of every camera host, h1..h16 (same plan as sdn/parking_topo.py LOTS)
SERVER_OF = (['srv1'] * 3 + ['srv2'] * 3 +            # Lot 1: h1-h6
             ['srv1', 'srv2', 'srv3', 'srv4'] +       # Lot 2: h7-h10
             ['srv3'] * 3 + ['srv4'] * 3)             # Lot 3: h11-h16
SERVER_IP = {'srv%d' % n: '10.0.0.%d' % (100 + n) for n in range(1, 5)}
SERVER_NAME = {ip: name for name, ip in SERVER_IP.items()}
# (mininet host, server ip) in Unity camera order (CameraStreamer: Lot 1, Lot 2, Lot 3)
CAMS = [('h%d' % (i + 1), SERVER_IP[srv]) for i, srv in enumerate(SERVER_OF)]
PRINT_LOCK = threading.Lock()
LOG = None
LOAD_LOCK = threading.Lock()
LOAD = {ip: 0 for ip in SERVER_IP.values()}    # server ip -> cameras currently sending to it
DOWN = {}                                       # server ip -> time it was last found unreachable
UP = {}                                         # REBALANCE: server ip -> time of its last good upload
OPT = None                                      # parsed command-line options


def say(msg):
    with PRINT_LOCK:
        print('[%s] %s' % (time.strftime('%H:%M:%S'), msg))
        sys.stdout.flush()


def write_log(rec):
    if LOG:
        with PRINT_LOCK:
            LOG.write(json.dumps(rec) + '\n')
            LOG.flush()


def host_pid(name):
    """PID of the Mininet host shell ('bash ... mininet:h1')."""
    out = subprocess.check_output(['pgrep', '-f', 'mininet:%s$' % name])
    return int(out.split()[0])


def enter_netns(host):
    """Move the CALLING THREAD into the network namespace of a Mininet host."""
    fd = os.open('/proc/%d/ns/net' % host_pid(host), os.O_RDONLY)
    try:
        if libc.setns(fd, CLONE_NEWNET) != 0:
            err = ctypes.get_errno()
            raise OSError(err, 'setns(%s): %s' % (host, os.strerror(err)))
    finally:
        os.close(fd)


def recv_exact(sock, n):
    buf = b''
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise ConnectionError('Unity closed the connection')
        buf += chunk
    return buf


class Camera(object):
    """One Unity camera <-> one Mininet host <-> one inference server."""

    def __init__(self, index, host, server, port, timeout):
        self.index, self.host, self.server = index, host, server
        self.primary = server         # the camera's own (default) server
        self.fails = 0                # consecutive failed uploads to self.server
        self.next_probe = 0.0         # when to try the own server again while moved
        with LOAD_LOCK:
            LOAD[server] += 1
        self.port, self.timeout = port, timeout
        self.unity_name = None
        self.latest = None            # newest frame not yet uploaded: (bytes, t_received)
        self.cv = threading.Condition()
        self.seq = int(time.time() * 100)   # keeps growing across relay restarts, so forwarders never skip new frames
        self.stats = {'ok': 0, 'hash_mismatch': 0, 'error': 0, 'skipped': 0, 'backend_down': 0}  # BACKEND
        self.lat_sum = 0.0

    # -------------------------------------------------- Unity side (main namespace)
    def listen(self, lsock):
        while True:
            conn, addr = lsock.accept()
            conn.settimeout(20)   # a dead Unity connection (e.g. after the VM slept) must not block this port forever
            say('%s: Unity camera connected from %s:%d (port %d)' % (self.host, addr[0], addr[1], self.port))
            try:
                while True:
                    (length,) = struct.unpack('!I', recv_exact(conn, 4))
                    payload = recv_exact(conn, length)
                    name_len = payload[0] if isinstance(payload[0], int) else ord(payload[0])
                    name = payload[1:1 + name_len].decode('utf-8', 'replace')
                    jpg = payload[1 + name_len:]
                    if self.unity_name != name:
                        self.unity_name = name
                        say('%s: carries Unity camera "%s" -> %s (%s)'
                            % (self.host, name, SERVER_NAME[self.server], self.server))
                    with self.cv:
                        if self.latest is not None:
                            self.stats['skipped'] += 1      # older frame replaced before upload
                        self.latest = (jpg, time.time())
                        self.cv.notify()
            except (ConnectionError, OSError) as e:
                say('%s: Unity connection ended (%s); waiting for reconnect' % (self.host, e))
            finally:
                conn.close()

    # -------------------------------------------------- network side (inside h_i)
    def upload_loop(self):
        enter_netns(self.host)        # every socket this thread opens now belongs to h_i
        say('%s: uploader ready inside Mininet host %s -> http://%s:8080/upload'
            % (self.host, self.host, self.server))
        while True:
            with self.cv:
                while self.latest is None:
                    self.cv.wait()
                jpg, t_rx = self.latest
                self.latest = None
            self.upload(jpg, t_rx)

    # -------------------------------------------------- server choice (failover)
    def upload(self, jpg, t_rx):
        now = time.time()
        if OPT.failover and self.server != self.primary and now >= self.next_probe:
            self.next_probe = now + OPT.probe_every          # moved away: try own server again
            if self.send(jpg, t_rx, self.primary):
                self.move(self.primary, 'own server reachable again')
                return
            if self.rebalance(jpg, t_rx):                     # REBALANCE
                return
        if self.send(jpg, t_rx, self.server):
            self.fails = 0
            return
        self.fails += 1
        if OPT.failover and self.fails >= OPT.fail_after:
            with LOAD_LOCK:
                DOWN[self.server] = time.time()
            new = self.pick_server()
            if new:
                self.move(new, '%s unreachable after %d tries' % (SERVER_NAME[self.server], self.fails))
            else:
                self.fails = 0
                say('%s: no reachable server left, keeps trying %s' % (self.host, SERVER_NAME[self.server]))

    def pick_server(self):
        """Reachable server with the fewest cameras (own server first on a tie)."""
        now = time.time()
        with LOAD_LOCK:
            ok = [ip for ip in sorted(LOAD) if ip != self.server
                  and now - DOWN.get(ip, 0) > OPT.probe_every]
            if not ok:
                return None
            return min(ok, key=lambda ip: (LOAD[ip], ip != self.primary, ip))

    def rebalance(self, jpg, t_rx):
        """REBALANCE: while moved, go to a live server with >= 2 fewer cameras."""
        now = time.time()
        with LOAD_LOCK:
            live = [ip for ip in sorted(LOAD) if ip != self.server
                    and now - UP.get(ip, 0) < OPT.probe_every
                    and now - DOWN.get(ip, 0) > OPT.probe_every]
            if not live:
                return False
            best = min(live, key=lambda ip: (LOAD[ip], ip))
            if LOAD[best] > LOAD[self.server] - 2:
                return False
            before = (LOAD[self.server], LOAD[best])
            LOAD[self.server] -= 1               # reserve now, so two cameras never both
            LOAD[best] += 1                      # move for the same imbalance
        if self.send(jpg, t_rx, best):
            self.move(best, 'rebalance: %s had %d cameras, %s had %d'
                      % (SERVER_NAME[self.server], before[0], SERVER_NAME[best], before[1]),
                      counted=True)
            return True
        with LOAD_LOCK:                          # could not reach it after all: undo
            LOAD[self.server] += 1
            LOAD[best] -= 1
            DOWN[best] = time.time()
        return False

    def move(self, new, why, counted=False):
        old = self.server
        with LOAD_LOCK:
            if not counted:
                LOAD[old] -= 1
                LOAD[new] += 1
        self.server, self.fails = new, 0
        self.next_probe = time.time() + OPT.probe_every
        event = 'BACK' if new == self.primary else 'REBALANCE' if why.startswith('rebalance') else 'FAILOVER'
        say('%s %s (%s): %s -> %s (%s)' % (event, self.host, self.unity_name or '?',
                                         SERVER_NAME[old], SERVER_NAME[new], why))
        write_log({'event': event.lower(), 'cam': self.host, 'unity_cam': self.unity_name,
                   'from': SERVER_NAME[old], 'to': SERVER_NAME[new], 'why': why, 't': time.time()})

    def send(self, jpg, t_rx, server):
        """Upload one frame to `server`; True if it arrived intact."""
        sha = hashlib.sha256(jpg).hexdigest()
        cam = self.unity_name or ('cam%d' % (self.index + 1))
        frame = '%s.jpg' % cam.replace(' ', '_')
        rec = {'cam': self.host, 'unity_cam': cam, 'server': SERVER_NAME[server],
               'own_server': SERVER_NAME[self.primary],
               'seq': self.seq, 'frame': frame, 'bytes': len(jpg), 't_unity_rx': t_rx}
        t1 = time.time()
        try:
            conn = http.client.HTTPConnection(server, 8080, timeout=OPT.connect_timeout)
            conn.connect()
            conn.sock.settimeout(self.timeout)
            rec['t_connected'] = time.time()
            conn.request('POST', '/upload', body=jpg, headers={
                'Content-Type': 'image/jpeg', 'X-Camera': self.host, 'X-Seq': str(self.seq),
                'X-Frame': frame, 'X-SHA256': sha, 'Connection': 'close'})
            resp = conn.getresponse()
            ans = json.loads(resp.read().decode())
            conn.close()
            rec['http_status'] = resp.status
            rec['status'] = ('backend_down' if ans.get('backend') == 'down' else  # BACKEND: GPU offline
                             'ok' if ans.get('sha256') == sha and ans.get('ok') else 'hash_mismatch')
        except Exception as e:
            rec['status'], rec['err'] = 'error', '%s: %s' % (type(e).__name__, e)
        t2 = time.time()
        rec.update({'t_start': t1, 't_end': t2, 'latency': t2 - t1,
                    'mbps': len(jpg) * 8 / max(t2 - t1, 1e-6) / 1e6})
        self.stats[rec['status']] += 1
        if rec['status'] == 'ok':
            UP[server] = t2                      # REBALANCE: this server is alive
            self.lat_sum += rec['latency']
        elif self.fails == 0 or self.stats['error'] % 20 == 0:
            say('%s: upload seq %d to %s %s %s' % (self.host, self.seq, SERVER_NAME[server],
                                                rec['status'].upper(), rec.get('err', '')))
        write_log(rec)
        self.seq += 1
        return rec['status'] == 'ok'


def main():
    global LOG, OPT
    ap = argparse.ArgumentParser(description='Unity -> Mininet camera relay')
    ap.add_argument('--base-port', type=int, default=5001, help='Unity camera 1 port (default 5001)')
    ap.add_argument('--cameras', type=int, default=len(CAMS),
                    help='number of cameras h1..hN (default %d; 6 = Lot 1 only)' % len(CAMS))
    ap.add_argument('--timeout', type=float, default=10, help='HTTP upload timeout, s')
    ap.add_argument('--log', default='/tmp/unity_relay.jsonl', help='JSON-lines per upload')
    ap.add_argument('--report', type=float, default=10, help='summary every N seconds (0 = off)')
    ap.add_argument('--no-failover', dest='failover', action='store_false',
                    help='never move a camera to another server')
    ap.add_argument('--fail-after', type=int, default=2,
                    help='failed uploads in a row before moving to another server (default 2)')
    ap.add_argument('--probe-every', type=float, default=15,
                    help='seconds between retries of the own server while moved (default 15)')
    ap.add_argument('--connect-timeout', type=float, default=3,
                    help='TCP connect timeout, s (default 3): how fast a dead server is noticed')
    a = ap.parse_args()
    OPT = a

    if os.geteuid() != 0:
        sys.exit('unity_relay.py must run as root (sudo): it enters the Mininet host namespaces')
    del CAMS[a.cameras:]
    for h, _ in CAMS:
        try:
            host_pid(h)
        except subprocess.CalledProcessError:
            sys.exit('Mininet host %s not found - is parking_topo.py running?' % h)
    LOG = open(a.log, 'a') if a.log else None

    cams = []
    for i, (h, srv) in enumerate(CAMS):
        cam = Camera(i, h, srv, a.base_port + i, a.timeout)
        lsock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)   # main namespace: Unity reaches it
        lsock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        lsock.bind(('0.0.0.0', cam.port))
        lsock.listen(1)
        for target, args in ((cam.listen, (lsock,)), (cam.upload_loop, ())):
            t = threading.Thread(target=target, args=args)
            t.daemon = True
            t.start()
        cams.append(cam)
        say('port %d -> %s -> %s (%s)' % (cam.port, h, SERVER_NAME[srv], srv))
    say('relay ready: press Play in Unity')

    try:
        while True:
            time.sleep(a.report if a.report > 0 else 3600)
            if a.report > 0:
                parts = []
                for c in cams:
                    ok = c.stats['ok']
                    parts.append('%s%s %d ok%s%s%s' % (
                        c.host, '' if c.server == c.primary else '->' + SERVER_NAME[c.server], ok,
                        ' (%.2fs)' % (c.lat_sum / ok) if ok else '',
                        ' %d err' % c.stats['error'] if c.stats['error'] else '',
                        ' %d skip' % c.stats['skipped'] if c.stats['skipped'] else ''))
                say('uploads: ' + ' | '.join(parts))
    except KeyboardInterrupt:
        say('relay stopped')


if __name__ == '__main__':
    main()
