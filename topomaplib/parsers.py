#
# TopoMap by Alex Palecki
# Version 2.0
#

from __future__ import annotations

import re
from collections import defaultdict, deque
from .platforms import NOS_LIKE, canon_if, first, looks_mac, vlan_set

# neighbor parsers
def parse_cdp(text, local_plat, source="cdp"):
    out = []
    for b in re.split(r"(?m)^\s*(?=Device ID\s*:)", text or ""):
        dev = first(r"Device ID\s*:\s*(\S+)", b)
        li = first(r"(?m)^\s*Interface\s*:\s*([^,\n]+)", b)
        if not dev or not li:
            continue
        ips = re.findall(r"IP(?:v4)? [Aa]ddress\s*:\s*(\d+\.\d+\.\d+\.\d+)", b)
        out.append(dict(
            source=source,
            local_if=canon_if(li, local_plat),
            remote_name=dev,
            port_id=re.sub(r"\s+is\s+(?:TAGGED|UNTAGGED|dual-mode)\b.*$", "",
                           first(r"Port ID \(outgoing port\)\s*:\s*(.+)", b) or "", flags=re.I).strip(),
            port_desc="",
            ip=ips[0] if ips else "",
            platform=first(r"Platform\s*:\s*([^,\n]+)", b),
            caps=first(r"Capabilities\s*:\s*(.+)", b),
            desc=first(r"Version\s*:\s*\n?\s*(.+)", b),
            duplex=first(r"Duplex\s*:\s*(\S+)", b),
            native=first(r"Native VLAN\s*:\s*(\d+)", b),
        ))
    return out


_LLDP_BRIEF_RE = re.compile(
    r"^(?P<dev>\S.*?)\s*(?P<li>(?:Gi|Te|Fa|Twe|Tw|Fo|Hu|Fi|Eth?|Po|mgmt)[A-Za-z]*\s?\d+(?:/\d+)*(?::\d+)?)"
    r"\s+(?P<hold>\d+)\s+(?:(?P<caps>[A-Z](?:,[A-Z])*)\s+)?(?P<pid>\S.*?)\s*$")


def parse_lldp_brief_cisco(text):
    rows = []
    for line in (text or "").splitlines():
        m = _LLDP_BRIEF_RE.match(line)
        if m and not line.lower().startswith("device id"):
            rows.append((m.group("dev").strip(), m.group("li").replace(" ", ""), m.group("pid").strip()))
    return rows


def _lldp_local_port(sname, chassis, port_id, brief, desc_map, used):
    def same(a, b):
        a, b = (a or "").lower(), (b or "").lower()
        return bool(a and b) and (a == b or (len(b) >= 14 and a.startswith(b)) or (len(a) >= 14 and b.startswith(a)))
    hits = [li for dev, li, pid in brief
            if (same(sname, dev) or same(chassis, dev)) and same(port_id, pid) and li not in used]
    if len(set(hits)) == 1:
        return hits[0]
    short = re.sub(r"\..*$", "", sname or "").lower()
    if len(short) >= 6:
        hits = [p for p, d in (desc_map or {}).items()
                if re.search(r"(?<![\w-])" + re.escape(short) + r"(?![\w-])", (d or "").lower()) and p not in used]
        if len(hits) == 1:
            return hits[0]
    return ""


def parse_lldp_cisco(text, local_plat, brief_text="", desc_map=None):
    out = []
    text = text or ""
    brief = parse_lldp_brief_cisco(brief_text)
    used = set()
    splitter = r"(?m)^(?=Local Intf\s*:)" if re.search(r"(?m)^Local Intf\s*:", text) else r"(?m)^(?=Chassis id\s*:)"
    for b in re.split(splitter, text):
        li = first(r"(?m)^(?:Local Intf|Local Port id)\s*:\s*(\S+)", b)
        sname = first(r"(?m)^System Name\s*:\s*(.*)$", b)
        chassis = first(r"Chassis id\s*:\s*(\S+)", b)
        if not li and chassis:
            li = _lldp_local_port(sname, chassis, first(r"(?m)^Port id\s*:\s*(.+)$", b), brief, desc_map, used)
            used.add(li)
        if not li:
            continue
        if not sname or sname.lower() in ("not advertised", "null"):
            sname = chassis
        if not sname:
            continue
        sdesc = first(r"System Description\s*:\s*(.*?)(?:\n\s*\n|\nTime remaining|\nSystem Capabilities)", b, re.S)
        ips = re.findall(r"(?:Management Address|IP)\s*:\s*(\d+\.\d+\.\d+\.\d+)", b)
        out.append(dict(
            source="lldp", local_if=canon_if(li, local_plat), remote_name=sname,
            port_id=first(r"(?m)^Port id\s*:\s*(.+)$", b),
            port_desc=first(r"(?m)^Port Description\s*:\s*(.*)$", b),
            ip=ips[0] if ips else "", platform="",
            caps=first(r"Enabled Capabilities\s*:\s*(.+)", b) or first(r"System Capabilities\s*:\s*(.+)", b),
            desc=sdesc.replace("\n", " ")[:300], duplex="", native="",
            mau=first(r"Media Attachment Unit type\s*:\s*(\S+)", b),
        ))
    return out


