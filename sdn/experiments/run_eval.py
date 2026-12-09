#!/usr/bin/env python3
"""SDN evaluation: static vs dynamic routing in three scenarios (Python 3.5, run with sudo).

Run while parking_topo.py is up with its default links (terminal 1). In terminal 2:
    cd ~/sdn-smart-parking-system/sdn
    sudo python3 experiments/run_eval.py --onos 127.0.0.1                 # 5 reps, ~35 min
    sudo python3 experiments/run_eval.py --reps 1 --scenarios normal      # smoke test, ~4 min
Do not run start_unity.py at the same time (this script stops it).

It tests the SDN design only: everything is measured host to host inside Mininet, camera
host h1 -> its server host srv1 (shortest path s1 -> s4). No Unity, Kaggle or Firebase.
  normal      no extra traffic
  congestion  the other two srv1 cameras of Lot 1, h2 and h3, each send UDP at --bg-mbps
              (default 6): 12 Mbps offered to the 10 Mbps link s1-s4
  linkfail    h1 pings srv1 every 10 ms; link s1-s4 is cut 3 s in, then restored
Metrics (normal and congestion):
  rtt_ms      latency: ping RTT h1 -> srv1, 5 pings/s for 20 s
  loss_pct    packet loss: share of those pings without a reply
  tcp_mbps    throughput: TCP iperf h1 -> srv1 for 15 s
  bg_loss_pct congestion only: UDP loss of the two background flows
  react_s     congestion only: seconds from the start of the background traffic to the
              router's first congestion-driven move (None in static mode)
Metrics (linkfail):
  recovery_ms longest gap between ping replies once the link is cut (None = never recovered)
  detect_ms / reroute_ms  when the router logged LINK DOWN / its failover MOVE, after the cut.
              In dynamic mode the router logs LINK DOWN only after it installed the failover,
              so the detection delay is the static-mode detect_ms.
Every run:
  link_flaps  links ONOS dropped although nobody cut them (linkfail: the deliberate cut is
              not counted). ONOS learns links from LLDP probes, which wait in the same queue
              as the data, so a saturated link can lose its probes and vanish for a moment.
  moves       routing changes the router made (failover moves count one per host pair)
Every run waits until ONOS has shown all 16 core links for --stable-secs, then starts a
fresh router (run_router.py --mode static|dynamic); a router that starts while a link is
missing is restarted. So each repetition begins on the shortest paths, untouched by the
previous run. Output: experiments/results/<date-time>/ with raw files per run and
runs.jsonl (one line per run).
"""
import argparse
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
SDN = os.path.dirname(HERE)
sys.path.insert(0, SDN)
import start_unity as su  # noqa: E402  (rest, pid_of, ping, known_hosts, fwd, ensure_master)

IP = su.IP
MAC = {'h%d' % i: '00:00:00:00:00:%02x' % i for i in range(1, 17)}
MAC.update({'srv%d' % n: '00:00:00:00:01:%02x' % n for n in range(1, 5)})
SRC, DST, BG = 'h1', 'srv1', ['h2', 'h3']
CUT = [('s1', 7), ('s4', 2)]          # link s1-s4 = s1 port 7 <-> s4 port 2 (parking_topo.py)
CORE_LINKS = 16                       # 12 lot-server links + 4 ring links
PING_RE = re.compile(r'\[(\d+\.\d+)\][^\n]*icmp_seq=(\d+)[^\n]*time=([\d.]+) ms')
SUM_RE = re.compile(r'(\d+) packets transmitted, (\d+) received')
PROCS = []
A = None
say = su.say


class Abort(Exception):
    pass


def abort(msg):
    raise Abort(msg)


# ------------------------------------------------------------------ processes
def mx(host):
    return ['mnexec', '-a', str(su.pid_of(host))]


def run_in(host, cmd, timeout):
    """Run cmd inside a Mininet host, return its output (stdout + stderr) as text."""
    p = subprocess.Popen(mx(host) + cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         preexec_fn=os.setsid)
    try:
        out, _ = p.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        os.killpg(p.pid, signal.SIGKILL)
        out, _ = p.communicate()
    return out.decode('utf-8', 'replace')


def spawn(cmd, out_path):
    p = subprocess.Popen(cmd, stdout=open(out_path, 'w'), stderr=subprocess.STDOUT,
                         preexec_fn=os.setsid)
    PROCS.append(p)
    return p


