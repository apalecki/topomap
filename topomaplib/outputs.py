#
# TopoMap by Alex Palecki
# Version 2.0
#

from __future__ import annotations

import csv
import datetime as dt
import html as htmlmod
import json
import os
from collections import defaultdict, deque
from .platforms import PLATFORM_LABEL, TOOL_VERSION
from .topology import fmt_speed
from .webmap import HTML_TEMPLATE

# output write
def write_outputs(out_dir, nodes, links, issues, stp_roots, title, seeds, layout="web", vlan_names=None):
    os.makedirs(out_dir, exist_ok=True)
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
            "tool": f"topomap {TOOL_VERSION}", "schema": 2, "nodes": list(nodes.values()), "links": links,
            "issues": issues, "stpRoots": stp_roots, "vlanNames": vlan_names or {}, "layout": layout}
    # json write
    with open(os.path.join(out_dir, "topology.json"), "w") as fh:
        json.dump(data, fh, indent=1, default=list)
    # html write
    for name, view in (("topology.html", l2_only(data)), ("topology-endpoints.html", dict(data, view="endpoints"))):
        payload = json.dumps(view, default=list).replace("</", "<\\/")
        with open(os.path.join(out_dir, name), "w", encoding="utf-8") as fh:
            fh.write(HTML_TEMPLATE.replace("__TITLE__", htmlmod.escape(title)).replace("__DATA__", payload))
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


# layer 2 only view
def l2_only(data):
    keep = {n["id"] for n in data["nodes"] if not n["endpoint"] and n["kind"] in ("switch", "router")}
    links = [L for L in data["links"] if L["a"] in keep and L["b"] in keep]
    lids = {L["id"] for L in links}
    ends = {L["id"]: [k for k in (L["a"], L["b"]) if k in keep] for L in data["links"] if L["id"] not in lids}
    extra, issues = defaultdict(list), []
    for i in data["issues"]:
        node = i["node"] if i["node"] in keep else None
        link = i["link"] if i["link"] in lids else None
        if i["link"] and not link and not node and ends.get(i["link"]):
            node = ends[i["link"]][0]
            extra[node].append({"sev": i["sev"], "msg": i["msg"]})
        issues.append(dict(i, node=node, link=link, also=[x for x in i.get("also") or [] if x in lids]))
    nodes = [dict(n, issues=n["issues"] + extra[n["id"]]) for n in data["nodes"] if n["id"] in keep]
    roots = {v: [k for k in ks if k in keep] for v, ks in data["stpRoots"].items()}
    return dict(data, view="l2", nodes=nodes, links=links, issues=issues,
                stpRoots={v: ks for v, ks in roots.items() if ks})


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