def parse_lldp_ruckus(text):
    out = []
    text = re.sub(r"\\\n\s+", "", text or "")
    for b in re.split(r"(?m)^(?=Local port\s*:)", text or ""):
        li = first(r"Local port\s*:\s*(\S+)", b)
        if not li:
            continue
        sname = first(r'System name\s*:\s*"?([^"\n]+)', b) or first(r"Chassis ID \([^)]*\)\s*:\s*(\S+)", b)
        if not sname:
            continue
        out.append(dict(
            source="lldp", local_if=canon_if(li, "ruckus_fastiron"), remote_name=sname,
            port_id=first(r"Port ID \([^)]*\)\s*:\s*(.+)", b),
            port_desc=first(r'Port description\s*:\s*"?([^"\n]+)', b),
            ip=first(r"Management address \(IPv4\)\s*:\s*(\S+)", b), platform="",
            caps=first(r"Enabled capabilities\s*:\s*(.+)", b) or first(r"System capabilities\s*:\s*(.+)", b),
            desc=first(r'System description\s*:\s*"?([^"\n]+)', b), duplex="", native="",
            mau=first(r"Operational MAU type\s*:\s*(\S+)", b),
        ))
    return out


def parse_lldp_exos(text):
    out = []
    for b in re.split(r"(?m)^(?=LLDP Port\s+\S+\s+detected)", text or ""):
        li = first(r"LLDP Port\s+(\S+)\s+detected", b)
        if not li:
            continue
        sname = first(r'System Name\s*:\s*"?([^"\n]+)', b) or first(r"Chassis ID\s*:\s*(\S+)", b)
        if not sname:
            continue
        out.append(dict(
            source="lldp", local_if=canon_if(li, "extreme_exos"), remote_name=sname,
            port_id=first(r'Port ID\s*:\s*"?([^"\n]+)', b),
            port_desc=first(r'Port Description\s*:\s*"?([^"\n]+)', b),
            ip=first(r"Management Address\s*:\s*(\d+\.\d+\.\d+\.\d+)", b), platform="",
            caps=first(r'Enabled Capabilities\s*:\s*"?([^"\n]+)', b),
            desc=first(r'System Description\s*:\s*"?([^"\n]+)', b), duplex="", native="",
        ))
    return out


def parse_edp_exos(text):
    out = []
    for line in (text or "").splitlines():
        m = re.match(r"^\s*(\d+(?::\d+)?)\s+(\S+)\s+((?:[0-9a-f]{2}:){7}[0-9a-f]{2})\s+(\d+(?::\d+)?)\s+\d+", line, re.I)
        if m:
            out.append(dict(source="edp", local_if=m.group(1), remote_name=m.group(2), port_id=m.group(4),
                            port_desc="", ip="", platform="ExtremeXOS", caps="Bridge", desc="ExtremeXOS",
                            duplex="", native=""))
    return out


def parse_lldp_voss(text):
    out = []
    for b in re.split(r"(?m)^(?=Port\s*:\s*\d)", text or ""):
        li = first(r"^Port\s*:\s*(\S+)", b)
        if not li:
            continue
        sname = first(r"SysName\s*:\s*(.+)", b) or first(r"ChassisId\s*:\s*.*?\s(\S+)\s*$", b, re.M)
        if not sname:
            continue
        pid = first(r"PortId\s*:\s*(?:[A-Za-z ]+?\s{2,})?(\S+)\s*$", b, re.M)
        out.append(dict(
            source="lldp", local_if=canon_if(li, "extreme_vsp"), remote_name=sname.strip(),
            port_id=pid, port_desc=first(r"PortDescr\s*:\s*(.+)", b),
            ip=first(r"Address\s*:\s*(\d+\.\d+\.\d+\.\d+)", b), platform="",
            caps=first(r"SysCap\s*:\s*(.+)", b), desc=first(r"SysDescr\s*:\s*(.+)", b), duplex="", native="",
        ))
    return out


