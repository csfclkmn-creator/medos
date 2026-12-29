1:"$Sreact.fragment"
2:I[42593,["8500","static/chunks/8500-f62a38ff68ab7f42.js","3521","static/chunks/3521-d0cac7cc257363db.js","8359","static/chunks/8359-9a91a8a86202c304.js","4647","static/chunks/4647-bf92554efa10d912.js","7177","static/chunks/app/layout-edfc87957d1fc75d.js"],""]
4:"$Sreact.suspense"
5:I[27478,["8500","static/chunks/8500-f62a38ff68ab7f42.js","3521","static/chunks/3521-d0cac7cc257363db.js","8359","static/chunks/8359-9a91a8a86202c304.js","4647","static/chunks/4647-bf92554efa10d912.js","7177","static/chunks/app/layout-edfc87957d1fc75d.js"],"default"]
6:I[54239,["8500","static/chunks/8500-f62a38ff68ab7f42.js","3521","static/chunks/3521-d0cac7cc257363db.js","8359","static/chunks/8359-9a91a8a86202c304.js","4647","static/chunks/4647-bf92554efa10d912.js","7177","static/chunks/app/layout-edfc87957d1fc75d.js"],"default"]
7:I[14327,["8500","static/chunks/8500-f62a38ff68ab7f42.js","3521","static/chunks/3521-d0cac7cc257363db.js","8359","static/chunks/8359-9a91a8a86202c304.js","4647","static/chunks/4647-bf92554efa10d912.js","7177","static/chunks/app/layout-edfc87957d1fc75d.js"],"default"]
8:I[57121,[],""]
9:I[74581,[],""]
a:I[11507,["8500","static/chunks/8500-f62a38ff68ab7f42.js","3521","static/chunks/3521-d0cac7cc257363db.js","8359","static/chunks/8359-9a91a8a86202c304.js","4647","static/chunks/4647-bf92554efa10d912.js","7177","static/chunks/app/layout-edfc87957d1fc75d.js"],"default"]
b:I[6004,["8500","static/chunks/8500-f62a38ff68ab7f42.js","3521","static/chunks/3521-d0cac7cc257363db.js","8359","static/chunks/8359-9a91a8a86202c304.js","4647","static/chunks/4647-bf92554efa10d912.js","7177","static/chunks/app/layout-edfc87957d1fc75d.js"],"default"]
c:I[15853,["8500","static/chunks/8500-f62a38ff68ab7f42.js","3521","static/chunks/3521-d0cac7cc257363db.js","8359","static/chunks/8359-9a91a8a86202c304.js","4647","static/chunks/4647-bf92554efa10d912.js","7177","static/chunks/app/layout-edfc87957d1fc75d.js"],"default"]
d:I[11384,["8500","static/chunks/8500-f62a38ff68ab7f42.js","3521","static/chunks/3521-d0cac7cc257363db.js","8359","static/chunks/8359-9a91a8a86202c304.js","4647","static/chunks/4647-bf92554efa10d912.js","7177","static/chunks/app/layout-edfc87957d1fc75d.js"],"default"]
e:I[79613,["8500","static/chunks/8500-f62a38ff68ab7f42.js","3521","static/chunks/3521-d0cac7cc257363db.js","8359","static/chunks/8359-9a91a8a86202c304.js","4647","static/chunks/4647-bf92554efa10d912.js","7177","static/chunks/app/layout-edfc87957d1fc75d.js"],"default"]
f:I[69143,["8500","static/chunks/8500-f62a38ff68ab7f42.js","3521","static/chunks/3521-d0cac7cc257363db.js","8359","static/chunks/8359-9a91a8a86202c304.js","4647","static/chunks/4647-bf92554efa10d912.js","7177","static/chunks/app/layout-edfc87957d1fc75d.js"],"default"]
10:I[94647,["8500","static/chunks/8500-f62a38ff68ab7f42.js","3521","static/chunks/3521-d0cac7cc257363db.js","8359","static/chunks/8359-9a91a8a86202c304.js","4647","static/chunks/4647-bf92554efa10d912.js","7177","static/chunks/app/layout-edfc87957d1fc75d.js"],"default"]
16:I[27123,[],"default",1]
:HL["/_next/static/css/4396ae28efba5d0a.css","style"]
:HL["/_next/static/css/e07f2bf4fa519943.css","style"]
:HL["/fonts/fonts.css","style"]
3:T41f,
(() => {
  try {
    const stored = window.localStorage.getItem("medos.theme");
    const theme = stored === "dark" ? "dark" : "light";
    document.documentElement.setAttribute("data-theme", theme);
  } catch {
    document.documentElement.setAttribute("data-theme", "light");
  }
  try {
    // Pre-size the sidebar rail so a pinned-expanded sidebar doesn't shift
    // page content on first paint. Defaults to expanded; only reflows on a
    // real desktop (the sidebar overlays on hover everywhere else).
    var path = window.location.pathname;
    if (path === "/login" || path.indexOf("/login/") === 0) {
      // No sidebar on the lock screen — collapse the rail column entirely.
      document.documentElement.style.setProperty("--rail-w", "0px");
    } else {
      var sb = window.localStorage.getItem("medos.sidebar.expanded");
      var canPin = window.matchMedia("(min-width: 900px) and (pointer: fine)").matches;
      if (sb !== "0" && canPin) document.documentElement.style.setProperty("--rail-w", "210px");
    }
  } catch {}
})();
0:{"P":null,"c":["","pathways"],"q":"","i":false,"f":[[["",{"children":["pathways",{"children":["__PAGE__",{}]}]},"$undefined","$undefined",16],[["$","$1","c",{"children":[[["$","link","0",{"rel":"stylesheet","href":"/_next/static/css/4396ae28efba5d0a.css","precedence":"next","crossOrigin":"$undefined","nonce":"$undefined"}]],["$","html",null,{"lang":"en","data-medos-app":"true","suppressHydrationWarning":true,"children":[["$","head",null,{"children":[["$","$L2",null,{"id":"medos-theme-init","strategy":"beforeInteractive","dangerouslySetInnerHTML":{"__html":"$3"}}],["$","link",null,{"rel":"stylesheet","href":"/fonts/fonts.css"}]]}],["$","body",null,{"suppressHydrationWarning":true,"children":[["$","div",null,{"className":"shell-frame","children":[["$","$4",null,{"fallback":null,"children":["$","$L5",null,{}]}],["$","$L6",null,{}],["$","main",null,{"className":"app-main","style":{"gridRow":2,"gridColumn":2,"position":"relative","overflow":"hidden","display":"flex","flexDirection":"column"},"children":[["$","$L7",null,{}],["$","$L8",null,{"parallelRouterKey":"children","error":"$undefined","errorStyles":"$undefined","errorScripts":"$undefined","template":["$","$L9",null,{}],"templateStyles":"$undefined","templateScripts":"$undefined","notFound":[[["$","title",null,{"children":"404: This page could not be found."}],["$","div",null,{"style":{"fontFamily":"system-ui,\"Segoe UI\",Roboto,Helvetica,Arial,sans-serif,\"Apple Color Emoji\",\"Segoe UI Emoji\"","height":"100vh","textAlign":"center","display":"flex","flexDirection":"column","alignItems":"center","justifyContent":"center"},"children":["$","div",null,{"children":[["$","style",null,{"dangerouslySetInnerHTML":{"__html":"body{color:#000;background:#fff;margin:0}.next-error-h1{border-right:1px solid rgba(0,0,0,.3)}@media (prefers-color-scheme:dark){body{color:#fff;background:#000}.next-error-h1{border-right:1px solid rgba(255,255,255,.3)}}"}}],["$","h1",null,{"className":"next-error-h1","style":{"display":"inline-block","margin":"0 20px 0 0","padding":"0 23px 0 0","fontSize":24,"fontWeight":500,"verticalAlign":"top","lineHeight":"49px"},"children":404}],["$","div",null,{"style":{"display":"inline-block"},"children":["$","h2",null,{"style":{"fontSize":14,"fontWeight":400,"lineHeight":"49px","margin":0},"children":"This page could not be found."}]}]]}]}]],[]],"forbidden":"$undefined","unauthorized":"$undefined"}]]}],["$","$La",null,{}],["$","$Lb",null,{}],["$","$Lc",null,{}],["$","$Ld",null,{}]]}],["$","$Le",null,{}],["$","$Lf",null,{}],["$","$L10",null,{}],["$","$L2",null,{"src":"/calc-runtime.js?v=20260512-mdcalc-live-v5","strategy":"afterInteractive"}]]}]]}]]}],{"children":[["$","$1","c",{"children":[null,["$","$L8",null,{"parallelRouterKey":"children","error":"$undefined","errorStyles":"$undefined","errorScripts":"$undefined","template":["$","$L9",null,{}],"templateStyles":"$undefined","templateScripts":"$undefined","notFound":"$undefined","forbidden":"$undefined","unauthorized":"$undefined"}]]}],{"children":[["$","$1","c",{"children":[["$","div",null,{"style":{"flex":1,"display":"flex","flexDirection":"column","height":"100%","overflow":"hidden"},"children":["$","$4",null,{"fallback":["$","div",null,{"style":{"flex":1,"width":"100%","minHeight":240,"display":"flex","alignItems":"center","justifyContent":"center","background":"var(--bg-base)"},"children":["$","div",null,{"style":{"textAlign":"center"},"children":[["$","div",null,{"className":"loader","style":{"width":30,"height":30,"margin":"0 auto 12px"}}],["$","p",null,{"style":{"fontSize":13,"color":"var(--text-muted)","letterSpacing":"0.04em"},"children":["Loading Pathways","…"]}]]}]}],"children":"$L11"}]}],["$L12"],"$L13"]}],{},null,false,null]},null,false,"$@14"]},null,false,null],"$L15",false]],"m":"$undefined","G":["$16",[]],"S":true,"h":null,"s":"$undefined","l":"$undefined","p":"$undefined","d":"$undefined","b":"UOYBkipclc6SChmewCdc3"}
17:I[48401,["3862","static/chunks/1a258343-f38bae3acb16db86.js","9953","static/chunks/9953-9c6861c445fea468.js","1441","static/chunks/1441-f95edd10f18b6257.js","7287","static/chunks/7287-5daafedfff6799e4.js","3405","static/chunks/3405-e2c55d0dd5a1bc7c.js","4840","static/chunks/app/pathways/page-86ecd8dc5b5ea865.js"],"default"]
18:I[90484,[],"OutletBoundary"]
1b:I[90484,[],"ViewportBoundary"]
1d:I[90484,[],"MetadataBoundary"]
11:["$","$L17",null,{}]
12:["$","link","0",{"rel":"stylesheet","href":"/_next/static/css/e07f2bf4fa519943.css","precedence":"next","crossOrigin":"$undefined","nonce":"$undefined"}]
13:["$","$L18",null,{"children":["$","$4",null,{"name":"Next.MetadataOutlet","children":"$@19"}]}]
1a:[]
14:"$W1a"
15:["$","$1","h",{"children":[null,["$","$L1b",null,{"children":"$L1c"}],["$","div",null,{"hidden":true,"children":["$","$L1d",null,{"children":["$","$4",null,{"name":"Next.Metadata","children":"$L1e"}]}]}],null]}]
1c:[["$","meta","0",{"charSet":"utf-8"}],["$","meta","1",{"name":"viewport","content":"width=device-width, initial-scale=1"}]]
1f:I[86869,[],"IconMark"]
19:null
1e:[["$","title","0",{"children":"Clinical Pathways · MedOS"}],["$","meta","1",{"name":"description","content":"AMBOSS-style medical reference: AI chat, 3D anatomy, disease library, clinical calculators"}],["$","link","2",{"rel":"icon","href":"/favicon.ico?603d046c9a6fdfbb","type":"image/x-icon","sizes":"16x16"}],["$","$L1f","3",{}]]
