#!/usr/bin/env python
"""
SDN-Enabled Cloud-Based Smart Parking System -- Mininet topology
Advance Modern Network project (D11515004, M11415814)

Version 3: 3 parking lots, 16 cameras, 4 inference servers.

    Lot 1  h1-h6   --- s1 --+                 +-- s4 --- srv1
                            |   every lot     +-- s5 --- srv2     server switches
    Lot 2  h7-h10  --- s2 --+-- switch to  ---+                   in a ring:
                            |   every server  +-- s6 --- srv3     s4-s5-s6-s7-s4
    Lot 3  h11-h16 --- s3 --+   switch        +-- s7 --- srv4

Rules:
  1. Two switch layers: lot switches s1-s3 (cameras), server switches s4-s7
     (one server each).
  2. Every lot switch connects to every server switch (3 x 4 = 12 links).
  3. The server switches form a ring s4-s5-s6-s7-s4 (4 links), so a detour
     is only one hop longer: if s1-s4 fails, s1 -> s5 -> s4.
     No links between lot switches.
  4. Every host connects to exactly one switch.
So every camera reaches every server in 2 switch hops, a broken core link costs
one extra hop, and losing a server switch loses only its own server.

All seven are OpenFlow 1.3 switches controlled by a remote ONOS.

Fixed port numbers (useful when writing flow rules / the routing app):
    s1: 1-6 -> h1-h6,    7 -> s4, 8 -> s5, 9 -> s6, 10 -> s7
    s2: 1-4 -> h7-h10,   7 -> s4, 8 -> s5, 9 -> s6, 10 -> s7
    s3: 1-6 -> h11-h16,  7 -> s4, 8 -> s5, 9 -> s6, 10 -> s7
    s4: 1 -> srv1, 2 -> s1, 3 -> s2, 4 -> s3, 5 -> s5, 6 -> s7
    s5: 1 -> srv2, 2 -> s1, 3 -> s2, 4 -> s3, 5 -> s6, 6 -> s4
    s6: 1 -> srv3, 2 -> s1, 3 -> s2, 4 -> s3, 5 -> s7, 6 -> s5
    s7: 1 -> srv4, 2 -> s1, 3 -> s2, 4 -> s3, 5 -> s4, 6 -> s6
    (ring ports: 5 -> next server switch, 6 -> previous one)

Usage (inside the VM, ONOS must already be running):
    sudo python parking_topo.py                   # ONOS on 127.0.0.1:6653
    sudo python parking_topo.py --ip 10.0.2.15    # ONOS elsewhere
    sudo python parking_topo.py --core-bw 5 --core-delay 5ms

or with the mn launcher:
    sudo mn --custom parking_topo.py --topo parking --link tc \
            --switch ovs,protocols=OpenFlow13 --controller remote,ip=127.0.0.1
"""

import argparse

# mininet.net must be imported first (circular import in Mininet 2.3.0d1)
from mininet.net import Mininet
from mininet.node import OVSSwitch, RemoteController
from mininet.link import TCLink
from mininet.cli import CLI
from mininet.log import info, setLogLevel
from mininet.topo import Topo


# Access switch -> (app lot id, default server of each camera).
# Cameras are numbered in order: cam-01 of a lot is on port 1 of its switch.
# Every server gets 4 cameras.
LOTS = [
    ('s1', 'ntust-main', ['srv1', 'srv1', 'srv1', 'srv2', 'srv2', 'srv2']),
    ('s2', 'ntust-lot-2', ['srv1', 'srv2', 'srv3', 'srv4']),
    ('s3', 'ntust-lot-3', ['srv3', 'srv3', 'srv3', 'srv4', 'srv4', 'srv4']),
]
LOT_SWITCHES = [lot[0] for lot in LOTS]

# Inference servers: name -> (ip, mac, switch, switch port). One switch each.
SERVERS = [
    ('srv1', '10.0.0.101/24', '00:00:00:00:01:01', 's4', 1),
    ('srv2', '10.0.0.102/24', '00:00:00:00:01:02', 's5', 1),
    ('srv3', '10.0.0.103/24', '00:00:00:00:01:03', 's6', 1),
    ('srv4', '10.0.0.104/24', '00:00:00:00:01:04', 's7', 1),
]
SERVER_SWITCHES = [srv[3] for srv in SERVERS]
N_SWITCHES = len(LOT_SWITCHES) + len(SERVER_SWITCHES)

