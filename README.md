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

On Extreme VDX, a login that isn't allowed to run `terminal length 0` (e.g. a restricted read-only
role) still works: the tool answers the `--More--` prompts itself. If a command times out, the tool
reconnects and tries it once more. A command that still fails is
listed as an error in `issues.csv` and the map, so an incomplete run doesn't look complete.

Only devices that advertise themselves as switches (bridge capability) are crawled. Phones, APs and
hosts show up as small endpoint dots (toggle "endpoints" in the map).

## Output (folder `topomap-YYYYmmdd-HHMM/`)

- `topology.html`: interactive map. Open it in any browser; it works offline.
  - Click a device or link for details. Drag to rearrange.
  - **Layout**: *Web* spreads the network out from the core (radial tree + force spread); *Stack*
    draws tiers - core on top, each further hop one tier down. **Re-layout** undoes dragging.
    The choice is remembered in the browser; add `#stack` or `#web` to the file URL to force one.
  - **Speeds**: each link is labelled with its speed (`10G`, `2x10G` for a LAG) and line thickness
    shows bandwidth. Click a link for the media (e.g. `10GBASE-SR fiber`, `1000BASE-T copper`) and
    each port's capability. Speed comes from the negotiated speed / LLDP MAU type; `~` means it was
    only guessed from the port names (e.g. `TenGigabitEthernet`).
  - **VCS fabrics** (Extreme/Brocade VDX): every member switch (rbridge) gets its own box inside a
    dashed "VCS fabric" outline, and each link is attached to the member that owns the port
    (`Te 5/0/9` -> rbridge 5). The fabric is managed through one IP, so only the principal is logged
    into. Lines between members come from `show fabric isl` (purple). Findings on a vLAG that spans
    members are reported once, e.g. "NetworkSwitch-1 + NetWorkSwitch-2 Po18". Use `--merge-vcs` for one box.
  - **VLAN picker**: highlights where a VLAN is carried, where it's STP-blocked, and its root bridge.
- `topology.drawio`: open at diagrams.net or in draw.io desktop. Can be exported to Visio (.vsdx).
- `devices.csv`, `links.csv` (one row per physical link), `issues.csv`, `topology.json`
- `raw/`: raw command output from every switch

## Rebuild without logging in again

```
python topomap.py --from-raw topomap-20261207-1030/raw x.x.x.x
```

(The trailing IP is optional. It marks which switch to draw at the top.)

If something parses wrong, especially on Extreme or older firmware, zip the `raw/` folder for that
switch and send it over so the parser can be adjusted. Sanitize anything you need to first.
