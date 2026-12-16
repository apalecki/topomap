#
# TopoMap by Alex Palecki
# Version 2.0
#

from __future__ import annotations

import re
from collections import defaultdict, deque
from .platforms import ANSIBLE_OS, NOS_LIKE, VENDOR, host_key, looks_mac, vlan_str
from .device import port_l2

# link speed
SRC_PREF = {"cdp": 0, "fdp": 1, "edp": 2, "lldp": 3}


_PORT_CLASS = [
    (("fourhundredgigabitethernet", "fourhundredgige", "400gigabitethernet", "400ge", "fh"), 400000),
    (("hundredgigabitethernet", "hundredgige", "100gigabitethernet", "100ge", "hu"), 100000),
    (("fiftygigabitethernet", "fiftygige", "50gigabitethernet", "50ge", "fif"), 50000),
    (("fortygigabitethernet", "fortygige", "40gigabitethernet", "40ge", "fo"), 40000),
    (("twentyfivegigabitethernet", "twentyfivegige", "25gigabitethernet", "25ge", "twe"), 25000),
    (("tengigabitethernet", "tengige", "10gigabitethernet", "10ge", "te", "xe"), 10000),
    (("fivegigabitethernet", "fivegige", "5gigabitethernet", "fi"), 5000),
    (("twogigabitethernet", "twogige", "2.5gigabitethernet", "tw"), 2500),
    (("gigabitethernet", "gige", "gi", "ge"), 1000),
    (("fastethernet", "fa"), 100),
]
_MAU_CODES = {10: "10BaseTHD", 11: "10BaseTFD", 15: "100BaseTXHD", 16: "100BaseTXFD", 17: "100BaseFXHD",
              18: "100BaseFXFD", 21: "1000BaseXHD", 22: "1000BaseXFD", 23: "1000BaseLXHD", 24: "1000BaseLXFD",
              25: "1000BaseSXHD", 26: "1000BaseSXFD", 27: "1000BaseCXHD", 28: "1000BaseCXFD", 29: "1000BaseTHD",
              30: "1000BaseTFD", 31: "10GigBaseX", 32: "10GigBaseLX4", 33: "10GigBaseR", 34: "10GigBaseER",
              35: "10GigBaseLR", 36: "10GigBaseSR", 37: "10GigBaseW", 38: "10GigBaseEW", 39: "10GigBaseLW",
              40: "10GigBaseSW", 41: "10GigBaseCX4", 46: "100BaseLX10", 47: "1000BaseBX10D", 48: "1000BaseBX10U",
              49: "1000BaseLX10", 54: "10GbaseT", 55: "10GbaseLRM", 56: "1000BaseKX", 57: "10GbaseKX4",
              58: "10GbaseKR", 70: "40GbaseKR4", 71: "40GbaseCR4", 72: "40GbaseSR4", 73: "40GbaseFR",
              74: "40GbaseLR4", 75: "100GbaseCR10", 76: "100GbaseSR10", 77: "100GbaseLR4", 78: "100GbaseER4"}


def port_class(name):
    n = (name or "").strip().strip('"').lower().replace(" ", "")
    if not n or looks_mac(n) or re.search(r":\d+$", n):
        return None
    for prefixes, mbps in _PORT_CLASS:
        if re.match(r"(?:" + "|".join(re.escape(x) for x in prefixes) + r")-?\d", n):
            return mbps
    return None


def mau_info(mau):
    m = (mau or "").strip().strip('"')
    if m.isdigit():
        m = _MAU_CODES.get(int(m), "")
    t = re.sub(r"^b(?=\d)", "", m.lower()).replace("-fd", "").replace("-hd", "")
    mm = re.match(r"(\d+)(g|gig)?base-?([a-z0-9]+?)(?:fd|hd)?$", t)
    if not mm:
        return None
    mbps = int(mm.group(1)) * (1000 if mm.group(2) else 1)
    kind = mm.group(3).upper()
    media = ("copper" if re.match(r"(T|TX|T4|T2|CX|CR|KR|KX)", kind) else "fiber/SFP" if kind == "X" else "fiber")
    if kind.startswith("CX") or kind.startswith("CR"):
        media = "copper (DAC/twinax)"
    label = f"{mbps // 1000}G" if mbps >= 10000 else str(mbps)
    label += f"BASE-{kind}"
    return mbps, label, media


