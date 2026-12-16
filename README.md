# topomap - Layer 2 topology mapper - runs locally

## Note that I highly recommend disabling core dumps if possible on the enviornment you are running this on.

Logs into a seed switch over SSH, reads its CDP/LLDP/FDP/EDP neighbors, and keeps crawling outward
until it runs out of switches. Then it draws the L2 topology: links, LAGs, VLANs per link, STP root
bridges and blocked ports, and flags mismatches.

| Platform | netmiko type | Status |
|---|---|---|
| Cisco IOS / IOS-XE (Catalyst) | `cisco_ios` | full |
| Cisco NX-OS (Nexus) | `cisco_nxos` | full, incl. vPC |
| Ruckus ICX (FastIron) | `ruckus_fastiron` | full, STP shows blocked ports only (no root) |
| Extreme EXOS / Switch Engine | `extreme_exos` | neighbors, LAGs, VLANs, blocked ports |
| Extreme VOSS / Fabric Engine | `extreme_vsp` | best effort: neighbors, MLTs, VLAN membership |

**Read-only** It only runs `show` commands. Nothing is configured or saved on the switches.

## Setup

```
python -m pip install -r requirements.txt      # Python 3.8+
```

Run it from a machine that can SSH to the switch management IPs.

## Run

```
python topomap.py x.x.x.x -u netadmin
```
Note: after -u , you would have your own login such as "-u topomap" etc;.

You'll be prompted for the password (it can't be passed by environment variable or option). Useful options:

| Option | What it does |
|---|---|
| `--include x.x.x.x/x` | only crawl neighbors whose mgmt IP is in this range (repeatable) - **Highly recommended** |
| `--exclude x.x.x.x/x` | never crawl this range |
| `--alt-username admin2` | second login to try if the first is rejected (e.g. Ruckus/Extreme use different accounts) |
| `--enable` | prompt for an enable secret |
| `--max-depth 3` | stop N hops from the seed (good for a first test run) |
| `--workers 8` | parallel SSH sessions |
| `--seed-type cisco_ios` | skip auto-detection for the seed |
| `--layout stack` | start the HTML map in Stack view instead of Web view (it can be switched in the page) |
| `--merge-vcs` | draw an Extreme VDX VCS fabric as one box instead of one box per member switch |
| `--cmd-timeout 300` | seconds to wait for each command's output (default 120) |
| `--debug` | save each SSH session's transcript to `debug/<ip>.log` in the output folder (passwords are masked) |

A restricted read-only login works on every platform, even where it isn't allowed to turn paging
off (`terminal length 0`, `skip-page-display`, `disable clipaging`, ...): the tool answers the
`--More--` prompts itself. If a command times out, the tool reconnects and tries it once more,
answering pager prompts on the retry. A command that still fails is listed as an error in
`issues.csv` and the map, so an incomplete run doesn't look complete. On Cisco, a login that can't
run `show spanning-tree blockedports` falls back to reading blocked ports from `show spanning-tree`.

Each switch gets **one login**: the same session is used to identify the platform (with
`show version`, and `show sys-info` only if that is not enough) and then to collect. A switch that
takes a long time to give a prompt after login is waited for (up to 60 seconds, or 3x `--timeout`),
then tried once more after 30 seconds. No other probe commands are sent, and every session is ended
with `exit` so nothing is left open on the switch.

Some failures are reported for what they are instead of as a timeout:

- *logged in, but this account is not authorized to run 'show version'*: the login works but command
  authorization denies it. Nothing is retried.
- *logged in, but the switch gave no prompt*: the password was accepted but the switch never opened a
  CLI. The message says whether the session stayed open but silent or was closed by the switch. This
  is a condition on the switch (commonly all of its SSH/VTY sessions are in use by idle or stuck
  sessions, or its AAA server is slow to answer), not something a longer wait fixes. Try
  `ssh <user>@<switch-ip>` by hand, and check `show who` on the switch from a console or another login.
- *the switch closed the connection during login*: the same, but the switch dropped the connection
  before a session was up.
- *unsupported platform*: for example Arista EOS. When a neighbor's own description already says so,
  the tool does not log into it at all and lists it as not crawled.

If 3 switches reject a login with no success in between (wrong password, TACACS trouble), the tool
stops offering that account to further switches so it doesn't get locked out.

Press **Ctrl-C once** to stop a crawl early: in-flight sessions finish and a partial map is written,
flagged with a finding that the crawl was interrupted. Ctrl-C twice aborts without writing anything.

Only devices that advertise themselves as switches (bridge capability) are crawled. Phones, APs and
hosts are endpoints: they are never logged into and only appear in `topology-endpoints.html`.
A neighbor that advertises "bridge" or "router" but describes itself as a server, hypervisor,
storage, printer, camera, UPS or management controller (Windows, VMware ESXi, Ubuntu, iDRAC and so
on) is treated as a host, so it is not drawn as a switch and no login is attempted on it. A neighbor
that advertises "bridge" with no description at all is still drawn as a switch (dashed outline if it
was not logged into), because many real switches look exactly like that.

`--include` also decides what counts as the main Layer 2 network. With `--include x.x.x.x/x`,
a switch seen as a neighbor whose address is outside x.x (or that advertises no address) is an
endpoint: it is left out of `topology.html` and the draw.io file, and appears in
`topology-endpoints.html` as a small circle marked SW (R for a router) next to the switch it hangs
off. The scope and seeds of a run are saved in `raw/run.json`, so `--from-raw` rebuilds apply the
same rule without repeating the options.

