#
# TopoMap by Alex Palecki
# Version 2.0
#

from __future__ import annotations

import re
from collections import defaultdict, deque
from .platforms import INVALID_RE, NOS_LIKE, canon_if, classify, detect_platform, display_name, first, host_key, prompt_to_host
from .parsers import choose_remote_port, parse_cdp, parse_desc_cisco, parse_desc_exos, parse_desc_nos, parse_edp_exos, parse_intf_ruckus, parse_isl_nos, parse_lag_cisco, parse_lag_exos, parse_lag_nos, parse_lag_ruckus, parse_lag_voss, parse_lldp_cisco, parse_lldp_exos, parse_lldp_nos, parse_lldp_ruckus, parse_lldp_voss, parse_speed_ruckus, parse_stp_blocked_cisco, parse_stp_exos, parse_stp_nos, parse_stp_root_cisco, parse_switchport_nos, parse_trunk_cisco, parse_version, parse_vlan_cisco, parse_vlan_exos, parse_vlan_nos, parse_vlan_ruckus, parse_vlan_voss, parse_vpc

# device builder
def empty_facts():
    return {"trunks": {}, "access": {}, "lags": {}, "member_of": {}, "vlans": {}, "stp_root": {},
            "stp_blocked": {}, "desc": {}, "vpc": {}, "port_vlans": {}, "port_state": {}, "stack_units": 0,
            "port_speed": {}}