# remote port picker
def choose_remote_port(pid, pdesc, rplat):
    pid = (pid or "").strip().strip('"')
    pdesc = (pdesc or "").strip().strip('"')
    if pid and not looks_mac(pid) and (not pid.isdigit() or rplat == "extreme_exos"):
        return pid
    if pdesc:
        if rplat == "extreme_vsp":
            m = re.search(r"Port\s+(\d+/\d+(?:/\d+)?)", pdesc)
            if m:
                return m.group(1)
        return pdesc
    return pid


# version parser
def parse_version(text, plat):
    t = text or ""
    r = {"model": "", "version": "", "serial": "", "hostname": ""}
    if plat == "ruckus_fastiron":
        r["model"] = first(r"HW:\s*(?:Stackable\s+)?(\S+)", t)
        r["version"] = first(r"SW:\s*Version\s+(\S+)", t)
        r["serial"] = first(r"Serial\s*#?\s*:\s*(\S+)", t)
    elif plat == "cisco_nxos":
        r["model"] = first(r"cisco (Nexus\S*\s+\S+)\s+[Cc]hassis", t) or first(r"cisco (\S+(?: \S+)?) [Cc]hassis", t)
        r["version"] = first(r"NXOS:\s*version\s+(\S+)", t) or first(r"system:\s+version\s+(\S+)", t)
        r["serial"] = first(r"Processor Board ID\s+(\S+)", t)
        r["hostname"] = first(r"Device name:\s*(\S+)", t)
    elif plat == "extreme_exos":
        r["model"] = first(r"System Type:\s*(.+)", t)
        r["version"] = first(r"Primary ver:\s*(\S+)", t) or first(r"Image\s*:.*version\s+(\S+)", t)
        r["hostname"] = first(r"SysName:\s*(\S+)", t)
    elif plat in NOS_LIKE:
        r["version"] = first(r"(?:Network|SLX-OS) Operating System Version:\s*(\S+)", t) or first(r"Firmware name:\s*(\S+)", t)
    elif plat == "extreme_vsp":
        sd = first(r"SysDescr\s*:\s*(.+)", t)
        r["model"] = sd.split()[0] if sd else ""
        r["version"] = first(r"\(([\d.]+[^)]*)\)", sd)
        r["serial"] = first(r"Serial#?\s*:\s*(\S+)", t)
        r["hostname"] = first(r"SysName\s*:\s*(\S+)", t)
    else:
        r["model"] = first(r"Model [Nn]umber\s*:\s*(\S+)", t) or first(r"(?m)^cisco\s+(\S+)\s+\(", t)
        r["version"] = first(r"Version\s+([\w.()\-:]+)", t)
        r["serial"] = first(r"System [Ss]erial [Nn]umber\s*:\s*(\S+)", t) or first(r"Processor board ID\s+(\S+)", t, re.I)
        r["hostname"] = first(r"(?m)^(\S+)\s+uptime is", t)
    r["version"] = r["version"].rstrip(",")
    return r


# cisco parsers
def parse_trunk_cisco(text, plat):
    res = {}
    section, ios_style, last = None, True, None
    for line in (text or "").splitlines():
        s = line.strip()
        if not s or set(s) <= set("-= "):
            continue
        low = s.lower()
        if low.startswith("port") and not re.match(r"port-?channel\d", low):
            if "native" in low or "mode" in low:
                section, ios_style = "status", "mode" in low
            elif "allowed on trunk" in low:
                section = "allowed"
            elif "allowed and active" in low:
                section = "active"
            elif "forwarding" in low:
                section = "fwd"
            else:
                section = None
            last = None
            continue
        if section is None:
            continue
        if not line[0].isspace() and re.match(r"[A-Za-z]", s):
            tok = s.split()
            port = canon_if(tok[0], plat)
            ent = res.setdefault(port, {"native": None, "allowed": "", "active": "", "fwd": "", "has_active": False})
            if section == "status":
                nat = tok[-1] if ios_style else (tok[1] if len(tok) > 1 else "")
                ent["native"] = int(nat) if nat.isdigit() else None
            else:
                ent[section] = " ".join(tok[1:])
                if section == "active":
                    ent["has_active"] = True
                last = (port, section)
        elif last and re.fullmatch(r"[\d,\-\s]+", s):
            res[last[0]][last[1]] += "," + s
    for p, e in res.items():
        e["allowed"] = vlan_set(e["allowed"])
        e["active"] = vlan_set(e["active"]) if e["has_active"] else None
        e["fwd"] = vlan_set(e["fwd"])
    return res


