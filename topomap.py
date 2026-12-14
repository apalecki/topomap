#
# TopoMap by Alex Palecki
# Version 1.0
#

from __future__ import annotations

import argparse
import csv
import datetime as dt
import getpass
import html as htmlmod
import ipaddress
import json
import logging
import os
import re
import sys
import threading
import time
from collections import defaultdict, deque
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait

# settings
TOOL_VERSION = "1.0"

# show commands per platform
COMMANDS = {
    "cisco_ios": [
        ("version", "show version"),
        ("cdp", "show cdp neighbors detail"),
        ("lldp", "show lldp neighbors detail"),
        ("lldp_brief", "show lldp neighbors"),
        ("trunk", "show interfaces trunk"),
        ("lag", "show etherchannel summary"),
        ("vlan", "show vlan brief"),
        ("stp_root", "show spanning-tree root"),
        ("stp_blocked", ["show spanning-tree blockedports", "show spanning-tree"]),
        ("desc", "show interfaces description"),
    ],
    "cisco_nxos": [
        ("version", "show version"),
        ("cdp", "show cdp neighbors detail"),
        ("lldp", "show lldp neighbors detail"),
        ("lldp_brief", "show lldp neighbors"),
        ("trunk", "show interface trunk"),
        ("lag", "show port-channel summary"),
        ("vlan", "show vlan brief"),
        ("stp_root", "show spanning-tree root"),
        ("stp_blocked", ["show spanning-tree blockedports", "show spanning-tree"]),
        ("vpc", "show vpc brief"),
        ("desc", "show interface description"),
    ],
    "ruckus_fastiron": [
        ("version", "show version"),
        ("stack", "show stack"),
        ("lldp", "show lldp neighbors detail"),
        ("fdp", "show fdp neighbors detail"),
        ("lag", ["show lag brief", "show lag"]),
        ("vlan", "show vlan"),
        ("intf", "show interfaces brief"),
    ],
    "extreme_exos": [
        ("version", "show switch"),
        ("serial", "show version"),
        ("lldp", "show lldp neighbors detailed"),
        ("edp", "show edp ports all"),
        ("cdp", "show cdp neighbor detail"),
        ("lag", "show sharing"),
        ("vlan", "show vlan detail"),
        ("stp", "show stpd s0 ports"),
        ("desc", "show ports description"),
    ],
    "extreme_nos": [
        ("version", "show version"),
        ("chassis", "show chassis"),
        ("vcs", "show vcs"),
        ("lldp", "show lldp neighbors detail"),
        ("lag", ["show port-channel detail", "show port-channel summary"]),
        ("switchport", "show interface switchport"),
        ("vlan", "show vlan brief"),
        ("stp", "show spanning-tree brief"),
        ("desc", "show interface description"),
        ("isl", ["show fabric isl rbridge-id all", "show fabric isl"]),
    ],
    "extreme_vsp": [
        ("version", "show sys-info"),
        ("lldp", "show lldp neighbor"),
        ("sonmp", "show autotopology nmm-table"),
        ("lag", "show mlt"),
        ("vlan", "show vlan members"),
        ("isis", "show isis adjacencies"),
    ],
}
COMMANDS["extreme_slx"] = COMMANDS["extreme_nos"]
SUPPORTED = set(COMMANDS)
NOS_LIKE = ("extreme_nos", "extreme_slx")
PAGING_CMD = {"extreme_nos": "terminal length 0", "extreme_slx": "terminal length 0",
              "ruckus_fastiron": "skip-page-display"}
VENDOR = {"cisco_ios": "cisco", "cisco_nxos": "cisco", "ruckus_fastiron": "ruckus",
          "extreme_exos": "extreme", "extreme_vsp": "extreme",
          "extreme_nos": "extreme", "extreme_slx": "extreme"}
PLATFORM_LABEL = {"cisco_ios": "Cisco IOS/IOS-XE", "cisco_nxos": "Cisco NX-OS",
                  "ruckus_fastiron": "Ruckus ICX", "extreme_exos": "Extreme EXOS",
                  "extreme_vsp": "Extreme VOSS",
                  "extreme_nos": "Extreme/Brocade VDX (Network OS)", "extreme_slx": "Extreme SLX-OS"}
INVALID_RE = re.compile(r"Invalid (input|command)|% ?Unrecognized|Unknown command|"
                        r"Syntax error|Incomplete command|% Ambiguous|Error - invalid", re.I)

MAC_RE = re.compile(r"^(?:[0-9a-f]{4}\.[0-9a-f]{4}\.[0-9a-f]{4}|(?:[0-9a-f]{2}[:-]){5}[0-9a-f]{2}|[0-9a-f]{12})$", re.I)


# name/ip helpers
def looks_mac(s):
    return bool(s and MAC_RE.match(s.strip()))


def is_ip(s):
    try:
        ipaddress.ip_address((s or "").strip())
        return True
    except ValueError:
        return False


def display_name(name):
    n = (name or "").strip().strip('"').strip()
    n = re.sub(r"\s*\(.*\)\s*$", "", n)
    if n and not is_ip(n) and not looks_mac(n):
        n = n.split(".")[0]
    return n


def host_key(name):
    n = display_name(name)
    return n.lower() or None


# platform detection
def detect_platform(text):
    t = (text or "").lower()
    if not t.strip():
        return None
    if "nx-os" in t or "nexus" in t or re.search(r"\bn[3579]k-", t):
        return "cisco_nxos"
    if "network operating system" in t or re.search(r"\bvdx", t):
        return "extreme_nos"
    if "slx-os" in t or re.search(r"\bslx[- ]?\d", t):
        return "extreme_slx"
    if "extremexos" in t or "switch engine" in t or re.search(r"\bexos\b", t):
        return "extreme_exos"
    if "voss" in t or "fabric engine" in t or re.search(r"\bvsp[- ]?\d", t) or "virtual services platform" in t:
        return "extreme_vsp"
    if ("ruckus" in t and "wireless" not in t) or re.search(r"\bicx", t) or "fastiron" in t or "brocade" in t:
        return "ruckus_fastiron"
    if "cisco" in t or re.search(r"\b(ws-c|c9[2-6]\d\d|ie-\d|catalyst)", t):
        return "cisco_ios"
    return None


# device classification
def classify(platform_text, caps, desc):
    p = f"{platform_text} {desc}".lower()
    capset = set()
    for tk in re.split(r"[\s,/\"]+", (caps or "").lower()):
        if tk in ("b", "br", "bridge", "switch", "switching"):
            capset.add("bridge")
        elif tk in ("r", "router", "routing"):
            capset.add("router")
        elif tk in ("t", "telephone", "phone"):
            capset.add("phone")
        elif tk in ("w", "wlan", "trans-bridge", "wlan-access-point"):
            capset.add("ap")
        elif tk in ("s", "station", "host"):
            capset.add("host")
    if "phone" in capset or re.search(r"\bphone\b|\bcp-\d|ip phone|polycom|yealink|avaya.*phone", p):
        return "phone"
    switchy = re.search(r"switch|catalyst|nexus|icx|ws-c|c9[2-6]|exos|voss|summit|vdx|slx", p)
    if "ap" in capset or (not switchy and re.search(
            r"\bair-|aironet|access point|\bap\b|ruckus wireless|\bcw91|wireless ap", p)):
        return "ap"
    if "bridge" in capset:
        return "switch"
    if "router" in capset:
        return "switch" if switchy else "router"
    if switchy:
        return "switch"
    if "host" in capset:
        return "host"
    return "other"


# interface name normalizing
_CISCO_PREFIX = [
    (r"twentyfivegig(?:abitethernet|e)?|twe", "Twe"),
    (r"fourhundredgig(?:abitethernet|e)?|fh", "FH"),
    (r"hundredgig(?:abitethernet|e)?|hu", "Hu"),
    (r"fiftygig(?:abitethernet|e)?|fif", "Fif"),
    (r"fortygig(?:abitethernet|e)?|fo", "Fo"),
    (r"tengig(?:abitethernet|e)?|te", "Te"),
    (r"fivegig(?:abitethernet|e)?|fi", "Fi"),
    (r"twogig(?:abitethernet|e)?|tw", "Tw"),
    (r"appgig(?:abitethernet|e)?|ap", "Ap"),
    (r"gig(?:abitethernet|e)?|gi", "Gi"),
    (r"fastethernet|fa", "Fa"),
    (r"port-?channel|po", "Po"),
    (r"ethernet|eth|et", "Eth"),
    (r"mgmt", "mgmt"),
    (r"vlan|vl", "Vlan"),
]


def canon_if(name, platform=None):
    if not name:
        return ""
    s = name.strip().strip('"').strip()
    if platform == "ruckus_fastiron":
        m = re.search(r"(\d+/\d+/\d+(?::\d+)?)$", s)
        if m:
            return m.group(1)
        m = re.fullmatch(r"(?:lg|lag)\s*(\d+)", s, re.I)
        return "lg" + m.group(1) if m else s
    if platform == "extreme_exos":
        m = re.search(r"(\d+:\d+)$", s) or re.search(r"(?:^|\s|port\s*)(\d+)$", s, re.I)
        return m.group(1) if m else s
    if platform == "extreme_vsp":
        m = re.search(r"(\d+/\d+(?:/\d+)?)$", s)
        return m.group(1) if m else s
    m = re.fullmatch(r"\d+[A-Za-z]+\s*(\d+/\d+/\d+(?::\d+)?)", s)
    if m:
        return m.group(1)
    m = re.fullmatch(r"([A-Za-z][A-Za-z\-]*)\s*(\d.*)", s)
    if not m:
        return s
    pre, rest = m.group(1).lower(), m.group(2)
    if pre in ("e", "ethe") and re.fullmatch(r"\d+/\d+/\d+", rest):
        return rest
    for rx, short in _CISCO_PREFIX:
        if re.fullmatch(rx, pre):
            return short + rest
    return s


# vlan helpers
def vlan_set(s):
    out = set()
    if not s:
        return out
    s = str(s).strip().lower()
    if s in ("none", "", "-", "--", "n/a"):
        return out
    for part in re.split(r"[,\s]+", s):
        m = re.fullmatch(r"(\d+)-(\d+)", part)
        if m:
            a, b = int(m.group(1)), min(int(m.group(2)), 4094)
            out.update(range(a, b + 1))
        elif part.isdigit():
            out.add(int(part))
    return out