def build_device(meta, raw):
    plat = meta.get("platform") or detect_platform(raw.get("version", ""))
    ip = meta.get("ip", "")
    dev = {"ip": ip, "ips": [ip] if ip else [], "platform": plat, "status": meta.get("status", "ok"),
           "error": meta.get("error", ""), "name_hint": meta.get("name_hint", ""), "neighbors": [],
           "facts": empty_facts(), "parse_errors": [], "model": "", "version": "", "serial": "", "aliases": set(), "vcs": {}}
    if dev["status"] != "ok":
        dev["name"] = display_name(dev["name_hint"]) or ip
        dev["key"] = host_key(dev["name"])
        return dev
    dev["cmd_errors"] = []
    for k, v in raw.items():
        if (v or "").startswith("% topomap: command failed"):
            detail = " ".join(ln.strip() for ln in v.splitlines() if ln.strip())[len("% topomap: command failed:"):]
            detail = re.sub(r"\s*Things you might try.*$", "", detail).strip(" :")
            dev["cmd_errors"].append((k, f"'{k}' command failed ({detail[:160] or 'no details'})"))
    raw = {k: ("" if INVALID_RE.search((v or "")[:400]) or (v or "").startswith("% topomap: command failed")
               else v) for k, v in raw.items()}
    v = parse_version(raw.get("version", ""), plat)
    if plat == "extreme_exos" and raw.get("serial"):
        v["serial"] = first(r"(?m)^Switch\s*:\s*\S+\s+(\S+)", raw["serial"]) or first(r"(?m)^Slot-1\s*:\s*\S+\s+(\S+)", raw["serial"])
    name = v["hostname"] or meta.get("hostname") or prompt_to_host(meta.get("prompt", "")) or ip
    dev.update(name=display_name(name), key=host_key(name), model=v["model"], version=v["version"], serial=v["serial"])
    f = dev["facts"]

    def safe(label, fn, *a):
        try:
            return fn(*a)
        except Exception as e:
            dev["parse_errors"].append(f"{label}: {e}")
            return None

    nbrs = []
    if plat in ("cisco_ios", "cisco_nxos"):
        nbrs += safe("cdp", parse_cdp, raw.get("cdp"), plat, "cdp") or []
        nbrs += safe("lldp", parse_lldp_cisco, raw.get("lldp"), plat, raw.get("lldp_brief"),
                     safe("desc", parse_desc_cisco, raw.get("desc"), plat) or {}) or []
        f["trunks"] = safe("trunk", parse_trunk_cisco, raw.get("trunk"), plat) or {}
        f["lags"] = safe("lag", parse_lag_cisco, raw.get("lag"), plat) or {}
        f["vlans"], f["access"] = safe("vlan", parse_vlan_cisco, raw.get("vlan"), plat) or ({}, {})
        f["stp_root"] = safe("stp_root", parse_stp_root_cisco, raw.get("stp_root"), plat) or {}
        f["stp_blocked"] = safe("stp_blocked", parse_stp_blocked_cisco, raw.get("stp_blocked"), plat) or {}
        f["desc"] = safe("desc", parse_desc_cisco, raw.get("desc"), plat) or {}
        if raw.get("vpc"):
            f["vpc"] = safe("vpc", parse_vpc, raw.get("vpc")) or {}
    elif plat == "ruckus_fastiron":
        nbrs += safe("lldp", parse_lldp_ruckus, raw.get("lldp")) or []
        nbrs += safe("fdp", parse_cdp, raw.get("fdp"), plat, "fdp") or []
        f["lags"] = safe("lag", parse_lag_ruckus, raw.get("lag")) or {}
        f["vlans"], f["port_vlans"] = safe("vlan", parse_vlan_ruckus, raw.get("vlan")) or ({}, {})
        d, st, lagmap = safe("intf", parse_intf_ruckus, raw.get("intf")) or ({}, {}, {})
        f["desc"], f["port_state"] = d, st
        f["port_speed"] = safe("intf", parse_speed_ruckus, raw.get("intf")) or {}
        for p, lg in lagmap.items():
            if not any(p in L["members"] for L in f["lags"].values()):
                f["lags"].setdefault(lg, {"name": lg, "members": [], "protocol": "", "member_flags": {}})["members"].append(p)
        f["stack_units"] = len(re.findall(r"(?m)^\s*\d+\s+[SD]\s+ICX", raw.get("stack", "")))
    elif plat == "extreme_exos":
        nbrs += safe("lldp", parse_lldp_exos, raw.get("lldp")) or []
        nbrs += safe("edp", parse_edp_exos, raw.get("edp")) or []
        nbrs += safe("cdp", parse_cdp, raw.get("cdp"), plat, "cdp") or []
        f["lags"] = safe("lag", parse_lag_exos, raw.get("lag")) or {}
        f["vlans"], f["port_vlans"] = safe("vlan", parse_vlan_exos, raw.get("vlan")) or ({}, {})
        f["port_state"] = safe("stp", parse_stp_exos, raw.get("stp")) or {}
        f["desc"] = safe("desc", parse_desc_exos, raw.get("desc")) or {}
    elif plat in NOS_LIKE:
        dev["model"] = first(r"Chassis Name\s*:\s*(.+)", raw.get("chassis", "")) or dev["model"]
        dev["serial"] = first(r"(?m)(?:Factory )?Serial Num\s*:[ \t]*(\S+)", raw.get("chassis", "")) or dev["serial"]
        nbrs += safe("lldp", parse_lldp_nos, raw.get("lldp")) or []
        f["lags"] = safe("lag", parse_lag_nos, raw.get("lag"), plat) or {}
        f["vlans"], f["port_vlans"] = safe("vlan", parse_vlan_nos, raw.get("vlan")) or ({}, {})
        f["port_vlans"].update(safe("switchport", parse_switchport_nos, raw.get("switchport")) or {})
        vids = set(f["vlans"]) or {v for p in f["port_vlans"].values() for v in p["tagged"] | ({p["native"]} if p["native"] else set())}
        f["stp_root"], f["stp_blocked"] = safe("stp", parse_stp_nos, raw.get("stp"), vids) or ({}, {})
        f["desc"] = safe("desc", parse_desc_nos, raw.get("desc")) or {}
        f["stack_units"] = len(re.findall(r"(?m)^\s*\d+\s+>?(?:[0-9A-Fa-f]{2}:){7}[0-9A-Fa-f]{2}", raw.get("vcs", "")))
        f["isl"] = safe("isl", parse_isl_nos, raw.get("isl")) or []
        for rb, hn in re.findall(r"(?m)^\s*(\d+)\s+>?(?:[0-9A-Fa-f]{2}:){7}[0-9A-Fa-f]{2}\*?\s+\S+\s+.*?(\S+)\s*$",
                                 raw.get("vcs", "")):
            dev["vcs"][rb] = display_name(hn)
            if host_key(hn) and host_key(hn) != dev["key"]:
                dev["aliases"].add(host_key(hn))
    elif plat == "extreme_vsp":
        nbrs += safe("lldp", parse_lldp_voss, raw.get("lldp")) or []
        f["lags"] = safe("lag", parse_lag_voss, raw.get("lag")) or {}
        f["vlans"], f["port_vlans"] = safe("vlan", parse_vlan_voss, raw.get("vlan")) or ({}, {})

    for lag, L in f["lags"].items():
        for mbr in L["members"]:
            f["member_of"][mbr] = lag

    for n in nbrs:
        nm = (n["remote_name"] or "").strip().strip('"').strip().lower()
        if re.fullmatch(r"-*|\(none\)(?:\.\(none\))?|none|null|not advertised|n/a|unknown", nm):
            n["remote_name"] = n["ip"] or f"unnamed@{dev['name']}:{n['local_if']}"

    lldp_on_port = defaultdict(set)
    for n in nbrs:
        if n["source"] == "lldp" and host_key(n["remote_name"]):
            lldp_on_port[n["local_if"]].add(host_key(n["remote_name"]))
    def _tunneled(n):
        if n["source"] not in ("fdp", "cdp") or n["local_if"] not in lldp_on_port:
            return False
        rk = host_key(n["remote_name"]) or ""
        return not any(rk == k or rk.startswith(k) or k.startswith(rk) for k in lldp_on_port[n["local_if"]])
    nbrs = [n for n in nbrs if not _tunneled(n)]

    for n in nbrs:
        n["remote_key"] = host_key(n["remote_name"])
        n["remote_display"] = display_name(n["remote_name"])
        n["remote_platform"] = detect_platform(f"{n['platform']} {n['desc']}")
        n["remote_if"] = canon_if(choose_remote_port(n["port_id"], n["port_desc"], n["remote_platform"]), n["remote_platform"])
        n["kind"] = classify(n["platform"], n["caps"], n["desc"])
        if n["remote_key"] and n["remote_key"] != dev["key"]:
            dev["neighbors"].append(n)
    return dev


