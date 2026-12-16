#
# TopoMap by Alex Palecki
# Version 2.0
#

from __future__ import annotations

import ipaddress
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from .platforms import SUPPORTED
from .device import build_device

# crawler
def in_scope(ip, include, exclude):
    try:
        a = ipaddress.ip_address(ip)
    except ValueError:
        return False
    if any(a in n for n in exclude):
        return False
    return not include or any(a in n for n in include)


def crawl(args, collector):
    include = [ipaddress.ip_network(c, strict=False) for c in args.include]
    exclude = [ipaddress.ip_network(c, strict=False) for c in args.exclude]
    seed_type = None if args.seed_type == "auto" else args.seed_type
    attempted, queued_keys = set(), set()
    crawled, failed, skip_reason = {}, {}, {}
    pending = {}
    done = 0
    interrupted = False
    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        def submit(ip, plat, depth, hint):
            if interrupted or ip in attempted or len(crawled) + len(pending) >= args.max_devices:
                return
            attempted.add(ip)
            collector.log(f"  -> {hint or ip} ({ip}) [{plat or 'auto'}] depth {depth}")
            pending[ex.submit(collector.collect, ip, plat, hint)] = depth

        for ip in args.seeds:
            submit(ip, seed_type, 0, "")
        while pending:
            try:
                finished, _ = wait(list(pending), return_when=FIRST_COMPLETED)
            except KeyboardInterrupt:
                interrupted = True
                for f in pending:
                    f.cancel()
                running = sum(1 for f in pending if f.running())
                collector.log(f"\n  interrupted - letting {running} in-flight session(s) finish, then writing a "
                              f"partial map (Ctrl-C again to abort without one)")
                finished, _ = wait(list(pending))
            results = []
            for fut in finished:
                depth = pending.pop(fut)
                if fut.cancelled():
                    continue
                meta, raw = fut.result()
                results.append((meta, raw, depth))
            for meta, raw, depth in sorted(results, key=lambda r: r[0]["ip"]):
                done += 1
                prog = f"[{done}/{done + len(pending)}]"
                dev = build_device(meta, raw)
                if dev["status"] != "ok":
                    collector.log(f"  !! {prog} {dev['name']} ({dev['ip']}): {dev['error']}")
                    failed[dev["key"]] = dev
                    continue
                if dev["key"] in crawled:
                    crawled[dev["key"]]["ips"].append(dev["ip"])
                    continue
                crawled[dev["key"]] = dev
                queued_keys |= dev["aliases"]
                collector.log(f"  ok {prog} {dev['name']} ({dev['ip']}) {dev['model']} - "
                              f"{len(dev['neighbors'])} neighbor entries")
                for n in dev["neighbors"]:
                    nk = n["remote_key"]
                    if nk in crawled or nk in queued_keys:
                        continue
                    if n["kind"] != "switch":
                        continue
                    if n["remote_platform"] is not None and n["remote_platform"] not in SUPPORTED:
                        skip_reason[nk] = "unsupported platform"
                    elif not n["ip"]:
                        skip_reason[nk] = "no management IP advertised"
                    elif not in_scope(n["ip"], include, exclude):
                        skip_reason[nk] = f"{n['ip']} outside --include/--exclude scope"
                    elif depth + 1 > args.max_depth:
                        skip_reason[nk] = "beyond --max-depth"
                    else:
                        queued_keys.add(nk)
                        skip_reason.pop(nk, None)
                        submit(n["ip"], n["remote_platform"], depth + 1, n["remote_display"])
    crawled = dict(sorted(crawled.items()))
    for k in list(skip_reason):
        if k in crawled or k in failed:
            skip_reason.pop(k)
    return crawled, failed, skip_reason, interrupted