def vlan_str(vs):
    if not vs:
        return ""
    v = sorted(vs)
    out, start, prev = [], v[0], v[0]
    for x in v[1:]:
        if x == prev + 1:
            prev = x
            continue
        out.append(f"{start}-{prev}" if prev > start else str(start))
        start = prev = x
    out.append(f"{start}-{prev}" if prev > start else str(start))
    return ",".join(out)


def prompt_to_host(prompt):
    p = (prompt or "").strip().lstrip("*").strip()
    p = re.sub(r"\s*[#>:]\s*$", "", p)
    p = p.split("@")[-1]
    p = re.sub(r"\(.*\)$", "", p).strip()
    p = re.sub(r"\.\d+$", "", p)
    return p.split()[0] if p.split() else ""


def first(rx, text, flags=0, group=1, default=""):
    m = re.search(rx, text or "", flags)
    return m.group(group).strip() if m else default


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


# pager handler
_ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
_MORE_RE = re.compile(r"--More--, next page: Space, next line: Return key, quit: Control-c|-+\s*More\s*-+|--More--")


def send_paged(conn, cmd, timeout):
    prompt_re = re.compile(r"(?m)^" + re.escape(conn.base_prompt) + r"[#>]\s*$")
    conn.clear_buffer()
    conn.write_channel(cmd + conn.RETURN)
    buf, end = "", time.time() + timeout
    while True:
        chunk = conn.read_channel()
        if chunk:
            buf += _ANSI_RE.sub("", chunk)
            if _MORE_RE.search(buf[-200:]):
                buf = _MORE_RE.sub("", buf)
                conn.write_channel(" ")
                end = time.time() + timeout
                continue
            if prompt_re.search(buf[-300:]):
                break
        elif time.time() > end:
            raise TimeoutError(f"no prompt after {timeout}s (paged read)")
        else:
            time.sleep(0.05)
    buf = re.sub(r"(?:\x08 \x08)+", "", buf)
    buf = re.sub(r"\x08+ *\x08*", "", buf.replace("\r", ""))
    lines = buf.split("\n")
    if lines and cmd.strip() in lines[0]:
        lines = lines[1:]
    while lines and (not lines[-1].strip() or prompt_re.match(lines[-1])):
        lines.pop()
    return "\n".join(lines)


def _read_quiet(conn, cmd, limit, quiet=2.0):
    conn.write_channel(cmd + "\n")
    buf, start = "", time.time()
    last = start
    while time.time() - start < limit:
        chunk = conn.read_channel()
        if chunk:
            buf += chunk
            last = time.time()
            if _MORE_RE.search(buf[-200:]):
                break
        elif buf and time.time() - last > quiet:
            break
        else:
            time.sleep(0.1)
    return _ANSI_RE.sub("", buf)


# ssh handler
class Collector:
    def __init__(self, creds, out_dir, timeout=20, cmd_timeout=120, verbose=False, debug=False):
        self.creds, self.out_dir, self.timeout, self.cmd_timeout, self.verbose = creds, out_dir, timeout, cmd_timeout, verbose
        self.debug = debug
        self.lock = threading.Lock()

    def log(self, msg):
        with self.lock:
            print(msg, flush=True)

    def _detect(self, ip, user, pw):
        from netmiko import ConnectHandler, SSHDetect
        try:
            plat = self._quick_detect(ip, user, pw)
            if plat:
                return plat
        except Exception as e:
            if "auth" in type(e).__name__.lower():
                raise
        try:
            guess = SSHDetect(device_type="autodetect", host=ip, username=user, password=pw,
                              conn_timeout=self.timeout, auth_timeout=self.timeout).autodetect()
            if guess in SUPPORTED:
                return guess
            if guess:
                g = guess.lower()
                for want, plat in (("nxos", "cisco_nxos"), ("cisco", "cisco_ios"), ("ruckus", "ruckus_fastiron"),
                                   ("brocade", "ruckus_fastiron"), ("exos", "extreme_exos"), ("vsp", "extreme_vsp"),
                                   ("voss", "extreme_vsp"), ("nos", "extreme_nos"), ("slx", "extreme_slx")):
                    if want in g:
                        return plat
        except Exception as e:
            if "auth" in type(e).__name__.lower():
                raise
        return self._quick_detect(ip, user, pw, extra=("show sys-info",))

    def _quick_detect(self, ip, user, pw, extra=()):
        from netmiko import ConnectHandler
        conn = ConnectHandler(device_type="terminal_server", host=ip, username=user, password=pw,
                              conn_timeout=self.timeout, auth_timeout=self.timeout)
        try:
            text = ""
            for cmd in ("show version",) + tuple(extra):
                text += _read_quiet(conn, cmd, 20)
                conn.write_channel(" q\n")
                plat = detect_platform(text)
                if plat:
                    return plat
        finally:
            conn.disconnect()
        return None

    def collect(self, ip, plat_hint=None, name_hint=""):
        from netmiko import ConnectHandler
        meta = {"ip": ip, "platform": plat_hint, "name_hint": name_hint, "status": "failed", "error": "",
                "collected_at": dt.datetime.now().isoformat(timespec="seconds")}
        raw = {}
        attempts = list(self.creds)
        timeouts = 0
        while attempts:
            user, pw, secret = attempts.pop(0)
            try:
                plat = plat_hint or self._detect(ip, user, pw)
                if plat not in SUPPORTED:
                    meta["error"] = "could not identify a supported platform"
                    break
                meta["platform"] = plat_hint = plat
                t = self.timeout * (1 + timeouts)
                extra = {}
                if self.debug:
                    os.makedirs(os.path.join(self.out_dir, "debug"), exist_ok=True)
                    extra = {"session_log": os.path.join(self.out_dir, "debug", f"{ip}.log"),
                             "session_log_file_mode": "append"}

                def connect():
                    return ConnectHandler(device_type=plat, host=ip, username=user, password=pw, secret=secret or "",
                                          conn_timeout=t, auth_timeout=t, banner_timeout=t, fast_cli=False, **extra)

                paged = False

                def check_paging():
                    nonlocal paged
                    if plat not in PAGING_CMD:
                        return
                    try:
                        r = conn.send_command(PAGING_CMD[plat], read_timeout=30)
                    except Exception:
                        r = "syntax error"
                    if INVALID_RE.search(r) or "unknown argument" in r:
                        if not paged:
                            self.log(f"  .. {name_hint or ip} ({ip}): this login can't turn off paging, "
                                     f"answering --More-- prompts instead")
                        paged = True

                def send(cmd):
                    if paged:
                        return send_paged(conn, cmd, self.cmd_timeout)
                    return conn.send_command(cmd, read_timeout=self.cmd_timeout)

                def run(cmd):
                    nonlocal conn
                    try:
                        return send(cmd)
                    except Exception as e:
                        first_err = e
                    self.log(f"  .. {name_hint or ip} ({ip}): '{cmd}' failed, reconnecting and retrying once")
                    try:
                        conn.disconnect()
                    except Exception:
                        pass
                    try:
                        conn = connect()
                        check_paging()
                        return send(cmd)
                    except Exception as e:
                        err = " ".join(ln.strip() for ln in str(e or first_err).splitlines() if ln.strip())
                        self.log(f"  !! {name_hint or ip} ({ip}): '{cmd}' failed again: {err[:120]}")
                        return f"% topomap: command failed: {cmd}: {type(e).__name__}: {err[:300]}"

                conn = connect()
                check_paging()
                try:
                    try:
                        if secret and not conn.check_enable_mode():
                            conn.enable()
                    except Exception:
                        pass
                    meta["prompt"] = conn.find_prompt()
                    meta["hostname"] = prompt_to_host(meta["prompt"])
                    for key, cmds in COMMANDS[plat]:
                        for cmd in ([cmds] if isinstance(cmds, str) else cmds):
                            out = run(cmd)
                            raw[key] = out
                            if not INVALID_RE.search(out[:400]):
                                break
                    if plat == "extreme_nos":
                        rbs = re.findall(r"(?m)^\s*(\d+)\s+>?(?:[0-9A-Fa-f]{2}:){7}[0-9A-Fa-f]{2}", raw.get("vcs", ""))
                        have = set(re.findall(r"Rbridge-id:\s*(\d+)", raw.get("isl", "")))
                        for rb in rbs:
                            if rb in have:
                                continue
                            out = run(f"show fabric isl rbridge-id {rb}")
                            if not INVALID_RE.search(out[:400]):
                                raw["isl"] = (raw.get("isl") or "") + "\n" + out
                finally:
                    conn.disconnect()
                meta["status"], meta["error"] = "ok", ""
                break
            except Exception as e:
                lines = [ln.strip() for ln in str(e).splitlines() if ln.strip()]
                meta["error"] = f"{type(e).__name__}: {' '.join(lines)[:300] if lines else 'no details'}"
                raw = {}
                name = type(e).__name__.lower()
                if ("timeout" in name or "ssh" in name) and timeouts < 2:
                    timeouts += 1
                    self.log(f"  .. {name_hint or ip} ({ip}): {type(e).__name__}, retry {timeouts}/2 in {10 * timeouts}s")
                    time.sleep(10 * timeouts)
                    attempts.insert(0, (user, pw, secret))
                    continue
                if "auth" not in type(e).__name__.lower():
                    break
        self.save_raw(meta, raw)
        return meta, raw

    def save_raw(self, meta, raw):
        name = prompt_to_host(meta.get("prompt", "")) or meta.get("name_hint") or meta["ip"]
        d = os.path.join(self.out_dir, "raw", re.sub(r"[^\w.\-]", "_", f"{name}_{meta['ip']}"))
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "meta.json"), "w") as fh:
            json.dump(meta, fh, indent=2)
        for k, v in raw.items():
            with open(os.path.join(d, f"{k}.txt"), "w", encoding="utf-8") as fh:
                fh.write(v or "")


