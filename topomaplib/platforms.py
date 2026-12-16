#
# TopoMap by Alex Palecki
# Version 2.0
#

from __future__ import annotations

import ipaddress
import re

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
              "ruckus_fastiron": "skip-page-display", "extreme_exos": "disable clipaging",
              "extreme_vsp": "terminal more disable"}
VENDOR = {"cisco_ios": "cisco", "cisco_nxos": "cisco", "ruckus_fastiron": "ruckus",
          "extreme_exos": "extreme", "extreme_vsp": "extreme",
          "extreme_nos": "extreme", "extreme_slx": "extreme"}
ANSIBLE_OS = {"cisco_ios": "cisco.ios.ios", "cisco_nxos": "cisco.nxos.nxos",
              "ruckus_fastiron": "community.network.icx", "extreme_exos": "community.network.exos",
              "extreme_vsp": "community.network.voss", "extreme_nos": "community.network.nos",
              "extreme_slx": "community.network.slxos"}
PLATFORM_LABEL = {"cisco_ios": "Cisco IOS/IOS-XE", "cisco_nxos": "Cisco NX-OS",
                  "ruckus_fastiron": "Ruckus ICX", "extreme_exos": "Extreme EXOS",
                  "extreme_vsp": "Extreme VOSS",
                  "extreme_nos": "Extreme/Brocade VDX (Network OS)", "extreme_slx": "Extreme SLX-OS",
                  "arista_eos": "Arista EOS (not supported)"}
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
    if "arista" in t:
        return "arista_eos"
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
    switchy = re.search(r"switch|catalyst|nexus|icx|ws-c|\bc9[2-6]\d\d|exos|voss|summit|vdx|slx", p)
    if "ap" in capset or (not switchy and re.search(
            r"\bair-|aironet|access point|\bap\b|ruckus wireless|\bcw91|wireless ap", p)):
        return "ap"
    netdev = switchy or re.search(
        r"cisco|procurve|aruba|arista|junos|juniper|cumulus|sonic|routeros|mikrotik|edgeswitch|unifi|\busw-|"
        r"fortiswitch|fortigate|ironware|fastiron|brocade|moxa|hirschmann|comware|huawei|\bh3c\b|mellanox|onyx|"
        r"networking|\bos10\b|powerconnect|netgear|allied tele|enterasys|extreme|nokia|firewall|pan-os", p)
    if not netdev and re.search(
            r"windows|vmware|\besxi?\b|proxmox|hyper-v|ubuntu|debian|centos|red hat|\brhel\b|rocky linux|almalinux|"
            r"fedora|suse|freebsd|truenas|synology|qnap|darwin|mac ?os|x86_64|amd64|\bidrac\b|\bilo\b|\bbmc\b|"
            r"ipmi|printer|laserjet|officejet|xerox|ricoh|lexmark|camera|\bups\b|\bpdu\b|flashblade|pure storage|"
            r"netapp|fw_version:|poweredge|proliant|optiplex|thinkpad|raspberry", p):
        return "host"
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