def parse_lag_cisco(text, plat):
    lags, cur = {}, None
    for line in (text or "").splitlines():
        m = re.search(r"\b(Po\d+)\(([A-Za-z]+)\)", line)
        if m and re.match(r"^\s*\d+\s", line):
            cur = m.group(1)
            lags[cur] = {"flags": m.group(2), "protocol": first(r"\b(LACP|PAgP|NONE)\b", line),
                         "members": [], "member_flags": {}}
            rest = line[m.end():]
        elif cur and re.match(r"^\s{6,}\S", line):
            rest = line
        else:
            if line.strip() and not line[0].isspace():
                cur = None
            continue
        for mm in re.finditer(r"([A-Za-z]+[\d/\.]+)\(([A-Za-z]+)\)", rest):
            ifn = canon_if(mm.group(1), plat)
            lags[cur]["members"].append(ifn)
            lags[cur]["member_flags"][ifn] = mm.group(2)
    return lags


def parse_vlan_cisco(text, plat):
    vlans, access, cur = {}, {}, None
    for line in (text or "").splitlines():
        m = re.match(r"^(\d+)\s+(\S+)\s+(active|suspended|act/\S+|sus/\S+)\s*(.*)$", line)
        if m:
            cur = int(m.group(1))
            vlans[cur] = m.group(2)
            ports = m.group(4)
        elif cur is not None and re.match(r"^\s{10,}\S", line):
            ports = line
        else:
            if line.strip() and not line[0].isspace():
                cur = None
            continue
        for p in re.split(r"[,\s]+", ports.strip()):
            if p:
                access[canon_if(p, plat)] = cur
    return vlans, access


def parse_stp_root_cisco(text, plat):
    res = {}
    for line in (text or "").splitlines():
        m = re.match(r"^\s*(?:VLAN|MST)0*(\d+)\s+(\d+)\s+([0-9a-f]{4}\.[0-9a-f]{4}\.[0-9a-f]{4})\s+(\d+)\s+\d+\s+\d+\s+\d+\s*(.*)$",
                     line, re.I)
        if m:
            rp = m.group(5).strip()
            is_root = (not rp) or "this bridge" in rp.lower()
            res[int(m.group(1))] = {"root_id": f"{m.group(2)} {m.group(3).lower()}",
                                    "root_port": "" if is_root else canon_if(rp, plat), "is_root": is_root}
    return res


def parse_stp_blocked_cisco(text, plat):
    if not re.search(r"Blocked Interfaces List", text or "") and re.search(r"(?m)^\S+\s+\w+\s+(BLK|FWD|LRN|LIS|BKN)\b", text or ""):
        return parse_stp_full_cisco(text, plat)
    res, last = defaultdict(set), None
    for line in (text or "").splitlines():
        m = re.match(r"^\s*(?:VLAN|MST)0*(\d+)\s+(.*)$", line, re.I)
        if m:
            last = int(m.group(1))
            ifs = m.group(2)
        elif last is not None and line[:1].isspace() and re.search(r"[A-Za-z]+\d", line):
            ifs = line
        else:
            last = None
            continue
        for p in re.split(r"[,\s]+", ifs.strip()):
            if p and re.match(r"[A-Za-z]", p):
                res[canon_if(p, plat)].add(last)
    return dict(res)


def parse_stp_full_cisco(text, plat):
    res, cur = defaultdict(set), None
    for line in (text or "").splitlines():
        m = re.match(r"^(?:VLAN|MST)0*(\d+)\s*$", line.strip(), re.I)
        if m:
            cur = int(m.group(1))
            continue
        m = re.match(r"^(\S+)\s+\w+\s+(BLK|BKN)\b", line)
        if m and cur is not None and re.match(r"[A-Za-z]", m.group(1)):
            res[canon_if(m.group(1), plat)].add(cur)
    return dict(res)