def stop(p, sig=signal.SIGINT, wait=10):
    if p.poll() is None:
        try:
            os.killpg(p.pid, sig)
        except OSError:
            pass
        try:
            p.wait(timeout=wait)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except OSError:
                pass
            p.wait()
    if p in PROCS:
        PROCS.remove(p)


def save(path, text):
    with open(path, 'w') as f:
        f.write(text)


# ------------------------------------------------------------------ network
def core_links():
    links = su.rest('GET', 'links')['links']
    return len([l for l in links if l.get('state', 'ACTIVE') == 'ACTIVE']) // 2


def wait_links(n, timeout):
    t0 = time.time()
    while time.time() - t0 < timeout:
        if core_links() == n:
            return True
        time.sleep(0.5)
    return False


def wait_stable(n, secs, timeout):
    """True once ONOS has shown all n core links without a gap for `secs` seconds.
    A link that lost its LLDP probes during the previous run (saturated queue) is still
    listed for a while, then dropped and re-learned (ONOS defaults: a probe every 3 s,
    a link dropped after 10 s without one); waiting longer than that lets it settle."""
    t0 = time.time()
    since = None
    while time.time() - t0 < timeout:
        if core_links() == n:
            since = since or time.time()
            if time.time() - since >= secs:
                return True
        else:
            since = None
        time.sleep(0.5)
    return False


def set_link(state):
    for sw, port in CUT:
        subprocess.check_call(['ip', 'link', 'set', '%s-eth%d' % (sw, port), state])


def start_router(mode, d):
    """Start a fresh router once the core links are stable. If it saw only part of the
    links at start, or ONOS dropped one during its first seconds, its shortest paths may
    avoid that link: stop it and start again (up to 3 attempts)."""
    out, log = os.path.join(d, 'router.out'), os.path.join(d, 'router.jsonl')
    for attempt in range(1, 4):
        if not wait_stable(CORE_LINKS, A.stable_secs, 120):
            abort('ONOS core links not stable for %.0f s (sees %d of %d)'
                  % (A.stable_secs, core_links(), CORE_LINKS))
        if os.path.exists(log):
            os.remove(log)
        p = spawn([sys.executable, '-u', os.path.join(SDN, 'run_router.py'), '--onos', A.onos,
                   '--mode', mode, '--log', log], out)
        t0 = time.time()
        while 'installed shortest paths' not in open(out).read():
            if p.poll() is not None:
                abort('router exited, see %s' % out)
            if time.time() - t0 > 300:
                abort('router did not install its paths within 300 s, see %s' % out)
            time.sleep(0.5)
        time.sleep(3)                               # let the rules reach the switches
        all_links = '(%d links' % (2 * CORE_LINKS) in open(out).read()
        dropped = [e for e in router_events(d) if e.get('event') == 'link_down']
        if all_links and not dropped:
            break
        say('    router started while ONOS was missing a link; restarting it (attempt %d)' % attempt)
        stop(p, wait=15)
    else:
        abort('router kept starting while ONOS was missing a link, see %s' % out)
    for _ in range(10):
        if su.ping(SRC, DST, 1):
            return p
        time.sleep(1)
    abort('h1 cannot reach srv1 through the router rules, see %s' % out)


# ------------------------------------------------------------------ measurements
def mean(xs):
    return sum(xs) / len(xs) if xs else None


def percentile(xs, q):
    if not xs:
        return None
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(round(q / 100.0 * (len(xs) - 1))))]


def parse_ping(text):
    replies = sorted((float(t), int(s), float(r)) for t, s, r in PING_RE.findall(text))
    m = SUM_RE.search(text)
    sent = int(m.group(1)) if m else None
    recv = int(m.group(2)) if m else len(replies)
    return replies, sent, recv


def ping_test(d, tag):
    txt = run_in(SRC, ['ping', '-D', '-n', '-i', '0.2', '-c', str(A.pings), IP[DST]],
                 timeout=A.pings * 0.2 + 30)
    save(os.path.join(d, tag + '_ping.txt'), txt)
    replies, sent, recv = parse_ping(txt)
    rtts = [r for _, _, r in replies]
    return {'rtt_ms': mean(rtts), 'rtt_p95_ms': percentile(rtts, 95),
            'loss_pct': 100.0 * (sent - recv) / sent if sent else None}


