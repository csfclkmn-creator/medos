"use strict";(self.webpackChunk_N_E=self.webpackChunk_N_E||[]).push([[4574],{22356:(e,t,i)=>{i.d(t,{w:()=>r});function r(){let e=window.location.hostname;return`http://${"localhost"===e?"127.0.0.1":e}:8002`}},54574:(e,t,i)=>{i.r(t),i.d(t,{default:()=>$});var r=i(95155),n=i(12115),a=i(81750),o=i(6266);i(53255);var l=i(7679),s=i(15629),d=i(98766),c=i(79176),u=i(66873),p=i(2982),h=i(64385),f=i(1275),g=i(89959),m=i(55766),x=i(92298),b=i(9005),v=i(92571),y=i(2606),w=i(22356),j=i(99714);let k={disease:"#ef4444",finding:"#f59e0b",pathology:"#dc2626",drug:"#0d9488",substance:"#8b5cf6",procedure:"#7c3aed",lab:"#0891b2",anatomy:"#a855f7",gene:"#0f766e"},S={causes:"#ef4444","caused by":"#f97316","manifests as":"#8b5cf6","manifests in":"#a855f7",induces:"#f59e0b","induced by":"#fbbf24","is a":"#6b7280","is type of":"#9ca3af","found at":"#0891b2","site of":"#06b6d4",associated:"#22c55e","associated finding":"#4ade80"},C={utd:{label:"UpToDate",bg:"#effaf1",fg:"#226937"},amboss:{label:"AMBOSS",bg:"#eaf4ff",fg:"#1e5f9f"},uworld:{label:"UWorld Library",bg:"#e7f6f4",fg:"#0f766e"},qbank:{label:"UWorld Q-Bank",bg:"#fff8dc",fg:"#7b5600"},books:{label:"Books",bg:"#f4ecff",fg:"#5b3aa8"},firstaid:{label:"First Aid",bg:"#fff0e6",fg:"#a44a16"},drugs:{label:"Drugs",bg:"#eef2f6",fg:"#374151"},diseases:{label:"Diseases",bg:"#fef2f2",fg:"#9b2c2c"},calc:{label:"Calculators",bg:"#edf1f7",fg:"#3b4a60"},anatomy:{label:"Anatomy",bg:"#ecfeff",fg:"#155e75"}},z=["qbank","uworld","amboss","utd","diseases","firstaid","books","drugs","calc","anatomy"],_={utd:{label:"UT",name:"UpToDate",bg:"#e8f8ef",fg:"#17633a"},amboss:{label:"AM",name:"AMBOSS",bg:"#eaf3ff",fg:"#185a9d"},uworld:{label:"UW",name:"UWorld",bg:"#e6f7f4",fg:"#0f766e"},qbank:{label:"QB",name:"UWorld Q-Bank",bg:"#fff4cc",fg:"#775a00"},books:{label:"BK",name:"Books",bg:"#f0e7ff",fg:"#5b3aa8"},firstaid:{label:"FA",name:"First Aid",bg:"#fff0e5",fg:"#a44a16"},diseases:{label:"DS",name:"Diseases",bg:"#ffe8e8",fg:"#9b2c2c"},drugs:{label:"RX",name:"Drugs",bg:"#eef2f6",fg:"#374151"},calc:{label:"CA",name:"Calculators",bg:"#edf1f7",fg:"#3b4a60"},anatomy:{label:"AN",name:"Anatomy",bg:"#e8fbff",fg:"#155e75"}},W=(0,n.createContext)({hovered:null,neighbours:new Set}),M={concept:function({data:e}){let{hovered:t,neighbours:i}=(0,n.useContext)(W),l=!!t&&!i.has(e.id),s=t===e.id,d=l?.16:e.baseOpacity,c=e.isCenter?{padW:16,padH:11,font:13,maxW:168}:{padW:12,padH:8,font:11.5,maxW:150};return(0,r.jsxs)("div",{style:{opacity:d,transition:"opacity .16s ease, box-shadow .16s ease, transform .16s ease",transform:s?"scale(1.05)":"scale(1)",background:e.isCenter?e.color:"var(--bg-card, #fff)",color:e.isCenter?(e=>{let t=e.replace("#","");if(6!==t.length)return"var(--text-primary)";let i=parseInt(t.slice(0,2),16)/255,r=parseInt(t.slice(2,4),16)/255,n=parseInt(t.slice(4,6),16)/255,a=e=>e<=.03928?e/12.92:((e+.055)/1.055)**2.4;return .2126*a(i)+.7152*a(r)+.0722*a(n)>.22?"#06111f":"#ffffff"})(e.color):"var(--text-primary, #14201d)",border:`${e.isCenter?2.5:1.5}px solid ${e.color}`,borderRadius:999,padding:`${c.padH}px ${c.padW}px`,fontSize:c.font,fontWeight:e.isCenter?700:600,maxWidth:c.maxW,textAlign:"center",lineHeight:1.2,boxShadow:s?`0 0 0 4px ${e.color}33, 0 6px 18px rgba(0,0,0,0.12)`:e.isCenter?"0 4px 14px rgba(0,0,0,0.12)":"0 1px 4px rgba(0,0,0,0.06)",cursor:e.isCenter?"default":"pointer",userSelect:"none",position:"relative"},children:[(0,r.jsx)(a.h7,{type:"target",position:o.yX.Top,style:{opacity:0,left:"50%",top:"50%",width:1,height:1,border:0,minWidth:0,minHeight:0}}),(0,r.jsx)(a.h7,{type:"source",position:o.yX.Bottom,style:{opacity:0,left:"50%",top:"50%",width:1,height:1,border:0,minWidth:0,minHeight:0}}),(0,r.jsx)("div",{style:{overflow:"hidden",textOverflow:"ellipsis",display:"-webkit-box",WebkitLineClamp:2,WebkitBoxOrient:"vertical"},children:e.label}),!e.isCenter&&e.sub&&(0,r.jsx)("div",{style:{fontSize:8.5,fontWeight:600,letterSpacing:"0.04em",textTransform:"uppercase",color:e.color,marginTop:2,opacity:.85},children:e.sub})]})}};function E(e){let t=new Map;for(let i of e.nodes)t.set(i.cui,new Set);for(let i of e.edges)t.get(i.source_cui)?.add(i.target_cui),t.get(i.target_cui)?.add(i.source_cui);let i=new Map,r=e.nodes.find(e=>e.is_center)?.cui??e.center_cui,n=[r];for(i.set(r,0);n.length;){let e=n.shift(),r=i.get(e);for(let a of t.get(e)??[])i.has(a)||(i.set(a,r+1),n.push(a))}for(let t of e.nodes)i.has(t.cui)||i.set(t.cui,2);return i}function $(){let e=function(){let[e,t]=(0,n.useState)("");return(0,n.useEffect)(()=>{t(new URLSearchParams(window.location.search).get("cui")||"")},["cui"]),e}(),[t,i]=(0,n.useState)(""),[o,f]=(0,n.useState)(null),[g,m]=(0,n.useState)(!1),[x,b]=(0,n.useState)(null),[v,y]=(0,n.useState)([]),[C,z]=(0,n.useState)(null),[_,$]=(0,n.useState)(null),T=(0,n.useRef)(null),[L,O]=(0,n.useState)({w:900,h:540}),[I,D,U]=(0,a.ck)([]),[B,H,F]=(0,a.fM)([]);(0,n.useEffect)(()=>{let e=T.current;if(!e)return;let t=new ResizeObserver(e=>{let t=e[0]?.contentRect;t&&O(e=>Math.abs(e.w-t.width)>8||Math.abs(e.h-t.height)>8?{w:Math.max(420,t.width),h:Math.max(420,t.height)}:e)});return t.observe(e),()=>t.disconnect()},[]);let P=(0,n.useCallback)(async(e,t=!0)=>{if(e){m(!0),b(null),$(null),z(null);try{let r=await fetch(`${(0,w.w)()}/umls/concept/${encodeURIComponent(e)}/causal-graph?limit=18&depth=2`);if(!r.ok){b(`No concept found for CUI ${e}`),f(null);return}let n=await r.json();if(f(n),i(e),t&&1)try{window.history.pushState({cui:e},"",`/graph?cui=${e}`)}catch{}}catch{b("Failed to load concept graph.")}finally{m(!1)}}},[]);(0,n.useEffect)(()=>{e&&(i(e),P(e,!1))},[e,P]),(0,n.useEffect)(()=>{let e=()=>{let e=new URLSearchParams(window.location.search).get("cui")||"";e?P(e,!1):(f(null),i(""))};return window.addEventListener("popstate",e),()=>window.removeEventListener("popstate",e)},[P]);let q=(0,n.useMemo)(()=>{var e,t;let i,r;return o?(e=L.w,t=L.h,i=E(o),r=function(e,t,i,r){let n=i/2,a=r/2,o=.34*Math.min(i,r),f=.58*Math.min(i,r),g=e.nodes.filter(e=>(t.get(e.cui)??2)===1).length||1,m=e.nodes.filter(e=>(t.get(e.cui)??2)>=2).length||1,x=0,b=0,v=e.nodes.map(e=>{let i=Math.min(t.get(e.cui)??2,2),r=n,l=a;if(1===i){let e=2*Math.PI*x++/g;r=n+o*Math.cos(e),l=a+o*Math.sin(e)}else if(2===i){let e=2*Math.PI*b++/m+.4;r=n+f*Math.cos(e),l=a+f*Math.sin(e)}return{id:e.cui,level:i,x:r,y:l}}),y=v.find(e=>0===e.level);y&&(y.fx=n,y.fy=a);let w=e.edges.map(e=>({source:e.source_cui,target:e.target_cui})),j=(0,l.A)(v).force("charge",(0,s.A)().strength(-320)).force("link",(0,d.A)(w).id(e=>e.id).distance(86).strength(.1)).force("collide",(0,c.A)().radius(e=>0===e.level?92:80).strength(1).iterations(3)).force("radial",(0,u.A)(e=>0===e.level?0:1===e.level?o:f,n,a).strength(e=>0===e.level?1:.45)).force("x",(0,p.A)(n).strength(.012)).force("y",(0,h.A)(a).strength(.012)).stop();for(let e=0;e<320;e++)j.tick();let k=new Map;for(let e of v)k.set(e.id,{x:e.x??n,y:e.y??a});return k}(o,i,e,t),{nodes:o.nodes.map(n=>{let a,o=r.get(n.cui)??{x:e/2,y:t/2},l=n.is_center?170:150,s=n.is_center?56:44;return{id:n.cui,type:"concept",position:{x:o.x-l/2,y:o.y-s/2},draggable:!1,data:{id:n.cui,label:n.preferred_name,sub:n.semantic_group,color:k[(n.semantic_group||"").toLowerCase()]??"#6366f1",isCenter:n.is_center,baseOpacity:(a=i.get(n.cui)??2)>=2?.6:1===a?.96:1}}}),edges:o.edges.map((e,t)=>{let r=Math.max(i.get(e.source_cui)??1,i.get(e.target_cui)??1),n=S[e.label]??"#94a3b8";return{id:`e${t}`,source:e.source_cui,target:e.target_cui,label:r>=2?void 0:e.label,labelStyle:{fontSize:9,fill:n,fontWeight:600},labelBgStyle:{fill:"var(--bg-card, #fff)",fillOpacity:.75},labelBgPadding:[3,1],style:{stroke:n,strokeWidth:1.4,opacity:r>=2?.32:.62}}})}):{nodes:[],edges:[]}},[o,L]);(0,n.useEffect)(()=>{D(q.nodes),H(q.edges)},[q,D,H]);let K=(0,n.useMemo)(()=>{let e=new Set;if(C&&o)for(let t of(e.add(C),o.edges))t.source_cui===C&&e.add(t.target_cui),t.target_cui===C&&e.add(t.source_cui);return e},[C,o]),Z=(0,n.useMemo)(()=>({hovered:C,neighbours:K}),[C,K]),V=o?.nodes.find(e=>e.is_center),G=(0,n.useCallback)(e=>{e&&e!==t&&(V&&y(e=>e.some(e=>e.cui===V.cui)?e:[...e,{cui:V.cui,name:V.preferred_name}]),P(e))},[V,t,P]),X=o?new Set([...E(o).values()]).size:0;return(0,r.jsx)("main",{style:{flex:1,minHeight:0,overflowY:"auto",background:"var(--bg-page)",color:"var(--text-primary)",padding:"20px 24px 64px"},children:(0,r.jsxs)("div",{style:{maxWidth:1180,margin:"0 auto",width:"100%"},children:[(0,r.jsxs)("div",{style:{display:"flex",alignItems:"flex-start",gap:14,marginBottom:16,flexWrap:"wrap"},children:[(0,r.jsxs)("div",{style:{flex:1,minWidth:240},children:[(0,r.jsx)("div",{style:{fontSize:10,fontWeight:800,letterSpacing:"0.14em",color:"var(--mod-concepts)",marginBottom:3},children:"CONCEPT WALK \xb7 CAUSAL EXPLORER"}),(0,r.jsx)("h1",{style:{margin:0,fontSize:24,lineHeight:1.2},children:V?.preferred_name||"Concept Graph"}),V&&(0,r.jsxs)("div",{style:{fontSize:11,color:"var(--text-muted)",marginTop:3},children:[t," \xb7 ",V.semantic_group]})]}),(0,r.jsx)("div",{style:{display:"flex",minWidth:260,flex:"0 1 360px"},children:(0,r.jsx)(j.A,{buttonLabel:"Explore",onPick:e=>{y([]),P(e)}})})]}),v.length>0&&(0,r.jsxs)("div",{style:{display:"flex",gap:4,flexWrap:"wrap",marginBottom:12,alignItems:"center"},children:[(0,r.jsx)("span",{style:{fontSize:9,fontWeight:700,color:"var(--text-muted)",letterSpacing:"0.1em",textTransform:"uppercase",marginRight:4},children:"Walk:"}),v.map((e,t)=>(0,r.jsx)("button",{onClick:()=>{y(e=>e.slice(0,t)),P(e.cui)},style:{fontSize:10,padding:"2px 8px",borderRadius:4,background:"var(--bg-subtle)",border:"1px solid var(--border)",color:"var(--text-secondary)",cursor:"pointer",maxWidth:160,overflow:"hidden",textOverflow:"ellipsis",whiteSpace:"nowrap"},title:`Go back to ${e.name}`,children:e.name},e.cui)),(0,r.jsxs)("span",{style:{fontSize:9,color:"var(--text-muted)"},children:["→ ",V?.preferred_name]})]}),x&&(0,r.jsx)("div",{style:{padding:"12px 14px",borderRadius:8,background:"rgba(239,68,68,0.08)",border:"1px solid rgba(239,68,68,0.25)",color:"#b91c1c",fontSize:13,marginBottom:12},children:x}),g&&(0,r.jsx)("div",{style:{textAlign:"center",padding:40,color:"var(--text-muted)",fontSize:13},children:"Loading concept graph…"}),!g&&o&&o.nodes.length>1&&(0,r.jsxs)(r.Fragment,{children:[(0,r.jsxs)("div",{ref:T,style:{height:"min(62vh, 620px)",width:"100%",border:"1px solid var(--border)",borderRadius:12,background:"var(--bg-card)",position:"relative",overflow:"hidden"},children:[(0,r.jsx)(W.Provider,{value:Z,children:(0,r.jsxs)(a.Gc,{nodes:I,edges:B,onNodesChange:U,onEdgesChange:F,nodeTypes:M,fitView:!0,fitViewOptions:{padding:.2},minZoom:.3,maxZoom:2.2,proOptions:{hideAttribution:!0},nodesConnectable:!1,elementsSelectable:!1,nodesDraggable:!1,onNodeMouseEnter:(e,t)=>z(t.id),onNodeMouseLeave:()=>z(null),onNodeClick:(e,i)=>{i.id!==t&&G(i.id)},onNodeContextMenu:(e,t)=>{e.preventDefault();let i=o.nodes.find(e=>e.cui===t.id);$({cui:t.id,name:i?.preferred_name||t.id}),requestAnimationFrame(()=>document.getElementById("concept-detail")?.scrollIntoView({behavior:"smooth",block:"center"}))},children:[(0,r.jsx)(a.VS,{gap:20,size:1,color:"var(--border)"}),(0,r.jsx)(a.H2,{showInteractive:!1})]})}),(0,r.jsxs)("div",{style:{position:"absolute",top:10,right:14,fontSize:9,color:"var(--text-muted)",pointerEvents:"none",textAlign:"right",lineHeight:1.5},children:[o.nodes.length-1," relations \xb7 ",X," layers",(0,r.jsx)("br",{}),(0,r.jsx)("span",{style:{opacity:.8},children:"left-click to walk \xb7 right-click / long-press to open below"})]})]}),_&&(0,r.jsx)(R,{cui:_.cui,name:_.name,onWalk:G,onClose:()=>$(null)},_.cui),V&&(0,r.jsx)(A,{cui:t,title:`Across the libraries \xb7 ${V.preferred_name}`}),V&&(0,r.jsx)(N,{cui:t,title:`Images, tables & diagrams \xb7 ${V.preferred_name}`},`media-${t}`)]}),!g&&o&&1===o.nodes.length&&(0,r.jsxs)("div",{style:{padding:"20px 0",textAlign:"center",color:"var(--text-muted)",fontSize:13},children:[(0,r.jsx)("div",{style:{fontSize:28,marginBottom:8},children:"\uD83D\uDD0D"}),(0,r.jsxs)("div",{children:["No causal or conceptual relations found for ",(0,r.jsx)("b",{children:V?.preferred_name})]}),V&&(0,r.jsx)(A,{cui:t,title:`Across the libraries \xb7 ${V.preferred_name}`})]}),!g&&!o&&!x&&(0,r.jsxs)("div",{style:{display:"flex",alignItems:"center",justifyContent:"center",flexDirection:"column",gap:12,padding:"80px 40px"},children:[(0,r.jsx)("div",{style:{fontSize:48},children:"\uD83D\uDD78️"}),(0,r.jsx)("div",{style:{fontSize:16,fontWeight:700},children:"Concept Walk"}),(0,r.jsx)("div",{style:{fontSize:13,color:"var(--text-muted)",maxWidth:440,textAlign:"center"},children:"Search for any medical concept to explore its causal chains, manifestations, and related conditions as a mind map — then dive into every source that covers it."})]})]})})}function R({cui:e,name:t,onWalk:i,onClose:a}){let[o,l]=(0,n.useState)(null);return(0,n.useEffect)(()=>{let t=!0;return fetch(`${(0,w.w)()}/umls/concept/${encodeURIComponent(e)}`).then(e=>e.ok?e.json():null).then(e=>{t&&l(e)}).catch(()=>{}),()=>{t=!1}},[e]),(0,r.jsxs)("div",{id:"concept-detail",style:{marginTop:18,border:"1px solid var(--border)",borderRadius:12,background:"var(--bg-card)",padding:"16px 18px",scrollMarginTop:12},children:[(0,r.jsxs)("div",{style:{display:"flex",alignItems:"flex-start",gap:12},children:[(0,r.jsxs)("div",{style:{flex:1},children:[(0,r.jsx)("div",{style:{fontSize:9,fontWeight:800,letterSpacing:"0.12em",color:"var(--mod-concepts)"},children:"OPENED CONCEPT"}),(0,r.jsx)("h2",{style:{margin:"2px 0 0",fontSize:19},children:o?.preferred_name||t}),(0,r.jsxs)("div",{style:{fontSize:11,color:"var(--text-muted)",marginTop:2},children:[e,o?.semantic_group?` \xb7 ${o.semantic_group}`:""]})]}),(0,r.jsx)("button",{onClick:()=>i(e),style:{fontSize:11,fontWeight:700,padding:"5px 11px",borderRadius:6,border:"1px solid color-mix(in srgb, var(--mod-concepts) 55%, var(--border))",background:"var(--accent-glow)",color:"var(--mod-concepts)",cursor:"pointer"},children:"Center here →"}),(0,r.jsx)("a",{href:`/umls?cui=${e}`,style:{fontSize:11,fontWeight:700,padding:"5px 11px",borderRadius:6,border:"1px solid var(--border)",color:"var(--text-secondary)",textDecoration:"none"},children:"Full page ↗"}),(0,r.jsx)("button",{onClick:a,"aria-label":"Close",style:{background:"none",border:"none",color:"var(--text-muted)",cursor:"pointer",fontSize:18,lineHeight:1,padding:2},children:"\xd7"})]}),o?.definition&&(0,r.jsx)("p",{style:{fontSize:13.5,lineHeight:1.6,color:"var(--text-secondary)",margin:"10px 0 0",maxWidth:820},children:o.definition}),(0,r.jsx)(A,{cui:e,title:"Found in",compact:!0})]})}function A({cui:e,title:t,compact:i}){let[a,o]=(0,n.useState)(null),[l,s]=(0,n.useState)({});(0,n.useEffect)(()=>{let t=!0;return o(null),fetch(`${(0,w.w)()}/umls/concept/${encodeURIComponent(e)}/mentions?per_source=${i?4:8}&limit=300`).then(e=>e.ok?e.json():null).then(e=>{t&&e&&(o(e.results||[]),s(e.source_counts||{}))}).catch(()=>{t&&o([])}),()=>{t=!1}},[e,i]);let d=(0,n.useMemo)(()=>{let e={};for(let t of a||[])"clinic_image"!==t.kind&&"uworld_table"!==t.kind&&(e[t.source]||=[]).push(t);return z.filter(t=>e[t]?.length).map(t=>[t,e[t]]).concat(Object.entries(e).filter(([e])=>!z.includes(e)))},[a]);return null===a?(0,r.jsx)("div",{style:{padding:"18px 0",color:"var(--text-muted)",fontSize:12},children:"Loading content…"}):0===a.length?(0,r.jsx)("div",{style:{padding:"14px 0",color:"var(--text-muted)",fontSize:12},children:"No linked content yet."}):(0,r.jsxs)("section",{style:{marginTop:i?14:26},children:[(0,r.jsxs)("h2",{style:{fontSize:14,margin:"0 0 12px"},children:[t,(0,r.jsxs)("span",{style:{color:"var(--text-muted)",fontWeight:500},children:[" \xb7 ",d.length," source",1===d.length?"":"s"]})]}),(0,r.jsx)("div",{style:{columns:i?"230px":"260px",columnGap:14},children:d.flatMap(([e,t])=>{let i=C[e]||{label:e.toUpperCase(),bg:"#f3f4f6",fg:"#374151"},n=l[e]??t.length;return t.map((t,a)=>(0,r.jsxs)("a",{href:t.href,style:{breakInside:"avoid",display:"block",marginBottom:14,border:"1px solid var(--border)",borderRadius:10,background:"var(--bg-card)",padding:"11px 12px",textDecoration:"none",color:"var(--text-primary)"},children:[(0,r.jsxs)("div",{style:{display:"flex",alignItems:"center",gap:6,marginBottom:6},children:[(0,r.jsx)("span",{style:{fontSize:9,fontWeight:800,padding:"2px 7px",borderRadius:4,background:i.bg,color:i.fg},children:i.label}),t.kind&&"topic"!==t.kind&&"article"!==t.kind&&(0,r.jsx)("span",{style:{fontSize:8.5,fontWeight:700,color:"var(--text-muted)",textTransform:"uppercase",letterSpacing:"0.04em"},children:t.kind.replace(/_/g," ")})]}),(0,r.jsx)("div",{style:{fontSize:13,fontWeight:600,lineHeight:1.35},children:t.title}),t.subtitle&&(0,r.jsx)("div",{style:{fontSize:11,color:"var(--text-muted)",marginTop:3,lineHeight:1.4},children:t.subtitle}),t.matched_term&&(0,r.jsxs)("div",{style:{fontSize:10,color:"var(--text-muted)",marginTop:5},children:["matched “",t.matched_term,"”",t.hit_count?` \xb7 ${t.hit_count}\xd7`:""," \xb7 ",n," in ",i.label]})]},`${e}:${t.source_id}:${a}`))})})]})}function T(e){let t=(e||"").toLowerCase();return _[t]||{label:t.slice(0,2).toUpperCase()||"MD",name:e||"Media",bg:"#f3f4f6",fg:"#374151"}}function L(e,t){return t?/^https?:\/\//i.test(t)?t:`${e}${t.startsWith("/")?"":"/"}${t}`:""}function N({cui:e,title:t}){let[i,a]=(0,n.useState)(null),[o,l]=(0,n.useState)(null),s=(0,n.useRef)(null),[d,c]=(0,n.useState)({cols:4,colW:215});if((0,n.useEffect)(()=>{let t=!0;return a(null),fetch(`${(0,w.w)()}/umls/concept/${encodeURIComponent(e)}/media?limit=120`).then(e=>e.ok?e.json():null).then(e=>{t&&a(e?.items||[])}).catch(()=>{t&&a([])}),()=>{t=!1}},[e]),(0,n.useEffect)(()=>{let e=s.current;if(!e)return;let t=()=>{let t=e.clientWidth;if(!t)return;let i=Math.max(1,Math.floor((t+14)/229)),r=(t-(i-1)*14)/i;c(e=>e.cols!==i||Math.abs(e.colW-r)>1?{cols:i,colW:r}:e)},i=new ResizeObserver(t);return i.observe(e),t(),()=>i.disconnect()},[i]),!i||0===i.length)return null;let u=(0,w.w)();return(0,r.jsxs)("section",{style:{marginTop:26},children:[(0,r.jsxs)("h2",{style:{fontSize:14,margin:"0 0 12px"},children:[t,(0,r.jsxs)("span",{style:{color:"var(--text-muted)",fontWeight:500},children:[" \xb7 ",i.length," item",1===i.length?"":"s"]})]}),(0,r.jsx)("div",{ref:s,style:{display:"grid",gridTemplateColumns:`repeat(${d.cols}, minmax(0, 1fr))`,gridAutoRows:"8px",gap:"14px",gridAutoFlow:"dense"},children:i.map((e,t)=>(0,r.jsx)(O,{item:e,base:u,cols:d.cols,colW:d.colW,onOpen:l},`${e.source}:${e.source_id}:${t}`))}),o&&(0,r.jsx)(B,{item:o,base:u,onClose:()=>l(null)})]})}function O({item:e,base:t,cols:i,colW:a,onOpen:o}){let l=(0,n.useRef)(null),[s,d]=(0,n.useState)("exhibit"===e.media_type?Math.min(2,i):1),[c,u]=(0,n.useState)(22),[p,h]=(0,n.useState)(!1),f=Math.min(s,i),g=f*a+(f-1)*14,m=T(e.source),x=(0,n.useCallback)(()=>{let e=l.current;e&&(u(Math.max(1,Math.ceil((e.getBoundingClientRect().height+14)/22))),h(!0))},[]);(0,n.useEffect)(()=>{let e=l.current;if(!e)return;let t=new ResizeObserver(x);return t.observe(e),x(),()=>t.disconnect()},[x,g]);let b=(0,n.useCallback)(t=>{t&&a&&d(Math.min(i,3,Math.max("exhibit"===e.media_type?2:1,Math.round(t/a))))},[i,a,e.media_type]);return(0,r.jsx)("div",{style:{gridColumn:`span ${f}`,gridRow:`span ${c}`,minWidth:0},children:(0,r.jsxs)("div",{ref:l,style:{border:"1px solid var(--border)",borderRadius:10,overflow:"hidden",background:"var(--bg-card)",opacity:+!!p,transition:"opacity .35s ease"},children:["image"===e.media_type?(0,r.jsx)(I,{item:e,base:t,reqSpan:b,onSized:x,onOpen:o}):(0,r.jsx)(D,{item:e,base:t,cellW:g,reqSpan:b,onSized:x,onOpen:o}),(0,r.jsxs)("div",{style:{padding:"7px 10px"},children:[(0,r.jsx)("span",{title:m.name,style:{fontSize:9,fontWeight:800,padding:"2px 6px",borderRadius:4,background:m.bg,color:m.fg},children:m.label}),(0,r.jsx)("div",{style:{fontSize:12,marginTop:5,lineHeight:1.35,color:"var(--text-primary)"},children:e.title})]})]})})}function I({item:e,base:t,reqSpan:i,onSized:a,onOpen:o}){let l=L(t,e.preview_href?e.preview_href:"utd"===e.source&&e.href.startsWith("/utd/graphic/")?e.href.replace("/utd/graphic/","/utd/thumb/"):e.href),s=L(t,e.href),[d,c]=(0,n.useState)(l);(0,n.useEffect)(()=>{c(l)},[l]);let u=()=>o(e);return(0,r.jsx)("div",{role:"button",tabIndex:0,"aria-label":`Open ${e.title||"media"}`,onClick:u,onKeyDown:e=>{("Enter"===e.key||" "===e.key)&&(e.preventDefault(),u())},style:{display:"block",cursor:"zoom-in",outlineOffset:-2},children:(0,r.jsx)("img",{src:d,alt:e.title,onLoad:e=>{i(e.currentTarget.naturalWidth),a()},onError:()=>{d!==s?c(s):a()},style:{display:"block",width:"100%",height:"auto",background:"#fff"}})})}function D({item:e,base:t,cellW:i,reqSpan:a,onSized:o,onOpen:l}){let[s,d]=(0,n.useState)(null),[c,u]=(0,n.useState)({w:0,h:0}),p=(0,n.useRef)(null);(0,n.useEffect)(()=>{let i=!0;return fetch(L(t,e.href)).then(e=>e.ok?e.text():null).then(e=>{i&&e&&d(e)}).catch(()=>{}),()=>{i=!1}},[t,e.href]);let h=c.w>0?Math.min(1,i/c.w):1,f=()=>l(e);return(0,r.jsx)("div",{role:"button",tabIndex:0,"aria-label":`Open ${e.title||"media"}`,onClick:f,onKeyDown:e=>{("Enter"===e.key||" "===e.key)&&(e.preventDefault(),f())},style:{display:"block",position:"relative",cursor:"zoom-in",outlineOffset:-2},children:(0,r.jsx)("div",{style:{height:c.h?Math.round(c.h*h):240,overflow:"hidden",background:"#fff"},children:null!=s&&(0,r.jsx)("iframe",{ref:p,srcDoc:s,title:e.title,onLoad:()=>{try{let e=p.current?.contentDocument;if(e?.body){let t=Math.max(e.body.scrollWidth,e.documentElement.scrollWidth,1),i=Math.max(e.body.scrollHeight,e.documentElement.scrollHeight,1);u({w:t,h:i}),a(t)}}catch{}o()},scrolling:"no",style:{width:c.w||i,height:c.h||240,border:0,display:"block",background:"#fff",transform:`scale(${h})`,transformOrigin:"top left"}})})})}function U(e){return Math.min(3,Math.max(.55,Number(e.toFixed(2))))}function B({item:e,base:t,onClose:i}){let[a,o]=(0,n.useState)({status:"loading"}),[l,s]=(0,n.useState)(1),d=(0,n.useRef)(null),c=T(e.source);(0,n.useEffect)(()=>{let e=document.body.style.overflow;return document.body.style.overflow="hidden",()=>{document.body.style.overflow=e}},[]),(0,n.useEffect)(()=>{function e(e){"Escape"===e.key&&i(),("+"===e.key||"="===e.key)&&s(e=>U(e+.18)),("-"===e.key||"_"===e.key)&&s(e=>U(e-.18)),"0"===e.key&&(s(1),d.current?.scrollTo({top:0,left:0,behavior:"smooth"}))}return document.addEventListener("keydown",e),()=>document.removeEventListener("keydown",e)},[i]),(0,n.useEffect)(()=>{let i=!1,r=[];return o({status:"loading"}),s(1),d.current?.scrollTo({top:0,left:0}),async function(){try{let n;if("exhibit"===e.media_type){let r=await fetch(L(t,e.href));if(!r.ok)throw Error("exhibit failed");let n=await r.text();i||o({status:"ok",html:n,title:e.title});return}let a="utd"===e.source?(n=Number(e.source_id||e.href.match(/\/utd\/graphic\/(\d+)/)?.[1]||""),Number.isFinite(n)&&n>0?n:null):null;if(a){let n=null,l=await fetch(`${t}/utd/graphic/${a}/meta`).catch(()=>null);l?.ok&&(n=await l.json());let s=n?.title||n?.graphicInfo?.title||n?.graphicInfo?.displayName||e.title,d=n?.caption||n?.legendText,c=await fetch(`${t}/utd/graphic/${a}`).catch(()=>null);if(i)return;if(c?.ok){let e=await c.blob();if(i)return;let t=URL.createObjectURL(e);r.push(t),i||o({status:"ok",imageSrc:t,title:s,caption:d});return}if(n?.imageHtml)return void o({status:"ok",html:n.imageHtml.replace(/<script\b[^>]*>[\s\S]*?<\/script>/gi,"").replace(/\s+on[a-z]+\s*=\s*(['"]).*?\1/gi,""),title:s,caption:d});let u=await fetch(`${t}/utd/thumb/${a}`).catch(()=>null);if(i)return;if(u?.ok){let e=await u.blob();if(i)return;let t=URL.createObjectURL(e);r.push(t),i||o({status:"ok",imageSrc:t,title:s,caption:d});return}throw Error("utd graphic failed")}o({status:"ok",imageSrc:L(t,e.href),title:e.title})}catch{i||o({status:"error",title:e.title})}}(),()=>{i=!0,r.forEach(e=>URL.revokeObjectURL(e))}},[t,e]);let u=a.title||e.title||"Media",p=e.source_href?e.source_href:L(t,e.href),h={zoom:l};function w(e){s(t=>U(t+e))}return(0,r.jsxs)(r.Fragment,{children:[(0,r.jsx)("div",{className:"graph-media-backdrop",onClick:i}),(0,r.jsxs)("section",{className:"graph-media-viewer",role:"dialog","aria-modal":"true","aria-label":u,onClick:e=>e.stopPropagation(),children:[(0,r.jsxs)("header",{className:"graph-media-viewer-header",children:[(0,r.jsxs)("div",{className:"graph-media-viewer-title",children:[(0,r.jsx)("span",{style:{background:c.bg,color:c.fg},children:c.label}),(0,r.jsx)("h2",{children:u})]}),(0,r.jsxs)("div",{className:"graph-media-viewer-controls",children:[(0,r.jsxs)("button",{type:"button",className:"graph-media-source-link",onClick:function(){p&&(window.dispatchEvent(new CustomEvent("TabBar:open",{detail:{href:p,title:u}})),i())},title:"Open source article",children:[(0,r.jsx)(f.A,{size:15}),(0,r.jsx)("span",{children:"Source"})]}),(0,r.jsx)("button",{type:"button",onClick:()=>w(-.18),disabled:l<=.55,title:"Zoom out","aria-label":"Zoom out",children:(0,r.jsx)(g.A,{size:16})}),(0,r.jsx)("button",{type:"button",onClick:()=>w(.18),disabled:l>=3,title:"Zoom in","aria-label":"Zoom in",children:(0,r.jsx)(m.A,{size:16})}),(0,r.jsx)("button",{type:"button",onClick:function(){s(1),requestAnimationFrame(()=>d.current?.scrollTo({top:0,left:0,behavior:"smooth"}))},title:"Reset view","aria-label":"Reset view",children:(0,r.jsx)(x.A,{size:16})}),(0,r.jsx)("button",{type:"button",onClick:i,title:"Close","aria-label":"Close",children:(0,r.jsx)(b.A,{size:18})})]})]}),(0,r.jsxs)("div",{className:"graph-media-viewer-stage",ref:d,onWheel:function(e){(e.ctrlKey||e.metaKey)&&(e.preventDefault(),w(e.deltaY<0?.18:-.18))},children:["loading"===a.status&&(0,r.jsxs)("div",{className:"graph-media-state",children:[(0,r.jsx)(v.A,{className:"graph-media-spin",size:30}),(0,r.jsx)("span",{children:"Loading visual..."})]}),"error"===a.status&&(0,r.jsxs)("div",{className:"graph-media-state",children:[(0,r.jsx)(y.A,{size:30}),(0,r.jsx)("span",{children:"Visual could not be loaded."})]}),"ok"===a.status&&a.imageSrc&&(0,r.jsxs)("figure",{className:"graph-media-figure",style:h,children:[(0,r.jsx)("img",{src:a.imageSrc,alt:u,draggable:!1,onError:()=>o({status:"error",title:u})}),a.caption&&(0,r.jsx)("figcaption",{children:a.caption})]}),"ok"===a.status&&a.html&&(0,r.jsx)("div",{className:"graph-media-html-shell",style:h,children:"exhibit"===e.media_type?(0,r.jsx)("iframe",{title:u,srcDoc:a.html}):(0,r.jsx)("div",{className:"graph-media-html",dangerouslySetInnerHTML:{__html:a.html}})})]})]}),(0,r.jsx)("style",{children:`
        .graph-media-backdrop {
          position: fixed;
          inset: 0;
          z-index: 1000;
          background: rgba(5, 10, 22, 0.72);
          backdrop-filter: blur(2px);
        }
        .graph-media-viewer {
          position: fixed;
          inset: 18px;
          z-index: 1001;
          display: flex;
          flex-direction: column;
          overflow: hidden;
          background: #f8fafc;
          border: 1px solid rgba(203, 213, 225, 0.95);
          border-radius: 10px;
          box-shadow: 0 24px 90px rgba(2, 6, 23, 0.42);
        }
        .graph-media-viewer-header {
          min-height: 58px;
          display: flex;
          align-items: center;
          justify-content: space-between;
          gap: 14px;
          padding: 10px 12px 10px 16px;
          border-bottom: 1px solid rgba(203, 213, 225, 0.92);
          background: rgba(255, 255, 255, 0.98);
        }
        .graph-media-viewer-title {
          min-width: 0;
          display: flex;
          align-items: center;
          gap: 10px;
        }
        .graph-media-viewer-title span {
          flex: 0 0 auto;
          min-width: 27px;
          border-radius: 4px;
          padding: 3px 6px;
          text-align: center;
          font-size: 10px;
          font-weight: 850;
        }
        .graph-media-viewer-title h2 {
          min-width: 0;
          margin: 0;
          overflow: hidden;
          color: #0f172a;
          font-size: 15px;
          line-height: 1.25;
          text-overflow: ellipsis;
          white-space: nowrap;
        }
        .graph-media-viewer-controls {
          flex: 0 0 auto;
          display: flex;
          align-items: center;
          gap: 6px;
        }
        .graph-media-viewer-controls button,
        .graph-media-source-link {
          height: 32px;
          border: 1px solid #d8e2f0;
          border-radius: 7px;
          background: #fff;
          color: #172033;
          display: inline-flex;
          align-items: center;
          justify-content: center;
          gap: 6px;
          text-decoration: none;
        }
        .graph-media-viewer-controls button {
          width: 32px;
          padding: 0;
          cursor: pointer;
        }
        .graph-media-viewer-controls button:disabled {
          cursor: not-allowed;
          opacity: 0.45;
        }
        .graph-media-source-link {
          width: auto;
          padding: 0 10px;
          cursor: pointer;
          font-size: 12px;
          font-weight: 700;
        }
        .graph-media-viewer-stage {
          flex: 1;
          min-height: 0;
          overflow: auto;
          padding: 22px;
          background: #101827;
        }
        .graph-media-state {
          min-height: 100%;
          display: grid;
          place-content: center;
          gap: 10px;
          color: #dbe8f7;
          text-align: center;
          font-size: 13px;
        }
        .graph-media-state svg:first-child {
          justify-self: center;
        }
        .graph-media-spin {
          animation: graphMediaSpin 1s linear infinite;
        }
        .graph-media-state svg:first-child + span {
          display: block;
        }
        .graph-media-figure {
          width: max-content;
          max-width: none;
          margin: 0 auto;
          transform-origin: top center;
        }
        .graph-media-figure img {
          display: block;
          max-width: none;
          max-height: none;
          background: #fff;
          border-radius: 6px;
          box-shadow: 0 16px 48px rgba(0, 0, 0, 0.28);
        }
        .graph-media-figure figcaption {
          max-width: 900px;
          margin: 10px auto 0;
          color: #dbe8f7;
          font-size: 12px;
          line-height: 1.45;
        }
        .graph-media-html-shell {
          width: max-content;
          min-width: min(900px, 100%);
          max-width: 1200px;
          margin: 0 auto;
          transform-origin: top center;
        }
        .graph-media-html-shell iframe {
          width: min(1100px, calc(100vw - 92px));
          min-height: calc(100vh - 132px);
          border: 0;
          border-radius: 6px;
          background: #fff;
          box-shadow: 0 16px 48px rgba(0, 0, 0, 0.28);
        }
        .graph-media-html {
          color: #111827;
          background: #fff;
          border-radius: 6px;
          padding: 18px 22px;
          box-shadow: 0 16px 48px rgba(0, 0, 0, 0.28);
          font-size: 15px;
          line-height: 1.48;
        }
        .graph-media-html table {
          border-collapse: collapse;
          width: 100%;
          margin: 10px 0;
          font-size: 14px;
        }
        .graph-media-html td,
        .graph-media-html th {
          border: 1px solid #cbd5e1;
          padding: 8px 10px;
          vertical-align: top;
        }
        .graph-media-html .ttl {
          font-size: 18px;
          font-weight: 800;
          margin-bottom: 10px;
        }
        .graph-media-html .subtitle1,
        .graph-media-html .subtitle1_single {
          background: #eef5fb;
          font-weight: 800;
        }
        @keyframes graphMediaSpin {
          from { transform: rotate(0deg); }
          to { transform: rotate(360deg); }
        }
        @media (max-width: 720px) {
          .graph-media-viewer {
            inset: 6px;
            border-radius: 8px;
          }
          .graph-media-viewer-header {
            align-items: flex-start;
            flex-direction: column;
            gap: 8px;
          }
          .graph-media-viewer-controls {
            width: 100%;
            overflow-x: auto;
          }
          .graph-media-viewer-stage {
            padding: 12px;
          }
          .graph-media-html-shell iframe {
            width: calc(100vw - 36px);
          }
        }
      `})]})}},99714:(e,t,i)=>{i.d(t,{A:()=>o});var r=i(95155),n=i(12115),a=i(22356);function o({onPick:e,placeholder:t="Search any medical concept…",buttonLabel:i="Search",initialValue:l="",autoFocus:s,minWidth:d=220}){let[c,u]=(0,n.useState)(l),[p,h]=(0,n.useState)([]),[f,g]=(0,n.useState)(!1),[m,x]=(0,n.useState)(0),[b,v]=(0,n.useState)(!1),y=(0,n.useRef)(null),w=(0,n.useRef)(null),j=(0,n.useRef)(!1);(0,n.useEffect)(()=>{let e=c.trim();if(v(!1),j.current){j.current=!1,h([]),g(!1);return}if(e.length<2)return void h([]);let t=!0,i=setTimeout(()=>{fetch(`${(0,a.w)()}/umls/autocomplete?q=${encodeURIComponent(e)}&limit=8`).then(e=>e.ok?e.json():null).then(e=>{t&&(h(e?.suggestions||[]),x(0),g(!0))}).catch(()=>{t&&h([])})},110);return()=>{t=!1,clearTimeout(i)}},[c]),(0,n.useEffect)(()=>{let e=e=>{y.current&&!y.current.contains(e.target)&&g(!1)};return document.addEventListener("mousedown",e),()=>document.removeEventListener("mousedown",e)},[]);let k=f&&p[m]&&p[m].term.toLowerCase().startsWith(c.toLowerCase())&&p[m].term.length>c.length?p[m].term.slice(c.length):"",S=t=>{j.current=!0,u(t.term),h([]),g(!1),e(t.cui,t.term)},C=async()=>{if(f&&p[m])return void S(p[m]);let t=c.trim();if(t)try{let i=await fetch(`${(0,a.w)()}/umls/resolve?q=${encodeURIComponent(t)}`),r=i.ok?await i.json():null;r?.cui?(g(!1),e(r.cui,t)):v(!0)}catch{v(!0)}};return(0,r.jsxs)("div",{ref:y,style:{position:"relative",display:"flex",gap:6,flex:1,minWidth:d},children:[(0,r.jsxs)("div",{style:{position:"relative",flex:1},children:[k&&(0,r.jsxs)("div",{"aria-hidden":!0,style:{position:"absolute",inset:0,height:34,padding:"0 10px",display:"flex",alignItems:"center",fontSize:13,pointerEvents:"none",whiteSpace:"pre",overflow:"hidden"},children:[(0,r.jsx)("span",{style:{color:"transparent"},children:c}),(0,r.jsx)("span",{style:{color:"var(--text-muted)",opacity:.55},children:k})]}),(0,r.jsx)("input",{ref:w,autoFocus:s,value:c,onChange:e=>{u(e.target.value),g(!0)},onFocus:()=>c.trim().length>=2&&p.length>0&&g(!0),onKeyDown:e=>{"ArrowDown"===e.key&&f?(e.preventDefault(),x(e=>Math.min(e+1,p.length-1))):"ArrowUp"===e.key&&f?(e.preventDefault(),x(e=>Math.max(e-1,0))):"Tab"===e.key&&k?(e.preventDefault(),u(p[m].term)):"Enter"===e.key?(e.preventDefault(),C()):"Escape"===e.key&&g(!1)},placeholder:t,style:{position:"relative",width:"100%",height:34,border:`1px solid ${b?"rgba(239,68,68,0.5)":"var(--border)"}`,borderRadius:6,padding:"0 10px",fontSize:13,background:"transparent",color:"var(--text-primary)"}})]}),(0,r.jsx)("button",{type:"button",onClick:()=>void C(),style:{height:34,padding:"0 14px",borderRadius:6,background:"#0f766e",color:"white",border:"none",fontSize:12,fontWeight:700,cursor:"pointer",flexShrink:0},children:i}),f&&p.length>0&&(0,r.jsx)("div",{style:{position:"absolute",top:38,left:0,right:0,zIndex:40,background:"var(--bg-card)",border:"1px solid var(--border)",borderRadius:8,boxShadow:"0 8px 24px rgba(0,0,0,0.14)",overflow:"hidden",maxHeight:340,overflowY:"auto"},children:p.map((e,t)=>(0,r.jsxs)("button",{type:"button",onMouseEnter:()=>x(t),onClick:()=>S(e),style:{display:"flex",alignItems:"center",gap:8,width:"100%",textAlign:"left",padding:"8px 11px",border:"none",cursor:"pointer",background:t===m?"var(--bg-subtle)":"transparent",color:"var(--text-primary)",fontSize:13},children:[(0,r.jsx)("span",{style:{flex:1,overflow:"hidden",textOverflow:"ellipsis",whiteSpace:"nowrap"},children:e.term}),e.semantic_group&&(0,r.jsx)("span",{style:{fontSize:9,color:"var(--text-muted)",textTransform:"uppercase",letterSpacing:"0.04em",flexShrink:0},children:e.semantic_group})]},e.cui+t))})]})}}}]);