def parse_desc_cisco(text, plat):
    res = {}
    for line in (text or "").splitlines():
        if plat == "cisco_ios":
            m = re.match(r"^(\S+)\s+(?:admin down|up|down|deleted)\s+(?:up|down)\s*(.*)$", line)
            if m and m.group(2).strip():
                res[canon_if(m.group(1), plat)] = m.group(2).strip()
        else:
            m = re.match(r"^((?:Eth|Po|mgmt)\S+)\s+\S+\s+\S+\s+(.+)$", line)
            if m and m.group(2).strip() not in ("--",):
                res[canon_if(m.group(1), plat)] = m.group(2).strip()
    return res


# nx-os vpc parser
def parse_vpc(text):
    r = {"domain": first(r"vPC domain id\s*:\s*(\d+)", text), "peerlink": "", "vpcs": {},
         "peer_status": first(r"Peer status\s*:\s*(.+)", text)}
    section = None
    for line in (text or "").splitlines():
        if "Peer-link status" in line:
            section = "pl"
        elif re.search(r"vPC status", line):
            section = "vpc"
        m = re.match(r"^\s*(\d+)\s+(Po\d+)\s+(up|down)", line)
        if m:
            if section == "pl" and not r["peerlink"]:
                r["peerlink"] = m.group(2)
            elif section == "vpc":
                r["vpcs"][m.group(2)] = m.group(1)
    return r


# ruckus parsers
def expand_ruckus_ports(s):
    toks = (s or "").replace(",", " ").split()
    ports, i = [], 0
    rx = re.compile(r"(?:e|eth|ethe|ethernet)?(\d+/\d+/\d+)", re.I)
    while i < len(toks):
        m = rx.fullmatch(toks[i])
        if m:
            p = m.group(1)
            if i + 2 < len(toks) and toks[i + 1].lower() == "to":
                m2 = rx.fullmatch(toks[i + 2])
                if m2:
                    a, b = p.split("/"), m2.group(1).split("/")
                    if a[:2] == b[:2]:
                        ports += [f"{a[0]}/{a[1]}/{n}" for n in range(int(a[2]), int(b[2]) + 1)]
                    else:
                        ports += [p, m2.group(1)]
                    i += 3
                    continue
            ports.append(p)
        i += 1
    return ports


def parse_lag_ruckus(text):
    lags = {}
    t = text or ""
    for m in re.finditer(r'===\s*LAG\s+"?([^"\n]+?)"?\s+ID\s+(\d+).*?(?=\n===|\Z)', t, re.S):
        ports = first(r"Ports\s*:\s*(.+)", m.group(0))
        lags["lg" + m.group(2)] = {"name": m.group(1), "members": expand_ruckus_ports(ports),
                                   "protocol": first(r"\((static|dynamic|keep-alive)", m.group(0)), "member_flags": {}}
    if lags:
        return lags
    for line in t.splitlines():
        tok = line.split()
        kinds = [i for i, x in enumerate(tok) if x.lower() in ("static", "dynamic", "keep-alive")]
        if not kinds or len(tok) < kinds[0] + 4:
            continue
        k = kinds[0]
        name = " ".join(tok[:k])
        trunk = tok[k + 2]
        lag_id = first(r"\((\d+)\)", name) or (trunk if trunk.isdigit() else "")
        members = expand_ruckus_ports(" ".join(tok[k + 4:]))
        key = "lg" + lag_id if lag_id else name
        lags[key] = {"name": re.sub(r"\(\d+\)", "", name).strip(), "members": members,
                     "protocol": tok[k].lower(), "member_flags": {}}
    return lags


def parse_vlan_ruckus(text):
    vlans, cur = {}, None
    members = {}
    for line in (text or "").splitlines():
        m = re.match(r"\s*PORT-VLAN\s+(\d+),\s*Name\s+([^,]*),", line)
        if m:
            cur = int(m.group(1))
            vlans[cur] = m.group(2).strip()
            members[cur] = {"tagged": set(), "untagged": set(), "dual": set()}
            continue
        m = re.match(r"\s*(Untagged|Tagged|DualMode)\s+Ports\s*:\s*(.*)", line, re.I)
        if not (m and cur is not None):
            continue
        kind = {"untagged": "untagged", "tagged": "tagged", "dualmode": "dual"}[m.group(1).lower()]
        rest = m.group(2).strip()
        if rest.lower().startswith("none"):
            continue
        mm = re.match(r"\(U(\d+)/M(\d+)\)\s*(.*)", rest)
        if mm:
            for n in mm.group(3).split():
                if n.isdigit():
                    members[cur][kind].add(f"{mm.group(1)}/{mm.group(2)}/{n}")
            continue
        mm = re.match(r"\(LAG\)\s*(.*)", rest)
        if mm:
            for n in mm.group(1).split():
                if n.isdigit():
                    members[cur][kind].add("lg" + n)
            continue
        for p in expand_ruckus_ports(rest):
            members[cur][kind].add(p)
    return vlans, members_to_ports(members)