def iperf_rows(text, min_fields):
    return [l.split(',') for l in text.splitlines() if l.count(',') >= min_fields - 1]


def tcp_test(d, tag):
    srv = spawn(mx(DST) + ['iperf', '-s', '-p', '5202'], os.path.join(d, tag + '_tcp_server.txt'))
    time.sleep(1)
    txt = run_in(SRC, ['iperf', '-c', IP[DST], '-p', '5202', '-t', str(A.tcp_secs), '-y', 'C'],
                 timeout=A.tcp_secs + 30)
    stop(srv, wait=3)
    save(os.path.join(d, tag + '_tcp.txt'), txt)
    rows = iperf_rows(txt, 9)
    return {'tcp_mbps': float(rows[-1][8]) / 1e6 if rows else None}


def measure(d, tag):
    m = ping_test(d, tag)
    m.update(tcp_test(d, tag))
    return m


def router_events(d):
    evs = []
    try:
        for line in open(os.path.join(d, 'router.jsonl')):
            try:
                evs.append(json.loads(line))
            except ValueError:
                pass
    except IOError:
        pass
    return evs


def count_moves(d):
    return len([e for e in router_events(d) if e.get('event') == 'move'])


def link_flaps(d, cut=None):
    """link_down events nobody caused; with cut = time of a deliberate cut, the events of
    that cut (within 5 s after it) are not counted."""
    return len([e for e in router_events(d) if e.get('event') == 'link_down'
                and not (cut is not None and cut - 0.5 <= e.get('t', 0) <= cut + 5)])


# ------------------------------------------------------------------ scenarios
def run_normal(d, mode):
    r = start_router(mode, d)
    try:
        m = measure(d, 'normal')
    finally:
        stop(r, wait=15)
    m['moves'] = count_moves(d)
    m['link_flaps'] = link_flaps(d)
    return m


def run_congestion(d, mode):
    r = start_router(mode, d)
    procs = []
    try:
        bg_secs = int(A.settle + A.pings * 0.2 + A.tcp_secs + 15)
        for i, h in enumerate(BG):
            port = str(5301 + i)
            procs.append(spawn(mx(DST) + ['iperf', '-s', '-u', '-p', port, '-y', 'C'],
                               os.path.join(d, 'bg_%s_server.txt' % h)))
        time.sleep(1)
        clients = []
        for i, h in enumerate(BG):
            clients.append(spawn(mx(h) + ['iperf', '-c', IP[DST], '-u', '-b', '%gM' % A.bg_mbps,
                                          '-t', str(bg_secs), '-p', str(5301 + i), '-y', 'C'],
                                 os.path.join(d, 'bg_%s_client.txt' % h)))
        t_bg = time.time()
        procs += clients
        time.sleep(A.settle)                        # dynamic: router sees the overload and reacts
        m = measure(d, 'congestion')
        for c in clients:                           # let them finish to get the server reports
            try:
                c.wait(timeout=bg_secs + 30)
            except subprocess.TimeoutExpired:
                pass
        time.sleep(2)
    finally:
        for p in procs:
            stop(p, wait=3)
        stop(r, wait=15)
    losses = []
    for h in BG:
        rows = []
        for side in ('client', 'server'):
            # iperf 2.1 clients print their own 14-field line with total -1 and loss -0.000;
            # only a server report (total datagrams > 0) carries the real loss
            rows = [r for r in iperf_rows(open(os.path.join(d, 'bg_%s_%s.txt' % (h, side))).read(), 14)
                    if float(r[11]) > 0]
            if rows:
                break
        if rows:
            losses.append(float(rows[-1][12]))
    m['bg_loss_pct'] = mean(losses)
    m['react_s'] = None
    for e in router_events(d):
        if e.get('event') == 'move' and 'congested' in e.get('why', '') and e.get('t', 0) >= t_bg:
            m['react_s'] = e['t'] - t_bg
            break
    m['moves'] = count_moves(d)
    m['link_flaps'] = link_flaps(d)
    return m


def recovery(replies, t_down, t_end):
    """Longest gap between consecutive ping replies that ends after the cut, or None if
    the replies never came back (no reply during the last second of the test)."""
    ts = [t for t, _, _ in replies]
    if not ts or ts[-1] < t_end - 1.0 or ts[-1] < t_down:
        return None
    gaps = [b - a for a, b in zip(ts, ts[1:]) if b > t_down]
    return max(gaps) * 1000.0 if gaps else None


