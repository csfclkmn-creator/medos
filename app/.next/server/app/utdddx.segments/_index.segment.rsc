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
:HL["/_next/static/css/4396ae28efba5d0a.css","style"]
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
0:{"rsc":["$","$1","c",{"children":[[["$","link","0",{"rel":"stylesheet","href":"/_next/static/css/4396ae28efba5d0a.css","precedence":"next"}]],["$","html",null,{"lang":"en","data-medos-app":"true","suppressHydrationWarning":true,"children":[["$","head",null,{"children":[["$","$L2",null,{"id":"medos-theme-init","strategy":"beforeInteractive","dangerouslySetInnerHTML":{"__html":"$3"}}],["$","link",null,{"rel":"stylesheet","href":"/fonts/fonts.css"}]]}],["$","body",null,{"suppressHydrationWarning":true,"children":[["$","div",null,{"className":"shell-frame","children":[["$","$4",null,{"fallback":null,"children":["$","$L5",null,{}]}],["$","$L6",null,{}],["$","main",null,{"className":"app-main","style":{"gridRow":2,"gridColumn":2,"position":"relative","overflow":"hidden","display":"flex","flexDirection":"column"},"children":[["$","$L7",null,{}],["$","$L8",null,{"parallelRouterKey":"children","template":["$","$L9",null,{}],"notFound":[[["$","title",null,{"children":"404: This page could not be found."}],["$","div",null,{"style":{"fontFamily":"system-ui,\"Segoe UI\",Roboto,Helvetica,Arial,sans-serif,\"Apple Color Emoji\",\"Segoe UI Emoji\"","height":"100vh","textAlign":"center","display":"flex","flexDirection":"column","alignItems":"center","justifyContent":"center"},"children":["$","div",null,{"children":[["$","style",null,{"dangerouslySetInnerHTML":{"__html":"body{color:#000;background:#fff;margin:0}.next-error-h1{border-right:1px solid rgba(0,0,0,.3)}@media (prefers-color-scheme:dark){body{color:#fff;background:#000}.next-error-h1{border-right:1px solid rgba(255,255,255,.3)}}"}}],["$","h1",null,{"className":"next-error-h1","style":{"display":"inline-block","margin":"0 20px 0 0","padding":"0 23px 0 0","fontSize":24,"fontWeight":500,"verticalAlign":"top","lineHeight":"49px"},"children":404}],["$","div",null,{"style":{"display":"inline-block"},"children":["$","h2",null,{"style":{"fontSize":14,"fontWeight":400,"lineHeight":"49px","margin":0},"children":"This page could not be found."}]}]]}]}]],[]]}]]}],["$","$La",null,{}],["$","$Lb",null,{}],["$","$Lc",null,{}],["$","$Ld",null,{}]]}],["$","$Le",null,{}],["$","$Lf",null,{}],["$","$L10",null,{}],["$","$L2",null,{"src":"/calc-runtime.js?v=20260512-mdcalc-live-v5","strategy":"afterInteractive"}]]}]]}]]}],"isPartial":false,"staleTime":300,"varyParams":null,"buildId":"UOYBkipclc6SChmewCdc3"}