def members_to_ports(members, native_known=True):
    pv = {}
    for v, m in members.items():
        for p in m.get("tagged", ()):
            pv.setdefault(p, {"tagged": set(), "native": None, "native_known": native_known})["tagged"].add(v)
        for p in list(m.get("untagged", ())) + list(m.get("dual", ())):
            pv.setdefault(p, {"tagged": set(), "native": None, "native_known": native_known})["native"] = v
    return pv


def parse_intf_ruckus(text):
    desc, state, lagmap = {}, {}, {}
    for line in (text or "").splitlines():
        m = re.match(r"^(\d+/\d+/\d+)\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)\s*(.*)$", line)
        if m:
            p = m.group(1)
            state[p] = m.group(3)
            if m.group(6).isdigit():
                lagmap[p] = "lg" + m.group(6)
            if m.group(11).strip():
                desc[p] = m.group(11).strip()
    return desc, state, lagmap


def parse_speed_ruckus(text):
    out = {}
    for line in (text or "").splitlines():
        m = re.match(r"^(\d+/\d+/\d+(?::\d+)?)\s+Up\s+\S+\s+\S+\s+(\d+(?:\.\d+)?)([MG])\b", line, re.I)
        if m:
            out[m.group(1)] = int(float(m.group(2)) * (1000 if m.group(3).upper() == "G" else 1))
    return out


# exos parsers
def _exos_port(tok):
    m = re.fullmatch(r"[*!#]?(\d+(?::\d+)?)[a-zA-Z]*,?", tok)
    return m.group(1) if m else None


def parse_lag_exos(text):
    lags, cur = {}, None
    for line in (text or "").splitlines():
        m = re.match(r"^\s*(\d+(?::\d+)?)\s+(\S+)\s+(LACP|Static|Health)\s+\d+\s+\S+\s+\S+\s+(\d+(?::\d+)?)\s+([YN-])\s+(\S+)",
                     line, re.I)
        if m:
            cur = "lag" + m.group(1)
            lags[cur] = {"name": cur, "protocol": m.group(3), "members": [m.group(4)],
                         "member_flags": {m.group(4): m.group(6)}, "master": m.group(1)}
            continue
        m = re.match(r"^\s+\S+\s+(\d+(?::\d+)?)\s+([YN-])\s+(\S+)", line)
        if cur and m:
            lags[cur]["members"].append(m.group(1))
            lags[cur]["member_flags"][m.group(1)] = m.group(3)
        elif line.strip() and not line[0].isspace():
            cur = None
    return lags


def parse_vlan_exos(text):
    vlans, members = {}, {}
    name, tag, mode, cur = None, None, None, None
    def flush():
        if name is not None and tag is not None:
            vlans[tag] = name
            members[tag] = cur
    for line in (text or "").splitlines():
        m = re.match(r"^VLAN Interface with name (\S+)", line)
        if m:
            flush()
            name, tag, mode, cur = m.group(1), None, None, {"tagged": set(), "untagged": set()}
            continue
        if name is None:
            continue
        mt = re.search(r"802\.1Q Tag (\d+)", line)
        if mt:
            tag = int(mt.group(1))
        s = line.strip()
        mk = re.match(r"^(Untag|Tagged)\s*:\s*(.*)$", s)
        if mk:
            mode = "untagged" if mk.group(1) == "Untag" else "tagged"
            rest = mk.group(2)
        elif mode and s and not re.match(r"^[A-Za-z][\w\s()\-/]*:", s):
            rest = s
        else:
            mode = None
            continue
        for tok in re.split(r"[,\s]+", rest):
            p = _exos_port(tok)
            if p:
                cur[mode].add(p)
    flush()
    return vlans, members_to_ports(members)