def fmt_speed(mbps):
    if not mbps:
        return ""
    return f"{mbps / 1000:g}G" if mbps >= 1000 else f"{mbps}M"


def link_speed(dev_a, a_if, a_names, dev_b, b_if, b_names, maus):
    a_cls = next((c for c in map(port_class, [a_if, *a_names]) if c), None)
    b_cls = next((c for c in map(port_class, [b_if, *b_names]) if c), None)
    op, src, media, phy = None, "", "", ""
    for dev, ifn in ((dev_a, a_if), (dev_b, b_if)):
        sp = dev and dev["facts"].get("port_speed", {}).get(ifn)
        if sp and not op:
            op, src = sp, "negotiated"
    infos = [mi for mi in map(mau_info, maus) if mi]
    if infos:
        if not op:
            op, src = infos[0][0], "negotiated"
        same = [mi for mi in infos if mi[0] == op]
        if same:
            phy, media = same[0][1], same[0][2]
        else:
            media = infos[0][2]
    if not op:
        known = [c for c in (a_cls, b_cls) if c]
        if known:
            op, src = min(known), "port type"
    return {"speed": op or 0, "speed_src": src, "phy": phy, "media": media, "a_cls": a_cls or 0, "b_cls": b_cls or 0}


def speed_summary(members):
    cnt = defaultdict(int)
    for m in members:
        cnt[m.get("speed") or 0] += 1
    parts = [(f"{c}×" if c > 1 else "") + (fmt_speed(sp) or "?") for sp, c in sorted(cnt.items(), key=lambda kv: -kv[0])]
    return " + ".join(parts) if any(cnt) else ""


# name resolver
def resolve_truncated_names(crawled, failed):
    known = {**failed, **crawled}
    alias = {}
    for k, d in crawled.items():
        for a in d.get("aliases", ()):
            if a not in known:
                alias.setdefault(a, k)
    by_ip = {}
    for k, d in known.items():
        for ip in d.get("ips") or [d.get("ip")]:
            if ip:
                by_ip.setdefault(ip, k)
    for d in crawled.values():
        for n in d["neighbors"]:
            rk = n["remote_key"]
            if not rk or rk in known:
                continue
            if rk in alias:
                n["remote_key"], n["remote_display"] = alias[rk], known[alias[rk]]["name"]
                continue
            target = by_ip.get(n["ip"]) if n["ip"] else None
            if target and not target.startswith(rk):
                target = None
            if not target and len(rk) >= 10:
                cands = {k for k in known if k.startswith(rk)} | {alias[a] for a in alias if a.startswith(rk)}
                target = cands.pop() if len(cands) == 1 else None
            if target:
                n["remote_key"], n["remote_display"] = target, known[target]["name"]
    seen = {}
    for d in crawled.values():
        for n in d["neighbors"]:
            seen.setdefault(n["remote_key"], n["remote_display"])
    for d in crawled.values():
        for n in d["neighbors"]:
            rk = n["remote_key"]
            if not rk or rk in known or len(rk) < 10:
                continue
            cands = [k for k in seen if k != rk and k and k.startswith(rk)]
            if len(cands) == 1:
                n["remote_key"], n["remote_display"] = cands[0], seen[cands[0]]