# raw file loader
def load_raw_dir(raw_dir):
    out = []
    for name in sorted(os.listdir(raw_dir)):
        d = os.path.join(raw_dir, name)
        if not os.path.isdir(d):
            continue
        meta = {"ip": "", "status": "ok"}
        mp = os.path.join(d, "meta.json")
        if os.path.exists(mp):
            with open(mp) as fh:
                meta.update(json.load(fh))
        raw = {}
        for fn in os.listdir(d):
            if fn.endswith(".txt"):
                with open(os.path.join(d, fn), encoding="utf-8", errors="replace") as fh:
                    raw[fn[:-4]] = fh.read()
        if not meta.get("hostname") and not meta.get("prompt"):
            meta["hostname"] = name.split("_")[0]
        out.append((meta, raw))
    return out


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
    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        def submit(ip, plat, depth, hint):
            if ip in attempted or len(crawled) + len(pending) >= args.max_devices:
                return
            attempted.add(ip)
            collector.log(f"  -> {hint or ip} ({ip}) [{plat or 'auto'}] depth {depth}")
            pending[ex.submit(collector.collect, ip, plat, hint)] = depth

        for ip in args.seeds:
            submit(ip, seed_type, 0, "")
        while pending:
            finished, _ = wait(list(pending), return_when=FIRST_COMPLETED)
            results = []
            for fut in finished:
                depth = pending.pop(fut)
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
    return crawled, failed, skip_reason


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
def build_topology(crawled, failed, skip_reason, seeds_keys, split_vcs=True):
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
                        vpc_domain=f.get("vpc", {}).get("domain", ""), vcs=d.get("vcs") or {})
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
                                 fabric=k, rbridge=rb)
    for k, d in failed.items():
        nodes[k] = dict(id=k, name=d["name"], ip=d["ip"], platform=d["platform"] or "",
                        vendor=VENDOR.get(d["platform"], "other"), model="", version="", serial="",
                        status="failed", reason=d["error"], kind="switch", endpoint=False, stack=0,
                        vlans="", root_vlans="", vpc_domain="")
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
                                 vpc_domain="")
            elif nodes[rk]["status"] != "ok" and not nodes[rk]["ip"] and n["ip"]:
                nodes[rk]["ip"] = n["ip"]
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
        if n["status"] == "not_crawled" and n["kind"] == "switch":
            issue("info", f"Neighbor switch {n['name']} was not crawled: {n['reason'] or 'unknown reason'}", node=k)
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


