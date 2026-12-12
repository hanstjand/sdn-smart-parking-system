#!/usr/bin/env python3
"""Start the Unity smart-parking demo on Hans's SDN network (Python 3.5, run with sudo).

Run AFTER parking_topo.py is up (terminal 1). In terminal 2:
    sudo python3 start_unity.py                 # ONOS at 172.17.0.5 (Setup ONOS Cluster)
    sudo python3 start_unity.py --onos 127.0.0.1 --mode static

It does, in order:
  1. checks ONOS and the 7 switches (parking_topo.py v3: 3 lots, 16 cameras, 4 servers, leaf-spine + ring)
  2. makes ONOS learn all 20 hosts (needs fwd briefly ON; sdn_router.py reads hosts only at start)
  3. turns ONOS fwd OFF and sets 1 s stats polling (as in Hans's README 8.2)
  4. starts sdn_router.py (--mode dynamic by default)      -> /tmp/router.out, /tmp/router.jsonl
  5. checks every camera host can reach its server
  6. starts image_receiver.py on srv1-srv4 (port 8080)     -> ./unity_rx/srv1 .. ./unity_rx/srv4
  7. starts unity_relay.py (ports 5001-5016)                -> /tmp/unity_relay.out
then prints a live summary. Ctrl-C stops everything (router removes its flow rules).
"""
import argparse
import base64
import json
import os
import signal
import subprocess
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
N_CAMS = 16                                     # h1-h6 Lot 1, h7-h10 Lot 2, h11-h16 Lot 3
SERVERS = ['srv1', 'srv2', 'srv3', 'srv4']
SWITCHES = ['s%d' % n for n in range(1, 8)]     # s1-s3 lot switches, s4-s7 one per server
CAM_HOSTS = ['h%d' % i for i in range(1, N_CAMS + 1)]
HOSTS = CAM_HOSTS + SERVERS
IP = {'h%d' % i: '10.0.0.%d' % i for i in range(1, N_CAMS + 1)}
IP.update({'srv%d' % n: '10.0.0.%d' % (100 + n) for n in range(1, 5)})
# default server of every camera (same plan as parking_topo.py LOTS and unity_relay.py)
SERVER_OF = dict(zip(CAM_HOSTS, ['srv1'] * 3 + ['srv2'] * 3 +
                     ['srv1', 'srv2', 'srv3', 'srv4'] +
                     ['srv3'] * 3 + ['srv4'] * 3))
AUTH = 'Basic ' + base64.b64encode(b'onos:rocks').decode()
URL = None
PROCS = []


def say(msg):
    print('[%s] %s' % (time.strftime('%H:%M:%S'), msg))
    sys.stdout.flush()


