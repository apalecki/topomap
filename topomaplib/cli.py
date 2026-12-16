#
# TopoMap by Alex Palecki
# Version 2.0
#

from __future__ import annotations

import argparse
import datetime as dt
import getpass
import ipaddress
import json
import logging
import os
import sys
from .platforms import SUPPORTED
from .device import build_device
from .collect import Collector, load_raw_dir
from .crawler import crawl, in_scope
from .topology import build_topology, compute_layout
from .outputs import write_outputs

# main
def main(argv=None):
    ap = argparse.ArgumentParser(description="Layer 2 topology mapper (Cisco / Ruckus ICX / Extreme) over SSH.")
    ap.add_argument("seeds", nargs="*", help="IP address(es) of the switch(es) to start from (e.g. your core)")
    ap.add_argument("-u", "--username", default=os.environ.get("TOPOMAP_USER"), help="SSH username (or env TOPOMAP_USER)")
    ap.add_argument("--enable", action="store_true", help="prompt for an enable secret")
    ap.add_argument("--alt-username", help="second account to try if the first is rejected (e.g. different on Ruckus/Extreme)")
    ap.add_argument("--seed-type", default="auto", choices=["auto"] + sorted(SUPPORTED),
                    help="platform of the seed switch(es); default auto-detect")
    ap.add_argument("--include", action="append", default=[], metavar="CIDR",
                    help="only crawl neighbors inside this network; switches seen outside it are drawn as "
                         "endpoints, in the endpoint map only (repeatable)")
    ap.add_argument("--exclude", action="append", default=[], metavar="CIDR", help="never crawl this network (repeatable)")
    ap.add_argument("--max-depth", type=int, default=12, help="hops from the seed to crawl (default 12)")
    ap.add_argument("--max-devices", type=int, default=500)
    ap.add_argument("--workers", type=int, default=8, help="parallel SSH sessions (default 8)")
    ap.add_argument("--timeout", type=int, default=20, help="SSH connect/auth timeout seconds")
    ap.add_argument("--cmd-timeout", type=int, default=120, help="per-command read timeout seconds")
    ap.add_argument("--debug", action="store_true",
                    help="save each SSH session's transcript to debug/<ip>.log (passwords are masked)")
    ap.add_argument("--from-raw", metavar="DIR", help="rebuild the map from a previous run's raw/ folder (no SSH)")
    ap.add_argument("--out", help="output folder (default topomap-YYYYmmdd-HHMM)")
    ap.add_argument("--title", default="Layer 2 Topology")
    ap.add_argument("--merge-vcs", action="store_true",
                    help="draw an Extreme VCS fabric as one box instead of one box per member switch")
    ap.add_argument("--layout", choices=("web", "stack"), default="web",
                    help="initial layout of the HTML map (can be switched in the page)")
    ap.add_argument("--drawio-endpoints", action="store_true", help="include phones/APs/hosts in the draw.io file")
    args = ap.parse_args(argv)
    if args.workers < 1:
        ap.error("--workers must be 1 or more")
    if args.max_devices < 1:
        ap.error("--max-devices must be 1 or more")
    if args.max_depth < 0:
        ap.error("--max-depth must be 0 or more")
    if args.timeout < 1 or args.cmd_timeout < 1:
        ap.error("--timeout and --cmd-timeout must be 1 or more")
    for opt, vals in (("--include", args.include), ("--exclude", args.exclude)):
        for c in vals:
            try:
                ipaddress.ip_network(c, strict=False)
            except ValueError as e:
                ap.error(f"{opt} {c}: {e}")
    if args.from_raw and not os.path.isdir(args.from_raw):
        ap.error(f"--from-raw: {args.from_raw} is not a folder")
    if not args.from_raw:
        seen = set()
        args.seeds = [x for x in args.seeds if not (x in seen or seen.add(x))]
        for x in args.seeds:
            try:
                ipaddress.ip_address(x)
            except ValueError:
                ap.error(f"seed '{x}' is not an IP address")
    logging.getLogger("paramiko").addHandler(logging.NullHandler())

    out_dir = args.out or f"topomap-{dt.datetime.now():%Y%m%d-%H%M}"
    if not args.out and os.path.exists(out_dir):
        out_dir = f"topomap-{dt.datetime.now():%Y%m%d-%H%M%S}"
    if args.from_raw:
        print(f"Rebuilding from {args.from_raw}")
        run_file = os.path.join(args.from_raw, "run.json")
        if os.path.exists(run_file):
            with open(run_file) as fh:
                run = json.load(fh)
            args.seeds = args.seeds or run.get("seeds", [])
            args.include = args.include or run.get("include", [])
            args.exclude = args.exclude or run.get("exclude", [])
    include = [ipaddress.ip_network(c, strict=False) for c in args.include]
    exclude = [ipaddress.ip_network(c, strict=False) for c in args.exclude]
    scope = (lambda ip: in_scope(ip, include, exclude) if ip else not include) if include or exclude else None
    if args.from_raw:
        crawled, failed, interrupted = {}, {}, False
        for meta, raw in load_raw_dir(args.from_raw):
            d = build_device(meta, raw)
            if d["status"] == "ok":
                if d["key"] in crawled:
                    crawled[d["key"]]["ips"].append(d["ip"])
                else:
                    crawled[d["key"]] = d
            else:
                failed[d["key"]] = d
        ok_ips = {ip for d in crawled.values() for ip in d["ips"]}
        failed = {k: v for k, v in failed.items() if k not in crawled and v["ip"] not in ok_ips}
        skip = {}
        for d in crawled.values():
            for n in d["neighbors"]:
                if n["kind"] == "switch" and n["remote_key"] not in crawled and n["remote_key"] not in failed:
                    skip[n["remote_key"]] = ("no management IP advertised" if not n["ip"] else
                                             f"{n['ip']} outside --include/--exclude scope"
                                             if scope and not scope(n["ip"]) else "not in the raw data set")
        seed_keys = set()
        for d in crawled.values():
            if d["ip"] in args.seeds or d["name"] in args.seeds:
                seed_keys.add(d["key"])
        if not seed_keys and crawled:
            ranked = sorted(crawled.values(), key=lambda d: (-sum(1 for i in d["facts"]["stp_root"].values() if i["is_root"]),
                                                              -len({n["remote_key"] for n in d["neighbors"] if n["kind"] == "switch"}),
                                                              d["key"]))
            seed_keys = {ranked[0]["key"]}
    else:
        if not args.seeds:
            ap.error("give at least one seed IP, or --from-raw DIR")
        try:
            import netmiko
        except ImportError:
            sys.exit("netmiko is not installed. Run:  pip install -r requirements.txt")
        user = args.username or input("SSH username: ")
        pw = getpass.getpass(f"Password for {user}: ")
        secret = getpass.getpass("Enable secret: ") if args.enable else ""
        creds = [(user, pw, secret)]
        if args.alt_username:
            creds.append((args.alt_username, getpass.getpass(f"Password for {args.alt_username}: "), secret))
        os.makedirs(out_dir, exist_ok=True)
        print(f"Crawling from {', '.join(args.seeds)} -> {out_dir}")
        collector = Collector(creds, out_dir, args.timeout, args.cmd_timeout, debug=args.debug)
        crawled, failed, skip, interrupted = crawl(args, collector)
        os.makedirs(os.path.join(out_dir, "raw"), exist_ok=True)
        with open(os.path.join(out_dir, "raw", "run.json"), "w") as fh:
            json.dump({"seeds": args.seeds, "include": args.include, "exclude": args.exclude}, fh)
        ok_ips = {ip for d in crawled.values() for ip in d["ips"]}
        failed = {k: v for k, v in failed.items() if k not in crawled and v["ip"] not in ok_ips}
        seed_keys = {d["key"] for d in crawled.values() if set(d["ips"]) & set(args.seeds)} or \
                    {d["key"] for d in failed.values() if d["ip"] in args.seeds}

    if not crawled and not failed:
        sys.exit("Nothing collected.")
    nodes, links, issues, roots = build_topology(crawled, failed, skip, seed_keys, split_vcs=not args.merge_vcs, scope=scope)
    if interrupted:
        issues.append({"sev": "info", "node": None, "link": None,
                       "msg": "the crawl was interrupted before it finished - this map is partial"})
    seed_keys = set(seed_keys) | {k for k, n in nodes.items() if n.get("fabric") in seed_keys}
    compute_layout(nodes, links, seed_keys, {k for ks in roots.values() for k in ks})
    for v, ks in roots.items():
        far = [k for k in ks if nodes[k]["hops"] >= 2]
        for k in far:
            issues.append({"sev": "warn", "node": k, "link": None,
                           "msg": f"{nodes[k]['name']} is STP root for VLAN {v} but sits {nodes[k]['hops']} hops from the "
                                  f"core - check bridge priorities"})
    vlan_names = {}
    for d in crawled.values():
        for v, nm in d["facts"]["vlans"].items():
            if nm and str(v) not in vlan_names:
                vlan_names[str(v)] = nm
    write_outputs(out_dir, nodes, links, issues, roots, args.title, sorted(seed_keys), args.layout, vlan_names)
    n_sw = len(crawled)
    print(f"\nDone: {n_sw} switches crawled, {len(failed)} failed, {len(links)} links, {len(issues)} findings.")
    print(f"Open {os.path.join(out_dir, 'topology.html')} in a browser (switches only), "
          f"or topology-endpoints.html for the map with phones, APs and hosts.")
