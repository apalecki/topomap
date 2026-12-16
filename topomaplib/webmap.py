#
# TopoMap by Alex Palecki
# Version 2.0
#

# html template
HTML_TEMPLATE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>__TITLE__</title>
<style>
:root{--chrome:#F0F0F0;--head1:#E4E7EB;--head2:#D9DEE4;--bd:#C8CDD2;--fg:#1E1E1E;--mut:#5A5F66;--dis:#A0A4A8;
--sel:#3399FF;--hl:#FFF200;--hl2:#FFE84D;--red:#E02020;--canvas:#FFFFFF;--ln:#8C8C8C;
--sp0:#9E9E9E;--sp1:#4A90D9;--sp2:#2E7D32;--sp3:#7B1FA2;--blk:#e04f16;
--gear:#1F5FA8;--gear2:#3C82C8;--ep:#7D8790;--wifi:#1D8A84;--err:#B23A2E;--warn:#d48806;--info:#2e90fa;--ok:#2E7D32}
*{box-sizing:border-box}
html,body{margin:0;height:100%}
body{display:flex;flex-direction:column;background:var(--chrome);color:var(--fg);
font:12px/1.45 "Segoe UI",Tahoma,"Microsoft Sans Serif",sans-serif}
#titlebar{display:flex;align-items:center;gap:10px;padding:5px 10px;background:linear-gradient(var(--head1),var(--head2));
border-bottom:1px solid var(--bd)}
#titlebar b{font-size:12px}
#titlebar .meta{color:var(--mut);font-size:11px;margin-left:auto}
#toolbar{display:flex;align-items:center;gap:6px;padding:4px 8px;background:var(--chrome);border-bottom:1px solid var(--bd);flex-wrap:wrap}
#toolbar .sep{width:1px;height:18px;background:var(--bd);margin:0 4px}
button,select,input[type=search]{font:inherit;color:var(--fg);background:#fff;border:1px solid var(--bd);border-radius:2px;padding:2px 8px}
button{background:linear-gradient(#fff,#ececec);cursor:pointer}
button:hover{border-color:#8fa8c0}button:active{background:#e4e7eb}
#q{width:170px;margin-left:auto}
#tabs{display:flex;background:var(--chrome);border-bottom:1px solid var(--bd);padding:3px 8px 0}
.tab{padding:3px 14px;border:1px solid var(--bd);border-bottom:none;border-radius:3px 3px 0 0;background:linear-gradient(var(--head1),var(--head2));font-size:11px}
.tab.active{background:var(--canvas);font-weight:600;position:relative;top:1px}
main{flex:1;display:flex;min-height:0}
#side{width:252px;min-width:252px;border-right:1px solid var(--bd);background:var(--chrome);overflow:auto;display:flex;flex-direction:column}
.acc{border-bottom:1px solid var(--bd)}
.acc>h3{margin:0;padding:5px 8px;font-size:11px;font-weight:600;background:linear-gradient(var(--head1),var(--head2));
border-top:1px solid #fff;cursor:pointer;user-select:none;display:flex;align-items:center;gap:6px}
.acc>h3::before{content:"";width:0;height:0;border-left:5px solid var(--mut);border-top:4px solid transparent;border-bottom:4px solid transparent;transition:transform .12s}
.acc.open>h3::before{transform:rotate(90deg)}
.acc>div{display:none;padding:6px 8px;background:var(--chrome)}
.acc.open>div{display:block}
.acc label{display:flex;gap:5px;align-items:center;margin:3px 0;color:var(--fg)}
.litem{padding:3px 6px;cursor:pointer;border-radius:2px;margin:1px 0}
.litem:hover{background:#e2e8ef}
.litem.active{background:var(--sel);color:#fff}
#tree{max-height:320px;overflow:auto;margin-top:4px}
.grp>h4{margin:2px 0 0;font-size:11px;font-weight:600;cursor:pointer;user-select:none;display:flex;gap:5px;align-items:center;padding:2px 2px}
.grp>h4::before{content:"";width:0;height:0;border-left:4px solid var(--mut);border-top:3.5px solid transparent;border-bottom:3.5px solid transparent;transition:transform .12s}
.grp.open>h4::before{transform:rotate(90deg)}
.grp>h4 .cnt{color:var(--mut);font-weight:400}
.grp>div{display:none;padding-left:14px}
.grp.open>div{display:block}
.trow{padding:1px 4px;cursor:pointer;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;border-radius:2px}
.trow:hover{background:#e2e8ef}
.trow.sel{background:var(--sel);color:#fff}
.trow.hl{background:var(--hl)}
.trow .tip{color:var(--mut);font-size:10px}
#wrap{flex:1;position:relative;min-width:0;background:var(--canvas)}
svg#map{width:100%;height:100%;display:block;cursor:grab;touch-action:none;user-select:none;background:var(--canvas)}
svg#map.panning{cursor:grabbing}
#right{width:340px;min-width:340px;border-left:1px solid var(--bd);background:#fff;overflow:auto;padding:10px 12px}
#right h2{font-size:14px;margin:2px 0 6px}
#right h3{font-size:11px;text-transform:uppercase;letter-spacing:.04em;color:var(--mut);margin:14px 0 4px}
.ptabs{display:flex;border-bottom:1px solid var(--bd);margin:6px 0 8px}
.ptab{padding:3px 10px;font-size:11px;border:1px solid transparent;border-bottom:none;cursor:pointer;border-radius:3px 3px 0 0}
.ptab.active{border-color:var(--bd);background:#fff;font-weight:600;position:relative;top:1px}
.kv{width:100%;border-collapse:collapse;font-size:11.5px}
.kv td,.kv th{padding:3px 6px 3px 0;vertical-align:top;border-bottom:1px solid #e4e7eb;word-break:break-word;text-align:left}
.kv td:first-child{color:var(--mut);white-space:nowrap;width:1%}
.kv th{font-weight:600}
.kv.grid td,.kv.grid th{word-break:normal;overflow-wrap:break-word;padding-right:8px}
.kv.grid td:first-child{white-space:normal;width:auto}
.kv.grid th{white-space:nowrap}
.iss{border-left:3px solid var(--info);padding:3px 7px;margin:3px 0;background:var(--chrome);cursor:pointer;font-size:11.5px}
.iss.error{border-color:var(--err)}.iss.warn{border-color:var(--warn)}
.iss:hover{outline:1px solid var(--bd)}
.pill{display:inline-block;padding:0 6px;border-radius:8px;font-size:10.5px;background:var(--chrome);border:1px solid var(--bd);margin-right:4px}
.pill.error{color:var(--err)}.pill.warn{color:var(--warn)}.pill.info{color:var(--info)}
.stats{display:grid;grid-template-columns:repeat(3,1fr);gap:5px;margin:8px 0}
.stat{background:var(--chrome);border:1px solid var(--bd);border-radius:3px;padding:5px 8px}
.stat b{display:block;font-size:16px}.stat span{color:var(--mut);font-size:10.5px}
.legend div{display:flex;align-items:center;gap:8px;margin:3px 0;font-size:11.5px}
.lnk{width:26px;height:0;border-top:2px solid var(--ln)}
.meta{color:var(--mut)}
a.nb{color:#1c5fae;cursor:pointer;text-decoration:none}a.nb:hover{text-decoration:underline}
#status{display:flex;gap:18px;padding:3px 10px;border-top:1px solid var(--bd);background:var(--chrome);color:var(--mut);font-size:11px}
#status span:last-child{margin-left:auto}
.link{fill:none;stroke:var(--lc,var(--ln));stroke-width:calc(1.6px*var(--ls,1))}
.link.bw{stroke-width:calc(var(--bw)*var(--ls,1))}
.link.isl{stroke:#5A7FA8;stroke-dasharray:1 5;stroke-linecap:round}
.link.onesided{stroke-dasharray:2 4}
.link.blocked{stroke:var(--blk);stroke-dasharray:8 5}
.link.carry{stroke:var(--sel)}
.link.sel{stroke:var(--sel);stroke-width:calc((var(--bw,2px) + 1.6px)*var(--ls,1))}
.lagloop{fill:none;stroke:var(--lc,var(--ln));stroke-width:1.2;pointer-events:none}
.far .plabel,.far .mlabel,.far .lagloop{display:none}
.nlbl.lh{visibility:hidden}
.link.sel+.lagloop,.loop-sel{stroke:var(--sel)}
.hit{fill:none;stroke:transparent;stroke-width:14;cursor:pointer}
.dim{opacity:.13}
.fabric{fill:#EAF1F8;fill-opacity:.55;stroke:#5A7FA8;stroke-width:1.2;stroke-dasharray:7 4}
.fablbl{font-size:11px;font-weight:700;fill:#3B5A7E}
.node{cursor:pointer}
.node text{pointer-events:none}
.nlbl{font-size:11px;fill:var(--fg);paint-order:stroke;stroke:#fff;stroke-width:3px;stroke-linejoin:round}
.node .halo{fill:var(--hl);opacity:0;rx:6}
.node.match .halo,.node.shl .halo{opacity:.9}
.node .outline{fill:none;stroke:none;rx:6}
.node.nc .outline{stroke:var(--ep);stroke-dasharray:5 3;stroke-width:1.3}
.node.failed .outline{stroke:var(--err);stroke-dasharray:5 3;stroke-width:1.6}
.node.nc .glyph,.node.failed .glyph{opacity:.55}
.node.sel .outline{stroke:var(--sel)!important;stroke-width:2.2;stroke-dasharray:none}
.node.ep circle.body{fill:#ECEFF2;stroke:var(--ep);stroke-width:1.4}
.node.ep.match circle.body{fill:var(--hl)}
.node.ep.sel circle.body{stroke:var(--sel);stroke-width:2.6}
.epl{font-size:8.5px;font-weight:700;fill:var(--mut)}
.plabel{font-size:10px;fill:var(--mut);paint-order:stroke;stroke:#fff;stroke-width:3px;stroke-linejoin:round;pointer-events:none}
.mlabel{font-size:10px;font-weight:600;fill:var(--fg);paint-order:stroke;stroke:#fff;stroke-width:3px;pointer-events:none}
.root rect{fill:var(--ok);stroke:none}.root text{fill:#fff;font-size:8.5px;font-weight:700}
.epb rect{fill:var(--head1);stroke:var(--bd)}.epb text{font-size:9px;fill:var(--mut)}
.dot.error{fill:var(--err)}.dot.warn{fill:var(--warn)}.dot.info{fill:var(--info)}
#nav{position:absolute;right:14px;bottom:14px;width:190px;background:#fff;border:1px solid var(--bd);border-radius:3px;
box-shadow:0 2px 8px rgba(0,0,0,.18)}
#navhead{display:flex;align-items:center;padding:2px 7px;font-size:10.5px;font-weight:600;background:linear-gradient(var(--head1),var(--head2));border-bottom:1px solid var(--bd)}
#navx{margin-left:auto;cursor:pointer;padding:0 3px;color:var(--mut)}
#navx:hover{color:var(--fg)}
#navsvg{width:188px;height:118px;display:block;cursor:crosshair}
#navzoom{width:178px;margin:3px 5px 5px}
.hidden{display:none!important}
@media print{#side,#right,#toolbar,#nav,#tabs,#status{display:none}#wrap{border:none}}
</style></head>
<body>
<div id="titlebar"><b>TopoMap</b><span id="ttl"></span><span class="meta" id="gen"></span></div>
<div id="toolbar">
  <button id="fit" title="Fit the whole map in the window">Fit</button>
  <button id="zo" title="Zoom out">&minus;</button><button id="zi" title="Zoom in">+</button>
  <button id="reset" title="Re-run the layout (undoes any dragging)">Re-layout</button>
  <span class="sep"></span>
  <label>VLAN <select id="vlan"><option value="">all</option></select></label>
  <span class="sep"></span>
  <button id="navbtn" title="Show the Map Navigator">Navigator</button>
  <a class="nb" id="alt"></a>
  <input type="search" id="q" placeholder="Search name / IP" title="Matches are highlighted in yellow; Enter jumps to the first">
</div>
<div id="tabs"><div class="tab active" id="tabttl"></div></div>
<main>
  <div id="side">
    <div class="acc open" id="accLayout"><h3>Map Layouts</h3><div>
      <div class="litem" data-layout="web">Radial (web)</div>
      <div class="litem" data-layout="stack">Layered (tiers)</div>
    </div></div>
    <div class="acc open" id="accNodes"><h3>Discovered Nodes</h3><div>
      <label>Group by <select id="grp">
        <option value="vendor">Vendor</option><option value="platform">Platform</option>
        <option value="kind">Role</option><option value="hops">Hops from core</option>
        <option value="status">Status</option></select></label>
      <div id="tree"></div>
    </div></div>
    <div class="acc" id="accNode"><h3>Node Display Options</h3><div>
      <label><input type="radio" name="lbl" value="name" checked> Label: device name</label>
      <label><input type="radio" name="lbl" value="ip"> Label: IP address</label>
      <label><input type="radio" name="lbl" value="model"> Label: model</label>
      <label id="eplbl"><input type="checkbox" id="ep"> Show endpoints (phones, APs, hosts)</label>
    </div></div>
    <div class="acc" id="accConn"><h3>Connection Display Options</h3><div>
      <label><input type="checkbox" id="spc" checked> Color links by speed</label>
      <label><input type="checkbox" id="sp" checked> Show speed as text</label>
      <label><input type="checkbox" id="lb" checked> Show port labels</label>
      <div class="legend" style="margin-top:4px">
        <div><span class="lnk" style="border-color:var(--sp0)"></span>&lt; 1G</div>
        <div><span class="lnk" style="border-color:var(--sp1)"></span>1G</div>
        <div><span class="lnk" style="border-color:var(--sp2)"></span>10G</div>
        <div><span class="lnk" style="border-color:var(--sp3)"></span>25G +</div>
      </div>
    </div></div>
    <div class="acc" id="accShort"><h3>Shortcuts</h3><div id="shorts"></div></div>
  </div>
  <div id="wrap"><svg id="map" aria-label="Layer 2 topology map"></svg>
    <div id="nav"><div id="navhead">Map Navigator<span id="navx" title="Close">&times;</span></div>
      <svg id="navsvg"></svg><input type="range" id="navzoom" min="-2.5" max="1.6" step="0.01" title="Zoom"></div>
  </div>
  <aside id="right"></aside>
</main>
<div id="status"><span id="st1"></span><span>hover = peek &middot; click = inspect &middot; drag = move &middot; wheel = zoom</span></div>
<script type="application/json" id="topo-data">__DATA__</script>
<script>
(function(){
const D=JSON.parse(document.getElementById('topo-data').textContent);
const NS='http://www.w3.org/2000/svg',W=128,H=74;
const $=s=>document.querySelector(s), svg=$('#map'), panel=$('#right');
function el(t,a,p){const e=document.createElementNS(NS,t);if(a)for(const k in a)e.setAttribute(k,a[k]);if(p)p.appendChild(e);return e}
function esc(s){return String(s==null?'':s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]))}
function vset(s){const r=new Set();if(!s)return r;String(s).split(',').forEach(p=>{const m=p.split('-');if(m.length==2){for(let i=+m[0];i<=+m[1];i++)r.add(i)}else if(p!=='')r.add(+p)});return r}
const SEV={error:0,warn:1,info:2};
function worst(list){let w=null;list.forEach(i=>{if(w==null||SEV[i.sev]<SEV[w])w=i.sev});return w}
const PL={cisco_ios:'Cisco IOS/IOS-XE',cisco_nxos:'Cisco NX-OS',ruckus_fastiron:'Ruckus ICX',extreme_exos:'Extreme EXOS',extreme_vsp:'Extreme VOSS',extreme_nos:'Extreme/Brocade VDX (Network OS)',extreme_slx:'Extreme SLX-OS',arista_eos:'Arista EOS (not supported)'};
const VEND={cisco:'Cisco',ruckus:'Ruckus',extreme:'Extreme',other:'Other / unknown'};
const KIND={switch:'Switches',router:'Routers',ap:'Wireless APs',phone:'Phones',host:'Hosts / servers'};
$('#ttl').textContent=D.title;$('#gen').textContent='Generated '+D.generated+' · '+D.tool;document.title=D.title;
const L2=D.view==='l2';
$('#tabttl').textContent='Map1 · '+D.title+(L2?' · switches only':D.view==='endpoints'?' · with endpoints':'');
if(D.view){const a=$('#alt');a.textContent=L2?'With endpoints':'Layer 2 only';a.href=L2?'topology-endpoints.html':'topology.html';
  a.title=L2?'Open the map that also shows phones, APs and hosts':'Open the map with switches only'}
else $('#alt').classList.add('hidden');
if(L2)$('#eplbl').classList.add('hidden');

const N={};D.nodes.forEach(n=>{N[n.id]=n;n.x0=n.x;n.y0=n.y;n.links=[];n.vset=vset(n.vlans);n.rset=vset(n.root_vlans)});
const LK={};D.links.forEach(l=>{LK[l.id]=l;N[l.a].links.push(l);N[l.b].links.push(l);
  l.carry=vset(l.vlans);l.ba=vset(l.a_blocked);l.bb=vset(l.b_blocked);l.lag=!!(l.a_lag||l.b_lag)});
const pairs={};D.links.forEach(l=>{const k=[l.a,l.b].sort().join('|');(pairs[k]=pairs[k]||[]).push(l)});
Object.values(pairs).forEach(a=>a.forEach((l,i)=>l.off=(i-(a.length-1)/2)*24));
const vl=new Set();D.links.forEach(l=>l.carry.forEach(v=>vl.add(v)));D.nodes.forEach(n=>n.vset.forEach(v=>vl.add(v)));
[...vl].sort((a,b)=>a-b).forEach(v=>{const o=document.createElement('option');o.value=v;o.textContent=v+(D.vlanNames[v]?' - '+D.vlanNames[v]:'');$('#vlan').appendChild(o)});

const view={x:0,y:0,k:1};let nsc=1,lsc=1,lodT=null;
const LPOS=[[0,22,'middle',11],[0,-22,'middle',-3],[32,0,'start',4],[-32,0,'end',4]];
const defs=el('defs',null,svg);
[['gsw','#5B9BD5','#1F5FA8'],['grt','#3C82C8','#16477E'],['gap','#4FC3BC','#1D8A84']].forEach(([id,c1,c2])=>{
  const g=el('linearGradient',{id,x1:0,y1:0,x2:0,y2:1},defs);
  el('stop',{offset:'0%','stop-color':c1},g);el('stop',{offset:'100%','stop-color':c2},g)});
const root=el('g',null,svg),gF=el('g',null,root),gL=el('g',null,root),gT=el('g',null,root),gN=el('g',null,root);
const FAB={};D.nodes.forEach(n=>{if(n.fabric)(FAB[n.fabric]=FAB[n.fabric]||{ms:[]}).ms.push(n)});
Object.values(FAB).forEach(f=>{if(f.ms.length<2)return;f.r=el('rect',{class:'fabric',rx:14},gF);
  f.t=el('text',{class:'fablbl'},gF);f.t.textContent='VCS fabric · '+f.ms.length+' switches'});
function drawFabric(){Object.values(FAB).forEach(f=>{if(!f.r)return;const P=24;
  const x0=Math.min(...f.ms.map(n=>n.x))-W/2-P,x1=Math.max(...f.ms.map(n=>n.x))+W/2+P,
        y0=Math.min(...f.ms.map(n=>n.y))-H/2-P-6,y1=Math.max(...f.ms.map(n=>n.y))+H/2+P;
  f.r.setAttribute('x',x0);f.r.setAttribute('y',y0);f.r.setAttribute('width',x1-x0);f.r.setAttribute('height',y1-y0);
  f.t.setAttribute('x',x0+12);f.t.setAttribute('y',y0+16)})}
function applyView(){root.setAttribute('transform',`translate(${view.x},${view.y}) scale(${view.k})`);
  const a=Math.min(2.4,Math.max(1,.55/view.k)),b=Math.min(6,Math.max(1,.82/view.k))/a;
  if(a!==nsc||b!==lsc){nsc=a;lsc=b;root.style.setProperty('--ls',Math.min(2.2,Math.max(1,.5/view.k)).toFixed(3));
    root.classList.toggle('far',view.k<.5);
    D.nodes.forEach(drawNode)}
  queueNav()}

function spdColor(l){const mx=Math.max(0,...l.members.map(m=>m.speed||0));
  return mx<1000?'var(--sp0)':mx<10000?'var(--sp1)':mx<25000?'var(--sp2)':'var(--sp3)'}
D.links.forEach(l=>{
  l.g=el('g',null,gL);
  l.p=el('path',{class:'link'+(l.one_sided?' onesided':'')},l.g);
  if(l.members.length>1||l.lag)l.loop=el('ellipse',{class:'lagloop',rx:11,ry:5.5},l.g);
  l.h=el('path',{class:'hit'},l.g);l.h.dataset.link=l.id;
  el('title',null,l.h).textContent=`${N[l.a].name} ${l.a_label} ⟷ ${N[l.b].name} ${l.b_label}`+
    (l.speed_label?`\n${l.speed_label}${l.media?' · '+l.media:''}`:'')+
    (l.members.length>1?'\n'+l.members.map(m=>`${m.a_if} ↔ ${m.b_if}`).join('\n'):'');
  l.ta=el('text',{class:'plabel','text-anchor':'middle'},gT);l.ta.textContent=l.a_label;
  l.tb=el('text',{class:'plabel','text-anchor':'middle'},gT);l.tb.textContent=l.b_label;
  l.tm=el('text',{class:'mlabel','text-anchor':'middle'},gT);
  if(l.speed_total){l.p.classList.add('bw');l.p.style.setProperty('--bw',bwWidth(l.speed_total)+'px')}
  if(l.isl)l.p.classList.add('isl');
  const w=worst(l.issues.filter(i=>i.sev!=='info'));if(w)l.dot=el('circle',{r:5,class:'dot '+w},gT);
});
function arrow(g,y,dir){const x0=dir>0?-15:15,x1=dir>0?9:-9;
  el('path',{d:`M${x0},${y} H${x1} M${x1},${y} l${-6*dir},-3.6 M${x1},${y} l${-6*dir},3.6`,
    stroke:'#fff','stroke-width':1.7,fill:'none','stroke-linecap':'round'},g)}
function glyph(n,g){const G=el('g',{class:'glyph'},g);
  if(n.kind==='router'){el('circle',{r:16,fill:'url(#grt)',stroke:'#123A66'},G);arrow(G,-5,1);arrow(G,5,-1)}
  else if(n.kind==='ap'){el('circle',{r:14,cy:2,fill:'url(#gap)',stroke:'#14655F'},G);
    el('path',{d:'M-9,-9 A13,13 0 0 1 9,-9 M-5,-13 A7.5,7.5 0 0 1 5,-13',stroke:'#1D8A84','stroke-width':1.8,fill:'none','stroke-linecap':'round'},G)}
  else{el('rect',{x:-23,y:-14,width:46,height:28,rx:3.5,fill:'url(#gsw)',stroke:'#123A66'},G);
    el('rect',{x:-23,y:-14,width:46,height:9,rx:3.5,fill:'#fff',opacity:.22},G);arrow(G,-5.5,1);arrow(G,5.5,-1)}}
D.nodes.forEach(n=>{
  const cls='node'+(n.endpoint?' ep':'')+(n.status==='failed'?' failed':n.status!=='ok'?' nc':'');
  n.g=el('g',{class:cls},gN);n.g.dataset.node=n.id;
  if(n.endpoint){el('circle',{r:11,class:'body'},n.g);const t=el('text',{class:'epl','text-anchor':'middle',y:3},n.g);
    t.textContent={phone:'P',ap:'AP',host:'H',switch:'SW',router:'R'}[n.kind]||'?';}
  else{el('rect',{x:-32,y:-22,width:64,height:44,class:'halo'},n.g);
    el('rect',{x:-29,y:-20,width:58,height:40,class:'outline'},n.g);
    glyph(n,n.g);
    n.lbl=el('text',{class:'nlbl'},n.g);setLbl(n,0);
    n.epb=el('g',{class:'epb hidden',transform:'translate(16,12)'},n.g);
    el('rect',{width:22,height:12,rx:6},n.epb);n.epbt=el('text',{x:11,y:9.5,'text-anchor':'middle'},n.epb);}
  n.badge=el('g',{class:'root hidden',transform:`translate(${n.endpoint?4:8},${n.endpoint?-24:-32})`},n.g);
  el('rect',{width:32,height:13,rx:6.5},n.badge);el('text',{x:16,y:10,'text-anchor':'middle'},n.badge).textContent='ROOT';
  const w=worst(n.issues.filter(i=>i.sev!=='info'));
  if(w)el('circle',{r:4.5,class:'dot '+w,cx:n.endpoint?9:-24,cy:n.endpoint?-9:-18},n.g);
  el('title',null,n.g).textContent=n.name+(n.ip?' ('+n.ip+')':'')+(n.model?'\n'+n.model:'')+
    (n.reason?'\n'+n.reason:'')+(vcsN(n)>1?'\nVCS fabric: '+vcsList(n):'');
});
function vcsN(n){return Object.keys(n.vcs||{}).length}
function vcsList(n){return Object.keys(n.vcs||{}).sort((a,b)=>a-b).map(rb=>rb+' '+n.vcs[rb]).join(', ')}
function portOwner(id,p){const n=N[id];if(!n||vcsN(n)<2||n.fabric)return '';const m=/^\D*(\d+)\/\d+\/\d+/.exec(p||'');return m&&n.vcs[m[1]]?' ['+n.vcs[m[1]]+']':''}
function trunc(s,n){s=String(s||'');return s.length>n?s.slice(0,n-1)+'…':s}
let lblProp='name';
function nodeLabel(n){const v=lblProp==='ip'?(n.mgmt_ip||n.ip||n.name):lblProp==='model'?(n.model||n.name):n.name;
  return trunc(v+(vcsN(n)>1&&!n.fabric?' (VCS ×'+vcsN(n)+')':''),22)}
function applyLabels(){D.nodes.forEach(n=>{if(n.lbl){n.lbl.textContent=nodeLabel(n);n.lw=null}});queueLod()}

function bez(a,c,b,t){const u=1-t;return[u*u*a[0]+2*u*t*c[0]+t*t*b[0],u*u*a[1]+2*u*t*c[1]+t*t*b[1]]}
function inside(n,p){return n.endpoint?Math.hypot(p[0]-n.x,p[1]-n.y)<14:Math.abs(p[0]-n.x)<30&&Math.abs(p[1]-n.y)<24}
function exitT(a,c,b,n,fromA){for(let i=0;i<=50;i++){const t=fromA?i/100:1-i/100;if(!inside(n,bez(a,c,b,t)))return t}return .5}
function place(t,p,dy){t.setAttribute('x',p[0].toFixed(1));t.setAttribute('y',(p[1]+(dy||0)).toFixed(1))}
function drawLink(l){
  const A=N[l.a],B=N[l.b],a=[A.x,A.y],b=[B.x,B.y],dx=b[0]-a[0],dy=b[1]-a[1],len=Math.hypot(dx,dy)||1;
  const c=[(a[0]+b[0])/2-dy/len*l.off*2,(a[1]+b[1])/2+dx/len*l.off*2];
  const d=`M${a[0]},${a[1]} Q${c[0]},${c[1]} ${b[0]},${b[1]}`;l.p.setAttribute('d',d);l.h.setAttribute('d',d);
  place(l.ta,bez(a,c,b,Math.min(.45,exitT(a,c,b,A,true)+22/len)),3);
  place(l.tb,bez(a,c,b,Math.max(.55,exitT(a,c,b,B,false)-22/len)),3);
  const m=bez(a,c,b,.5);place(l.tm,m,-7);if(l.dot){l.dot.setAttribute('cx',m[0]);l.dot.setAttribute('cy',m[1])}
  if(l.loop){const q=bez(a,c,b,.38),ang=Math.atan2(dy,dx)*180/Math.PI;
    l.loop.setAttribute('transform',`translate(${q[0].toFixed(1)},${q[1].toFixed(1)}) rotate(${ang.toFixed(1)})`)}
}
function bwWidth(mbps){return mbps<=1000?1.6:mbps<=2000?2.4:mbps<=10000?3.2:mbps<=25000?4.2:mbps<=50000?5.4:7}
function fmtSp(m){return !m?'':m>=1000?(m/1000)+'G':m+'M'}
function memberType(m){if(!m.speed)return '<span class="meta">unknown</span>';
  const caps=[m.a_cls,m.b_cls].filter(Boolean).map(fmtSp);
  return `<b>${esc(fmtSp(m.speed))}</b>${m.speed_src==='port type'?' <span class="meta">(guessed)</span>':m.speed_src==='LAG'?' <span class="meta">(same as other LAG members)</span>':''}`+
    (m.phy||m.media?'<br>'+esc([m.phy,m.media].filter(Boolean).join(' ')):'')+
    (caps.length?'<br><span class="meta">ports: '+esc(caps.join(' / '))+'</span>':'')}
function speedText(l){return l.speed_label?(l.speed_est?'≈':'')+l.speed_label:(l.members.length>1?'×'+l.members.length:'')}
function drawNode(n){n.g.setAttribute('transform',n.endpoint||nsc===1?`translate(${n.x},${n.y})`:`translate(${n.x},${n.y}) scale(${nsc.toFixed(3)})`)}
function queueLod(){if(lodT)return;lodT=requestAnimationFrame(()=>{lodT=null;declutter()})}
function lblRank(n){const c=n.g.classList;return(c.contains('sel')?1e6:0)+(c.contains('match')||c.contains('shl')?1e5:0)+(n.status==='failed'?5e4:0)+n.links.length}
function setLbl(n,i){const p=LPOS[i];n.lp=i;n.lbl.setAttribute('text-anchor',p[2]);n.lbl.setAttribute('y',p[3]);
  n.lbl.setAttribute('transform',`translate(${p[0]},${p[1]}) scale(${lsc.toFixed(3)})`)}
function declutter(){
  const ns=D.nodes.filter(n=>n.lbl&&visible(n)),k=view.k,fs=11*nsc*lsc*k;
  if(lsc<=1.001){ns.forEach(n=>{setLbl(n,0);n.lbl.classList.remove('lh')});return}
  const vw=svg.getBoundingClientRect().width,iw=29*nsc*k,ih=20*nsc*k,icons=ns.map(n=>[n.x*k-iw,n.y*k-ih,n.x*k+iw,n.y*k+ih]),placed=[];
  ns.forEach(n=>{if(!n.badge.classList.contains('hidden'))placed.push([n.x*k+8*nsc*k,n.y*k-32*nsc*k,n.x*k+40*nsc*k,n.y*k-19*nsc*k])});
  ns.map((n,i)=>i).sort((a,b)=>lblRank(ns[b])-lblRank(ns[a])||ns[a].id.localeCompare(ns[b].id)).forEach(i=>{const n=ns[i];
    if(n.lw==null)n.lw=n.lbl.getComputedTextLength();
    const w=n.lw*nsc*lsc*k+6,h=fs*1.3,cx=n.x*k,cy=n.y*k,dx=32*nsc*k,dy=22*nsc*k;
    const R=[[cx-w/2,cy+dy,cx+w/2,cy+dy+h],[cx-w/2,cy-dy-h,cx+w/2,cy-dy],[cx+dx,cy-h/2,cx+dx+w,cy+h/2],[cx-dx-w,cy-h/2,cx-dx,cy+h/2]];
    const free=r=>!placed.some(b=>r[0]<b[2]&&r[2]>b[0]&&r[1]<b[3]&&r[3]>b[1])&&!icons.some((b,j)=>j!==i&&r[0]<b[2]&&r[2]>b[0]&&r[1]<b[3]&&r[3]>b[1]);
    const ok=(r,j)=>!(j===1&&!n.badge.classList.contains('hidden'))&&free(r),inV=r=>r[0]+view.x>=0&&r[2]+view.x<=vw;
    let at=fs>=6?R.findIndex((r,j)=>ok(r,j)&&inV(r)):-1;if(at<0&&n.g.classList.contains('sel'))at=0;
    setLbl(n,at<0?0:at);n.lbl.classList.toggle('lh',at<0);if(at>=0)placed.push(R[at])})}

const GAPX=42,GAPY=72,EPS=26;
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
    ks.forEach((k,i)=>{const r=Math.floor(i/cols),cc=i%cols;pos[k]=[pos[p][0]+(cc-(cols-1)/2)*EPS,pos[p][1]+H/2+20+r*EPS]})});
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
function runLayout(kind,animate){layoutKind=kind;
  document.querySelectorAll('.litem[data-layout]').forEach(e=>e.classList.toggle('active',e.dataset.layout===kind));
  const pos=kind==='stack'?layoutStack():layoutWeb();
  const from={};D.nodes.forEach(n=>{from[n.id]=[n.x,n.y];const p=pos[n.id]||[n.x,n.y];n.tx=p[0];n.ty=p[1]});
  fit(true);
  if(!animate||window.matchMedia&&matchMedia('(prefers-reduced-motion: reduce)').matches){
    D.nodes.forEach(n=>{n.x=n.tx;n.y=n.ty});redraw();return}
  const t0=performance.now(),dur=650;
  (function step(t){const u=Math.min(1,(t-t0)/dur),e=u<.5?2*u*u:1-Math.pow(-2*u+2,2)/2;
    D.nodes.forEach(n=>{n.x=from[n.id][0]+(n.tx-from[n.id][0])*e;n.y=from[n.id][1]+(n.ty-from[n.id][1])*e});redraw();
    if(u<1)requestAnimationFrame(step)})(t0)}
function redraw(){D.nodes.forEach(drawNode);D.links.forEach(drawLink);drawFabric();queueNav()}

let showEP=D.view==='endpoints',showLbl=true,showSpd=true,colorSpd=true,vlan=null,sel=null;
$('#ep').checked=showEP;
function visible(n){return !n.endpoint||showEP}
function blockedFor(l,v){return v==null?(l.ba.size||l.bb.size||l.a_blocked_any||l.b_blocked_any):(l.ba.has(v)||l.bb.has(v)||l.a_blocked_any||l.b_blocked_any)}
const epCount={};D.nodes.forEach(n=>{if(!n.endpoint)return;
  const p=n.links.map(l=>l.a===n.id?l.b:l.a).find(id=>!N[id].endpoint);if(p)epCount[p]=(epCount[p]||0)+1});
function applyFilter(){
  D.nodes.forEach(n=>{n.g.classList.toggle('hidden',!visible(n));
    const isRoot=vlan==null?n.rset.size>0:n.rset.has(vlan);n.badge.classList.toggle('hidden',!isRoot);
    if(n.epb){const c=epCount[n.id];n.epb.classList.toggle('hidden',!(c&&!showEP));
      if(c)n.epbt.textContent=c;}
    const has=vlan==null||n.vset.has(vlan)||n.links.some(l=>l.carry.has(vlan));n.g.classList.toggle('dim',!has)});
  D.links.forEach(l=>{const vis=visible(N[l.a])&&visible(N[l.b]);
    [l.g,l.ta,l.tb,l.tm,l.dot].forEach(e=>e&&e.classList.toggle('hidden',!vis));
    [l.ta,l.tb].forEach(e=>e.classList.toggle('hidden',!vis||!showLbl));
    l.tm.textContent=showSpd?speedText(l):(l.members.length>1?'×'+l.members.length:'');
    if(colorSpd&&!l.isl)l.g.style.setProperty('--lc',spdColor(l));else l.g.style.removeProperty('--lc');
    const carries=vlan==null||l.carry.has(vlan);
    l.p.classList.toggle('blocked',carries&&!!blockedFor(l,vlan));
    l.p.classList.toggle('carry',vlan!=null&&carries);
    [l.g,l.ta,l.tb,l.tm,l.dot].forEach(e=>e&&e.classList.toggle('dim',!carries))});
  queueLod()}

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
  ${L2?'':`<div class="stat"><b>${ep}</b><span>endpoints</span></div>`}<div class="stat"><b>${vl.size}</b><span>VLANs seen</span></div></div>`;
  const roots=Object.entries(D.stpRoots);
  if(roots.length){const by={};roots.forEach(([v,ks])=>ks.forEach(k=>(by[k]=by[k]||[]).push(+v)));
    h+='<h3>STP root bridges</h3><table class="kv">'+Object.entries(by).map(([k,vs])=>`<tr><td>${nb(k,N[k].name)}</td><td>VLAN ${wb(compress(vs))}</td></tr>`).join('')+'</table>'}
  h+=`<h3>Findings <span class="pill error">${c.error}</span><span class="pill warn">${c.warn}</span><span class="pill info">${c.info}</span></h3>`+issueList(D.issues);
  h+=`<h3>Legend</h3><div class="legend">
  <div><svg width="30" height="20" viewBox="-15 -10 30 20"><rect x="-13" y="-8" width="26" height="16" rx="2" fill="#3C82C8" stroke="#123A66"/></svg>Switch (blue box, arrows)</div>
  <div><svg width="30" height="20" viewBox="-15 -10 30 20"><circle r="8" fill="#1F5FA8" stroke="#123A66"/></svg>Router</div>
  ${L2?'':'<div><svg width="30" height="20" viewBox="-15 -10 30 20"><circle r="7" cy="1" fill="#2AA7A0" stroke="#14655F"/></svg>Wireless AP</div>'}
  <div><svg width="30" height="20" viewBox="-15 -10 30 20"><rect x="-13" y="-8" width="26" height="16" rx="3" fill="none" stroke="#7D8790" stroke-dasharray="4 2"/></svg>Seen as neighbor, not logged into</div>
  <div><svg width="30" height="20" viewBox="-15 -10 30 20"><rect x="-13" y="-8" width="26" height="16" rx="3" fill="none" stroke="#B23A2E" stroke-dasharray="4 2"/></svg>Login/collection failed</div>
  <div><span class="lnk" style="border-top-width:1.6px"></span><span class="lnk" style="border-top-width:3.2px;width:16px"></span><span class="lnk" style="border-top-width:7px;width:16px"></span>Thicker line = more bandwidth</div>
  <div><svg width="30" height="14" viewBox="0 0 30 14"><line x1="2" y1="7" x2="28" y2="7" stroke="#8C8C8C" stroke-width="1.6"/><ellipse cx="15" cy="7" rx="9" ry="4.5" fill="none" stroke="#8C8C8C"/></svg>Loop = LAG / port-channel</div>
  <div><span class="lnk" style="border-top:2px dashed var(--blk)"></span>STP blocking on at least one end</div>
  <div><span class="lnk" style="border-top:2px dotted var(--ln)"></span>Only one side reports the neighbor</div>
  <div><span style="background:var(--ok);color:#fff;border-radius:7px;font-size:9px;font-weight:700;padding:1px 7px">ROOT</span>STP root (for selected VLAN, or any)</div>
  <div><span style="background:var(--hl);border:1px solid var(--bd);width:22px;height:12px;border-radius:3px"></span>Search / shortcut match</div></div>
  <p class="meta">Drag devices to rearrange · wheel to zoom · drag background to pan · pick a VLAN to trace it.</p>`;
  return h}
function wb(s){return esc(s).replace(/,/g,',<wbr>')}
function compress(vs){vs=[...new Set(vs)].sort((a,b)=>a-b);const o=[];let s=vs[0],p=vs[0];for(let i=1;i<=vs.length;i++){if(vs[i]===p+1){p=vs[i];continue}o.push(p>s?s+'-'+p:''+s);s=p=vs[i]}return o.join(',')}

let nodeTab='det';
function nodeDetails(n){
  const rows=[['Name',n.name],['Management IP',n.mgmt_ip||n.ip],['All IPs',(n.ips||[]).join(', ')],
    ['Platform',PL[n.platform]||n.platform],['Model',n.model],['Software',n.version],['Serial',n.serial],
    ['Role',n.kind],['Hops from core',n.hops>=0?n.hops:''],['Stack units',n.stack||''],
    ['VCS fabric',n.fabric?'rbridge '+n.rbridge+(n.fabric!==n.id?' · managed through '+N[n.fabric].name+(N[n.fabric].ip?' ('+N[n.fabric].ip+')':''):' · principal / login switch'):''],
    ['VCS fabric members',vcsN(n)>1?vcsList(n):''],['vPC domain',n.vpc_domain],
    ['Status',n.status==='ok'?'collected':n.status==='failed'?'login/collection failed':'not logged into'],
    ['Why',n.reason],['STP root for VLAN',n.root_vlans]].filter(r=>r[1]!==''&&r[1]!=null);
  let h=`<table class="kv">${rows.map(r=>`<tr><td>${r[0]}</td><td>${wb(r[1])}</td></tr>`).join('')}</table>`;
  h+='<h3>Findings</h3>'+issueList(n.issues);return h}
function nodeIfaces(n){
  if(!n.links.length)return '<div class="meta">No links recorded.</div>';
  let h='<table class="kv grid"><tr><th>Local port</th><th>LAG</th><th>Neighbor</th><th>Remote port</th><th>Speed</th></tr>';
  n.links.forEach(l=>{const me=l.a===n.id?'a':'b',ot=me==='a'?'b':'a';
    l.members.forEach(m=>{h+=`<tr><td style="color:var(--fg)"><a class="nb" data-link="${l.id}">${esc(m[me+'_if'])}</a>${m[me+'_desc']?'<br><span class="meta">'+esc(m[me+'_desc'])+'</span>':''}</td>`+
      `<td>${esc(l[me+'_lag']||'')}</td><td>${nb(l[ot],N[l[ot]].name)}</td><td>${esc(m[ot+'_if'])}</td><td>${esc(fmtSp(m.speed)||'?')}</td></tr>`})});
  return h+'</table>'}
function nodeVlans(n){
  const mine=n.vset.size?[...n.vset]:[...new Set(n.links.flatMap(l=>[...l.carry]))];
  if(!mine.length)return '<div class="meta">No VLAN data for this device.</div>';
  let h='<table class="kv grid"><tr><th>VLAN</th><th>Name</th><th>Status</th><th>On ports</th></tr>';
  mine.sort((a,b)=>a-b).forEach(v=>{
    const ports=n.links.filter(l=>l.carry.has(v)).map(l=>l.a===n.id?l.a_label:l.b_label);
    const st=[n.rset.has(v)?'root':'',n.links.some(l=>(l.a===n.id?l.ba:l.bb).has(v))?'blocked':''].filter(Boolean).join(', ');
    h+=`<tr><td>${v}</td><td>${esc(D.vlanNames[v]||'')}</td><td>${st}</td><td>${esc(ports.join(', '))}</td></tr>`});
  return h+'</table>'}
function nodePanel(n){
  const tabs=[['det','Node Details'],['if','Interface Data'],['vl','VLAN Data']];
  let h=`<p><a class="nb" data-go="">← Overview</a></p><h2>${esc(n.name)}</h2>
  <div class="ptabs">${tabs.map(([k,t])=>`<div class="ptab${nodeTab===k?' active':''}" data-tab="${k}">${t}</div>`).join('')}</div>`;
  h+=nodeTab==='if'?nodeIfaces(n):nodeTab==='vl'?nodeVlans(n):nodeDetails(n);
  return h}
function linkPanel(l){
  const A=N[l.a],B=N[l.b];const f=(s,k)=>l[s+'_'+k];
  const blk=s=>f(s,'blocked')||(f(s,'blocked_any')?'yes':'');
  const rows=[['Port / LAG',f('a','label'),f('b','label')],['Mode',f('a','mode'),f('b','mode')],
    ['Native / untagged',f('a','native'),f('b','native')],['VLANs',f('a','vlans'),f('b','vlans')],
    ['STP blocking',blk('a'),blk('b')],['Root port for VLAN',f('a','root'),f('b','root')],['vPC',f('a','vpc'),f('b','vpc')]]
    .filter(r=>r[1]!=null&&r[1]!==''||r[2]!=null&&r[2]!=='');
  const conn=l.speed_label?`<p><b>Connection:</b> ${esc(l.speed_label)}${l.members.length>1&&l.speed_total?' ('+esc(fmtSp(l.speed_total))+' total)':''}${l.media?' · '+esc(l.media):''}${l.speed_est?' <span class="meta">(speed partly guessed from port type)</span>':''}</p>`:'';
  let h=`<p><a class="nb" data-go="">← Overview</a></p><h2>${nb(A.id,A.name)} ⟷ ${nb(B.id,B.name)}</h2>${conn}
  <table class="kv"><tr><th></th><th>${esc(A.name)}</th><th>${esc(B.name)}</th></tr>${rows.map(r=>`<tr><td>${r[0]}</td><td>${wb(r[1]==null?'-':r[1])}</td><td>${wb(r[2]==null?'-':r[2])}</td></tr>`).join('')}</table>
  <h3>Physical links (${l.members.length})</h3><table class="kv grid"><tr><th>${esc(A.name)}</th><th>${esc(B.name)}</th><th>Type</th><th>Seen via</th></tr>`+
  l.members.map(m=>`<tr><td>${esc(m.a_if+portOwner(l.a,m.a_if))}${m.a_flag?' ('+esc(m.a_flag)+')':''}${m.a_desc?'<br><span class="meta">'+esc(m.a_desc)+'</span>':''}</td><td>${esc(m.b_if+portOwner(l.b,m.b_if))}${m.b_flag?' ('+esc(m.b_flag)+')':''}${m.b_desc?'<br><span class="meta">'+esc(m.b_desc)+'</span>':''}</td><td>${memberType(m)}</td><td>${esc(m.sources.join(', '))}</td></tr>`).join('')+'</table>';
  if(l.vlans)h+=`<h3>VLANs carried end to end</h3><div>${wb(l.vlans)}</div>`;
  h+='<h3>Findings</h3>'+issueList(l.issues);return h}
function select(kind,obj){
  D.nodes.forEach(n=>n.g.classList.remove('sel'));D.links.forEach(l=>{l.p.classList.remove('sel');if(l.loop)l.loop.classList.remove('loop-sel')});
  document.querySelectorAll('.trow.sel').forEach(e=>e.classList.remove('sel'));
  sel=obj?{kind,obj}:null;
  if(kind==='n'){obj.g.classList.add('sel');panel.innerHTML=nodePanel(obj);
    const r=document.querySelector(`.trow[data-go="${CSS.escape(obj.id)}"]`);if(r)r.classList.add('sel')}
  else if(kind==='l'){obj.p.classList.add('sel');if(obj.loop)obj.loop.classList.add('loop-sel');panel.innerHTML=linkPanel(obj)}
  else panel.innerHTML=summary();
  panel.scrollTop=0;queueLod()}
panel.addEventListener('click',e=>{
  const tb=e.target.closest('.ptab');
  if(tb&&sel&&sel.kind==='n'){nodeTab=tb.dataset.tab;panel.innerHTML=nodePanel(sel.obj);return}
  const t=e.target.closest('[data-go],[data-link]');if(!t)return;
  if(t.dataset.link){const l=LK[t.dataset.link];select('l',l);center((N[l.a].x+N[l.b].x)/2,(N[l.a].y+N[l.b].y)/2)}
  else if(t.dataset.go){const n=N[t.dataset.go];if(n.endpoint&&!showEP){showEP=true;$('#ep').checked=true;applyFilter()}select('n',n);center(n.x,n.y)}
  else select(null)});

const GRPS={
  vendor:n=>VEND[n.vendor]||'Other / unknown',
  platform:n=>PL[n.platform]||(n.platform||'Unknown'),
  kind:n=>KIND[n.kind]||n.kind,
  hops:n=>n.hops===0?'Seed / core':n.hops>0?n.hops+' hop'+(n.hops>1?'s':''):'Unknown distance',
  status:n=>n.status==='ok'?'Collected':n.status==='failed'?'Login failed':'Not crawled'};
function buildTree(){
  const by={},g=GRPS[$('#grp').value];
  D.nodes.slice().sort((a,b)=>a.name.localeCompare(b.name)).forEach(n=>{const k=g(n);(by[k]=by[k]||[]).push(n)});
  const tree=$('#tree');tree.innerHTML='';
  Object.keys(by).sort().forEach(k=>{
    const d=document.createElement('div');d.className='grp';
    d.innerHTML=`<h4>${esc(k)} <span class="cnt">(${by[k].length})</span></h4><div></div>`;
    const box=d.lastChild;
    by[k].forEach(n=>{const r=document.createElement('div');r.className='trow';r.dataset.go=n.id;
      r.innerHTML=esc(n.name)+(n.mgmt_ip||n.ip?` <span class="tip">${esc(n.mgmt_ip||n.ip)}</span>`:'');
      r.title=n.name+(n.model?' · '+n.model:'');box.appendChild(r)});
    d.firstChild.onclick=()=>d.classList.toggle('open');
    tree.appendChild(d)})}
$('#grp').onchange=buildTree;
$('#tree').addEventListener('click',e=>{const r=e.target.closest('.trow');if(!r)return;
  const n=N[r.dataset.go];if(!n)return;
  if(n.endpoint&&!showEP){showEP=true;$('#ep').checked=true;applyFilter();runLayout(layoutKind,false)}
  select('n',n);view.k=Math.max(view.k,.8);center(n.x,n.y)});
$('#tree').addEventListener('dblclick',e=>{const r=e.target.closest('.trow');if(r){const n=N[r.dataset.go];if(n){nodeTab='det';select('n',n)}}});

const SHORTS=[['Seed switches',n=>(D.seeds||[]).includes(n.id)],
  ['STP root bridges',n=>n.rset.size>0],
  ['Unreachable',n=>n.status==='failed'],
  ['Not crawled',n=>n.status==='not_crawled'&&!n.endpoint],
  ['With findings',n=>n.issues.length>0]];
let shortOn=-1;
function buildShorts(){const box=$('#shorts');box.innerHTML='';
  SHORTS.forEach(([t,f],i)=>{const c=D.nodes.filter(f).length;
    const d=document.createElement('div');d.className='litem'+(shortOn===i?' active':'');
    d.textContent=t+' ('+c+')';d.onclick=()=>{shortOn=shortOn===i?-1:i;applyShort();buildShorts()};
    box.appendChild(d)})}
function applyShort(){const f=shortOn<0?null:SHORTS[shortOn][1];
  D.nodes.forEach(n=>n.g.classList.toggle('shl',!!(f&&f(n))));queueLod();
  document.querySelectorAll('.trow').forEach(r=>{const n=N[r.dataset.go];r.classList.toggle('hl',!!(f&&n&&f(n)))})}

function center(x,y){const r=svg.getBoundingClientRect();view.x=r.width/2-x*view.k;view.y=r.height/2-y*view.k;applyView()}
function fit(target){const ns=D.nodes.filter(visible);if(!ns.length)return;const r=svg.getBoundingClientRect();
  const X=n=>target===true?n.tx:n.x,Y=n=>target===true?n.ty:n.y;
  const x0=Math.min(...ns.map(X))-W,x1=Math.max(...ns.map(X))+W,y0=Math.min(...ns.map(Y))-H*1.5,y1=Math.max(...ns.map(Y))+H*1.5;
  view.k=Math.max(.08,Math.min(1.6,Math.min((r.width-Math.min(120,r.width*.16))/(x1-x0),(r.height-Math.min(30,r.height*.05))/(y1-y0))));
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
  if(drag.node){const n=drag.node;n.x=drag.ox+dx/view.k;n.y=drag.oy+dy/view.k;drawNode(n);n.links.forEach(drawLink);if(n.fabric)drawFabric();queueNav()}
  else{view.x=drag.vx+dx;view.y=drag.vy+dy;applyView()}});
svg.addEventListener('pointerup',()=>{if(drag&&!drag.moved){if(drag.node){nodeTab=nodeTab||'det';select('n',drag.node)}else if(drag.link)select('l',drag.link);else select(null)}
  drag=null;svg.classList.remove('panning')});
$('#zi').onclick=()=>{const r=svg.getBoundingClientRect();zoomAt(r.width/2,r.height/2,1.25)};
$('#zo').onclick=()=>{const r=svg.getBoundingClientRect();zoomAt(r.width/2,r.height/2,.8)};
$('#fit').onclick=()=>fit();
$('#reset').onclick=()=>runLayout(layoutKind,true);
document.querySelectorAll('.litem[data-layout]').forEach(e=>e.onclick=()=>{
  try{localStorage.setItem('topomap-layout',e.dataset.layout)}catch(_){}runLayout(e.dataset.layout,true)});
document.querySelectorAll('.acc>h3').forEach(h=>h.onclick=()=>h.parentElement.classList.toggle('open'));
$('#ep').onchange=e=>{showEP=e.target.checked;applyFilter();runLayout(layoutKind,true)};
$('#lb').onchange=e=>{showLbl=e.target.checked;applyFilter()};
$('#sp').onchange=e=>{showSpd=e.target.checked;applyFilter()};
$('#spc').onchange=e=>{colorSpd=e.target.checked;applyFilter()};
document.querySelectorAll('input[name=lbl]').forEach(r=>r.onchange=e=>{lblProp=e.target.value;applyLabels()});
$('#vlan').onchange=e=>{vlan=e.target.value===''?null:+e.target.value;applyFilter();if(!sel)select(null)};
$('#q').addEventListener('input',e=>{const q=e.target.value.trim().toLowerCase();
  if(q&&shortOn>=0){shortOn=-1;applyShort();buildShorts()}
  D.nodes.forEach(n=>n.g.classList.toggle('match',!!q&&matches(n,q)));queueLod();
  document.querySelectorAll('.trow').forEach(r=>{const n=N[r.dataset.go];r.classList.toggle('hl',!!q&&n&&matches(n,q))})});
function matches(n,q){return n.name.toLowerCase().includes(q)||String(n.ip).includes(q)||String(n.mgmt_ip||'').includes(q)||(!n.fabric&&Object.values(n.vcs||{}).some(v=>v.toLowerCase().includes(q)))}
$('#q').addEventListener('keydown',e=>{if(e.key!=='Enter')return;const q=e.target.value.trim().toLowerCase();
  const n=q&&(D.nodes.find(n=>n.name.toLowerCase()===q)||D.nodes.find(n=>!n.endpoint&&matches(n,q))||D.nodes.find(n=>matches(n,q)));
  if(n){if(n.endpoint&&!showEP){showEP=true;$('#ep').checked=true;applyFilter()}select('n',n);view.k=Math.max(view.k,1);center(n.x,n.y)}});

const nav=$('#nav'),navsvg=$('#navsvg'),navz=$('#navzoom');
const navG=el('g',null,navsvg),navDots=el('g',null,navG),navVP=el('rect',{fill:'none',stroke:'#E02020','stroke-width':1.6},navG);
let navT=null,navScale={s:1,x0:0,y0:0};
function queueNav(){queueLod();if(nav.classList.contains('hidden'))return;if(navT)return;
  navT=requestAnimationFrame(()=>{navT=null;syncNav()})}
function syncNav(){
  const ns=D.nodes.filter(visible);if(!ns.length)return;
  const x0=Math.min(...ns.map(n=>n.x))-W,x1=Math.max(...ns.map(n=>n.x))+W,
        y0=Math.min(...ns.map(n=>n.y))-H,y1=Math.max(...ns.map(n=>n.y))+H;
  const NW=188,NH=118,s=Math.min(NW/(x1-x0),NH/(y1-y0));
  navScale={s,x0:x0-((NW/s-(x1-x0))/2),y0:y0-((NH/s-(y1-y0))/2)};
  while(navDots.firstChild)navDots.removeChild(navDots.firstChild);
  ns.forEach(n=>{if(n.endpoint)return;
    el('rect',{x:((n.x-navScale.x0)*s-2).toFixed(1),y:((n.y-navScale.y0)*s-1.5).toFixed(1),width:4,height:3,
      fill:n.status==='failed'?'#B23A2E':n.status!=='ok'?'#A0A4A8':'#3C82C8'},navDots)});
  const r=svg.getBoundingClientRect();
  const vx=(0-view.x)/view.k,vy=(0-view.y)/view.k,vw=r.width/view.k,vh=r.height/view.k;
  const bx0=Math.max(1,(vx-navScale.x0)*s),by0=Math.max(1,(vy-navScale.y0)*s),
        bx1=Math.min(NW-1,(vx+vw-navScale.x0)*s),by1=Math.min(NH-1,(vy+vh-navScale.y0)*s);
  navVP.setAttribute('x',Math.min(bx0,NW-5).toFixed(1));navVP.setAttribute('y',Math.min(by0,NH-5).toFixed(1));
  navVP.setAttribute('width',Math.max(4,bx1-bx0).toFixed(1));navVP.setAttribute('height',Math.max(4,by1-by0).toFixed(1));
  navz.value=Math.log(view.k)}
let navDrag=false;
function navGo(e){const r=navsvg.getBoundingClientRect();
  const wx=(e.clientX-r.left)/navScale.s+navScale.x0,wy=(e.clientY-r.top)/navScale.s+navScale.y0;center(wx,wy)}
navsvg.addEventListener('pointerdown',e=>{navDrag=true;navsvg.setPointerCapture(e.pointerId);navGo(e)});
navsvg.addEventListener('pointermove',e=>{if(navDrag)navGo(e)});
navsvg.addEventListener('pointerup',()=>navDrag=false);
navz.addEventListener('input',e=>{const r=svg.getBoundingClientRect();
  const k=Math.exp(+e.target.value),cx=(r.width/2-view.x)/view.k,cy=(r.height/2-view.y)/view.k;
  view.k=k;view.x=r.width/2-cx*k;view.y=r.height/2-cy*k;applyView()});
$('#navx').onclick=()=>nav.classList.add('hidden');
$('#navbtn').onclick=()=>{nav.classList.toggle('hidden');queueNav()};

const stat={error:0,warn:0,info:0};D.issues.forEach(i=>stat[i.sev]++);
$('#st1').textContent=`${D.nodes.filter(n=>n.status==='ok').length} switches · ${D.links.length} links · `+
  `${D.issues.length} findings (${stat.error} errors, ${stat.warn} warnings)`;

let startLayout=D.layout==='stack'?'stack':'web';try{const v=localStorage.getItem('topomap-layout');if(v==='web'||v==='stack')startLayout=v}catch(_){}
const hashL=(location.hash.match(/\b(web|stack)\b/)||[])[1];if(hashL)startLayout=hashL;
applyLabels();buildTree();buildShorts();applyFilter();select(null);
requestAnimationFrame(()=>runLayout(startLayout,false));
window.addEventListener('resize',queueNav);
})();
</script>
</body></html>
"""