def run_linkfail(d, mode):
    r = start_router(mode, d)
    try:
        p = spawn(mx(SRC) + ['ping', '-D', '-n', '-i', '0.01', '-w', str(A.fail_secs), IP[DST]],
                  os.path.join(d, 'linkfail_ping.txt'))
        time.sleep(A.cut_at)
        t_down = time.time()
        set_link('down')
        p.wait(timeout=A.fail_secs + 15)
        t_end = time.time()
        PROCS.remove(p)
        set_link('up')
        if not wait_links(CORE_LINKS, 60):
            abort('ONOS does not see link s1-s4 again after 60 s')
        time.sleep(2)
    finally:
        stop(r, wait=15)
    replies, sent, recv = parse_ping(open(os.path.join(d, 'linkfail_ping.txt')).read())
    m = {'t_down': t_down, 'recovery_ms': recovery(replies, t_down, t_end),
         'loss_pct': 100.0 * (sent - recv) / sent if sent else None,
         'detect_ms': None, 'reroute_ms': None}
    for e in router_events(d):
        if e.get('t', 0) < t_down:
            continue
        if e.get('event') == 'link_down' and m['detect_ms'] is None:
            m['detect_ms'] = (e['t'] - t_down) * 1000.0
        if e.get('event') == 'move' and e.get('why') == 'failover' and m['reroute_ms'] is None:
            m['reroute_ms'] = (e['t'] - t_down) * 1000.0
    m['moves'] = count_moves(d)
    m['link_flaps'] = link_flaps(d, cut=t_down)
    return m


SCENARIOS = {'normal': run_normal, 'congestion': run_congestion, 'linkfail': run_linkfail}