# Core links: every lot switch to every server switch (full mesh between layers).
# Lot switch port 7 + j -> j-th server switch; server switch port 2 + i -> i-th lot switch.
CORE_LINKS = [(lot_sw, 7 + j, srv_sw, 2 + i)
              for i, lot_sw in enumerate(LOT_SWITCHES)
              for j, srv_sw in enumerate(SERVER_SWITCHES)]
# Ring of server switches s4-s5-s6-s7-s4: port 5 -> next, port 6 -> previous.
CORE_LINKS += [(sw, 5, SERVER_SWITCHES[(j + 1) % len(SERVER_SWITCHES)], 6)
               for j, sw in enumerate(SERVER_SWITCHES)]


def build_cameras():
    """Camera hosts h1-h16, numbered lot by lot."""
    cameras = []
    for switch, lot, servers in LOTS:
        for port, server in enumerate(servers, 1):
            n = len(cameras) + 1
            cameras.append({
                'host': 'h%d' % n,
                'ip': '10.0.0.%d/24' % n,
                'mac': '00:00:00:00:00:%02x' % n,
                'lot': lot,
                'camera': 'cam-%02d' % port,
                'switch': switch,
                'port': port,
                'server': server,
            })
    return cameras


CAMERAS = build_cameras()


class ParkingTopo(Topo):
    """16 camera hosts in 3 lots, 7 OpenFlow switches (leaf-spine), 4 inference servers."""

    def build(self, host_bw=100, core_bw=10, core_delay='2ms',
              server_bw=100):
        # Fixed DPIDs so ONOS shows of:0000000000000001 .. 07
        for n in range(1, N_SWITCHES + 1):
            self.addSwitch('s%d' % n, dpid='%016x' % n)

        for c in CAMERAS:
            self.addHost(c['host'], ip=c['ip'], mac=c['mac'])
            self.addLink(c['host'], c['switch'], port1=0, port2=c['port'],
                         bw=host_bw)

        for name, ip, mac, switch, port in SERVERS:
            self.addHost(name, ip=ip, mac=mac)
            self.addLink(name, switch, port1=0, port2=port, bw=server_bw)

        # Lot layer -> server layer full mesh (2-hop path to every server) plus
        # the server-switch ring (one-hop-longer detour when a core link fails)
        for a, port_a, b, port_b in CORE_LINKS:
            self.addLink(a, b, port1=port_a, port2=port_b,
                         bw=core_bw, delay=core_delay)


# Allows: sudo mn --custom parking_topo.py --topo parking
topos = {'parking': ParkingTopo}


def print_cameras():
    info('\n*** %-5s %-11s %-12s %-7s %s\n'
         % ('host', 'ip', 'lot', 'camera', 'default server'))
    for c in CAMERAS:
        info('    %-5s %-11s %-12s %-7s %s\n'
             % (c['host'], c['ip'].split('/')[0], c['lot'], c['camera'],
                c['server']))
    info('*** Servers: %s\n' % ', '.join(
        '%s %s' % (s[0], s[1].split('/')[0]) for s in SERVERS))


def main():
    parser = argparse.ArgumentParser(description='Smart parking SDN topology')
    parser.add_argument('--ip', default='127.0.0.1',
                        help='ONOS controller IP (default: 127.0.0.1)')
    parser.add_argument('--port', type=int, default=6653,
                        help='ONOS OpenFlow port (default: 6653)')
    parser.add_argument('--host-bw', type=float, default=100,
                        help='camera link bandwidth in Mbps (default: 100)')
    parser.add_argument('--core-bw', type=float, default=10,
                        help='switch-to-switch bandwidth in Mbps (default: 10)')
    parser.add_argument('--core-delay', default='2ms',
                        help='switch-to-switch delay (default: 2ms)')
    parser.add_argument('--server-bw', type=float, default=100,
                        help='server link bandwidth in Mbps (default: 100)')
    args = parser.parse_args()

    setLogLevel('info')

    topo = ParkingTopo(host_bw=args.host_bw, core_bw=args.core_bw,
                       core_delay=args.core_delay, server_bw=args.server_bw)
    net = Mininet(topo=topo,
                  switch=lambda name, **kw: OVSSwitch(
                      name, protocols='OpenFlow13', **kw),
                  controller=None,
                  link=TCLink,
                  autoSetMacs=False)
    net.addController('onos', controller=RemoteController,
                      ip=args.ip, port=args.port)

    net.start()
    print_cameras()
    info('*** ONOS GUI: http://<vm>:8181/onos/ui  (onos / rocks)\n')
    info('*** Try: pingall | h1 ping srv1 | link s1 s4 down (detour) | link s4 srv1 down (server lost)\n\n')
    CLI(net)
    net.stop()


if __name__ == '__main__':
    main()