# topology builder
def build_topology(crawled, failed, skip_reason, seeds_keys, split_vcs=True, scope=None):
    resolve_truncated_names(crawled, failed)
    nodes, issues = {}, []
    member_of, owner_rb = {}, {}
    if split_vcs:
        for k, d in crawled.items():
            if len(d.get("vcs") or {}) > 1:
                owner_rb[k] = {}
                for rb, nm in d["vcs"].items():
                    mk = k if host_key(nm) == k else host_key(nm)
                    owner_rb[k][rb] = mk
                    member_of[mk] = k

    def dev_of(key):
        return crawled.get(member_of.get(key, key))

    def home(key, ifn):
        rbmap = owner_rb.get(key)
        m = rbmap and re.match(r"\D*(\d+)/\d+/\d+", ifn or "")
        return rbmap.get(m.group(1), key) if m else key

    def issue(sev, msg, node=None, link=None):
        issues.append({"sev": sev, "msg": msg, "node": node, "link": link})

    for k, d in crawled.items():
        f = d["facts"]
        nodes[k] = dict(id=k, name=d["name"], ip=", ".join(d["ips"]), platform=d["platform"],
                        vendor=VENDOR.get(d["platform"], "other"), model=d["model"], version=d["version"],
                        serial=d["serial"], status="ok", reason="", kind="switch", endpoint=False,
                        stack=f["stack_units"], vlans=vlan_str(set(f["vlans"])), root_vlans="",
                        vpc_domain=f.get("vpc", {}).get("domain", ""), vcs=d.get("vcs") or {},
                        mgmt_ip=d["ips"][0] if d["ips"] else "", ips=list(d["ips"]),
                        ansible_network_os=ANSIBLE_OS.get(d["platform"], ""), vlan_ids=sorted(f["vlans"]))
        for pe in d["parse_errors"]:
            issue("info", f"Parser problem ({pe}) - raw output saved; send it over to improve parsing", node=k)
        for ck, ce in d.get("cmd_errors", []):
            what = "neighbors from this switch are missing, so the crawl may have stopped here" if ck in (
                "lldp", "cdp", "fdp", "edp") else "data from this command is missing"
            issue("error", f"{d['name']}: {ce} - {what}", node=k)
        for rb, mk in sorted(owner_rb.get(k, {}).items(), key=lambda kv: int(kv[0])):
            if mk == k:
                nodes[k].update(fabric=k, rbridge=rb)
            else:
                nodes[mk] = dict(nodes[k], id=mk, name=d["vcs"][rb], ip="", model=f"VCS rbridge {rb}",
                                 version=d["version"], serial="", stack=0, root_vlans="", vlans=nodes[k]["vlans"],
                                 fabric=k, rbridge=rb, mgmt_ip="", ips=[], managed_via=k)
    for k, d in failed.items():
        nodes[k] = dict(id=k, name=d["name"], ip=d["ip"], platform=d["platform"] or "",
                        vendor=VENDOR.get(d["platform"], "other"), model="", version="", serial="",
                        status="failed", reason=d["error"], kind="switch", endpoint=False, stack=0,
                        vlans="", root_vlans="", vpc_domain="", mgmt_ip=d["ip"], ips=[d["ip"]] if d["ip"] else [],
                        ansible_network_os=ANSIBLE_OS.get(d["platform"], ""), vlan_ids=[])
        issue("error", f"Could not collect from {d['name']} ({d['ip']}): {d['error']}", node=k)

    halves = {}
    for k, d in crawled.items():
        for n in d["neighbors"]:
            rk = n["remote_key"]
            if rk not in nodes:
                nodes[rk] = dict(id=rk, name=n["remote_display"], ip=n["ip"], platform=n["remote_platform"] or "",
                                 vendor=VENDOR.get(n["remote_platform"], "other"),
                                 model=n["platform"] or (n["desc"][:60] if n["desc"] else ""), version="", serial="",
                                 status="not_crawled", reason=skip_reason.get(rk, ""), kind=n["kind"],
                                 endpoint=n["kind"] not in ("switch", "router"), stack=0, vlans="", root_vlans="",
                                 vpc_domain="", mgmt_ip=n["ip"], ips=[n["ip"]] if n["ip"] else [],
                                 ansible_network_os=ANSIBLE_OS.get(n["remote_platform"], ""), vlan_ids=[])
            elif nodes[rk]["status"] != "ok" and not nodes[rk]["ip"] and n["ip"]:
                nodes[rk]["ip"] = nodes[rk]["mgmt_ip"] = n["ip"]
                nodes[rk]["ips"] = [n["ip"]]
            hk = (k, n["local_if"], rk)
            h = halves.get(hk)
            if h is None:
                halves[hk] = {"local": k, "local_if": n["local_if"], "remote": rk, "remote_if": n["remote_if"],
                              "sources": {n["source"]}, "duplex": n["duplex"], "src": n["source"],
                              "rnames": [x for x in (n["port_desc"], n["port_id"]) if x], "mau": n.get("mau", "")}
            else:
                h["sources"].add(n["source"])
                better = SRC_PREF.get(n["source"], 9) < SRC_PREF.get(h["src"], 9)
                if n["remote_if"] and (not h["remote_if"] or looks_mac(h["remote_if"]) or better):
                    h["remote_if"], h["src"] = n["remote_if"], n["source"]
                h["duplex"] = h["duplex"] or n["duplex"]
                h["rnames"] += [x for x in (n["port_desc"], n["port_id"]) if x]
                h["mau"] = h["mau"] or n.get("mau", "")

    by_dir = defaultdict(list)
    for h in sorted(halves.values(), key=lambda h: (h["local"], h["local_if"])):
        by_dir[(h["local"], h["remote"])].append(h)
    used, links = set(), []
    for (A, B), hs in sorted(by_dir.items()):
        for h in hs:
            if id(h) in used:
                continue
            used.add(id(h))
            rev = [g for g in by_dir.get((B, A), []) if id(g) not in used]
            match = next((g for g in rev if g["local_if"] == h["remote_if"]), None) or \
                next((g for g in rev if g["remote_if"] == h["local_if"]), None)
            if match:
                used.add(id(match))
            L = {"a": A, "a_if": h["local_if"], "b": B,
                 "b_if": match["local_if"] if match else h["remote_if"],
                 "sources": sorted(h["sources"] | (match["sources"] if match else set())),
                 "one_sided": match is None and B in crawled,
                 "duplex": h["duplex"] or (match["duplex"] if match else "")}
            L.update(link_speed(crawled.get(A), L["a_if"], match["rnames"] if match else [],
                                crawled.get(B), L["b_if"], h["rnames"],
                                [h["mau"], match["mau"] if match else ""]))
            L["a"], L["b"] = home(A, L["a_if"]), home(B, L["b_if"])
            if L["a"] > L["b"]:
                L["a"], L["b"], L["a_if"], L["b_if"] = L["b"], L["a"], L["b_if"], L["a_if"]
                L["a_cls"], L["b_cls"] = L["b_cls"], L["a_cls"]
            links.append(L)

    for k, rbmap in owner_rb.items():
        for pa, pb, bw in crawled[k]["facts"].get("isl", []):
            a, b = home(k, pa), home(k, pb)
            if a == b:
                continue
            ca, cb = port_class(pa), port_class(pb)
            L = {"a": a, "a_if": pa, "b": b, "b_if": pb, "sources": ["isl"], "one_sided": False, "duplex": "",
                 "isl": True, "speed": bw or min([c for c in (ca, cb) if c], default=0),
                 "speed_src": "negotiated" if bw else "port type", "phy": "", "media": "VCS fabric ISL",
                 "a_cls": ca or 0, "b_cls": cb or 0}
            if L["a"] > L["b"]:
                L["a"], L["b"], L["a_if"], L["b_if"] = L["b"], L["a"], L["b_if"], L["a_if"]
                L["a_cls"], L["b_cls"] = L["b_cls"], L["a_cls"]
            links.append(L)

    for L in links:
        for side in ("a", "b"):
            dev = dev_of(L[side])
            L[side + "_l2"] = port_l2(dev, L[side + "_if"]) if dev and not L.get("isl") else None

    bundles = {}
    for L in links:
        la = L["a_l2"]["lag"] if L["a_l2"] else None
        lb = L["b_l2"]["lag"] if L["b_l2"] else None
        key = ((L["a"], L["b"], "isl") if L.get("isl") else
               (L["a"], L["b"], la, lb) if (la or lb) else (L["a"], L["b"], L["a_if"], L["b_if"], "single"))
        bundles.setdefault(key, []).append(L)

    out_links = []
    ordered = sorted(bundles.items(), key=lambda kv: str(kv[0]))

    def logical(mem):
        m = mem[0]
        lag = {sd: (m[sd + "_l2"] or {}).get("lag") or "" for sd in ("a", "b")}
        ends = [(member_of.get(m[sd], m[sd]), lag[sd] or ("" if any(lag.values()) else m[sd + "_if"]))
                for sd in ("a", "b")]
        return tuple(sorted(ends))
    groups, also = defaultdict(list), defaultdict(list)
    for i, (key, mem) in enumerate(ordered):
        groups[logical(mem)].append(i)

    for i, (key, mem) in enumerate(ordered):
        m0 = mem[0]
        neg = {m["speed"] for m in mem if m["speed_src"] == "negotiated"}
        if len(mem) > 1 and len(neg) == 1:
            for m in mem:
                if m["speed_src"] in ("port type", ""):
                    m["speed"], m["speed_src"] = next(iter(neg)), "LAG"
        a2, b2 = m0["a_l2"], m0["b_l2"]
        lid = f"l{i}"
        def agg(side, fld):
            s = set()
            for m in mem:
                if m[side + "_l2"]:
                    s |= m[side + "_l2"][fld]
            return s
        a_allowed = a2["allowed"] if a2 and a2["known"] else None
        b_allowed = b2["allowed"] if b2 and b2["known"] else None
        eff = (a_allowed & b_allowed) if (a_allowed is not None and b_allowed is not None) else (
            a_allowed if a_allowed is not None else (b_allowed if b_allowed is not None else set()))
        rec = {
            "id": lid, "a": m0["a"], "b": m0["b"],
            "a_lag": a2["lag"] if a2 else "", "b_lag": b2["lag"] if b2 else "",
            "a_label": (a2["lag"] if a2 and a2["lag"] else m0["a_if"]),
            "b_label": (b2["lag"] if b2 and b2["lag"] else m0["b_if"]),
            "members": [{"a_if": m["a_if"], "b_if": m["b_if"], "sources": m["sources"],
                         "a_flag": m["a_l2"]["flag"] if m["a_l2"] else "", "b_flag": m["b_l2"]["flag"] if m["b_l2"] else "",
                         "a_desc": m["a_l2"]["desc"] if m["a_l2"] else "", "b_desc": m["b_l2"]["desc"] if m["b_l2"] else "",
                         "speed": m["speed"], "speed_src": m["speed_src"], "phy": m["phy"], "media": m["media"],
                         "a_cls": m["a_cls"], "b_cls": m["b_cls"]}
                        for m in sorted(mem, key=lambda m: m["a_if"])],
            "a_mode": a2["mode"] if a2 else "", "b_mode": b2["mode"] if b2 else "",
            "a_native": (a2["native"] if a2 and a2["native_known"] else ("?" if a2 and a2["known"] else None)),
            "b_native": (b2["native"] if b2 and b2["native_known"] else ("?" if b2 and b2["known"] else None)),
            "a_vlans": vlan_str(a_allowed) if a_allowed is not None else "",
            "b_vlans": vlan_str(b_allowed) if b_allowed is not None else "",
            "vlans": vlan_str(eff),
            "a_blocked": vlan_str(agg("a", "blocked")), "b_blocked": vlan_str(agg("b", "blocked")),
            "a_blocked_any": any(m["a_l2"] and m["a_l2"]["blocked_any"] for m in mem),
            "b_blocked_any": any(m["b_l2"] and m["b_l2"]["blocked_any"] for m in mem),
            "a_root": vlan_str(agg("a", "root")), "b_root": vlan_str(agg("b", "root")),
            "a_vpc": a2["vpc"] if a2 else "", "b_vpc": b2["vpc"] if b2 else "",
            "one_sided": any(m["one_sided"] for m in mem),
            "isl": bool(m0.get("isl")),
            "speed_label": speed_summary(mem),
            "speed_total": sum(m["speed"] or 0 for m in mem),
            "speed_est": any(m["speed_src"] == "port type" for m in mem),
            "media": ", ".join(sorted({f"{m['phy']} {m['media']}".strip() for m in mem if m["phy"] or m["media"]})),
            "sources": sorted({s for m in mem for s in m["sources"]}),
        }
        out_links.append(rec)
        A, B = nodes[rec["a"]]["name"], nodes[rec["b"]]["name"]
        title = f"{A} {rec['a_label']} <-> {B} {rec['b_label']}"
        grp = groups[logical(mem)]
        if len(grp) > 1:
            if i != grp[0]:
                also[f"l{grp[0]}"].append(lid)
                continue

            def side_names(sd):
                prin, names = member_of.get(m0[sd], m0[sd]), []
                for j in grp:
                    for t in ("a", "b"):
                        x = ordered[j][1][0][t]
                        if member_of.get(x, x) == prin and nodes[x]["name"] not in names:
                            names.append(nodes[x]["name"])
                return " + ".join(names)
            A, B = side_names("a"), side_names("b")
            title = f"{A} {rec['a_label']} <-> {B} {rec['b_label']}"
            mem = [m for j in grp for m in ordered[j][1]]
        if any(m["one_sided"] for m in mem):
            issue("warn", f"{title}: only one side reports this neighbor - check CDP/LLDP on both ends", link=lid)
        slow = []
        for m in mem:
            if m["duplex"].lower().startswith("half"):
                issue("warn", f"{title}: {m['a_if']} reports half duplex", link=lid)
            if (m["speed_src"] == "negotiated" and m["a_cls"] and m["b_cls"]
                    and m["speed"] < min(m["a_cls"], m["b_cls"])):
                slow.append(m)
        if slow:
            m = slow[0]
            what = f"{len(slow)} of {len(mem)} members run" if len(mem) > 1 else "runs"
            issue("info", f"{title}: {what} at {fmt_speed(m['speed'])}{' (' + m['phy'] + ')' if m['phy'] else ''} "
                          f"although both ports are {fmt_speed(min(m['a_cls'], m['b_cls']))}-capable - "
                          f"lower-speed optics/cable or a fixed speed setting", link=lid)
        if (rec["a_lag"] or rec["b_lag"]) and len({m["speed"] for m in mem if m["speed_src"] == "negotiated"}) > 1:
            issue("warn", f"{title}: LAG members run at different speeds ({rec['speed_label']}) - "
                          f"members with a different speed usually won't bundle", link=lid)
        if a2 and b2 and a2["known"] and b2["known"]:
            if {a2["mode"], b2["mode"]} == {"trunk", "access"}:
                issue("error", f"{title}: trunk on one side, access on the other", link=lid)
            oa, ob = a_allowed - b_allowed, b_allowed - a_allowed
            native_note = False
            if a2["native_known"] and b2["native_known"] and a2["native"] != b2["native"] and \
                    (a2["native"] is None or b2["native"] is None):
                side, nm, v = (a2, A, a2["native"]) if a2["native"] is not None else (b2, B, b2["native"])
                other = B if nm == A else A
                oa.discard(v)
                ob.discard(v)
                native_note = True
                issue("info", f"{title}: {nm} sends VLAN {v} untagged (native) but {other} has no untagged VLAN "
                              f"on this port - VLAN {v} won't pass; harmless unless you rely on it", link=lid)
            if oa or ob:
                parts = []
                if oa:
                    parts.append(f"only on {A}: {vlan_str(oa)}")
                if ob:
                    parts.append(f"only on {B}: {vlan_str(ob)}")
                issue("warn", f"{title}: VLAN mismatch ({'; '.join(parts)})", link=lid)
            if a2["native_known"] and b2["native_known"] and a2["native"] != b2["native"] and not native_note:
                issue("warn", f"{title}: native/untagged VLAN mismatch ({A}={a2['native'] or 'none'}, "
                              f"{B}={b2['native'] or 'none'})", link=lid)
        if a2 and b2 and bool(a2["lag"]) != bool(b2["lag"]):
            side = A if a2["lag"] else B
            issue("warn", f"{title}: link is in a LAG/port-channel on {side} only", link=lid)
        for m in mem:
            for side, nm in (("a", A), ("b", B)):
                l2 = m[side + "_l2"]
                if l2 and l2["lag"] and l2["flag"] and l2["flag"] not in ("P", "H", "A", "Y") and \
                        dev_of(m[side])["platform"] in ("cisco_ios", "cisco_nxos") + NOS_LIKE:
                    issue("warn", f"{nm} {m[side + '_if']} is up in {l2['lag']} but not bundled (flag {l2['flag']})", link=lid)
        for side, nm in (("a", A), ("b", B)):
            bl = rec[side + "_blocked"]
            if bl:
                issue("info", f"STP blocking on {nm} {rec[side + '_label']} for VLAN(s) {bl}", link=lid)
            elif rec[side + "_blocked_any"]:
                issue("info", f"STP blocking on {nm} {rec[side + '_label']}", link=lid)

    for i in issues:
        if i["link"] in also:
            i["also"] = also[i["link"]]

    for k, d in crawled.items():
        for lag in d["facts"]["lags"]:
            mine = lambda x: member_of.get(x, x) == k
            peers = {L["b"] if mine(L["a"]) else L["a"] for L in out_links
                     if (mine(L["a"]) and L["a_lag"] == lag) or (mine(L["b"]) and L["b_lag"] == lag)}
            if len({member_of.get(p, p) for p in peers}) > 1:
                names = ", ".join(sorted(nodes[p]["name"] for p in peers))
                issue("info", f"{d['name']} {lag} connects to several devices ({names}) - fine for vPC/MLAG/stack peers",
                      node=k)

    roots_by_vlan = defaultdict(lambda: defaultdict(list))
    stp_roots = defaultdict(list)
    for k, d in crawled.items():
        mine = []
        for v, info in d["facts"]["stp_root"].items():
            roots_by_vlan[v][info["root_id"]].append(d["name"])
            if info["is_root"]:
                stp_roots[v].append(k)
                mine.append(v)
        nodes[k]["root_vlans"] = vlan_str(set(mine))
    split = sorted(v for v, ids in roots_by_vlan.items() if len(ids) > 1)
    if split:
        groups = defaultdict(list)
        for v in split:
            sig = tuple(sorted((rid, tuple(sorted(ns))) for rid, ns in roots_by_vlan[v].items()))
            groups[sig].append(v)
        for sig, vs in groups.items():
            desc = "; ".join(f"{', '.join(ns)} see root {rid}" for rid, ns in sig)
            issue("warn", f"VLAN(s) {vlan_str(set(vs))}: switches disagree on the STP root ({desc}). "
                          f"Usually an STP domain boundary (e.g. Rapid-PVST vs RSTP/MSTP) or a filtered BPDU path.")
    for k, n in nodes.items():
        if scope and n["status"] == "not_crawled" and not n["endpoint"] and not scope(n["mgmt_ip"]):
            n["endpoint"] = True
        if n["status"] == "not_crawled" and n["kind"] == "switch":
            issue("info", f"Neighbor switch {n['name']} was not crawled: {n['reason'] or 'unknown reason'}"
                  + (" - drawn in the endpoint map only" if n["endpoint"] else ""), node=k)
    return nodes, out_links, issues, {str(v): ks for v, ks in stp_roots.items()}