def parse_stp_exos(text):
    state = {}
    for line in (text or "").splitlines():
        m = re.match(r"^\s*(\d+(?::\d+)?)\s+\S+\s+(FORWARDING|BLOCKING|LEARNING|LISTENING|DISABLED|DISCARDING)", line)
        if m:
            state[m.group(1)] = "Blocked" if m.group(2) in ("BLOCKING", "DISCARDING") else m.group(2).title()
    return state


def parse_desc_exos(text):
    res = {}
    for line in (text or "").splitlines():
        m = re.match(r"^\s*(\d+(?::\d+)?)\s{2,}(.+)$", line)
        if m:
            res[m.group(1)] = m.group(2).strip()
    return res


# voss parsers
def expand_voss_ports(s):
    out = []
    for part in re.split(r"[,\s]+", s or ""):
        m = re.fullmatch(r"(\d+)/(\d+)-(?:(\d+)/)?(\d+)", part)
        if m:
            out += [f"{m.group(1)}/{n}" for n in range(int(m.group(2)), int(m.group(4)) + 1)]
        elif re.fullmatch(r"\d+/\d+(?:/\d+)?", part):
            out.append(part)
    return out


def parse_lag_voss(text):
    lags = {}
    for line in (text or "").splitlines():
        m = re.match(r"^\s*(\d+)\s+\d+\s+(\S+)\s+(?:trunk|access)\s+\S+\s+\S+\s+(\S+)", line)
        if m:
            lags["mlt" + m.group(1)] = {"name": m.group(2), "members": expand_voss_ports(m.group(3)),
                                        "protocol": "", "member_flags": {}}
    return lags


def parse_vlan_voss(text):
    members = {}
    for line in (text or "").splitlines():
        m = re.match(r"^\s*(\d+)\s+(\S+)", line)
        if m and re.search(r"\d+/\d+", m.group(2)):
            members[int(m.group(1))] = {"tagged": set(expand_voss_ports(m.group(2)))}
    return {v: "" for v in members}, members_to_ports(members, native_known=False)


# vdx/slx parsers
_NOS_IF = r"[A-Za-z][A-Za-z\-]*\s*\d+(?:/\d+)*"


def parse_lldp_nos(text):
    out = []
    t = text or ""
    splitter = r"(?m)^(?=\s*Neighbors for Interface)" if "Neighbors for Interface" in t else r"(?m)^(?=\s*Local Interface\s*:)"
    for b in re.split(splitter, t):
        li = first(r"Local Interface\s*:\s*(" + _NOS_IF + ")", b) or first(r"Neighbors for Interface\s+(" + _NOS_IF + ")", b)
        if not li:
            continue
        sname = first(r"System Name\s*:\s*(.+)", b) or first(r"Chassis ID\s*:\s*(\S+)", b)
        if not sname:
            continue
        rif = first(r"(?m)Remote Interface\s*:\s*(.+?)\s*(?:\(|$)", b)
        out.append(dict(
            source="lldp", local_if=canon_if(li), remote_name=sname.strip(), port_id=rif,
            port_desc=first(r"Port Interface Description\s*:\s*(.+)", b),
            ip=first(r"Management Address\s*:\s*(\d+\.\d+\.\d+\.\d+)", b), platform="",
            caps=first(r"System Capabilities Enabled\s*:\s*(.+)", b) or first(r"System Capabilities\s*:\s*(.+)", b),
            desc=first(r"System Description\s*:\s*(.+)", b), duplex="", native="",
            mau=first(r"Operational MAU Type\s*:\s*(\S+)", b),
        ))
    return out


def parse_isl_nos(text):
    out, seen = [], set()
    for line in (text or "").splitlines():
        ifs = re.findall(r"\b((?:Te|Fo|Hu|Gi|Twe|Fi|Eth)[A-Za-z]*\s*\d+/\d+/\d+(?::\d+)?)", line)
        if len(ifs) != 2:
            continue
        a, b = canon_if(ifs[0]), canon_if(ifs[1])
        rb = lambda x: re.match(r"\D*(\d+)/", x).group(1)
        if rb(a) == rb(b):
            continue
        key = frozenset((a, b))
        if key in seen:
            continue
        seen.add(key)
        bw = re.search(r"\b(\d+)G\b", line)
        out.append((a, b, int(bw.group(1)) * 1000 if bw else 0))
    return out


