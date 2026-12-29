"use strict";(self.webpackChunk_N_E=self.webpackChunk_N_E||[]).push([[7287],{87287:(t,a,e)=>{e.d(a,{A:()=>u});var r=e(95155),i=e(12115),o=e(89959),d=e(55766),l=e(8962),n=e(92298),c=e(9005),h=e(92571),p=e(2606),s=e(22356),m=e(37398);function g(t){return Math.min(3,Math.max(.65,Number(t.toFixed(2))))}function u({graphicId:t,onClose:a}){let[e,b]=(0,i.useState)(null),[x,f]=(0,i.useState)(null),[k,v]=(0,i.useState)("loading"),[y,w]=(0,i.useState)(1),j=(0,i.useRef)(null);(0,i.useEffect)(()=>{let t=document.body.style.overflow;return document.body.style.overflow="hidden",()=>{document.body.style.overflow=t}},[]),(0,i.useEffect)(()=>{function t(t){let e=t.target,r=e?.tagName==="INPUT"||e?.tagName==="TEXTAREA";"Escape"===t.key?a():r||("+"===t.key||"="===t.key?(t.preventDefault(),w(t=>g(t+.15))):"-"===t.key||"_"===t.key?(t.preventDefault(),w(t=>g(t-.15))):"0"===t.key&&(t.preventDefault(),T()))}return document.addEventListener("keydown",t),()=>document.removeEventListener("keydown",t)},[a]),(0,i.useEffect)(()=>{b(null),f(null),v("loading"),w(1),j.current?.scrollTo({top:0,left:0});let a=(0,s.w)(),e=`${a}/utd/graphic/${t}`,r=`${a}/utd/graphic/${t}/meta`,i=`${a}/utd/thumb/${t}`,o=!1,d=null;return async function(){let t=null;try{let a=await fetch(r);a.ok&&(t=await a.json(),!o&&t&&f(t))}catch{}let a=await fetch(e).catch(()=>null);if(o)return;if(a?.ok){let t=await a.blob();if(o)return;b(d=URL.createObjectURL(t)),v("ok");return}if(t?.imageHtml)return v("ok");let l=await fetch(i).catch(()=>null);if(!o){if(l?.ok){let t=await l.blob();if(o)return;b(d=URL.createObjectURL(t)),v("ok");return}v("error")}}(),()=>{o=!0,d&&URL.revokeObjectURL(d)}},[t]);let z=x?.title||x?.caption||`Figure / Table #${t}`,N=x?.caption||x?.legendText,C="ok"===k&&!e&&!!x?.imageHtml;function A(t){w(a=>g(a+t))}function T(){w(1),requestAnimationFrame(()=>{j.current?.scrollTo({top:0,left:0,behavior:"smooth"})})}let _=(0,i.useCallback)(t=>{w(g(t))},[]),E=(0,i.useCallback)(()=>{w(t=>t<1.8?g(1.8):1)},[]);(0,m.Fh)(j,{value:y,min:.65,max:3,onChange:_,ignoreSelector:".utd-graphic-controls"}),(0,m.u1)(j,E,{ignoreSelector:".utd-graphic-controls"});let R={"--utd-graphic-zoom":y,zoom:y};return(0,r.jsxs)(r.Fragment,{children:[(0,r.jsx)("div",{className:"utd-graphic-backdrop",onClick:a}),(0,r.jsxs)("section",{className:"utd-graphic-drawer",role:"dialog","aria-modal":"true","aria-label":z,onClick:t=>t.stopPropagation(),children:[(0,r.jsxs)("header",{className:"utd-graphic-header",children:[(0,r.jsxs)("div",{className:"utd-graphic-title-block",children:[(0,r.jsx)("span",{className:"utd-graphic-kicker",children:"UpToDate visual"}),(0,r.jsx)("h2",{children:z})]}),(0,r.jsxs)("div",{className:"utd-graphic-controls","aria-label":"Graphic controls",children:[(0,r.jsx)("button",{type:"button",onClick:()=>A(-.15),disabled:y<=.65,title:"Zoom out","aria-label":"Zoom out",children:(0,r.jsx)(o.A,{size:16})}),(0,r.jsx)("input",{type:"range",min:.65,max:3,step:.05,value:y,onChange:t=>w(g(Number(t.target.value))),"aria-label":"Zoom"}),(0,r.jsx)("button",{type:"button",onClick:()=>A(.15),disabled:y>=3,title:"Zoom in","aria-label":"Zoom in",children:(0,r.jsx)(d.A,{size:16})}),(0,r.jsx)("span",{className:"utd-graphic-zoom-readout",children:`${Math.round(100*y)}%`}),(0,r.jsx)("button",{type:"button",onClick:function(){w(.65),requestAnimationFrame(()=>{j.current?.scrollTo({top:0,left:0,behavior:"smooth"})})},title:"Overview zoom","aria-label":"Overview zoom",children:(0,r.jsx)(l.A,{size:16})}),(0,r.jsx)("button",{type:"button",onClick:T,title:"Reset view","aria-label":"Reset view",children:(0,r.jsx)(n.A,{size:16})}),(0,r.jsx)("button",{type:"button",className:"utd-graphic-close",onClick:a,title:"Close","aria-label":"Close",children:(0,r.jsx)(c.A,{size:18})})]})]}),(0,r.jsxs)("div",{className:"utd-graphic-stage",ref:j,onWheel:function(t){(t.ctrlKey||t.metaKey)&&(t.preventDefault(),A(t.deltaY<0?.15:-.15))},children:["loading"===k&&(0,r.jsxs)("div",{className:"utd-graphic-state",children:[(0,r.jsx)(h.A,{size:30,style:{animation:"utdGraphicSpin 1s linear infinite"}}),(0,r.jsx)("span",{children:"Decrypting graphic..."})]}),"error"===k&&(0,r.jsxs)("div",{className:"utd-graphic-state",children:[(0,r.jsx)("div",{className:"utd-graphic-state-icon",children:(0,r.jsx)(p.A,{size:30})}),(0,r.jsxs)("p",{children:["Graphic could not be loaded.",(0,r.jsx)("small",{children:"Try reopening it or restart MedOS if the local library is still starting."})]})]}),"ok"===k&&e&&(0,r.jsx)("div",{className:"utd-graphic-zoom-content",style:R,children:(0,r.jsxs)("figure",{className:"utd-graphic-figure",children:[(0,r.jsx)("img",{src:e,alt:z,className:"utd-graphic-image",draggable:!1}),N&&(0,r.jsx)("figcaption",{children:N})]})}),C&&(0,r.jsx)("div",{className:"utd-graphic-zoom-content is-html",style:R,children:(0,r.jsx)("div",{className:"utd-graphic-html",dangerouslySetInnerHTML:{__html:x?.imageHtml||""}})})]})]}),(0,r.jsx)("style",{children:`
        @keyframes utdGraphicSpin {
          from { transform: rotate(0deg); }
          to { transform: rotate(360deg); }
        }

        .utd-graphic-backdrop {
          position: fixed;
          inset: 0;
          z-index: 1000 !important;
          background: rgba(6, 12, 24, 0.68);
          backdrop-filter: blur(2px);
        }

        .utd-graphic-drawer {
          position: fixed;
          inset: 18px;
          z-index: 1001 !important;
          display: flex;
          flex-direction: column;
          overflow: hidden;
          width: auto;
          background: #f7f9fc;
          border: 1px solid rgba(216, 226, 240, 0.92);
          border-radius: 10px;
          box-shadow: 0 24px 80px rgba(2, 6, 23, 0.32);
        }

        .utd-graphic-header {
          min-height: 58px;
          flex-shrink: 0;
          display: flex;
          align-items: center;
          justify-content: space-between;
          gap: 16px;
          padding: 10px 12px 10px 16px;
          border-bottom: 1px solid rgba(216, 226, 240, 0.96);
          background: rgba(255, 255, 255, 0.96);
        }

        .utd-graphic-title-block {
          min-width: 0;
          display: grid;
          gap: 2px;
        }

        .utd-graphic-title-block h2 {
          margin: 0;
          overflow: hidden;
          color: var(--text-primary);
          font-size: 15px;
          font-weight: 700;
          line-height: 1.25;
          text-overflow: ellipsis;
          white-space: nowrap;
        }

        .utd-graphic-kicker {
          color: #00857c;
          font-size: 9px;
          font-weight: 800;
          letter-spacing: 0.16em;
          text-transform: uppercase;
        }

        .utd-graphic-controls {
          flex-shrink: 0;
          display: flex;
          align-items: center;
          gap: 6px;
        }

        .utd-graphic-controls button {
          width: 32px;
          height: 32px;
          display: inline-flex;
          align-items: center;
          justify-content: center;
          border: 1px solid rgba(148, 163, 184, 0.45);
          border-radius: 7px;
          background: #fff;
          color: #334155;
          cursor: pointer;
        }

        .utd-graphic-controls button:hover:not(:disabled) {
          border-color: rgba(0, 133, 124, 0.45);
          color: #00756e;
          background: rgba(0, 133, 124, 0.06);
        }

        .utd-graphic-controls button:disabled {
          cursor: default;
          color: #cbd5e1;
          background: #f8fafc;
        }

        .utd-graphic-controls input[type="range"] {
          width: 124px;
          accent-color: #00857c;
        }

        .utd-graphic-close {
          margin-left: 4px;
        }

        .utd-graphic-zoom-readout {
          min-width: 44px;
          color: #475569;
          font-family: var(--font-mono, monospace);
          font-size: 11px;
          font-weight: 700;
          text-align: center;
        }

        .utd-graphic-stage {
          flex: 1;
          min-height: 0;
          overflow: auto;
          overscroll-behavior: contain;
          touch-action: pan-x pan-y;
          -webkit-overflow-scrolling: touch;
          padding: 18px;
          background:
            linear-gradient(90deg, rgba(148, 163, 184, 0.08) 1px, transparent 1px),
            linear-gradient(rgba(148, 163, 184, 0.08) 1px, transparent 1px),
            #eef3f8;
          background-size: 22px 22px;
        }

        .utd-graphic-zoom-content {
          width: fit-content;
          min-width: min(100%, 980px);
          max-width: none;
          margin: 0 auto;
          transform-origin: top center;
        }

        .utd-graphic-zoom-content.is-html {
          min-width: min(100%, 1120px);
        }

        .utd-graphic-figure {
          width: fit-content;
          min-width: min(100%, 760px);
          max-width: 100%;
          margin: 0 auto;
          padding: 14px;
          border: 1px solid rgba(203, 213, 225, 0.9);
          border-radius: 8px;
          background: #fff;
          box-shadow: 0 8px 30px rgba(15, 23, 42, 0.08);
        }

        .utd-graphic-image {
          display: block;
          max-width: min(100%, 1600px);
          max-height: none;
          object-fit: contain;
          user-select: none;
        }

        .utd-graphic-figure figcaption {
          max-width: 980px;
          margin: 12px 0 0;
          padding-top: 10px;
          border-top: 1px solid rgba(226, 232, 240, 0.94);
          color: #475569;
          font-size: 12px;
          line-height: 1.6;
        }

        .utd-graphic-html {
          min-width: min(1120px, calc(100vw - 84px));
          padding: 16px;
          border: 1px solid rgba(203, 213, 225, 0.9);
          border-radius: 8px;
          background: #fff;
          box-shadow: 0 8px 30px rgba(15, 23, 42, 0.08);
          color: #0f172a;
          font-size: 13px;
          line-height: 1.5;
        }

        .utd-graphic-html img {
          max-width: 100%;
          height: auto;
        }

        .utd-graphic-html table,
        .utd-graphic-html .table-default-style,
        .utd-graphic-html .table-header-footer-style,
        .utd-graphic-html .table-footer-only-style {
          width: 100%;
          min-width: 880px;
          border-collapse: collapse;
          color: #0f172a;
          font-size: 12px;
          line-height: 1.45;
        }

        .utd-graphic-html th,
        .utd-graphic-html td {
          border: 1px solid #d8e2f0;
          padding: 8px 10px;
          vertical-align: top;
        }

        .utd-graphic-html th {
          background: #f8fafc;
          color: #1e293b;
          font-weight: 700;
        }

        .utd-graphic-html .ttl {
          margin: 0 0 14px;
          color: #0f172a;
          font-size: 15px;
          font-weight: 700;
          line-height: 1.35;
        }

        .utd-graphic-html .graphic_footnotes {
          margin-top: 14px;
          padding-top: 12px;
          border-top: 1px solid #d8e2f0;
          color: #475569;
          font-size: 11px;
          line-height: 1.6;
        }

        html[data-theme="dark"] .utd-graphic-drawer {
          background: var(--bg-card);
          border-color: var(--border);
          box-shadow: 0 24px 80px rgba(0, 0, 0, 0.54);
        }

        html[data-theme="dark"] .utd-graphic-header {
          background: rgba(15, 23, 42, 0.96);
          border-bottom-color: var(--border);
        }

        html[data-theme="dark"] .utd-graphic-controls button {
          background: var(--bg-subtle);
          border-color: var(--border);
          color: var(--text-primary);
        }

        html[data-theme="dark"] .utd-graphic-controls button:hover:not(:disabled) {
          background: rgba(45, 212, 191, 0.12);
          border-color: rgba(45, 212, 191, 0.4);
          color: #67e8f9;
        }

        html[data-theme="dark"] .utd-graphic-controls button:disabled {
          background: rgba(15, 23, 42, 0.72);
          color: var(--text-muted);
        }

        html[data-theme="dark"] .utd-graphic-zoom-readout,
        html[data-theme="dark"] .utd-graphic-state,
        html[data-theme="dark"] .utd-graphic-state p,
        html[data-theme="dark"] .utd-graphic-state small {
          color: var(--text-secondary);
        }

        html[data-theme="dark"] .utd-graphic-stage {
          background:
            linear-gradient(90deg, rgba(148, 163, 184, 0.08) 1px, transparent 1px),
            linear-gradient(rgba(148, 163, 184, 0.08) 1px, transparent 1px),
            var(--bg-base);
          background-size: 22px 22px;
        }

        html[data-theme="dark"] .utd-graphic-figure,
        html[data-theme="dark"] .utd-graphic-html {
          background: var(--bg-card) !important;
          border-color: var(--border) !important;
          color: var(--text-primary) !important;
          box-shadow: 0 8px 30px rgba(0, 0, 0, 0.32);
        }

        html[data-theme="dark"] .utd-graphic-figure figcaption {
          border-top-color: var(--border);
          color: var(--text-secondary);
        }

        html[data-theme="dark"] .utd-graphic-html table,
        html[data-theme="dark"] .utd-graphic-html thead,
        html[data-theme="dark"] .utd-graphic-html tbody,
        html[data-theme="dark"] .utd-graphic-html tfoot,
        html[data-theme="dark"] .utd-graphic-html tr,
        html[data-theme="dark"] .utd-graphic-html .table-default-style,
        html[data-theme="dark"] .utd-graphic-html .table-header-footer-style,
        html[data-theme="dark"] .utd-graphic-html .table-footer-only-style {
          background: var(--bg-card) !important;
          border-color: var(--border-strong) !important;
          color: var(--text-primary) !important;
        }

        html[data-theme="dark"] .utd-graphic-html th,
        html[data-theme="dark"] .utd-graphic-html td {
          background: var(--bg-card) !important;
          border-color: var(--border-strong) !important;
          color: var(--text-primary) !important;
        }

        html[data-theme="dark"] .utd-graphic-html th,
        html[data-theme="dark"] .utd-graphic-html thead td {
          background: var(--bg-subtle) !important;
          color: var(--text-primary) !important;
        }

        html[data-theme="dark"] .utd-graphic-html th *,
        html[data-theme="dark"] .utd-graphic-html td * {
          background: transparent !important;
          color: inherit !important;
          border-color: inherit !important;
        }

        html[data-theme="dark"] .utd-graphic-html tr:nth-child(even) td {
          background: rgba(30, 41, 59, 0.72) !important;
        }

        html[data-theme="dark"] .utd-graphic-html p,
        html[data-theme="dark"] .utd-graphic-html div,
        html[data-theme="dark"] .utd-graphic-html span,
        html[data-theme="dark"] .utd-graphic-html em,
        html[data-theme="dark"] .utd-graphic-html strong,
        html[data-theme="dark"] .utd-graphic-html li,
        html[data-theme="dark"] .utd-graphic-html .ttl {
          color: var(--text-primary) !important;
        }

        html[data-theme="dark"] .utd-graphic-html a {
          color: #7dd3fc !important;
        }

        html[data-theme="dark"] .utd-graphic-html .graphic_footnotes {
          border-top-color: var(--border);
          color: var(--text-secondary) !important;
        }

        html[data-theme="dark"] .utd-graphic-html .graphic_footnotes,
        html[data-theme="dark"] .utd-graphic-html .graphic_footnotes * {
          color: var(--text-secondary) !important;
        }

        .utd-graphic-state {
          min-height: 100%;
          display: flex;
          flex-direction: column;
          align-items: center;
          justify-content: center;
          gap: 12px;
          color: #64748b;
          text-align: center;
        }

        .utd-graphic-state-icon {
          width: 68px;
          height: 68px;
          display: flex;
          align-items: center;
          justify-content: center;
          border: 1px solid rgba(0, 133, 124, 0.18);
          border-radius: 16px;
          background: rgba(0, 133, 124, 0.08);
          color: #00857c;
        }

        .utd-graphic-state p {
          margin: 0;
          color: #475569;
          font-size: 13px;
          line-height: 1.55;
        }

        .utd-graphic-state small {
          display: block;
          margin-top: 4px;
          color: #64748b;
          font-size: 11px;
        }

        @media (max-width: 720px) {
          .utd-graphic-drawer {
            inset: 0;
            border: 0;
            border-radius: 0;
          }

          .utd-graphic-header {
            min-height: 96px;
            align-items: stretch;
            flex-direction: column;
            gap: 9px;
            padding: calc(8px + env(safe-area-inset-top, 0px)) 10px 8px;
          }

          .utd-graphic-title-block h2 {
            font-size: 13px;
            white-space: normal;
            display: -webkit-box;
            -webkit-line-clamp: 2;
            -webkit-box-orient: vertical;
          }

          .utd-graphic-controls {
            width: 100%;
            gap: 5px;
          }

          .utd-graphic-controls input[type="range"] {
            flex: 1;
            min-width: 72px;
          }

          .utd-graphic-controls button {
            width: 34px;
            height: 34px;
          }

          .utd-graphic-stage {
            padding: 10px;
          }

          .utd-graphic-html {
            min-width: 760px;
            padding: 12px;
          }

          .utd-graphic-html table,
          .utd-graphic-html .table-default-style,
          .utd-graphic-html .table-header-footer-style,
          .utd-graphic-html .table-footer-only-style {
            min-width: 720px;
          }
        }
      `})]})}}}]);