# output write
def write_outputs(out_dir, nodes, links, issues, stp_roots, title, seeds, layout="web"):
    os.makedirs(out_dir, exist_ok=True)
    vlan_names = {}
    for n in nodes.values():
        pass
    node_issues = defaultdict(list)
    link_issues = defaultdict(list)
    for i in issues:
        if i["node"]:
            node_issues[i["node"]].append({"sev": i["sev"], "msg": i["msg"]})
        if i["link"]:
            for lid in [i["link"]] + i.get("also", []):
                link_issues[lid].append({"sev": i["sev"], "msg": i["msg"]})
    for k, n in nodes.items():
        n["issues"] = node_issues.get(k, [])
    for L in links:
        L["issues"] = link_issues.get(L["id"], [])
    data = {"title": title, "generated": dt.datetime.now().strftime("%Y-%m-%d %H:%M"), "seeds": seeds,
            "tool": f"topomap {TOOL_VERSION}", "nodes": list(nodes.values()), "links": links,
            "issues": issues, "stpRoots": stp_roots, "vlanNames": VLAN_NAMES, "layout": layout}
    # json write
    with open(os.path.join(out_dir, "topology.json"), "w") as fh:
        json.dump(data, fh, indent=1, default=list)
    payload = json.dumps(data, default=list).replace("</", "<\\/")
    page = HTML_TEMPLATE.replace("__TITLE__", htmlmod.escape(title)).replace("__DATA__", payload)
    # html write
    with open(os.path.join(out_dir, "topology.html"), "w", encoding="utf-8") as fh:
        fh.write(page)
    # devices csv write
    with open(os.path.join(out_dir, "devices.csv"), "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["name", "ip", "platform", "model", "version", "serial", "status", "kind", "stp_root_vlans", "note"])
        for n in sorted(nodes.values(), key=lambda n: n["name"].lower()):
            w.writerow([n["name"], n["ip"], PLATFORM_LABEL.get(n["platform"], n["platform"]), n["model"], n["version"],
                        n["serial"], n["status"], n["kind"], n["root_vlans"],
                        n["reason"] or vcs_note(n)])
    # links csv write
    with open(os.path.join(out_dir, "links.csv"), "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["device_a", "port_a", "lag_a", "device_b", "port_b", "lag_b", "mode_a", "mode_b", "native_a",
                    "native_b", "vlans_a", "vlans_b", "stp_blocked_a", "stp_blocked_b", "discovered_by", "issues",
                    "speed", "speed_source", "media", "port_type_a", "port_type_b"])
        for L in links:
            for m in L["members"]:
                w.writerow([nodes[L["a"]]["name"], m["a_if"], L["a_lag"], nodes[L["b"]]["name"], m["b_if"], L["b_lag"],
                            L["a_mode"], L["b_mode"], L["a_native"], L["b_native"], L["a_vlans"], L["b_vlans"],
                            L["a_blocked"] or ("yes" if L["a_blocked_any"] else ""),
                            L["b_blocked"] or ("yes" if L["b_blocked_any"] else ""),
                            "/".join(m["sources"]), " | ".join(i["msg"] for i in L["issues"]),
                            fmt_speed(m["speed"]), m["speed_src"], f"{m['phy']} {m['media']}".strip(),
                            fmt_speed(m["a_cls"]), fmt_speed(m["b_cls"])])
    # issues csv write
    with open(os.path.join(out_dir, "issues.csv"), "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["severity", "issue"])
        order = {"error": 0, "warn": 1, "info": 2}
        for i in sorted(issues, key=lambda i: order[i["sev"]]):
            w.writerow([i["sev"], i["msg"]])
    # drawio write
    write_drawio(os.path.join(out_dir, "topology.drawio"), nodes, links)


# vlan names
VLAN_NAMES = {}

# drawio write
DRAWIO_STYLE = {
    "cisco": "fillColor=#dae8fc;strokeColor=#6c8ebf;",
    "ruckus": "fillColor=#ffe6cc;strokeColor=#d79b00;",
    "extreme": "fillColor=#e1d5e7;strokeColor=#9673a6;",
    "other": "fillColor=#f5f5f5;strokeColor=#666666;",
}


def vcs_note(n):
    if n.get("fabric") and n["fabric"] != n["id"]:
        return f"VCS fabric member (rbridge {n['rbridge']}), managed through {n['fabric']}"
    v = n.get("vcs") or {}
    if len(v) < 2:
        return ""
    return "VCS fabric: " + ", ".join(f"rbridge {rb} {nm}" for rb, nm in sorted(v.items(), key=lambda kv: int(kv[0])))


def write_drawio(path, nodes, links, include_endpoints=False):
    esc = lambda s: htmlmod.escape(str(s), quote=True)
    cells = ['<mxCell id="0"/>', '<mxCell id="1" parent="0"/>']
    ids = {}
    for i, n in enumerate(nodes.values()):
        if n["endpoint"] and not include_endpoints:
            continue
        nid = f"n{i}"
        ids[n["id"]] = nid
        style = "rounded=1;whiteSpace=wrap;html=1;arcSize=12;" + DRAWIO_STYLE.get(n["vendor"], DRAWIO_STYLE["other"])
        if n["status"] != "ok":
            style += "dashed=1;" + ("strokeColor=#b85450;" if n["status"] == "failed" else "")
        label = f"<b>{esc(n['name'])}</b><br>{esc(n['model'])}<br>{esc(n['ip'])}"
        if len(n.get("vcs") or {}) > 1:
            label += "<br><i>VCS: " + esc(", ".join(n["vcs"][rb] for rb in sorted(n["vcs"], key=int))) + "</i>"
        cells.append(f'<mxCell id="{nid}" value="{esc(label)}" style="{style}" vertex="1" parent="1">'
                     f'<mxGeometry x="{n["x"] - 80:.0f}" y="{n["y"] - 30:.0f}" width="160" height="60" as="geometry"/></mxCell>')
    for j, L in enumerate(links):
        if L["a"] not in ids or L["b"] not in ids:
            continue
        eid = f"e{j}"
        lag = bool(L["a_lag"] or L["b_lag"])
        style = f"endArrow=none;html=1;rounded=0;strokeWidth={4 if lag else 2};"
        if L["a_blocked"] or L["b_blocked"] or L["a_blocked_any"] or L["b_blocked_any"]:
            style += "dashed=1;strokeColor=#e04f16;"
        mid = L.get("speed_label") or (f"x{len(L['members'])}" if len(L["members"]) > 1 else "")
        cells.append(f'<mxCell id="{eid}" value="{esc(mid)}" style="{style}" edge="1" parent="1" '
                     f'source="{ids[L["a"]]}" target="{ids[L["b"]]}"><mxGeometry relative="1" as="geometry"/></mxCell>')
        for k, (lbl, x) in enumerate(((L["a_label"], -0.7), (L["b_label"], 0.7))):
            cells.append(f'<mxCell id="{eid}l{k}" value="{esc(lbl)}" style="edgeLabel;html=1;align=center;'
                         f'verticalAlign=middle;resizable=0;points=[];fontSize=10;" vertex="1" connectable="0" '
                         f'parent="{eid}"><mxGeometry x="{x}" relative="1" as="geometry"><mxPoint as="offset"/>'
                         f'</mxGeometry></mxCell>')
    xml = ('<mxfile host="topomap"><diagram name="L2 Topology" id="l2"><mxGraphModel grid="1" gridSize="10" '
           'guides="1" tooltips="1" connect="1" arrows="0" fold="1" page="0" pageScale="1" math="0" shadow="0">'
           '<root>' + "".join(cells) + '</root></mxGraphModel></diagram></mxfile>')
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(xml)


# html template
HTML_TEMPLATE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>__TITLE__</title>
<style>
:root{--bg:#f6f7f9;--panel:#fff;--fg:#1d2330;--muted:#667085;--line:#8a94a6;--border:#d6dae1;
--cisco:#2f6fdb;--cisco-bg:#e9f0fd;--ruckus:#d9771e;--ruckus-bg:#fdf1e4;--extreme:#7c4dcc;--extreme-bg:#f1eafb;
--other:#7a8496;--other-bg:#eef0f3;--err:#d92d20;--warn:#d48806;--info:#2e90fa;--ok:#12b76a;--blk:#e04f16;--hl:#7a5af8}
@media (prefers-color-scheme:dark){:root:not([data-theme=light]){--bg:#10141b;--panel:#171c25;--fg:#e6e9ef;--muted:#98a2b3;
--line:#6b7485;--border:#2a3140;--cisco:#6f9ff2;--cisco-bg:#18253d;--ruckus:#f0a25a;--ruckus-bg:#36250f;--extreme:#b18ef0;
--extreme-bg:#291f3d;--other:#98a2b3;--other-bg:#222934}}
:root[data-theme=dark]{--bg:#10141b;--panel:#171c25;--fg:#e6e9ef;--muted:#98a2b3;--line:#6b7485;--border:#2a3140;
--cisco:#6f9ff2;--cisco-bg:#18253d;--ruckus:#f0a25a;--ruckus-bg:#36250f;--extreme:#b18ef0;--extreme-bg:#291f3d;
--other:#98a2b3;--other-bg:#222934}
*{box-sizing:border-box}
html,body{margin:0;height:100%}
body{display:flex;flex-direction:column;background:var(--bg);color:var(--fg);font:13px/1.45 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
header{display:flex;flex-wrap:wrap;gap:8px 16px;align-items:center;padding:8px 16px;border-bottom:1px solid var(--border);background:var(--panel)}
header h1{font-size:15px;margin:0}
.meta{color:var(--muted);font-size:12px}
.ctl{display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-left:auto}
.ctl label{display:flex;gap:4px;align-items:center;color:var(--muted)}
input[type=search],select,button{font:inherit;color:var(--fg);background:var(--bg);border:1px solid var(--border);border-radius:6px;padding:4px 8px}
button{cursor:pointer}button:hover{border-color:var(--hl)}
main{flex:1;display:flex;min-height:0}
#wrap{flex:1;position:relative;min-width:0}
svg#map{width:100%;height:100%;display:block;cursor:grab;touch-action:none;user-select:none}
svg#map.panning{cursor:grabbing}
aside{width:380px;border-left:1px solid var(--border);background:var(--panel);overflow:auto;padding:14px 16px}
@media (max-width:820px){main{flex-direction:column}aside{width:auto;height:42%;border-left:0;border-top:1px solid var(--border)}}
aside h2{font-size:15px;margin:0 0 6px}
aside h3{font-size:12px;text-transform:uppercase;letter-spacing:.04em;color:var(--muted);margin:16px 0 6px}
.kv{width:100%;border-collapse:collapse;font-size:12px}
.kv td{padding:3px 6px 3px 0;vertical-align:top;border-bottom:1px solid var(--border);word-break:break-word}
.kv td:first-child{color:var(--muted);white-space:nowrap;width:1%}
.kv th{text-align:left;font-weight:600;padding:3px 6px 3px 0;border-bottom:1px solid var(--border)}
.iss{border-left:3px solid var(--info);padding:4px 8px;margin:4px 0;background:var(--bg);border-radius:0 4px 4px 0;cursor:pointer;font-size:12px}
.iss.error{border-color:var(--err)}.iss.warn{border-color:var(--warn)}
.iss:hover{outline:1px solid var(--border)}
.pill{display:inline-block;padding:0 6px;border-radius:9px;font-size:11px;background:var(--bg);border:1px solid var(--border);margin-right:4px}
.pill.error{color:var(--err)}.pill.warn{color:var(--warn)}.pill.info{color:var(--info)}
.stats{display:grid;grid-template-columns:repeat(3,1fr);gap:6px;margin:8px 0}
.stat{background:var(--bg);border-radius:6px;padding:6px 8px}.stat b{display:block;font-size:17px}
.stat span{color:var(--muted);font-size:11px}
.legend div{display:flex;align-items:center;gap:8px;margin:3px 0;font-size:12px}
.sw{width:22px;height:12px;border-radius:3px;border:1.5px solid}
.lnk{width:26px;height:0;border-top:2px solid var(--line)}
a.nb{color:var(--hl);cursor:pointer;text-decoration:none}a.nb:hover{text-decoration:underline}
.link{fill:none;stroke:var(--line);stroke-width:2}
.link.lag{stroke-width:5}
.link.bw{stroke-width:var(--bw)}
.link.isl{stroke:var(--extreme);stroke-dasharray:1 5;stroke-linecap:round}
.fabric{fill:var(--extreme-bg);fill-opacity:.45;stroke:var(--extreme);stroke-width:1.5;stroke-dasharray:7 4}
.fablbl{font-size:12px;font-weight:700;fill:var(--extreme)}
.link.bw.sel{stroke-width:calc(var(--bw) + 2px)}
.link.onesided{stroke-dasharray:2 4}
.link.blocked{stroke:var(--blk);stroke-dasharray:8 5}
.link.carry{stroke:var(--hl)}
.link.sel{stroke:var(--hl);stroke-width:4}
.link.lag.sel{stroke-width:7}
.hit{fill:none;stroke:transparent;stroke-width:14;cursor:pointer}
.dim{opacity:.13}
.node{cursor:pointer}
.node rect,.node circle{fill:var(--other-bg);stroke:var(--other);stroke-width:1.5}
.node.cisco rect,.node.cisco circle{fill:var(--cisco-bg);stroke:var(--cisco)}
.node.ruckus rect,.node.ruckus circle{fill:var(--ruckus-bg);stroke:var(--ruckus)}
.node.extreme rect,.node.extreme circle{fill:var(--extreme-bg);stroke:var(--extreme)}
.node.nc rect,.node.nc circle{stroke-dasharray:5 3}
.node.failed rect{stroke:var(--err);stroke-dasharray:5 3}
.node.sel rect,.node.sel circle,.node.match rect,.node.match circle{stroke:var(--hl);stroke-width:3}
.node text{pointer-events:none}
.nm{font-weight:600;font-size:12px;fill:var(--fg)}
.sub{font-size:10px;fill:var(--muted)}
.epl{font-size:9px;font-weight:700;fill:var(--fg)}
.plabel{font-size:10px;fill:var(--muted);paint-order:stroke;stroke:var(--bg);stroke-width:3px;stroke-linejoin:round;pointer-events:none}
.mlabel{font-size:10px;font-weight:600;fill:var(--fg);paint-order:stroke;stroke:var(--bg);stroke-width:3px;pointer-events:none}
.root rect{fill:var(--ok);stroke:none}.root text{fill:#fff;font-size:9px;font-weight:700}
.dot.error{fill:var(--err)}.dot.warn{fill:var(--warn)}.dot.info{fill:var(--info)}
#zoom{position:absolute;right:12px;bottom:12px;display:flex;flex-direction:column;gap:4px}
#zoom button{width:32px;height:32px;padding:0;background:var(--panel)}
.hidden{display:none}
</style></head>
<body>
<header>
  <h1 id="ttl"></h1><span class="meta" id="gen"></span>
  <div class="ctl">
    <input type="search" id="q" placeholder="Find device / IP" size="16">
    <label>VLAN <select id="vlan"><option value="">all</option></select></label>
    <label><input type="checkbox" id="ep"> endpoints</label>
    <label>Layout <select id="layout" title="How devices are arranged"><option value="web">Web</option><option value="stack">Stack</option></select></label>
    <label><input type="checkbox" id="lb" checked> port labels</label>
    <label><input type="checkbox" id="sp" checked> speeds</label>
    <button id="reset" title="Re-run the layout (undoes any dragging)">Re-layout</button>
  </div>
</header>
<main>
  <div id="wrap"><svg id="map" aria-label="Layer 2 topology map"></svg>
    <div id="zoom"><button id="zi" aria-label="Zoom in">+</button><button id="zo" aria-label="Zoom out">&minus;</button><button id="fit" aria-label="Fit">&#x2922;</button></div>
  </div>
  <aside id="panel"></aside>
</main>
<script type="application/json" id="topo-data">__DATA__</script>
<script>
(function(){
const D=JSON.parse(document.getElementById('topo-data').textContent);
const NS='http://www.w3.org/2000/svg',W=164,H=50;
const $=s=>document.querySelector(s), svg=$('#map'), panel=$('#panel');
function el(t,a,p){const e=document.createElementNS(NS,t);if(a)for(const k in a)e.setAttribute(k,a[k]);if(p)p.appendChild(e);return e}
function esc(s){return String(s==null?'':s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]))}
function vset(s){const r=new Set();if(!s)return r;String(s).split(',').forEach(p=>{const m=p.split('-');if(m.length==2){for(let i=+m[0];i<=+m[1];i++)r.add(i)}else if(p!=='')r.add(+p)});return r}
const SEV={error:0,warn:1,info:2};
function worst(list){let w=null;list.forEach(i=>{if(w==null||SEV[i.sev]<SEV[w])w=i.sev});return w}
const PL={cisco_ios:'Cisco IOS/IOS-XE',cisco_nxos:'Cisco NX-OS',ruckus_fastiron:'Ruckus ICX',extreme_exos:'Extreme EXOS',extreme_vsp:'Extreme VOSS',extreme_nos:'Extreme/Brocade VDX (Network OS)',extreme_slx:'Extreme SLX-OS'};
$('#ttl').textContent=D.title;$('#gen').textContent='Generated '+D.generated+' · '+D.tool;document.title=D.title;

const N={};D.nodes.forEach(n=>{N[n.id]=n;n.x0=n.x;n.y0=n.y;n.links=[];n.vset=vset(n.vlans);n.rset=vset(n.root_vlans)});
const LK={};D.links.forEach(l=>{LK[l.id]=l;N[l.a].links.push(l);N[l.b].links.push(l);
  l.carry=vset(l.vlans);l.ba=vset(l.a_blocked);l.bb=vset(l.b_blocked);l.lag=!!(l.a_lag||l.b_lag)});
const pairs={};D.links.forEach(l=>{const k=[l.a,l.b].sort().join('|');(pairs[k]=pairs[k]||[]).push(l)});
Object.values(pairs).forEach(a=>a.forEach((l,i)=>l.off=(i-(a.length-1)/2)*24));
const vl=new Set();D.links.forEach(l=>l.carry.forEach(v=>vl.add(v)));D.nodes.forEach(n=>n.vset.forEach(v=>vl.add(v)));
[...vl].sort((a,b)=>a-b).forEach(v=>{const o=document.createElement('option');o.value=v;o.textContent=v+(D.vlanNames[v]?' - '+D.vlanNames[v]:'');$('#vlan').appendChild(o)});

const view={x:0,y:0,k:1};
const root=el('g',null,svg),gF=el('g',null,root),gL=el('g',null,root),gT=el('g',null,root),gN=el('g',null,root);
const FAB={};D.nodes.forEach(n=>{if(n.fabric)(FAB[n.fabric]=FAB[n.fabric]||{ms:[]}).ms.push(n)});
Object.values(FAB).forEach(f=>{if(f.ms.length<2)return;f.r=el('rect',{class:'fabric',rx:16},gF);
  f.t=el('text',{class:'fablbl'},gF);f.t.textContent='VCS fabric · '+f.ms.length+' switches'});
function drawFabric(){Object.values(FAB).forEach(f=>{if(!f.r)return;const P=26;
  const x0=Math.min(...f.ms.map(n=>n.x))-W/2-P,x1=Math.max(...f.ms.map(n=>n.x))+W/2+P,
        y0=Math.min(...f.ms.map(n=>n.y))-H/2-P-8,y1=Math.max(...f.ms.map(n=>n.y))+H/2+P;
  f.r.setAttribute('x',x0);f.r.setAttribute('y',y0);f.r.setAttribute('width',x1-x0);f.r.setAttribute('height',y1-y0);
  f.t.setAttribute('x',x0+14);f.t.setAttribute('y',y0+18)})}
function applyView(){root.setAttribute('transform',`translate(${view.x},${view.y}) scale(${view.k})`)}

D.links.forEach(l=>{
  l.g=el('g',null,gL);
  l.p=el('path',{class:'link'+(l.lag?' lag':'')+(l.one_sided?' onesided':'')},l.g);
  l.h=el('path',{class:'hit'},l.g);l.h.dataset.link=l.id;
  el('title',null,l.h).textContent=`${N[l.a].name} ${l.a_label} ⟷ ${N[l.b].name} ${l.b_label}`;
  l.ta=el('text',{class:'plabel','text-anchor':'middle'},gT);l.ta.textContent=l.a_label;
  l.tb=el('text',{class:'plabel','text-anchor':'middle'},gT);l.tb.textContent=l.b_label;
  l.tm=el('text',{class:'mlabel','text-anchor':'middle'},gT);
  if(l.speed_total){l.p.classList.add('bw');l.p.style.setProperty('--bw',bwWidth(l.speed_total)+'px')}
  if(l.isl)l.p.classList.add('isl');
  const w=worst(l.issues.filter(i=>i.sev!=='info'));if(w)l.dot=el('circle',{r:5,class:'dot '+w},gT);
});
D.nodes.forEach(n=>{
  const cls='node '+n.vendor+(n.status==='failed'?' failed':n.status!=='ok'?' nc':'');
  n.g=el('g',{class:cls},gN);n.g.dataset.node=n.id;
  if(n.endpoint){el('circle',{r:11},n.g);const t=el('text',{class:'epl','text-anchor':'middle',y:3},n.g);
    t.textContent={phone:'P',ap:'AP',host:'H'}[n.kind]||'?';}
  else{el('rect',{x:-W/2,y:-H/2,width:W,height:H,rx:8},n.g);
    const a=el('text',{class:'nm','text-anchor':'middle',y:-5},n.g);a.textContent=trunc(n.name+(vcsN(n)>1&&!n.fabric?' (VCS ×'+vcsN(n)+')':''),26);
    const b=el('text',{class:'sub','text-anchor':'middle',y:11},n.g);
    b.textContent=trunc([n.model,n.status==='failed'?'unreachable':n.ip].filter(Boolean).join(' · '),30);}
  n.badge=el('g',{class:'root hidden',transform:`translate(${W/2-22},${-H/2-8})`},n.g);
  el('rect',{width:34,height:14,rx:7},n.badge);el('text',{x:17,y:10.5,'text-anchor':'middle'},n.badge).textContent='ROOT';
  const w=worst(n.issues.filter(i=>i.sev!=='info'));
  if(w)el('circle',{r:5,class:'dot '+w,cx:n.endpoint?9:-W/2+6,cy:n.endpoint?-9:-H/2+6},n.g);
  el('title',null,n.g).textContent=n.name+(n.ip?' ('+n.ip+')':'')+(n.reason?'\n'+n.reason:'')+(vcsN(n)>1?'\nVCS fabric: '+vcsList(n):'');
});
function vcsN(n){return Object.keys(n.vcs||{}).length}
function vcsList(n){return Object.keys(n.vcs||{}).sort((a,b)=>a-b).map(rb=>rb+' '+n.vcs[rb]).join(', ')}
function portOwner(id,p){const n=N[id];if(!n||vcsN(n)<2||n.fabric)return '';const m=/^\D*(\d+)\/\d+\/\d+/.exec(p||'');return m&&n.vcs[m[1]]?' ['+n.vcs[m[1]]+']':''}
function trunc(s,n){s=String(s||'');return s.length>n?s.slice(0,n-1)+'…':s}

function bez(a,c,b,t){const u=1-t;return[u*u*a[0]+2*u*t*c[0]+t*t*b[0],u*u*a[1]+2*u*t*c[1]+t*t*b[1]]}
function inside(n,p){return n.endpoint?Math.hypot(p[0]-n.x,p[1]-n.y)<14:Math.abs(p[0]-n.x)<W/2+3&&Math.abs(p[1]-n.y)<H/2+3}
function exitT(a,c,b,n,fromA){for(let i=0;i<=50;i++){const t=fromA?i/100:1-i/100;if(!inside(n,bez(a,c,b,t)))return t}return .5}
function place(t,p,dy){t.setAttribute('x',p[0].toFixed(1));t.setAttribute('y',(p[1]+(dy||0)).toFixed(1))}
function drawLink(l){
  const A=N[l.a],B=N[l.b],a=[A.x,A.y],b=[B.x,B.y],dx=b[0]-a[0],dy=b[1]-a[1],len=Math.hypot(dx,dy)||1;
  const c=[(a[0]+b[0])/2-dy/len*l.off*2,(a[1]+b[1])/2+dx/len*l.off*2];
  const d=`M${a[0]},${a[1]} Q${c[0]},${c[1]} ${b[0]},${b[1]}`;l.p.setAttribute('d',d);l.h.setAttribute('d',d);
  place(l.ta,bez(a,c,b,Math.min(.45,exitT(a,c,b,A,true)+22/len)),3);
  place(l.tb,bez(a,c,b,Math.max(.55,exitT(a,c,b,B,false)-22/len)),3);
  const m=bez(a,c,b,.5);place(l.tm,m,-6);if(l.dot){l.dot.setAttribute('cx',m[0]);l.dot.setAttribute('cy',m[1])}
}
function bwWidth(mbps){return mbps<=1000?1.6:mbps<=2000?2.4:mbps<=10000?3.2:mbps<=25000?4.2:mbps<=50000?5.4:7}
function fmtSp(m){return !m?'':m>=1000?(m/1000)+'G':m+'M'}
function memberType(m){if(!m.speed)return '<span class="meta">unknown</span>';
  const caps=[m.a_cls,m.b_cls].filter(Boolean).map(fmtSp);
  return `<b>${esc(fmtSp(m.speed))}</b>${m.speed_src==='port type'?' <span class="meta">(guessed)</span>':m.speed_src==='LAG'?' <span class="meta">(same as other LAG members)</span>':''}`+
    (m.phy||m.media?'<br>'+esc([m.phy,m.media].filter(Boolean).join(' ')):'')+
    (caps.length?'<br><span class="meta">ports: '+esc(caps.join(' / '))+'</span>':'')}
function speedText(l){return l.speed_label?(l.speed_est?'≈':'')+l.speed_label:(l.members.length>1?'×'+l.members.length:'')}
function drawNode(n){n.g.setAttribute('transform',`translate(${n.x},${n.y})`)}

const GAPX=44,GAPY=84,EPS=26;
function mainIds(){return D.nodes.filter(n=>!n.endpoint).map(n=>n.id)}
function epKids(){const k={};D.nodes.filter(n=>n.endpoint).forEach(n=>{
  const p=n.links.map(l=>l.a===n.id?l.b:l.a).find(id=>!N[id].endpoint);(k[p||'']=k[p||'']||[]).push(n.id)});
  Object.values(k).forEach(a=>a.sort());return k}
function adjMap(){const A={};mainIds().forEach(id=>A[id]=new Set());
  D.links.forEach(l=>{if(A[l.a]&&A[l.b]&&l.a!==l.b){A[l.a].add(l.b);A[l.b].add(l.a)}});
  Object.values(FAB).forEach(f=>f.ms.forEach(x=>f.ms.forEach(y=>{if(x!==y&&A[x.id]&&A[y.id])A[x.id].add(y.id)})));return A}
function sameFab(u,v){return N[u].fabric&&N[u].fabric===N[v].fabric}
function components(A){const seen=new Set(),out=[];
  const order=Object.keys(A).sort((a,b)=>(N[a].hops===0?0:1)-(N[b].hops===0?0:1)||A[b].size-A[a].size||a.localeCompare(b));
  order.forEach(s=>{if(seen.has(s))return;const c=[s];seen.add(s);
    for(let i=0;i<c.length;i++)[...A[c[i]]].sort().forEach(v=>{if(!seen.has(v)){seen.add(v);c.push(v)}});out.push(c)});
  return out.sort((a,b)=>b.length-a.length)}
function layers(c,A){let roots=c.filter(id=>N[id].hops===0);
  if(!roots.length)roots=[c.slice().sort((a,b)=>A[b].size-A[a].size||a.localeCompare(b))[0]];
  const L={};roots.forEach(r=>L[r]=0);const q=[...roots];
  for(let i=0;i<q.length;i++){const u=q[i];[...A[u]].sort().forEach(v=>{if(L[v]==null){L[v]=L[u]+1;q.push(v)}})}
  return L}
function epGrid(n){const cols=Math.min(6,n);return{cols,rows:Math.ceil(n/Math.max(cols,1))}}

function layoutStack(){
  const A=adjMap(),kids=epKids(),pos={};let xoff=0;const SX=W+GAPX;
  components(A).forEach(c=>{
    const L=layers(c,A),nl=Math.max(...c.map(id=>L[id]))+1;
    const tiers=[...Array(nl)].map((_,i)=>c.filter(id=>L[id]===i).sort());
    const idx={};tiers.forEach(t=>t.forEach((id,j)=>idx[id]=(j+.5)/t.length));
    for(let it=0;it<16;it++){const down=it%2===0;
      const rng=[...Array(nl).keys()].filter(i=>down?i>0:i<nl-1);if(!down)rng.reverse();
      rng.forEach(i=>{const ref=down?i-1:i+1,b={};
        tiers[i].forEach(id=>{const ns=[...A[id]].filter(v=>L[v]===ref);b[id]=ns.length?ns.reduce((s,v)=>s+idx[v],0)/ns.length:idx[id]});
        tiers[i].sort((x,y)=>b[x]-b[y]||x.localeCompare(y));tiers[i].forEach((id,j)=>idx[id]=(j+.5)/tiers[i].length)})}
    const ROW=Math.max(8,Math.ceil(Math.sqrt(c.length)*1.4)),rows=[];
    tiers.forEach(t=>{const nr=Math.ceil(t.length/ROW),per=Math.ceil(t.length/nr);
      for(let j=0;j<t.length;j+=per)rows.push({ids:t.slice(j,j+per),first:j===0})});
    const width=Math.max(...rows.map(r=>r.ids.length))*SX;let y=0;
    rows.forEach((r,ri)=>{if(ri&&r.first)y+=34;
      const half=!r.first&&(rows[ri-1].ids.length-r.ids.length)%2===0?SX/2:0;
      const x0=xoff+(width-r.ids.length*SX)/2+SX/2+half;
      r.ids.forEach((id,j)=>pos[id]=[x0+j*SX,y]);
      const ep=showEP?Math.max(0,...r.ids.map(id=>epGrid((kids[id]||[]).length).rows)):0;
      y+=H+GAPY+(ep?ep*EPS+12:0)});
    xoff+=width+SX});
  Object.entries(kids).forEach(([p,ks])=>{if(!pos[p])return;const{cols}=epGrid(ks.length);
    ks.forEach((k,i)=>{const r=Math.floor(i/cols),cc=i%cols;pos[k]=[pos[p][0]+(cc-(cols-1)/2)*EPS,pos[p][1]+H/2+24+r*EPS]})});
  orphanEPs(pos,kids);return pos}

function layoutWeb(){
  const A0=adjMap(),kids=epKids(),pos={};const boxes=[];
  const rep={};mainIds().forEach(id=>rep[id]=N[id].fabric&&FAB[N[id].fabric]&&FAB[N[id].fabric].r?N[id].fabric:id);
  const A={};Object.keys(A0).forEach(id=>{const r=rep[id];A[r]=A[r]||new Set();A0[id].forEach(v=>{if(rep[v]!==r)A[r].add(rep[v])})});
  const block={};Object.entries(FAB).forEach(([k,f])=>{if(!f.r||!A[k])return;const cols=Math.min(3,f.ms.length),rows=Math.ceil(f.ms.length/cols);
    block[k]={cols,rows,ex:(cols-1)*(W+GAPX)/2+20,ey:(rows-1)*(H+GAPY*.6)/2+30}});
  components(A).forEach(c=>{
    const L=layers(c,A),ch={},par={};c.forEach(id=>ch[id]=[]);
    c.slice().sort((a,b)=>L[a]-L[b]||a.localeCompare(b)).forEach(id=>{if(!L[id])return;
      const p=[...A[id]].filter(v=>L[v]===L[id]-1).sort((x,y)=>A[y].size-A[x].size||x.localeCompare(y))[0];par[id]=p;ch[p].push(id)});
    const leaves={},cnt=id=>leaves[id]=ch[id].length?ch[id].reduce((s,k)=>s+cnt(k),0):1;
    const roots=c.filter(id=>!L[id]);roots.forEach(cnt);
    const nl=Math.max(...c.map(id=>L[id]))+1,perL=[...Array(nl)].map((_,i)=>c.filter(id=>L[id]===i).length);
    const rad=[roots.length>1?roots.length*(W+GAPX)/(2*Math.PI):0];
    for(let i=1;i<nl;i++)rad[i]=Math.max(rad[i-1]+W*.8+GAPY*.6,perL[i]*(W*.62)/(2*Math.PI));
    const ang={},place=(id,a0,a1)=>{ang[id]=(a0+a1)/2;let a=a0;
      ch[id].sort((x,y)=>leaves[y]-leaves[x]||x.localeCompare(y)).forEach(k=>{const sp=(a1-a0)*leaves[k]/leaves[id];place(k,a,a+sp);a+=sp})};
    const tot=roots.reduce((s,r)=>s+leaves[r],0);let a=-Math.PI/2;
    roots.forEach(r=>{const sp=2*Math.PI*leaves[r]/tot;place(r,a,a+sp);a+=sp});
    const P={};c.forEach(id=>P[id]=[rad[L[id]]*Math.cos(ang[id]),rad[L[id]]*Math.sin(ang[id])]);
    const ext={},exy={};c.forEach(id=>{const k=showEP?(kids[id]||[]).length:0;ext[id]=k?24+Math.ceil(k/10)*EPS:0;exy[id]=ext[id];
      if(block[id]){ext[id]+=block[id].ex;exy[id]+=block[id].ey}});
    const E=[];c.forEach(u=>A[u].forEach(v=>{if(u<v)E.push([u,v])}));
    const K=W*.95,IT=c.length>150?220:320;let T=K*.6;
    for(let it=0;it<IT;it++){const d={};c.forEach(id=>d[id]=[0,0]);
      for(let i=0;i<c.length;i++){const u=c[i],pu=P[u];for(let j=i+1;j<c.length;j++){const v=c[j],pv=P[v];
        let dx=pu[0]-pv[0],dy=pu[1]-pv[1],q=dx*dx+dy*dy;if(q<1){dx=(i-j)%3||1;dy=1;q=dx*dx+dy*dy}
        if(q>K*K*16)continue;const f=K*K/q;d[u][0]+=dx*f;d[u][1]+=dy*f;d[v][0]-=dx*f;d[v][1]-=dy*f}}
      E.forEach(([u,v])=>{const dx=P[u][0]-P[v][0],dy=P[u][1]-P[v][1],dist=Math.hypot(dx,dy)||1,f=dist/(sameFab(u,v)?K*.35:K);
        d[u][0]-=dx*f;d[u][1]-=dy*f;d[v][0]+=dx*f;d[v][1]+=dy*f});
      c.forEach(id=>{const g=L[id]===0?.12:.02;d[id][0]-=P[id][0]*g;d[id][1]-=P[id][1]*g;
        const m=Math.hypot(d[id][0],d[id][1])||1,s=Math.min(m,T)/m;P[id][0]+=d[id][0]*s;P[id][1]+=d[id][1]*s});
      if(it>IT*.4)for(let pass=0;pass<2;pass++)for(let i=0;i<c.length;i++)for(let j=i+1;j<c.length;j++){
        const u=c[i],v=c[j],dx=P[u][0]-P[v][0],dy=P[u][1]-P[v][1];
        const ox=W+GAPX*.6+ext[u]+ext[v]-Math.abs(dx),oy=H+GAPY*.5+exy[u]+exy[v]-Math.abs(dy);
        if(ox>0&&oy>0){if(ox/(W+GAPX)<oy/(H+GAPY)){const s=(dx<0?-1:1)*ox/2;P[u][0]+=s;P[v][0]-=s}
          else{const s=(dy<0?-1:1)*oy/2;P[u][1]+=s;P[v][1]-=s}}}
      T=Math.max(2,T*.985)}
    const cc=[];c.forEach(id=>{if(!block[id]){cc.push(id);return}
      const b=block[id],ms=FAB[id].ms.map(n=>n.id),slots=[];
      for(let r=0;r<b.rows;r++)for(let q=0;q<b.cols;q++)slots.push([P[id][0]+(q-(b.cols-1)/2)*(W+GAPX),P[id][1]+(r-(b.rows-1)/2)*(H+GAPY*.6)]);
      const want={};ms.forEach(m=>{const ns=[...A0[m]].filter(v=>rep[v]!==id&&P[rep[v]]);
        want[m]=ns.length?[ns.reduce((s,v)=>s+P[rep[v]][0],0)/ns.length,ns.reduce((s,v)=>s+P[rep[v]][1],0)/ns.length]:P[id]});
      const free=slots.slice();ms.slice().sort((x,y)=>A0[y].size-A0[x].size).forEach(m=>{
        let bi=0,bd=1e18;free.forEach((sl,i)=>{const d=(sl[0]-want[m][0])**2+(sl[1]-want[m][1])**2;if(d<bd){bd=d;bi=i}});
        P[m]=free.splice(bi,1)[0];cc.push(m)})});
    c=cc;
    const xs=c.map(id=>P[id][0]),ys=c.map(id=>P[id][1]);
    boxes.push({c,P,x0:Math.min(...xs)-W,x1:Math.max(...xs)+W,y0:Math.min(...ys)-H*2,y1:Math.max(...ys)+H*2})});
  let xoff=0;boxes.forEach(b=>{b.c.forEach(id=>pos[id]=[b.P[id][0]-b.x0+xoff,b.P[id][1]-b.y0]);xoff+=b.x1-b.x0+W});
  Object.entries(kids).forEach(([p,ks])=>{if(!pos[p])return;const A2=[...(A0[p]||[])].filter(v=>pos[v]);
    let ax=0,ay=0;A2.forEach(v=>{ax+=pos[v][0]-pos[p][0];ay+=pos[v][1]-pos[p][1]});const base=A2.length?Math.atan2(-ay,-ax):Math.PI/2;
    ks.forEach((k,i)=>{const ring=Math.floor(i/10),inRing=Math.min(10,ks.length-ring*10),r=W/2+18+ring*EPS;
      const t=base+((i%10)-(inRing-1)/2)*(Math.PI*2/Math.max(inRing,6))*.55;pos[k]=[pos[p][0]+r*Math.cos(t),pos[p][1]+r*.62*Math.sin(t)]})});
  orphanEPs(pos,kids);return pos}
function orphanEPs(pos,kids){const ys=Object.values(pos).map(p=>p[1]);const y=(ys.length?Math.max(...ys):0)+120;
  (kids['']||[]).forEach((k,i)=>pos[k]=[i*40,y])}

let layoutKind='web';
function runLayout(kind,animate){layoutKind=kind;const pos=kind==='stack'?layoutStack():layoutWeb();
  const from={};D.nodes.forEach(n=>{from[n.id]=[n.x,n.y];const p=pos[n.id]||[n.x,n.y];n.tx=p[0];n.ty=p[1]});
  fit(true);
  if(!animate||window.matchMedia&&matchMedia('(prefers-reduced-motion: reduce)').matches){
    D.nodes.forEach(n=>{n.x=n.tx;n.y=n.ty});redraw();return}
  const t0=performance.now(),dur=650;
  (function step(t){const u=Math.min(1,(t-t0)/dur),e=u<.5?2*u*u:1-Math.pow(-2*u+2,2)/2;
    D.nodes.forEach(n=>{n.x=from[n.id][0]+(n.tx-from[n.id][0])*e;n.y=from[n.id][1]+(n.ty-from[n.id][1])*e});redraw();
    if(u<1)requestAnimationFrame(step)})(t0)}
function redraw(){D.nodes.forEach(drawNode);D.links.forEach(drawLink);drawFabric()}

let showEP=false,showLbl=true,showSpd=true,vlan=null,sel=null;
function visible(n){return !n.endpoint||showEP}
function blockedFor(l,v){return v==null?(l.ba.size||l.bb.size||l.a_blocked_any||l.b_blocked_any):(l.ba.has(v)||l.bb.has(v)||l.a_blocked_any||l.b_blocked_any)}
function applyFilter(){
  D.nodes.forEach(n=>{n.g.classList.toggle('hidden',!visible(n));
    const isRoot=vlan==null?n.rset.size>0:n.rset.has(vlan);n.badge.classList.toggle('hidden',!isRoot);
    const has=vlan==null||n.vset.has(vlan)||n.links.some(l=>l.carry.has(vlan));n.g.classList.toggle('dim',!has)});
  D.links.forEach(l=>{const vis=visible(N[l.a])&&visible(N[l.b]);
    [l.g,l.ta,l.tb,l.tm,l.dot].forEach(e=>e&&e.classList.toggle('hidden',!vis));
    [l.ta,l.tb].forEach(e=>e.classList.toggle('hidden',!vis||!showLbl));
    l.tm.textContent=showSpd?speedText(l):(l.members.length>1?'×'+l.members.length:'');
    const carries=vlan==null||l.carry.has(vlan);
    l.p.classList.toggle('blocked',carries&&!!blockedFor(l,vlan));
    l.p.classList.toggle('carry',vlan!=null&&carries);
    [l.g,l.ta,l.tb,l.tm,l.dot].forEach(e=>e&&e.classList.toggle('dim',!carries))});
}

function nb(id,label){return `<a class="nb" data-go="${esc(id)}">${esc(label)}</a>`}
function issueList(list){if(!list.length)return '<div class="meta">None</div>';
  return list.slice().sort((a,b)=>SEV[a.sev]-SEV[b.sev]).map(i=>`<div class="iss ${i.sev}" ${i.link?`data-link="${i.link}"`:i.node?`data-go="${esc(i.node)}"`:''}><span class="pill ${i.sev}">${i.sev}</span>${esc(i.msg)}</div>`).join('')}
function summary(){
  const ok=D.nodes.filter(n=>n.status==='ok').length,fail=D.nodes.filter(n=>n.status==='failed').length;
  const nc=D.nodes.filter(n=>n.status==='not_crawled'&&!n.endpoint).length,ep=D.nodes.filter(n=>n.endpoint).length;
  const c={error:0,warn:0,info:0};D.issues.forEach(i=>c[i.sev]++);
  let h=`<h2>Overview</h2><div class="stats">
  <div class="stat"><b>${ok}</b><span>switches mapped</span></div><div class="stat"><b>${D.links.length}</b><span>links</span></div>
  <div class="stat"><b>${fail}</b><span>unreachable</span></div><div class="stat"><b>${nc}</b><span>not crawled</span></div>
  <div class="stat"><b>${ep}</b><span>endpoints</span></div><div class="stat"><b>${vl.size}</b><span>VLANs seen</span></div></div>`;
  const roots=Object.entries(D.stpRoots);
  if(roots.length){const by={};roots.forEach(([v,ks])=>ks.forEach(k=>(by[k]=by[k]||[]).push(+v)));
    h+='<h3>STP root bridges</h3><table class="kv">'+Object.entries(by).map(([k,vs])=>`<tr><td>${nb(k,N[k].name)}</td><td>VLAN ${esc(compress(vs))}</td></tr>`).join('')+'</table>'}
  h+=`<h3>Findings <span class="pill error">${c.error}</span><span class="pill warn">${c.warn}</span><span class="pill info">${c.info}</span></h3>`+issueList(D.issues);
  h+=`<h3>Legend</h3><div class="legend">
  <div><span class="sw" style="background:var(--cisco-bg);border-color:var(--cisco)"></span>Cisco</div>
  <div><span class="sw" style="background:var(--ruckus-bg);border-color:var(--ruckus)"></span>Ruckus</div>
  <div><span class="sw" style="background:var(--extreme-bg);border-color:var(--extreme)"></span>Extreme</div>
  <div><span class="sw" style="background:var(--other-bg);border-color:var(--other);border-style:dashed"></span>Seen as neighbor, not logged into</div>
  <div><span class="sw" style="border-color:var(--err);border-style:dashed"></span>Login/collection failed</div>
  <div><span class="lnk" style="border-top-width:1.6px"></span><span class="lnk" style="border-top-width:3.2px;width:16px"></span><span class="lnk" style="border-top-width:7px;width:16px"></span>Thicker line = more bandwidth (1G → 10G → 40G+)</div>
  <div><span class="mlabel" style="font-size:11px;font-weight:600">2×10G</span>Link speed (LAG members × speed); ≈ = guessed from port type</div>
  <div><span class="lnk" style="border-top:2px dashed var(--blk)"></span>STP blocking on at least one end</div>
  <div><span class="lnk" style="border-top:2px dotted var(--line)"></span>Only one side reports the neighbor</div>
  <div><span class="sw" style="background:var(--ok);border-color:var(--ok);width:28px"></span>STP root (for selected VLAN, or any)</div></div>
  <p class="meta">Drag devices to rearrange · scroll to zoom · drag background to pan · pick a VLAN to trace it.</p>`;
  return h}
function compress(vs){vs=[...new Set(vs)].sort((a,b)=>a-b);const o=[];let s=vs[0],p=vs[0];for(let i=1;i<=vs.length;i++){if(vs[i]===p+1){p=vs[i];continue}o.push(p>s?s+'-'+p:''+s);s=p=vs[i]}return o.join(',')}
function nodePanel(n){
  const rows=[['IP',n.ip],['Platform',PL[n.platform]||n.platform],['Model',n.model],['Software',n.version],['Serial',n.serial],
    ['Stack units',n.stack||''],['VCS fabric',n.fabric?'rbridge '+n.rbridge+(n.fabric!==n.id?' · managed through '+N[n.fabric].name+(N[n.fabric].ip?' ('+N[n.fabric].ip+')':''):' · principal / login switch'):''],
    ['VCS fabric members',vcsN(n)>1?vcsList(n):''],['vPC domain',n.vpc_domain],['Status',n.status==='ok'?'collected':n.status==='failed'?'login/collection failed':'not logged into'],
    ['Why',n.reason],['STP root for VLAN',n.root_vlans],['VLANs defined',n.vlans]].filter(r=>r[1]);
  let h=`<p><a class="nb" data-go="">← Overview</a></p><h2>${esc(n.name)}</h2><table class="kv">${rows.map(r=>`<tr><td>${r[0]}</td><td>${esc(r[1])}</td></tr>`).join('')}</table>`;
  h+=`<h3>Links (${n.links.length})</h3><table class="kv"><tr><th>Local</th><th>Neighbor</th><th>Remote</th></tr>`+
    n.links.map(l=>{const me=l.a===n.id?'a':'b',ot=me==='a'?'b':'a';return `<tr><td><a class="nb" data-link="${l.id}">${esc(l[me+'_label'])}</a>${l.members.length>1?' ×'+l.members.length:''}</td><td>${nb(l[ot],N[l[ot]].name)}</td><td>${esc(l[ot+'_label'])}</td></tr>`}).join('')+'</table>';
  h+='<h3>Findings</h3>'+issueList(n.issues);return h}
function linkPanel(l){
  const A=N[l.a],B=N[l.b];const f=(s,k)=>l[s+'_'+k];
  const blk=s=>f(s,'blocked')||(f(s,'blocked_any')?'yes':'');
  const rows=[['Port / LAG',f('a','label'),f('b','label')],['Mode',f('a','mode'),f('b','mode')],
    ['Native / untagged',f('a','native'),f('b','native')],['VLANs',f('a','vlans'),f('b','vlans')],
    ['STP blocking',blk('a'),blk('b')],['Root port for VLAN',f('a','root'),f('b','root')],['vPC',f('a','vpc'),f('b','vpc')]]
    .filter(r=>r[1]!=null&&r[1]!==''||r[2]!=null&&r[2]!=='');
  const conn=l.speed_label?`<p><b>Connection:</b> ${esc(l.speed_label)}${l.members.length>1&&l.speed_total?' ('+esc(fmtSp(l.speed_total))+' total)':''}${l.media?' · '+esc(l.media):''}${l.speed_est?' <span class="meta">(speed partly guessed from port type)</span>':''}</p>`:'';
  let h=`<p><a class="nb" data-go="">← Overview</a></p><h2>${nb(A.id,A.name)} ⟷ ${nb(B.id,B.name)}</h2>${conn}
  <table class="kv"><tr><th></th><th>${esc(A.name)}</th><th>${esc(B.name)}</th></tr>${rows.map(r=>`<tr><td>${r[0]}</td><td>${esc(r[1]==null?'-':r[1])}</td><td>${esc(r[2]==null?'-':r[2])}</td></tr>`).join('')}</table>
  <h3>Physical links (${l.members.length})</h3><table class="kv"><tr><th>${esc(A.name)}</th><th>${esc(B.name)}</th><th>Type</th><th>Seen via</th></tr>`+
  l.members.map(m=>`<tr><td>${esc(m.a_if+portOwner(l.a,m.a_if))}${m.a_flag?' ('+esc(m.a_flag)+')':''}${m.a_desc?'<br><span class="meta">'+esc(m.a_desc)+'</span>':''}</td><td>${esc(m.b_if+portOwner(l.b,m.b_if))}${m.b_flag?' ('+esc(m.b_flag)+')':''}${m.b_desc?'<br><span class="meta">'+esc(m.b_desc)+'</span>':''}</td><td>${memberType(m)}</td><td>${esc(m.sources.join(', '))}</td></tr>`).join('')+'</table>';
  if(l.vlans)h+=`<h3>VLANs carried end to end</h3><div>${esc(l.vlans)}</div>`;
  h+='<h3>Findings</h3>'+issueList(l.issues);return h}
function select(kind,obj){
  D.nodes.forEach(n=>n.g.classList.remove('sel'));D.links.forEach(l=>l.p.classList.remove('sel'));
  sel=obj?{kind,obj}:null;
  if(kind==='n'){obj.g.classList.add('sel');panel.innerHTML=nodePanel(obj)}
  else if(kind==='l'){obj.p.classList.add('sel');panel.innerHTML=linkPanel(obj)}
  else panel.innerHTML=summary();
  panel.scrollTop=0}
panel.addEventListener('click',e=>{const t=e.target.closest('[data-go],[data-link]');if(!t)return;
  if(t.dataset.link){const l=LK[t.dataset.link];select('l',l);center((N[l.a].x+N[l.b].x)/2,(N[l.a].y+N[l.b].y)/2)}
  else if(t.dataset.go){const n=N[t.dataset.go];if(n.endpoint&&!showEP){showEP=true;$('#ep').checked=true;applyFilter()}select('n',n);center(n.x,n.y)}
  else select(null)});

function center(x,y){const r=svg.getBoundingClientRect();view.x=r.width/2-x*view.k;view.y=r.height/2-y*view.k;applyView()}
function fit(target){const ns=D.nodes.filter(visible);if(!ns.length)return;const r=svg.getBoundingClientRect();
  const X=n=>target===true?n.tx:n.x,Y=n=>target===true?n.ty:n.y;
  const x0=Math.min(...ns.map(X))-W,x1=Math.max(...ns.map(X))+W,y0=Math.min(...ns.map(Y))-H*1.5,y1=Math.max(...ns.map(Y))+H*1.5;
  view.k=Math.max(.08,Math.min(1.6,Math.min(r.width/(x1-x0),r.height/(y1-y0))));
  view.x=(r.width-(x1+x0)*view.k)/2;view.y=(r.height-(y1+y0)*view.k)/2;applyView()}
function zoomAt(px,py,f){const k=Math.max(.05,Math.min(5,view.k*f));view.x=px-(px-view.x)*k/view.k;view.y=py-(py-view.y)*k/view.k;view.k=k;applyView()}
svg.addEventListener('wheel',e=>{e.preventDefault();const r=svg.getBoundingClientRect();zoomAt(e.clientX-r.left,e.clientY-r.top,Math.exp(-e.deltaY*.0015))},{passive:false});
let drag=null;
svg.addEventListener('pointerdown',e=>{const ng=e.target.closest('[data-node]'),lk=e.target.closest('[data-link]');
  drag={sx:e.clientX,sy:e.clientY,moved:false,node:ng?N[ng.dataset.node]:null,link:lk?LK[lk.dataset.link]:null,vx:view.x,vy:view.y};
  if(drag.node){drag.ox=drag.node.x;drag.oy=drag.node.y}else svg.classList.add('panning');
  svg.setPointerCapture(e.pointerId)});
svg.addEventListener('pointermove',e=>{if(!drag)return;const dx=e.clientX-drag.sx,dy=e.clientY-drag.sy;
  if(Math.abs(dx)+Math.abs(dy)>3)drag.moved=true;if(!drag.moved)return;
  if(drag.node){const n=drag.node;n.x=drag.ox+dx/view.k;n.y=drag.oy+dy/view.k;drawNode(n);n.links.forEach(drawLink);if(n.fabric)drawFabric()}
  else{view.x=drag.vx+dx;view.y=drag.vy+dy;applyView()}});
svg.addEventListener('pointerup',()=>{if(drag&&!drag.moved){if(drag.node)select('n',drag.node);else if(drag.link)select('l',drag.link);else select(null)}
  drag=null;svg.classList.remove('panning')});
$('#zi').onclick=()=>{const r=svg.getBoundingClientRect();zoomAt(r.width/2,r.height/2,1.25)};
$('#zo').onclick=()=>{const r=svg.getBoundingClientRect();zoomAt(r.width/2,r.height/2,.8)};
$('#fit').onclick=()=>fit();
$('#reset').onclick=()=>runLayout(layoutKind,true);
$('#layout').onchange=e=>{try{localStorage.setItem('topomap-layout',e.target.value)}catch(_){}runLayout(e.target.value,true)};
$('#ep').onchange=e=>{showEP=e.target.checked;applyFilter();runLayout(layoutKind,true)};
$('#lb').onchange=e=>{showLbl=e.target.checked;applyFilter()};
$('#sp').onchange=e=>{showSpd=e.target.checked;applyFilter()};
$('#vlan').onchange=e=>{vlan=e.target.value===''?null:+e.target.value;applyFilter();if(!sel)select(null)};
$('#q').addEventListener('input',e=>{const q=e.target.value.trim().toLowerCase();
  D.nodes.forEach(n=>n.g.classList.toggle('match',!!q&&matches(n,q)))});
function matches(n,q){return n.name.toLowerCase().includes(q)||String(n.ip).includes(q)||(!n.fabric&&Object.values(n.vcs||{}).some(v=>v.toLowerCase().includes(q)))}
$('#q').addEventListener('keydown',e=>{if(e.key!=='Enter')return;const q=e.target.value.trim().toLowerCase();
  const n=q&&(D.nodes.find(n=>n.name.toLowerCase()===q)||D.nodes.find(n=>!n.endpoint&&matches(n,q))||D.nodes.find(n=>matches(n,q)));
  if(n){if(n.endpoint&&!showEP){showEP=true;$('#ep').checked=true;applyFilter()}select('n',n);view.k=Math.max(view.k,1);center(n.x,n.y)}});
let startLayout=D.layout==='stack'?'stack':'web';try{const v=localStorage.getItem('topomap-layout');if(v==='web'||v==='stack')startLayout=v}catch(_){}
const hashL=(location.hash.match(/\b(web|stack)\b/)||[])[1];if(hashL)startLayout=hashL;
$('#layout').value=startLayout;
applyFilter();select(null);requestAnimationFrame(()=>runLayout(startLayout,false));window.addEventListener('resize',()=>{});
})();
</script>
</body></html>
"""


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
                    help="only crawl neighbors inside this network (repeatable)")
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
    logging.getLogger("paramiko").addHandler(logging.NullHandler())

    out_dir = args.out or f"topomap-{dt.datetime.now():%Y%m%d-%H%M}"
    if args.from_raw:
        print(f"Rebuilding from {args.from_raw}")
        crawled, failed = {}, {}
        for meta, raw in load_raw_dir(args.from_raw):
            d = build_device(meta, raw)
            if d["status"] == "ok":
                if d["key"] in crawled:
                    crawled[d["key"]]["ips"].append(d["ip"])
                else:
                    crawled[d["key"]] = d
            else:
                failed[d["key"]] = d
        failed = {k: v for k, v in failed.items() if k not in crawled}
        skip = {}
        for d in crawled.values():
            for n in d["neighbors"]:
                if n["kind"] == "switch" and n["remote_key"] not in crawled and n["remote_key"] not in failed:
                    skip[n["remote_key"]] = ("no management IP advertised" if not n["ip"] else
                                             "not in the raw data set")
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
        crawled, failed, skip = crawl(args, collector)
        failed = {k: v for k, v in failed.items() if k not in crawled}
        seed_keys = {d["key"] for d in crawled.values() if set(d["ips"]) & set(args.seeds)} or \
                    {d["key"] for d in failed.values() if d["ip"] in args.seeds}

    if not crawled and not failed:
        sys.exit("Nothing collected.")
    nodes, links, issues, roots = build_topology(crawled, failed, skip, seed_keys, split_vcs=not args.merge_vcs)
    seed_keys = set(seed_keys) | {k for k, n in nodes.items() if n.get("fabric") in seed_keys}
    compute_layout(nodes, links, seed_keys, {k for ks in roots.values() for k in ks})
    for v, ks in roots.items():
        far = [k for k in ks if nodes[k]["hops"] >= 2]
        for k in far:
            issues.append({"sev": "warn", "node": k, "link": None,
                           "msg": f"{nodes[k]['name']} is STP root for VLAN {v} but sits {nodes[k]['hops']} hops from the "
                                  f"core - check bridge priorities"})
    global VLAN_NAMES
    VLAN_NAMES = {}
    for d in crawled.values():
        for v, nm in d["facts"]["vlans"].items():
            if nm and str(v) not in VLAN_NAMES:
                VLAN_NAMES[str(v)] = nm
    write_outputs(out_dir, nodes, links, issues, roots, args.title, sorted(seed_keys), args.layout)
    n_sw = len(crawled)
    print(f"\nDone: {n_sw} switches crawled, {len(failed)} failed, {len(links)} links, {len(issues)} findings.")
    print(f"Open {os.path.join(out_dir, 'topology.html')} in a browser.")


# entry point
if __name__ == "__main__":
    main()