def parse_lag_nos(text, plat):
    lags, cur = {}, None
    for line in (text or "").splitlines():
        m = re.search(r"Aggregator\s*:\s*Po(?:rt-channel)?\s*(\d+)\s*(\(vLAG\))?", line, re.I)
        if m:
            cur = "Po" + m.group(1)
            lags[cur] = {"name": cur + (" (vLAG)" if m.group(2) else ""), "members": [], "member_flags": {},
                         "protocol": "LACP" if "lacp" in line.lower() else ("static" if "static" in line.lower() else "")}
            continue
        m = re.search(r"Link\s*:\s*(" + _NOS_IF + r").*?sync\s*:\s*(\d)", line, re.I)
        if cur and m:
            ifn = canon_if(m.group(1))
            lags[cur]["members"].append(ifn)
            lags[cur]["member_flags"][ifn] = "P" if m.group(2) == "1" else "s"
    if not lags:
        lags = parse_lag_cisco(text, plat)
    return lags


def parse_vlan_nos(text):
    vlans, members, cur = {}, {}, None
    for line in (text or "").splitlines():
        m = re.match(r"^(\d+)\s+(\S+)\s+(ACTIVE|INACTIVE)\S*\s*(.*)$", line, re.I)
        if m:
            cur = int(m.group(1))
            vlans[cur] = m.group(2)
            members[cur] = {"tagged": set(), "untagged": set()}
            rest = m.group(4)
        elif cur is not None and re.match(r"^\s{8,}\S", line):
            rest = line
        else:
            if line.strip() and not line[0].isspace():
                cur = None
            continue
        for mm in re.finditer(r"(" + _NOS_IF + r")\s*\(([A-Za-z])\)", rest):
            kind = "tagged" if mm.group(2).lower() == "t" else "untagged"
            members[cur][kind].add(canon_if(mm.group(1)))
    return vlans, members_to_ports(members)


def parse_switchport_nos(text):
    pv = {}
    for b in re.split(r"(?m)^(?=\s*Interface name\s*:)", text or ""):
        ifn = first(r"Interface name\s*:\s*(.+)", b)
        if not ifn:
            continue
        mode = first(r"Switchport mode\s*:\s*(\S+)", b).lower()
        act = vlan_set(first(r"Active Vlans\s*:\s*(.+)", b))
        dv = first(r"Default Vlan\s*:\s*(\d+)", b)
        ft = first(r"Acceptable frame types\s*:\s*(.+)", b).lower()
        native = int(dv) if dv and dv != "0" and "tagged only" not in ft else None
        if mode == "access":
            native = native or (min(act) if act else None)
            tagged = set()
        else:
            tagged = act - ({native} if native else set())
        if act or mode:
            pv[canon_if(ifn)] = {"tagged": tagged, "native": native, "native_known": True}
    return pv


def parse_stp_nos(text, vlan_ids):
    roots, blocked = {}, defaultdict(set)
    t = text or ""
    parts = re.split(r"(?m)^\s*VLAN\s*(\d+)\b.*$", t)
    sections = [(None, parts[0])] + [(int(parts[i]), parts[i + 1]) for i in range(1, len(parts) - 1, 2)]
    for vid, sec in sections:
        rp, ra = first(r"Root ID\s+Priority\s+(\d+)", sec), first(r"Root ID[\s\S]*?Address\s+(\S+)", sec)
        ba = first(r"Bridge ID[\s\S]*?Address\s+(\S+)", sec)
        if not ra:
            continue
        vids = [vid] if vid is not None else (sorted(vlan_ids) or [1])
        root_port = ""
        for line in sec.splitlines():
            m = re.match(r"^\s*(" + _NOS_IF + r")\s+(\w+)\s+(\w+)\b", line)
            if not m:
                continue
            ifn, role, sts = canon_if(m.group(1)), m.group(2).upper(), m.group(3).upper()
            if role in ("RTPT", "ROOT", "RP"):
                root_port = ifn
            if sts in ("BLK", "DSC", "BLOCKING", "DISCARDING"):
                blocked[ifn].update(vids)
        is_root = ba.lower() == ra.lower() or not root_port
        for v in vids:
            roots[v] = {"root_id": f"{rp} {ra.lower()}", "root_port": "" if is_root else root_port, "is_root": is_root}
    return roots, dict(blocked)


def parse_desc_nos(text):
    res = {}
    for line in (text or "").splitlines():
        m = re.match(r"^(" + _NOS_IF + r")\s+(?:admin down|up|down)\s+(?:up|down)\s+(.+)$", line, re.I)
        if m and m.group(2).strip():
            res[canon_if(m.group(1))] = m.group(2).strip()
    return res