def rest(method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(URL + path, data=data, method=method)
    req.add_header('Authorization', AUTH)
    if data is not None:
        req.add_header('Content-Type', 'application/json')
    raw = urllib.request.urlopen(req, timeout=5).read().decode()
    return json.loads(raw) if raw else None


def pid_of(host):
    out = subprocess.check_output(['pgrep', '-f', 'mininet:%s$' % host])
    return int(out.split()[0])


def in_host(host, cmd, **kw):
    return subprocess.call(['mnexec', '-a', str(pid_of(host))] + cmd, **kw)


def spawn_in_host(host, cmd, out):
    p = subprocess.Popen(['mnexec', '-a', str(pid_of(host))] + cmd,
                         stdout=open(out, 'w'), stderr=subprocess.STDOUT, preexec_fn=os.setsid)
    PROCS.append((host + ' receiver', p))
    return p


def spawn(name, cmd, out):
    p = subprocess.Popen(cmd, stdout=open(out, 'w'), stderr=subprocess.STDOUT, preexec_fn=os.setsid)
    PROCS.append((name, p))
    return p


def ping(src, dst, count=1):
    return in_host(src, ['ping', '-c', str(count), '-W', '1', IP[dst]],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) == 0


def known_hosts():
    return {h['ipAddresses'][0] for h in rest('GET', 'hosts')['hosts'] if h.get('ipAddresses')}


def fwd(on):
    path = 'applications/org.onosproject.fwd/active'
    try:
        rest('POST' if on else 'DELETE', path)
    except Exception:
        pass


def local_node_id(onos_ip):
    nodes = rest('GET', 'cluster').get('nodes', [])
    for n in nodes:
        if n.get('ip') == onos_ip:
            return n['id'], nodes
    return None, nodes


def ensure_master(onos_ip):
    """Make the ONOS node the switches are connected to (onos_ip) MASTER of s1-s7."""
    try:
        nid, nodes = local_node_id(onos_ip)
    except Exception as e:
        say('    could not read ONOS cluster (%s); assuming single node' % e)
        return
    if len(nodes) <= 1:
        return
    say('    cluster nodes: %s' % ', '.join('%s %s %s' % (n['id'], n.get('ip'), n.get('status')) for n in nodes))
    if nid is None:
        fail('no ONOS cluster node has IP %s; cannot fix switch mastership' % onos_ip)
    devs = sorted(d['id'] for d in rest('GET', 'devices')['devices'])
    for d in devs:
        try:
            cur = rest('GET', 'mastership/%s/master' % d).get('nodeId')
        except Exception:
            cur = None
        if cur != nid:
            say('    %s master is %s -> setting %s (%s) as MASTER' % (d, cur, nid, onos_ip))
            try:
                rest('PUT', 'mastership', {'deviceId': d, 'nodeId': nid, 'role': 'MASTER'})
            except Exception as e:
                say('    warning: setting mastership for %s failed (%s)' % (d, e))
    time.sleep(3)
    bad = []
    for d in devs:
        try:
            cur = rest('GET', 'mastership/%s/master' % d).get('nodeId')
        except Exception:
            cur = None
        if cur != nid:
            bad.append('%s (master %s)' % (d, cur))
    if bad:
        fail('node %s is not master of %s. In the ONOS CLI run:\n'
             '  device-role <deviceId> %s master\nfor each, or use a single-node ONOS.'
             % (onos_ip, ', '.join(bad), nid))
    say('    %s (%s) is MASTER of all %d switches' % (nid, onos_ip, len(devs)))


def stop_all(*_):
    say('stopping ...')
    for name, p in reversed(PROCS):
        if p.poll() is None:
            try:
                os.killpg(p.pid, signal.SIGINT)     # router deletes its rules on SIGINT
            except OSError:
                pass
    time.sleep(2)
    for name, p in PROCS:
        if p.poll() is None:
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except OSError:
                pass
    say('stopped. ONOS fwd is still OFF; to use fwd again: '
        "curl -u onos:rocks -X POST %sapplications/org.onosproject.fwd/active" % URL)
    sys.exit(0)


def fail(msg):
    say('ERROR: ' + msg)
    stop_all()


def count_files(d):
    n = 0
    for _, _, files in os.walk(d):
        n += len(files)
    return n


def main():
    global URL
    ap = argparse.ArgumentParser()
    ap.add_argument('--onos', default='172.17.0.5', help='ONOS IP (REST :8181)')
    ap.add_argument('--mode', choices=['static', 'dynamic'], default='dynamic')
    ap.add_argument('--threshold', default='0.7')
    a = ap.parse_args()
    URL = 'http://%s:8181/onos/v1/' % a.onos
    if os.geteuid() != 0:
        sys.exit('run with sudo: sudo python3 start_unity.py')
    signal.signal(signal.SIGINT, stop_all)
    signal.signal(signal.SIGTERM, stop_all)
    rx_root = os.path.join(HERE, 'unity_rx')

    # 1. ONOS + switches + Mininet
    say('1/7 checking ONOS at %s and the Mininet topology' % URL)
    try:
        devs = [d for d in rest('GET', 'devices')['devices'] if d.get('available')]
    except Exception as e:
        sys.exit('cannot reach ONOS REST at %s (%s). Is ONOS running? Use --onos <ip>' % (URL, e))
    for h in HOSTS:
        try:
            pid_of(h)
        except subprocess.CalledProcessError:
            sys.exit('Mininet host %s not found. Start the topology first (terminal 1):\n'
                     '  sudo python parking_topo.py --ip %s' % (h, a.onos))
    if len(devs) < len(SWITCHES):
        sys.exit('ONOS sees %d available switches, expected %d (s1-s7). Is parking_topo.py v3 '
                 '(3 lots, one switch per server) running? Wait a few seconds and retry.' % (len(devs), len(SWITCHES)))
    say('    ONOS sees %d switches, Mininet hosts present' % len(devs))
    subprocess.call(['pkill', '-f', 'run_router.py'])
    subprocess.call(['pkill', '-f', 'sdn_router.py'])
    subprocess.call(['pkill', '-f', 'unity_relay.py'])
    subprocess.call(['pkill', '-f', 'image_receiver.py'])

    # 2. host discovery (router reads the host list once at start)
    say('2/7 letting ONOS discover the %d hosts' % len(HOSTS))
    want = set(IP.values())
    if not want <= known_hosts():
        fwd(True)
        time.sleep(2)
        for _ in range(3):
            for h in HOSTS:
                ping(h, SERVER_OF.get(h, 'h1'))
            if want <= known_hosts():
                break
            time.sleep(2)
    missing = want - known_hosts()
    if missing:
        fail('ONOS has not learned hosts %s. Check hostprovider app / switches.' % sorted(missing))
    say('    all %d hosts known to ONOS' % len(HOSTS))

    # 3. fwd off + 1 s statistics (README 8.2)
    # In a 3-node cluster only the MASTER node of a switch can program it. parking_topo.py
    # connects the switches to one node only, so that node must be master of s1-s7.
    ensure_master(a.onos)

    say('3/7 turning ONOS fwd OFF, stats polling 1 s')
    fwd(False)
    for comp, key in (('org.onosproject.provider.of.device.impl.OpenFlowDeviceProvider', 'portStatsPollFrequency'),
                      ('org.onosproject.provider.of.flow.impl.OpenFlowRuleProvider', 'flowPollFrequency')):
        try:
            rest('POST', 'configuration/' + comp, {key: 1})
        except Exception as e:
            say('    warning: could not set %s (%s)' % (key, e))
    time.sleep(3)

    # 4. routing app
    say('4/7 starting sdn_router.py --mode %s' % a.mode)
    spawn('router', [sys.executable, '-u', os.path.join(HERE, 'run_router.py'), '--onos', a.onos,
                     '--mode', a.mode, '--threshold', a.threshold, '--log', '/tmp/router.jsonl'],
          '/tmp/router.out')
    # wait until the router has installed its initial paths (slow on a 3-node cluster)
    t0 = time.time()
    while True:
        if PROCS[-1][1].poll() is not None:
            fail('router exited, see /tmp/router.out:\n' + open('/tmp/router.out').read()[-1500:])
        if 'installed shortest paths' in open('/tmp/router.out').read():
            break
        if time.time() - t0 > 300:
            fail('router has not installed its paths after 300 s; see /tmp/router.out:\n'
                 + open('/tmp/router.out').read()[-1500:])
        time.sleep(1)
    say('    router installed its paths after %.0f s' % (time.time() - t0))
    for line in open('/tmp/router.out').read().splitlines():
        if 'installed shortest paths' in line:
            say('    ' + line.strip()[:160])
    try:
        n = len(rest('GET', 'flows/application/org.amn.parking').get('flows', []))
        added = sum(1 for f in rest('GET', 'flows/application/org.amn.parking').get('flows', [])
                    if f.get('state') == 'ADDED')
        say('    ONOS holds %d router flow rules, %d in state ADDED' % (n, added))
    except Exception as e:
        say('    could not count router flows (%s)' % e)
    time.sleep(3)
    for sw in SWITCHES:
        try:
            out = subprocess.check_output(['ovs-ofctl', '-O', 'OpenFlow13', 'dump-flows', sw]).decode()
            n = sum(1 for l in out.splitlines() if 'priority=' in l)
            say('    %s has %d OpenFlow rules on the switch itself' % (sw, n))
        except Exception as e:
            say('    could not read rules on %s (%s)' % (sw, e))

    # 5. reachability through the router's rules
    say('5/7 checking each camera host reaches its server through sdn_router rules')
    bad = sorted(SERVER_OF)
    for attempt in range(5):
        bad = [h for h in bad if not ping(h, SERVER_OF[h], 2)]
        if not bad:
            break
        say('    attempt %d: no reply yet from %s, retrying' % (attempt + 1, ', '.join(bad)))
        time.sleep(3)
    if bad:
        say('    diagnostics saved to /tmp/unity_diag.txt')
        with open('/tmp/unity_diag.txt', 'w') as f:
            for h in ('h1', 'srv1'):
                f.write('=== %s ip/arp ===\n' % h)
                f.flush()
                in_host(h, ['sh', '-c', 'ip -4 addr; ip neigh'], stdout=f, stderr=subprocess.STDOUT)
            f.write('=== ONOS hosts ===\n%s\n' % json.dumps(rest('GET', 'hosts'), indent=1)[:3000])
            f.write('=== ONOS devices ===\n%s\n' % json.dumps(
                [(d['id'], d.get('available'), d.get('role')) for d in rest('GET', 'devices')['devices']]))
            f.write('\n=== s1 OpenFlow rules ===\n')
            f.flush()
            subprocess.call(['ovs-ofctl', '-O', 'OpenFlow13', 'dump-flows', 's1'], stdout=f, stderr=subprocess.STDOUT)
    if bad:
        fail('no route from %s (see /tmp/router.out)' % ', '.join(bad))
    say('    all %d cameras reach their server (Lot 1 h1-h6, Lot 2 h7-h10, Lot 3 h11-h16)' % len(SERVER_OF))

    # 6. receivers
    say('6/7 starting image receivers on %s (port 8080)' % ', '.join(SERVERS))
    for srv in SERVERS:
        spawn_in_host(srv, [sys.executable, '-u', os.path.join(HERE, 'image_receiver.py'), '--port', '8080',
                            '--name', srv, '--outdir', os.path.join(rx_root, srv),
                            '--backend-stale', '6',   # BACKEND: no GPU behind srv -> report down -> failover
                            '--log', '/tmp/rx_%s.jsonl' % srv], '/tmp/rx_%s.out' % srv)
    time.sleep(2)

    # 7. relay
    say('7/7 starting unity_relay.py (Unity ports 5001-%d)' % (5000 + N_CAMS))
    spawn('relay', [sys.executable, '-u', os.path.join(HERE, 'unity_relay.py'),
                    '--log', '/tmp/unity_relay.jsonl'], '/tmp/unity_relay.out')
    time.sleep(2)
    for name, p in PROCS:
        if p.poll() is not None:
            fail('%s exited early; check its /tmp/*.out log' % name)

    say('READY. Press Play in Unity. Frames are saved under %s/<srv>/<h1..h16>/' % rx_root)
    say('logs: /tmp/router.out (routing decisions), /tmp/unity_relay.out, /tmp/rx_srv1.out .. /tmp/rx_srv4.out')
    say('Demo: in mininet>  link s1 s4 down  (router detours s1-s5-s4)   link s4 srv1 down  (relay moves srv1 cameras)')
    say('Ctrl-C here stops everything.')
    while True:
        time.sleep(10)
        for name, p in PROCS:
            if p.poll() is not None:
                fail('%s stopped unexpectedly; check its /tmp/*.out log' % name)
        parts = []
        for srv in SERVERS:
            d = os.path.join(rx_root, srv)
            per = []
            if os.path.isdir(d):
                for h in sorted(os.listdir(d)):
                    per.append('%s:%d' % (h, count_files(os.path.join(d, h))))
            parts.append('%s [%s]' % (srv, ' '.join(per) or 'no frames yet'))
        say('frames received  ' + '   '.join(parts))


if __name__ == '__main__':
    main()