# ------------------------------------------------------------------ setup
def setup(out):
    if os.geteuid() != 0:
        sys.exit('run with sudo: sudo python3 experiments/run_eval.py')
    su.URL = 'http://%s:8181/onos/v1/' % A.onos
    if not shutil.which('iperf'):
        sys.exit('iperf (version 2) is missing: sudo apt-get install iperf')
    try:
        devs = [x for x in su.rest('GET', 'devices')['devices'] if x.get('available')]
    except Exception as e:
        sys.exit('cannot reach ONOS REST at %s (%s). Use --onos <ip>' % (su.URL, e))
    for h in su.HOSTS:
        try:
            su.pid_of(h)
        except subprocess.CalledProcessError:
            sys.exit('Mininet host %s not found. Start the topology first: sudo python parking_topo.py' % h)
    if len(devs) < 7:
        sys.exit('ONOS sees %d switches, expected 7. Wait a few seconds and retry.' % len(devs))
    for name in ('start_unity.py', 'run_router.py', 'sdn_router.py', 'unity_relay.py',
                 'image_receiver.py', 'cloud_forwarder.py'):
        subprocess.call(['pkill', '-f', name])
    time.sleep(2)
    for sw, port in CUT:                            # in case an earlier run was interrupted
        subprocess.call(['ip', 'link', 'set', '%s-eth%d' % (sw, port), 'up'])
    if not wait_links(CORE_LINKS, 30):
        sys.exit('ONOS sees %d core links, expected %d (all 16 up?)' % (core_links(), CORE_LINKS))

    say('letting ONOS learn the 20 hosts')
    want = set(IP.values())
    if not want <= su.known_hosts():
        su.fwd(True)
        time.sleep(2)
        for _ in range(3):
            for h in su.HOSTS:
                su.ping(h, su.SERVER_OF.get(h, 'h1'))
            if want <= su.known_hosts():
                break
            time.sleep(2)
    if not want <= su.known_hosts():
        sys.exit('ONOS has not learned hosts %s' % sorted(want - su.known_hosts()))
    su.ensure_master(A.onos)
    su.fwd(False)
    for comp, key in (('org.onosproject.provider.of.device.impl.OpenFlowDeviceProvider', 'portStatsPollFrequency'),
                      ('org.onosproject.provider.of.flow.impl.OpenFlowRuleProvider', 'flowPollFrequency')):
        try:
            su.rest('POST', 'configuration/' + comp, {key: 1})
        except Exception as e:
            say('warning: could not set %s (%s)' % (key, e))
    # static ARP between the measured hosts, so no run depends on ARP broadcasts
    for h in [SRC] + BG:
        run_in(h, ['ip', 'neigh', 'replace', IP[DST], 'lladdr', MAC[DST], 'dev', h + '-eth0',
                   'nud', 'permanent'], 10)
        run_in(DST, ['ip', 'neigh', 'replace', IP[h], 'lladdr', MAC[h], 'dev', DST + '-eth0',
                     'nud', 'permanent'], 10)
    meta = {'started': time.strftime('%Y-%m-%d %H:%M:%S'), 'args': vars(A),
            'tc_s1_s4': subprocess.check_output(['tc', 'qdisc', 'show', 'dev', 's1-eth7']).decode(),
            'iperf': subprocess.Popen(['iperf', '-v'], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
                               .communicate()[0].decode().strip()}
    save(os.path.join(out, 'meta.json'), json.dumps(meta, indent=1))


def chown_to_user(path):
    uid, gid = os.environ.get('SUDO_UID'), os.environ.get('SUDO_GID')
    if not uid:
        return
    for root, dirs, files in os.walk(path):
        for n in [root] + [os.path.join(root, x) for x in dirs + files]:
            os.chown(n, int(uid), int(gid))


def main():
    global A
    ap = argparse.ArgumentParser(description='static vs dynamic SDN routing evaluation')
    ap.add_argument('--onos', default='127.0.0.1', help='ONOS IP (REST :8181)')
    ap.add_argument('--reps', type=int, default=5)
    ap.add_argument('--scenarios', default='normal,congestion,linkfail')
    ap.add_argument('--modes', default='static,dynamic')
    ap.add_argument('--bg-mbps', type=float, default=6.0, help='UDP rate of each background flow')
    ap.add_argument('--pings', type=int, default=100, help='pings at 5/s for the RTT test')
    ap.add_argument('--tcp-secs', type=int, default=15)
    ap.add_argument('--settle', type=float, default=25,
                    help='s of background traffic before measuring (the router needs ~13 s to react)')
    ap.add_argument('--stable-secs', type=float, default=15,
                    help='s all core links must stay up in ONOS before each run starts')
    ap.add_argument('--fail-secs', type=int, default=12, help='length of the link-failure ping')
    ap.add_argument('--cut-at', type=float, default=3, help='s into that ping when s1-s4 is cut')
    ap.add_argument('--out', default=os.path.join(HERE, 'results', time.strftime('%Y%m%d-%H%M%S')))
    A = ap.parse_args()
    scenarios = A.scenarios.split(',')
    modes = A.modes.split(',')
    for s in scenarios:
        if s not in SCENARIOS:
            sys.exit('unknown scenario %s (normal, congestion, linkfail)' % s)
    os.makedirs(A.out, exist_ok=True)
    setup(A.out)
    say('results -> %s' % A.out)
    runs = open(os.path.join(A.out, 'runs.jsonl'), 'a')
    total, n = A.reps * len(scenarios) * len(modes), 0
    try:
        for rep in range(1, A.reps + 1):
            for scen in scenarios:
                for mode in modes:                  # modes alternate, so drift hits both alike
                    n += 1
                    d = os.path.join(A.out, '%s_%s_r%d' % (scen, mode, rep))
                    os.makedirs(d, exist_ok=True)
                    say('run %d/%d: %s, %s, repetition %d' % (n, total, scen, mode, rep))
                    m = SCENARIOS[scen](d, mode)
                    rec = dict(m, scenario=scen, mode=mode, rep=rep, t=time.time())
                    runs.write(json.dumps(rec) + '\n')
                    runs.flush()
                    say('    ' + ', '.join('%s=%s' % (k, '%.1f' % v if isinstance(v, float) else v)
                                           for k, v in sorted(m.items()) if k != 't_down'))
        say('done. Results in %s (runs.jsonl has one line per run)' % A.out)
    except Abort as e:
        say('ERROR: %s' % e)
    except KeyboardInterrupt:
        say('interrupted; finished runs are in runs.jsonl')
    finally:
        for p in list(PROCS):
            stop(p, wait=15)
        for sw, port in CUT:
            subprocess.call(['ip', 'link', 'set', '%s-eth%d' % (sw, port), 'up'])
        runs.close()
        chown_to_user(A.out)
        say('ONOS fwd stays OFF. start_unity.py works as before.')


if __name__ == '__main__':
    main()