# layout
def compute_layout(nodes, links, seed_keys, top_keys=()):
    X, Y, ROWMAX = 200, 150, 14
    adj = defaultdict(set)
    for L in links:
        if not nodes[L["a"]]["endpoint"] and not nodes[L["b"]]["endpoint"]:
            adj[L["a"]].add(L["b"])
            adj[L["b"]].add(L["a"])
    for k, n in nodes.items():
        if n.get("fabric") and n["fabric"] != k and n["fabric"] in nodes:
            adj[k].add(n["fabric"])
            adj[n["fabric"]].add(k)
    main = [k for k, n in nodes.items() if not n["endpoint"]]
    order = sorted(main, key=lambda k: (k not in seed_keys, nodes[k]["status"] != "ok", -len(adj[k]), k))
    seen, pos, layer_of, hops_of, xoff = set(), {}, {}, {}, 0
    for s in order:
        if s in seen:
            continue
        comp, dq = {s}, deque([s])
        while dq:
            u = dq.popleft()
            for v in adj[u]:
                if v not in comp:
                    comp.add(v)
                    dq.append(v)
        seen |= comp
        hops = {k: 0 for k in comp if k in seed_keys} or {s: 0}
        dq = deque(hops)
        while dq:
            u = dq.popleft()
            for v in adj[u]:
                if v not in hops:
                    hops[v] = hops[u] + 1
                    dq.append(v)
        hops_of.update(hops)
        starts = [k for k in comp if k in seed_keys or k in top_keys] or [s]
        layer = {k: 0 for k in starts}
        dq = deque(starts)
        while dq:
            u = dq.popleft()
            for v in sorted(adj[u]):
                if v not in layer:
                    layer[v] = layer[u] + 1
                    dq.append(v)
        layer_of.update(layer)
        nl = max(layer.values()) + 1
        layers = [sorted(k for k in comp if layer[k] == i) for i in range(nl)]
        idx = {k: i for Lr in layers for i, k in enumerate(Lr)}
        for it in range(8):
            down = it % 2 == 0
            for i in (range(1, nl) if down else range(nl - 2, -1, -1)):
                ref = i - 1 if down else i + 1
                def bc(k):
                    ns = [idx[v] for v in adj[k] if layer.get(v) == ref]
                    return sum(ns) / len(ns) if ns else idx[k]
                layers[i].sort(key=lambda k: (bc(k), k))
                for j, k in enumerate(layers[i]):
                    idx[k] = j
        rows = [Lr[j:j + ROWMAX] for Lr in layers for j in range(0, max(len(Lr), 1), ROWMAX)]
        width = max(len(r) for r in rows) * X
        y = 0
        for r in rows:
            x0 = xoff + (width - len(r) * X) / 2 + X / 2
            for j, k in enumerate(r):
                pos[k] = (x0 + j * X, y)
            y += Y
        xoff += width + X / 2
    kids = defaultdict(list)
    orphans = []
    for k, n in nodes.items():
        if n["endpoint"]:
            parents = sorted({L["b"] if L["a"] == k else L["a"] for L in links if k in (L["a"], L["b"])} & set(pos))
            (kids[parents[0]] if parents else orphans).append(k)
    for p, ks in kids.items():
        px, py = pos[p]
        cols = min(8, len(ks))
        for i, k in enumerate(sorted(ks)):
            r, c = divmod(i, cols)
            pos[k] = (px + (c - (cols - 1) / 2) * 30, py + 62 + r * 28)
    maxy = max((p[1] for p in pos.values()), default=0)
    for i, k in enumerate(sorted(orphans)):
        pos[k] = (i * 40, maxy + 120)
    for k, n in nodes.items():
        n["x"], n["y"] = pos.get(k, (0, 0))
        n["layer"] = layer_of.get(k, -1)
        n["hops"] = hops_of.get(k, -1)