# port l2 lookup
def port_l2(dev, ifn):
    f, plat = dev["facts"], dev["platform"]
    lag = f["member_of"].get(ifn)
    r = {"if": ifn, "lag": lag, "mode": "", "allowed": set(), "native": None, "native_known": True,
         "blocked": set(), "blocked_any": False, "root": set(), "desc": f["desc"].get(ifn, ""), "known": False,
         "flag": (f["lags"][lag]["member_flags"].get(ifn, "") if lag else ""), "vpc": ""}
    keys = [k for k in (lag, ifn) if k]
    if plat in ("cisco_ios", "cisco_nxos"):
        tk = next((k for k in keys if k in f["trunks"]), None)
        if tk:
            t = f["trunks"][tk]
            r.update(mode="trunk", known=True, native=t["native"],
                     allowed=(t["active"] if t["active"] is not None else t["allowed"]))
        else:
            ak = next((k for k in keys if k in f["access"]), None)
            if ak:
                r.update(mode="access", known=True, native=f["access"][ak], allowed={f["access"][ak]})
        if lag and f.get("vpc"):
            r["vpc"] = "peer-link" if f["vpc"].get("peerlink") == lag else (
                f"vPC {f['vpc']['vpcs'][lag]}" if lag in f["vpc"].get("vpcs", {}) else "")
    else:
        cands = keys + (f["lags"][lag]["members"] if lag else [])
        if lag and f["lags"][lag].get("master"):
            cands.insert(0, f["lags"][lag]["master"])
        pv = next((f["port_vlans"][k] for k in cands if k in f["port_vlans"]), None)
        if pv:
            nat = pv["native"]
            r.update(known=True, native=nat, native_known=pv.get("native_known", True),
                     allowed=pv["tagged"] | ({nat} if nat else set()),
                     mode="trunk" if (pv["tagged"] and (len(pv["tagged"]) > 1 or nat)) or not pv.get("native_known", True)
                     else ("trunk" if pv["tagged"] else "access"))
        st = f["port_state"].get(ifn, "")
        r["blocked_any"] = st.lower().startswith("block")
    for k in keys:
        r["blocked"] |= f["stp_blocked"].get(k, set())
    r["root"] = {v for v, i in f["stp_root"].items() if i["root_port"] and i["root_port"] in keys}
    return r