## Output (folder `topomap-YYYYmmdd-HHMM/`)

- `topology.html`: the pure Layer 2 map - switches and the links between them, nothing else. Phones,
  APs and hosts are not in this file at all. Interactive, desktop-tool style (light theme, Segoe UI).
  Open it in any browser; it works offline.
- `topology-endpoints.html`: the same map with phones, APs and hosts drawn around their switch.
  Each file has a toolbar link to the other. Findings are the same in both; a finding about a
  switch port that faces an endpoint is listed under that switch in the Layer 2 map.
  - **Left panel** (accordion): *Map Layouts* (Radial / Layered), *Discovered Nodes* (a tree of every
    device, groupable by Vendor / Platform / Role / Hops / Status - click to jump to it on the map),
    *Node Display Options* (label = name / IP / model; in the endpoint map, show or hide endpoints), *Connection Display Options*
    (color links by speed, speed text, port labels) and *Shortcuts* (seeds, STP roots, unreachable,
    not crawled, with findings - click to highlight them in yellow).
  - **Right pane**: overview with stats, findings and legend; clicking a device shows tabs
    **Node Details / Interface Data / VLAN Data**; clicking a link compares both ends port by port.
  - **Map Navigator**: a floating mini-map with a red viewport rectangle (drag it to pan) and a
    zoom slider. Close it with ×, reopen with the Navigator button.
  - **Search** highlights matches in yellow; Enter jumps to the first match.
  - **Zoomed out**, icons and names stay readable: names move beside or above an icon when there is
    no room below, and a name that would overlap another is hidden (hover the icon, or zoom in, to
    see it). Port labels and speed text appear once you zoom in.
  - Devices are drawn as role icons (switch, router, wireless AP); dashed outlines mark devices that
    were seen but not logged into (gray) or failed (red). In the endpoint map, a gray count badge on
    a switch shows how many endpoints are hidden under it when endpoints are switched off.
  - **Links**: gray lines; thickness = bandwidth; optional speed colors (gray &lt;1G, blue 1G,
    green 10G, purple 25G+); a small loop marks a LAG/port-channel; orange dashes = STP blocking;
    dots = only one side reported the neighbor. Speed text like `2x10G`; `≈` = guessed from port type.
  - **Layouts**: *Radial* spreads the network out from the core; *Layered* draws tiers - core on top,
    each further hop one tier down. Re-layout undoes dragging. The choice is remembered in the
    browser; add `#stack` or `#web` to the file URL to force one.
  - **VCS fabrics** (Extreme/Brocade VDX): every member switch (rbridge) gets its own icon inside a
    dashed "VCS fabric" outline, and each link is attached to the member that owns the port
    (`Te 5/0/9` -> rbridge 5). The fabric is managed through one IP, so only the principal is logged
    into. Lines between members come from `show fabric isl` (dotted). Findings on a vLAG that spans
    members are reported once, e.g. "NetworkSwitch-1 + NetWorkSwitch-2 Po18". Use `--merge-vcs` for one box.
  - **VLAN picker** (toolbar): highlights where a VLAN is carried, where it's STP-blocked, and its
    root bridge.
- `topology.drawio`: open at diagrams.net or in draw.io desktop. Can be exported to Visio (.vsdx).
- `devices.csv`, `links.csv` (one row per physical link), `issues.csv`, `topology.json`
- `raw/`: raw command output from every switch

## Automation (Ansible and others)

`topology.json` is written for machine use as well as for the map. Each entry in `nodes` carries,
besides the drawing fields:

| Field | Meaning |
|---|---|
| `name`, `id` | device name (use as the inventory hostname) |
| `mgmt_ip` | the IP topomap reached it on (use as `ansible_host`); empty for VCS member switches |
| `ips` | every management IP seen for the device |
| `ansible_network_os` | ready-to-use value, e.g. `cisco.ios.ios`, `community.network.icx`, `community.network.nos` |
| `platform`, `vendor` | netmiko platform name and vendor family |
| `model`, `version`, `serial` | hardware model, OS version, serial number |
| `kind` | role: switch, router, ap, phone, host |
| `status` | `ok` (collected), `failed`, or `not_crawled` |
| `hops` | distance from the seed/core (0 = seed) - handy for grouping core/distribution/access |
| `stack` | stack unit count |
| `vlan_ids` | every VLAN defined on the device, as a list of numbers |
| `fabric`, `rbridge`, `managed_via` | VCS membership; `managed_via` names the principal switch to log into |

`links` lists every connection with ports, LAGs, VLANs, speeds and STP state per side, and
`vlanNames` maps VLAN ids to names. Build inventory groups by filtering nodes on `platform`,
`kind`, `hops`, or name prefixes.

## Code layout

`topomap.py` is the entry point; the code lives in `topomaplib/`:
`platforms.py` (platform tables and helpers), `parsers.py` (CLI output parsers), `device.py`
(per-device assembly), `collect.py` (SSH, paging, retries), `crawler.py` (parallel crawl),
`topology.py` (link/topology building and layout), `outputs.py` (json/csv/drawio/html writers),
`webmap.py` (the HTML map), `cli.py` (argument handling and main).

## Rebuild without logging in again

```
python topomap.py --from-raw topomap-20261207-1030/raw x.x.x.x
```

(The trailing IP is optional. It marks which switch to draw at the top.)

If something parses wrong, especially on Extreme or older firmware, zip the `raw/` folder for that
switch and send it over so the parser can be adjusted. Sanitize anything you need to first.
