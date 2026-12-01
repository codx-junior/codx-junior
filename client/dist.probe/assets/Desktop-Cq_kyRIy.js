import{d as ut,w as vt,g as mt,a7 as gt,P as ft,o as pe,c as ue,k as Re,X as bt,x as Ke,be as Ae,a5 as wt,e as he,u as _t,j as xt,b as Dt}from"./syntax-highlight-BFVFTKvs.js";import{a as yt}from"./appComponentsMap-DWpYLkjW.js";import{_ as Ct}from"./index-satXJR1d.js";import"./monaco-aRoxVQQP.js";import"./MicIndicator-DbqYYT1q.js";function At(r,e){e===void 0&&(e={});var t=e.insertAt;if(!(typeof document>"u")){var i=document.head||document.getElementsByTagName("head")[0],n=document.createElement("style");n.type="text/css",t==="top"&&i.firstChild?i.insertBefore(n,i.firstChild):i.appendChild(n),n.styleSheet?n.styleSheet.cssText=r:n.appendChild(document.createTextNode(r))}}var zt=`.dv-scrollable {
  position: relative;
  overflow: hidden;
}
.dv-scrollable .dv-scrollbar {
  position: absolute;
  border-radius: 2px;
  background-color: transparent;
  /* GPU optimizations */
  will-change: background-color, transform;
  transform: translate3d(0, 0, 0);
  backface-visibility: hidden;
  transition-property: background-color;
  transition-timing-function: ease-in-out;
  transition-duration: 1s;
  transition-delay: 0s;
}
.dv-scrollable .dv-scrollbar-horizontal {
  bottom: 0px;
  left: 0px;
  height: 4px;
}
.dv-scrollable .dv-scrollbar-vertical {
  right: 0px;
  top: 0px;
  width: 4px;
}
.dv-scrollable:hover .dv-scrollbar, .dv-scrollable.dv-scrollable-resizing .dv-scrollbar, .dv-scrollable.dv-scrollable-scrolling .dv-scrollbar {
  background-color: var(--dv-scrollbar-background-color, rgba(255, 255, 255, 0.25));
}
.dv-svg {
  display: inline-block;
  fill: currentcolor;
  line-height: 1;
  stroke: currentcolor;
  stroke-width: 0;
}
.dockview-theme-dark {
  --dv-paneview-active-outline-color: dodgerblue;
  --dv-tabs-and-actions-container-font-size: 13px;
  --dv-tabs-and-actions-container-height: 35px;
  --dv-drag-over-background-color: rgba(83, 89, 93, 0.5);
  --dv-drag-over-border-color: transparent;
  --dv-tabs-container-scrollbar-color: #888;
  --dv-icon-hover-background-color: rgba(90, 93, 94, 0.31);
  --dv-floating-box-shadow: 8px 8px 8px 0px rgba(83, 89, 93, 0.5);
  --dv-overlay-z-index: 999;
  --dv-tab-font-size: inherit;
  --dv-border-radius: 0px;
  --dv-tab-margin: 0;
  --dv-sash-color: transparent;
  --dv-active-sash-color: transparent;
  --dv-active-sash-transition-duration: 0.1s;
  --dv-active-sash-transition-delay: 0.5s;
  --dv-group-view-background-color: #1e1e1e;
  --dv-tabs-and-actions-container-background-color: #252526;
  --dv-activegroup-visiblepanel-tab-background-color: #1e1e1e;
  --dv-activegroup-hiddenpanel-tab-background-color: #2d2d2d;
  --dv-inactivegroup-visiblepanel-tab-background-color: #1e1e1e;
  --dv-inactivegroup-hiddenpanel-tab-background-color: #2d2d2d;
  --dv-tab-divider-color: #1e1e1e;
  --dv-activegroup-visiblepanel-tab-color: white;
  --dv-activegroup-hiddenpanel-tab-color: #969696;
  --dv-inactivegroup-visiblepanel-tab-color: #8f8f8f;
  --dv-inactivegroup-hiddenpanel-tab-color: #626262;
  --dv-separator-border: rgb(68, 68, 68);
  --dv-paneview-header-border-color: rgba(204, 204, 204, 0.2);
}
.dockview-theme-dark .dv-drop-target-container .dv-drop-target-anchor.dv-drop-target-anchor-container-changed {
  opacity: 0;
  transition: none;
}

.dockview-theme-light {
  --dv-paneview-active-outline-color: dodgerblue;
  --dv-tabs-and-actions-container-font-size: 13px;
  --dv-tabs-and-actions-container-height: 35px;
  --dv-drag-over-background-color: rgba(83, 89, 93, 0.5);
  --dv-drag-over-border-color: transparent;
  --dv-tabs-container-scrollbar-color: #888;
  --dv-icon-hover-background-color: rgba(90, 93, 94, 0.31);
  --dv-floating-box-shadow: 8px 8px 8px 0px rgba(83, 89, 93, 0.5);
  --dv-overlay-z-index: 999;
  --dv-tab-font-size: inherit;
  --dv-border-radius: 0px;
  --dv-tab-margin: 0;
  --dv-sash-color: transparent;
  --dv-active-sash-color: transparent;
  --dv-active-sash-transition-duration: 0.1s;
  --dv-active-sash-transition-delay: 0.5s;
  --dv-group-view-background-color: white;
  --dv-tabs-and-actions-container-background-color: #f3f3f3;
  --dv-activegroup-visiblepanel-tab-background-color: white;
  --dv-activegroup-hiddenpanel-tab-background-color: #ececec;
  --dv-inactivegroup-visiblepanel-tab-background-color: white;
  --dv-inactivegroup-hiddenpanel-tab-background-color: #ececec;
  --dv-tab-divider-color: white;
  --dv-activegroup-visiblepanel-tab-color: rgb(51, 51, 51);
  --dv-activegroup-hiddenpanel-tab-color: rgba(51, 51, 51, 0.7);
  --dv-inactivegroup-visiblepanel-tab-color: rgba(51, 51, 51, 0.7);
  --dv-inactivegroup-hiddenpanel-tab-color: rgba(51, 51, 51, 0.35);
  --dv-separator-border: rgba(128, 128, 128, 0.35);
  --dv-paneview-header-border-color: rgb(51, 51, 51);
  --dv-scrollbar-background-color: rgba(0, 0, 0, 0.25);
}
.dockview-theme-light .dv-drop-target-container .dv-drop-target-anchor.dv-drop-target-anchor-container-changed {
  opacity: 0;
  transition: none;
}

.dockview-theme-vs {
  --dv-paneview-active-outline-color: dodgerblue;
  --dv-tabs-and-actions-container-font-size: 13px;
  --dv-tabs-and-actions-container-height: 35px;
  --dv-drag-over-background-color: rgba(83, 89, 93, 0.5);
  --dv-drag-over-border-color: transparent;
  --dv-tabs-container-scrollbar-color: #888;
  --dv-icon-hover-background-color: rgba(90, 93, 94, 0.31);
  --dv-floating-box-shadow: 8px 8px 8px 0px rgba(83, 89, 93, 0.5);
  --dv-overlay-z-index: 999;
  --dv-tab-font-size: inherit;
  --dv-border-radius: 0px;
  --dv-tab-margin: 0;
  --dv-sash-color: transparent;
  --dv-active-sash-color: transparent;
  --dv-active-sash-transition-duration: 0.1s;
  --dv-active-sash-transition-delay: 0.5s;
  --dv-group-view-background-color: #1e1e1e;
  --dv-tabs-and-actions-container-background-color: #252526;
  --dv-activegroup-visiblepanel-tab-background-color: #1e1e1e;
  --dv-activegroup-hiddenpanel-tab-background-color: #2d2d2d;
  --dv-inactivegroup-visiblepanel-tab-background-color: #1e1e1e;
  --dv-inactivegroup-hiddenpanel-tab-background-color: #2d2d2d;
  --dv-tab-divider-color: #1e1e1e;
  --dv-activegroup-visiblepanel-tab-color: white;
  --dv-activegroup-hiddenpanel-tab-color: #969696;
  --dv-inactivegroup-visiblepanel-tab-color: #8f8f8f;
  --dv-inactivegroup-hiddenpanel-tab-color: #626262;
  --dv-separator-border: rgb(68, 68, 68);
  --dv-paneview-header-border-color: rgba(204, 204, 204, 0.2);
  --dv-tabs-and-actions-container-background-color: #2d2d30;
  --dv-tabs-and-actions-container-height: 20px;
  --dv-tabs-and-actions-container-font-size: 11px;
  --dv-activegroup-visiblepanel-tab-background-color: #007acc;
  --dv-inactivegroup-visiblepanel-tab-background-color: #3f3f46;
  --dv-activegroup-visiblepanel-tab-color: white;
  --dv-activegroup-hiddenpanel-tab-color: white;
  --dv-inactivegroup-visiblepanel-tab-color: white;
  --dv-inactivegroup-hiddenpanel-tab-color: white;
}
.dockview-theme-vs .dv-drop-target-container .dv-drop-target-anchor.dv-drop-target-anchor-container-changed {
  opacity: 0;
  transition: none;
}
.dockview-theme-vs .dv-groupview.dv-active-group > .dv-tabs-and-actions-container {
  box-sizing: content-box;
  border-bottom: 2px solid var(--dv-activegroup-visiblepanel-tab-background-color);
}
.dockview-theme-vs .dv-groupview.dv-active-group > .dv-tabs-and-actions-container .dv-tab.dv-active-tab {
  border-top: 2px solid var(--dv-activegroup-visiblepanel-tab-background-color);
}
.dockview-theme-vs .dv-groupview.dv-active-group > .dv-tabs-and-actions-container .dv-tab.dv-inactive-tab {
  border-top: 2px solid var(--dv-activegroup-hiddenpanel-tab-background-color);
}
.dockview-theme-vs .dv-groupview.dv-inactive-group > .dv-tabs-and-actions-container {
  box-sizing: content-box;
  border-bottom: 2px solid var(--dv-inactivegroup-visiblepanel-tab-background-color);
}
.dockview-theme-vs .dv-groupview.dv-inactive-group > .dv-tabs-and-actions-container .dv-tab.dv-active-tab {
  border-top: 2px solid var(--dv-inactivegroup-visiblepanel-tab-background-color);
}
.dockview-theme-vs .dv-groupview.dv-inactive-group > .dv-tabs-and-actions-container .dv-tab.dv-inactive-tab {
  border-top: 2px solid var(--dv-inactivegroup-hiddenpanel-tab-background-color);
}

.dockview-theme-abyss {
  --dv-paneview-active-outline-color: dodgerblue;
  --dv-tabs-and-actions-container-font-size: 13px;
  --dv-tabs-and-actions-container-height: 35px;
  --dv-drag-over-background-color: rgba(83, 89, 93, 0.5);
  --dv-drag-over-border-color: transparent;
  --dv-tabs-container-scrollbar-color: #888;
  --dv-icon-hover-background-color: rgba(90, 93, 94, 0.31);
  --dv-floating-box-shadow: 8px 8px 8px 0px rgba(83, 89, 93, 0.5);
  --dv-overlay-z-index: 999;
  --dv-tab-font-size: inherit;
  --dv-border-radius: 0px;
  --dv-tab-margin: 0;
  --dv-sash-color: transparent;
  --dv-active-sash-color: transparent;
  --dv-active-sash-transition-duration: 0.1s;
  --dv-active-sash-transition-delay: 0.5s;
  --dv-color-abyss-dark: #000c18;
  --dv-color-abyss: #10192c;
  --dv-color-abyss-light: #1c1c2a;
  --dv-color-abyss-lighter: #2b2b4a;
  --dv-color-abyss-accent: rgb(91, 30, 207);
  --dv-color-abyss-primary-text: white;
  --dv-color-abyss-secondary-text: rgb(148, 151, 169);
  --dv-group-view-background-color: var(--dv-color-abyss-dark);
  --dv-tabs-and-actions-container-background-color: var(
      --dv-color-abyss-light
  );
  --dv-activegroup-visiblepanel-tab-background-color: var(
      --dv-color-abyss-dark
  );
  --dv-activegroup-hiddenpanel-tab-background-color: var(--dv-color-abyss);
  --dv-inactivegroup-visiblepanel-tab-background-color: var(
      --dv-color-abyss-dark
  );
  --dv-inactivegroup-hiddenpanel-tab-background-color: var(--dv-color-abyss);
  --dv-tab-divider-color: var(--dv-color-abyss-lighter);
  --dv-activegroup-visiblepanel-tab-color: white;
  --dv-activegroup-hiddenpanel-tab-color: rgba(255, 255, 255, 0.5);
  --dv-inactivegroup-visiblepanel-tab-color: rgba(255, 255, 255, 0.5);
  --dv-inactivegroup-hiddenpanel-tab-color: rgba(255, 255, 255, 0.25);
  --dv-separator-border: var(--dv-color-abyss-lighter);
  --dv-paneview-header-border-color: var(--dv-color-abyss-lighter);
  --dv-paneview-active-outline-color: #596f99;
}
.dockview-theme-abyss .dv-drop-target-container .dv-drop-target-anchor.dv-drop-target-anchor-container-changed {
  opacity: 0;
  transition: none;
}

.dockview-theme-dracula {
  --dv-paneview-active-outline-color: dodgerblue;
  --dv-tabs-and-actions-container-font-size: 13px;
  --dv-tabs-and-actions-container-height: 35px;
  --dv-drag-over-background-color: rgba(83, 89, 93, 0.5);
  --dv-drag-over-border-color: transparent;
  --dv-tabs-container-scrollbar-color: #888;
  --dv-icon-hover-background-color: rgba(90, 93, 94, 0.31);
  --dv-floating-box-shadow: 8px 8px 8px 0px rgba(83, 89, 93, 0.5);
  --dv-overlay-z-index: 999;
  --dv-tab-font-size: inherit;
  --dv-border-radius: 0px;
  --dv-tab-margin: 0;
  --dv-sash-color: transparent;
  --dv-active-sash-color: transparent;
  --dv-active-sash-transition-duration: 0.1s;
  --dv-active-sash-transition-delay: 0.5s;
  --dv-group-view-background-color: #282a36;
  --dv-tabs-and-actions-container-background-color: #191a21;
  --dv-activegroup-visiblepanel-tab-background-color: #282a36;
  --dv-activegroup-hiddenpanel-tab-background-color: #21222c;
  --dv-inactivegroup-visiblepanel-tab-background-color: #282a36;
  --dv-inactivegroup-hiddenpanel-tab-background-color: #21222c;
  --dv-tab-divider-color: #191a21;
  --dv-activegroup-visiblepanel-tab-color: rgb(248, 248, 242);
  --dv-activegroup-hiddenpanel-tab-color: rgb(98, 114, 164);
  --dv-inactivegroup-visiblepanel-tab-color: rgba(248, 248, 242, 0.5);
  --dv-inactivegroup-hiddenpanel-tab-color: rgba(98, 114, 164, 0.5);
  --dv-separator-border: #bd93f9;
  --dv-paneview-header-border-color: #bd93f9;
  --dv-paneview-active-outline-color: #6272a4;
}
.dockview-theme-dracula .dv-drop-target-container .dv-drop-target-anchor.dv-drop-target-anchor-container-changed {
  opacity: 0;
  transition: none;
}
.dockview-theme-dracula .dv-groupview.dv-active-group > .dv-tabs-and-actions-container .dv-tabs-container > .dv-tab.dv-active-tab {
  position: relative;
}
.dockview-theme-dracula .dv-groupview.dv-active-group > .dv-tabs-and-actions-container .dv-tabs-container > .dv-tab.dv-active-tab::after {
  position: absolute;
  left: 0px;
  top: 0px;
  content: "";
  width: 100%;
  height: 1px;
  background-color: #94527e;
  z-index: 999;
}
.dockview-theme-dracula .dv-groupview.dv-inactive-group > .dv-tabs-and-actions-container .dv-tabs-container > .dv-tab.dv-active-tab {
  position: relative;
}
.dockview-theme-dracula .dv-groupview.dv-inactive-group > .dv-tabs-and-actions-container .dv-tabs-container > .dv-tab.dv-active-tab::after {
  position: absolute;
  left: 0px;
  bottom: 0px;
  content: "";
  width: 100%;
  height: 1px;
  background-color: #5e3d5a;
  z-index: 999;
}

.dockview-theme-replit {
  --dv-paneview-active-outline-color: dodgerblue;
  --dv-tabs-and-actions-container-font-size: 13px;
  --dv-tabs-and-actions-container-height: 35px;
  --dv-drag-over-background-color: rgba(83, 89, 93, 0.5);
  --dv-drag-over-border-color: transparent;
  --dv-tabs-container-scrollbar-color: #888;
  --dv-icon-hover-background-color: rgba(90, 93, 94, 0.31);
  --dv-floating-box-shadow: 8px 8px 8px 0px rgba(83, 89, 93, 0.5);
  --dv-overlay-z-index: 999;
  --dv-tab-font-size: inherit;
  --dv-border-radius: 0px;
  --dv-tab-margin: 0;
  --dv-sash-color: transparent;
  --dv-active-sash-color: transparent;
  --dv-active-sash-transition-duration: 0.1s;
  --dv-active-sash-transition-delay: 0.5s;
  box-sizing: border-box;
  padding: 10px;
  background-color: #ebeced;
  --dv-group-view-background-color: #ebeced;
  --dv-tabs-and-actions-container-background-color: #fcfcfc;
  --dv-activegroup-visiblepanel-tab-background-color: #f0f1f2;
  --dv-activegroup-hiddenpanel-tab-background-color: #fcfcfc;
  --dv-inactivegroup-visiblepanel-tab-background-color: #f0f1f2;
  --dv-inactivegroup-hiddenpanel-tab-background-color: #fcfcfc;
  --dv-tab-divider-color: transparent;
  --dv-activegroup-visiblepanel-tab-color: rgb(51, 51, 51);
  --dv-activegroup-hiddenpanel-tab-color: rgb(51, 51, 51);
  --dv-inactivegroup-visiblepanel-tab-color: rgb(51, 51, 51);
  --dv-inactivegroup-hiddenpanel-tab-color: rgb(51, 51, 51);
  --dv-separator-border: transparent;
  --dv-paneview-header-border-color: rgb(51, 51, 51);
  --dv-sash-color: #cfd1d3;
  --dv-active-sash-color: #babbbb;
}
.dockview-theme-replit .dv-drop-target-container .dv-drop-target-anchor.dv-drop-target-anchor-container-changed {
  opacity: 0;
  transition: none;
}
.dockview-theme-replit .dv-resize-container:has(> .dv-groupview) {
  border-radius: 8px;
}
.dockview-theme-replit .dv-resize-container {
  border-radius: 10px !important;
  border: none;
}
.dockview-theme-replit .dv-groupview {
  overflow: hidden;
  border-radius: 10px;
}
.dockview-theme-replit .dv-groupview .dv-tabs-and-actions-container {
  border-bottom: 1px solid rgba(128, 128, 128, 0.35);
}
.dockview-theme-replit .dv-groupview .dv-tabs-and-actions-container .dv-tab {
  margin: 4px;
  border-radius: 8px;
}
.dockview-theme-replit .dv-groupview .dv-tabs-and-actions-container .dv-tab .dv-svg {
  height: 8px;
  width: 8px;
}
.dockview-theme-replit .dv-groupview .dv-tabs-and-actions-container .dv-tab:hover {
  background-color: #e4e5e6 !important;
}
.dockview-theme-replit .dv-groupview .dv-content-container {
  background-color: #fcfcfc;
}
.dockview-theme-replit .dv-groupview.dv-active-group {
  border: 1px solid rgba(128, 128, 128, 0.35);
}
.dockview-theme-replit .dv-groupview.dv-inactive-group {
  border: 1px solid transparent;
}
.dockview-theme-replit .dv-vertical > .dv-sash-container > .dv-sash {
  background-color: transparent;
}
.dockview-theme-replit .dv-vertical > .dv-sash-container > .dv-sash:not(.disabled)::after {
  content: "";
  height: 4px;
  width: 40px;
  border-radius: 2px;
  top: 50%;
  left: 50%;
  transform: translate(-50%, -50%);
  background-color: var(--dv-sash-color);
  position: absolute;
}
.dockview-theme-replit .dv-vertical > .dv-sash-container > .dv-sash:not(.disabled):hover, .dockview-theme-replit .dv-vertical > .dv-sash-container > .dv-sash:not(.disabled):active {
  background-color: transparent;
}
.dockview-theme-replit .dv-vertical > .dv-sash-container > .dv-sash:not(.disabled):hover::after, .dockview-theme-replit .dv-vertical > .dv-sash-container > .dv-sash:not(.disabled):active::after {
  background-color: var(--dv-active-sash-color);
}
.dockview-theme-replit .dv-horizontal > .dv-sash-container > .dv-sash {
  background-color: transparent;
}
.dockview-theme-replit .dv-horizontal > .dv-sash-container > .dv-sash:not(.disabled)::after {
  content: "";
  height: 40px;
  width: 4px;
  border-radius: 2px;
  top: 50%;
  left: 50%;
  transform: translate(-50%, -50%);
  background-color: var(--dv-sash-color);
  position: absolute;
}
.dockview-theme-replit .dv-horizontal > .dv-sash-container > .dv-sash:not(.disabled):hover, .dockview-theme-replit .dv-horizontal > .dv-sash-container > .dv-sash:not(.disabled):active {
  background-color: transparent;
}
.dockview-theme-replit .dv-horizontal > .dv-sash-container > .dv-sash:not(.disabled):hover::after, .dockview-theme-replit .dv-horizontal > .dv-sash-container > .dv-sash:not(.disabled):active::after {
  background-color: var(--dv-active-sash-color);
}

.dockview-theme-abyss-spaced {
  --dv-paneview-active-outline-color: dodgerblue;
  --dv-tabs-and-actions-container-font-size: 13px;
  --dv-tabs-and-actions-container-height: 35px;
  --dv-drag-over-background-color: rgba(83, 89, 93, 0.5);
  --dv-drag-over-border-color: transparent;
  --dv-tabs-container-scrollbar-color: #888;
  --dv-icon-hover-background-color: rgba(90, 93, 94, 0.31);
  --dv-floating-box-shadow: 8px 8px 8px 0px rgba(83, 89, 93, 0.5);
  --dv-overlay-z-index: 999;
  --dv-tab-font-size: inherit;
  --dv-border-radius: 0px;
  --dv-tab-margin: 0;
  --dv-sash-color: transparent;
  --dv-active-sash-color: transparent;
  --dv-active-sash-transition-duration: 0.1s;
  --dv-active-sash-transition-delay: 0.5s;
  --dv-tab-font-size: 12px;
  --dv-border-radius: 20px;
  --dv-tab-margin: 0.5rem 0.25rem;
  --dv-tabs-and-actions-container-height: 44px;
  --dv-border-radius: 20px;
  box-sizing: border-box;
  --dv-color-abyss-dark: rgb(11, 6, 17);
  --dv-color-abyss: #16121f;
  --dv-color-abyss-light: #201d2b;
  --dv-color-abyss-lighter: #2a2837;
  --dv-color-abyss-accent: rgb(91, 30, 207);
  --dv-color-abyss-primary-text: white;
  --dv-color-abyss-secondary-text: rgb(148, 151, 169);
  --dv-drag-over-border: 2px solid var(--dv-color-abyss-accent);
  --dv-drag-over-background-color: "";
  --dv-group-view-background-color: var(--dv-color-abyss-dark);
  --dv-tabs-and-actions-container-background-color: var(--dv-color-abyss);
  --dv-activegroup-visiblepanel-tab-background-color: var(
      --dv-color-abyss-lighter
  );
  --dv-activegroup-hiddenpanel-tab-background-color: var(
      --dv-color-abyss-light
  );
  --dv-inactivegroup-visiblepanel-tab-background-color: var(
      --dv-color-abyss-lighter
  );
  --dv-inactivegroup-hiddenpanel-tab-background-color: var(
      --dv-color-abyss-light
  );
  --dv-tab-divider-color: transparent;
  --dv-activegroup-visiblepanel-tab-color: var(--dv-color-abyss-primary-text);
  --dv-activegroup-hiddenpanel-tab-color: var(
      --dv-color-abyss-secondary-text
  );
  --dv-inactivegroup-visiblepanel-tab-color: var(
      --dv-color-abyss-primary-text
  );
  --dv-inactivegroup-hiddenpanel-tab-color: var(
      --dv-color-abyss-secondary-text
  );
  --dv-separator-border: transparent;
  --dv-paneview-header-border-color: rgb(51, 51, 51);
  --dv-active-sash-color: var(--dv-color-abyss-accent);
  --dv-floating-box-shadow: 8px 8px 8px 0px rgba(0, 0, 0, 0.5);
  padding: 10px;
  background-color: var(--dv-color-abyss-dark);
}
.dockview-theme-abyss-spaced .dv-resize-container:has(> .dv-groupview) {
  border-radius: 8px;
}
.dockview-theme-abyss-spaced .dv-sash {
  border-radius: 4px;
}
.dockview-theme-abyss-spaced .dv-drop-target-anchor {
  border-radius: calc(var(--dv-border-radius) / 4);
}
.dockview-theme-abyss-spaced .dv-drop-target-anchor.dv-drop-target-content {
  border-radius: var(--dv-border-radius);
}
.dockview-theme-abyss-spaced .dv-resize-container {
  border-radius: var(--dv-border-radius) !important;
  border: none;
}
.dockview-theme-abyss-spaced .dv-tabs-overflow-container,
.dockview-theme-abyss-spaced .dv-tabs-overflow-dropdown-default {
  border-radius: 8px;
  height: unset !important;
}
.dockview-theme-abyss-spaced .dv-tab {
  border-radius: 8px;
}
.dockview-theme-abyss-spaced .dv-tab .dv-svg {
  height: 8px;
  width: 8px;
}
.dockview-theme-abyss-spaced .dv-groupview {
  border-radius: var(--dv-border-radius);
}
.dockview-theme-abyss-spaced .dv-groupview .dv-tabs-and-actions-container {
  padding: 0px calc(var(--dv-border-radius) / 2);
}
.dockview-theme-abyss-spaced .dv-groupview .dv-content-container {
  background-color: var(--dv-tabs-and-actions-container-background-color);
}
.dockview-theme-abyss-spaced .dv-resize-container .dv-groupview {
  border: 2px solid var(--dv-color-abyss-dark);
}

.dockview-theme-light-spaced {
  --dv-paneview-active-outline-color: dodgerblue;
  --dv-tabs-and-actions-container-font-size: 13px;
  --dv-tabs-and-actions-container-height: 35px;
  --dv-drag-over-background-color: rgba(83, 89, 93, 0.5);
  --dv-drag-over-border-color: transparent;
  --dv-tabs-container-scrollbar-color: #888;
  --dv-icon-hover-background-color: rgba(90, 93, 94, 0.31);
  --dv-floating-box-shadow: 8px 8px 8px 0px rgba(83, 89, 93, 0.5);
  --dv-overlay-z-index: 999;
  --dv-tab-font-size: inherit;
  --dv-border-radius: 0px;
  --dv-tab-margin: 0;
  --dv-sash-color: transparent;
  --dv-active-sash-color: transparent;
  --dv-active-sash-transition-duration: 0.1s;
  --dv-active-sash-transition-delay: 0.5s;
  --dv-tab-font-size: 12px;
  --dv-border-radius: 20px;
  --dv-tab-margin: 0.5rem 0.25rem;
  --dv-tabs-and-actions-container-height: 44px;
  --dv-border-radius: 20px;
  box-sizing: border-box;
  --dv-drag-over-border: 2px solid rgb(91, 30, 207);
  --dv-drag-over-background-color: "";
  --dv-group-view-background-color: #f6f5f9;
  --dv-tabs-and-actions-container-background-color: white;
  --dv-activegroup-visiblepanel-tab-background-color: #ededf0;
  --dv-activegroup-hiddenpanel-tab-background-color: #f9f9fa;
  --dv-inactivegroup-visiblepanel-tab-background-color: #ededf0;
  --dv-inactivegroup-hiddenpanel-tab-background-color: #f9f9fa;
  --dv-tab-divider-color: transparent;
  --dv-activegroup-visiblepanel-tab-color: rgb(104, 107, 130);
  --dv-activegroup-hiddenpanel-tab-color: rgb(148, 151, 169);
  --dv-inactivegroup-visiblepanel-tab-color: rgb(104, 107, 130);
  --dv-inactivegroup-hiddenpanel-tab-color: rgb(148, 151, 169);
  --dv-separator-border: transparent;
  --dv-paneview-header-border-color: rgb(51, 51, 51);
  --dv-active-sash-color: rgb(91, 30, 207);
  --dv-floating-box-shadow: 8px 8px 8px 0px rgba(0, 0, 0, 0.1);
  padding: 10px;
  background-color: #f6f5f9;
  --dv-scrollbar-background-color: rgba(0, 0, 0, 0.25);
}
.dockview-theme-light-spaced .dv-resize-container:has(> .dv-groupview) {
  border-radius: 8px;
}
.dockview-theme-light-spaced .dv-sash {
  border-radius: 4px;
}
.dockview-theme-light-spaced .dv-drop-target-anchor {
  border-radius: calc(var(--dv-border-radius) / 4);
}
.dockview-theme-light-spaced .dv-drop-target-anchor.dv-drop-target-content {
  border-radius: var(--dv-border-radius);
}
.dockview-theme-light-spaced .dv-resize-container {
  border-radius: var(--dv-border-radius) !important;
  border: none;
}
.dockview-theme-light-spaced .dv-tabs-overflow-container,
.dockview-theme-light-spaced .dv-tabs-overflow-dropdown-default {
  border-radius: 8px;
  height: unset !important;
}
.dockview-theme-light-spaced .dv-tab {
  border-radius: 8px;
}
.dockview-theme-light-spaced .dv-tab .dv-svg {
  height: 8px;
  width: 8px;
}
.dockview-theme-light-spaced .dv-groupview {
  border-radius: var(--dv-border-radius);
}
.dockview-theme-light-spaced .dv-groupview .dv-tabs-and-actions-container {
  padding: 0px calc(var(--dv-border-radius) / 2);
}
.dockview-theme-light-spaced .dv-groupview .dv-content-container {
  background-color: var(--dv-tabs-and-actions-container-background-color);
}
.dockview-theme-light-spaced .dv-resize-container .dv-groupview {
  border: 2px solid rgba(255, 255, 255, 0.1);
}
.dv-drop-target-container {
  position: absolute;
  z-index: 9999;
  top: 0px;
  left: 0px;
  height: 100%;
  width: 100%;
  pointer-events: none;
  overflow: hidden;
  --dv-transition-duration: 300ms;
}
.dv-drop-target-container .dv-drop-target-anchor {
  position: relative;
  border: var(--dv-drag-over-border);
  background-color: var(--dv-drag-over-background-color);
  opacity: 1;
  /* GPU optimizations */
  will-change: transform, opacity;
  transform: translate3d(0, 0, 0);
  backface-visibility: hidden;
  contain: layout paint;
  transition: opacity var(--dv-transition-duration) ease-in, top var(--dv-transition-duration) ease-out, left var(--dv-transition-duration) ease-out, width var(--dv-transition-duration) ease-out, height var(--dv-transition-duration) ease-out;
}
.dv-drop-target {
  position: relative;
  --dv-transition-duration: 70ms;
}
.dv-drop-target > .dv-drop-target-dropzone {
  position: absolute;
  left: 0px;
  top: 0px;
  height: 100%;
  width: 100%;
  z-index: 1000;
  pointer-events: none;
}
.dv-drop-target > .dv-drop-target-dropzone > .dv-drop-target-selection {
  position: relative;
  box-sizing: border-box;
  height: 100%;
  width: 100%;
  border: var(--dv-drag-over-border);
  background-color: var(--dv-drag-over-background-color);
  transition: top var(--dv-transition-duration) ease-out, left var(--dv-transition-duration) ease-out, width var(--dv-transition-duration) ease-out, height var(--dv-transition-duration) ease-out, opacity var(--dv-transition-duration) ease-out;
  will-change: transform;
  pointer-events: none;
}
.dv-drop-target > .dv-drop-target-dropzone > .dv-drop-target-selection.dv-drop-target-top.dv-drop-target-small-vertical {
  border-top: 1px solid var(--dv-drag-over-border-color);
}
.dv-drop-target > .dv-drop-target-dropzone > .dv-drop-target-selection.dv-drop-target-bottom.dv-drop-target-small-vertical {
  border-bottom: 1px solid var(--dv-drag-over-border-color);
}
.dv-drop-target > .dv-drop-target-dropzone > .dv-drop-target-selection.dv-drop-target-left.dv-drop-target-small-horizontal {
  border-left: 1px solid var(--dv-drag-over-border-color);
}
.dv-drop-target > .dv-drop-target-dropzone > .dv-drop-target-selection.dv-drop-target-right.dv-drop-target-small-horizontal {
  border-right: 1px solid var(--dv-drag-over-border-color);
}
.dv-dockview {
  position: relative;
  background-color: var(--dv-group-view-background-color);
  contain: layout;
}
.dv-dockview .dv-watermark-container {
  position: absolute;
  top: 0px;
  left: 0px;
  height: 100%;
  width: 100%;
  z-index: 1;
}
.dv-dockview .dv-overlay-render-container {
  position: relative;
}

.dv-groupview.dv-active-group > .dv-tabs-and-actions-container .dv-tabs-container > .dv-tab.dv-active-tab {
  background-color: var(--dv-activegroup-visiblepanel-tab-background-color);
  color: var(--dv-activegroup-visiblepanel-tab-color);
}
.dv-groupview.dv-active-group > .dv-tabs-and-actions-container .dv-tabs-container > .dv-tab.dv-inactive-tab {
  background-color: var(--dv-activegroup-hiddenpanel-tab-background-color);
  color: var(--dv-activegroup-hiddenpanel-tab-color);
}
.dv-groupview.dv-inactive-group > .dv-tabs-and-actions-container .dv-tabs-container > .dv-tab.dv-active-tab {
  background-color: var(--dv-inactivegroup-visiblepanel-tab-background-color);
  color: var(--dv-inactivegroup-visiblepanel-tab-color);
}
.dv-groupview.dv-inactive-group > .dv-tabs-and-actions-container .dv-tabs-container > .dv-tab.dv-inactive-tab {
  background-color: var(--dv-inactivegroup-hiddenpanel-tab-background-color);
  color: var(--dv-inactivegroup-hiddenpanel-tab-color);
}

/**
 * when a tab is dragged we lose the above stylings because they are conditional on parent elements
 * therefore we also set some stylings for the dragging event
 **/
.dv-tab.dv-tab-dragging {
  background-color: var(--dv-activegroup-visiblepanel-tab-background-color);
  color: var(--dv-activegroup-visiblepanel-tab-color);
}
.dv-groupview {
  display: flex;
  height: 100%;
  background-color: var(--dv-group-view-background-color);
  overflow: hidden;
  flex-direction: column;
}
.dv-groupview:focus {
  outline: none;
}
.dv-groupview > .dv-content-container {
  flex-grow: 1;
  min-height: 0;
  outline: none;
}
.dv-groupview.dv-groupview-header-bottom {
  flex-direction: column-reverse;
}
.dv-groupview.dv-groupview-header-left {
  flex-direction: row;
}
.dv-groupview.dv-groupview-header-right {
  flex-direction: row-reverse;
}
.dv-root-wrapper {
  height: 100%;
  width: 100%;
}
.dv-grid-view,
.dv-branch-node {
  height: 100%;
  width: 100%;
}
.dv-debug .dv-resize-container .dv-resize-handle-top {
  background-color: red;
}
.dv-debug .dv-resize-container .dv-resize-handle-bottom {
  background-color: green;
}
.dv-debug .dv-resize-container .dv-resize-handle-left {
  background-color: yellow;
}
.dv-debug .dv-resize-container .dv-resize-handle-right {
  background-color: blue;
}
.dv-debug .dv-resize-container .dv-resize-handle-topleft,
.dv-debug .dv-resize-container .dv-resize-handle-topright,
.dv-debug .dv-resize-container .dv-resize-handle-bottomleft,
.dv-debug .dv-resize-container .dv-resize-handle-bottomright {
  background-color: cyan;
}

.dv-resize-container {
  --dv-overlay-z-index: var(--dv-overlay-z-index, 999);
  position: absolute;
  z-index: calc(var(--dv-overlay-z-index) - 2);
  border: 1px solid var(--dv-tab-divider-color);
  box-shadow: var(--dv-floating-box-shadow);
  /* GPU optimizations for floating group movement */
  will-change: transform, opacity;
  transform: translate3d(0, 0, 0);
  backface-visibility: hidden;
}
.dv-resize-container.dv-hidden {
  display: none;
}
.dv-resize-container.dv-resize-container-dragging {
  opacity: 0.5;
  /* Enhanced GPU acceleration during drag */
  will-change: transform, opacity;
}
.dv-resize-container .dv-resize-handle-top {
  height: 4px;
  width: calc(100% - 8px);
  left: 4px;
  top: -2px;
  z-index: var(--dv-overlay-z-index);
  position: absolute;
  cursor: ns-resize;
}
.dv-resize-container .dv-resize-handle-bottom {
  height: 4px;
  width: calc(100% - 8px);
  left: 4px;
  bottom: -2px;
  z-index: var(--dv-overlay-z-index);
  position: absolute;
  cursor: ns-resize;
}
.dv-resize-container .dv-resize-handle-left {
  height: calc(100% - 8px);
  width: 4px;
  left: -2px;
  top: 4px;
  z-index: var(--dv-overlay-z-index);
  position: absolute;
  cursor: ew-resize;
}
.dv-resize-container .dv-resize-handle-right {
  height: calc(100% - 8px);
  width: 4px;
  right: -2px;
  top: 4px;
  z-index: var(--dv-overlay-z-index);
  position: absolute;
  cursor: ew-resize;
}
.dv-resize-container .dv-resize-handle-topleft {
  height: 4px;
  width: 4px;
  top: -2px;
  left: -2px;
  z-index: var(--dv-overlay-z-index);
  position: absolute;
  cursor: nw-resize;
}
.dv-resize-container .dv-resize-handle-topright {
  height: 4px;
  width: 4px;
  right: -2px;
  top: -2px;
  z-index: var(--dv-overlay-z-index);
  position: absolute;
  cursor: ne-resize;
}
.dv-resize-container .dv-resize-handle-bottomleft {
  height: 4px;
  width: 4px;
  left: -2px;
  bottom: -2px;
  z-index: var(--dv-overlay-z-index);
  position: absolute;
  cursor: sw-resize;
}
.dv-resize-container .dv-resize-handle-bottomright {
  height: 4px;
  width: 4px;
  right: -2px;
  bottom: -2px;
  z-index: var(--dv-overlay-z-index);
  position: absolute;
  cursor: se-resize;
}
.dv-render-overlay {
  --dv-overlay-z-index: var(--dv-overlay-z-index, 999);
  position: absolute;
  z-index: 1;
  width: 100%;
  height: 100%;
  contain: layout paint;
  isolation: isolate;
  /* GPU optimizations */
  will-change: transform;
  transform: translate3d(0, 0, 0);
  backface-visibility: hidden;
}
.dv-render-overlay.dv-render-overlay-float {
  z-index: calc(var(--dv-overlay-z-index) - 1);
}

.dv-debug .dv-render-overlay {
  outline: 1px solid red;
  outline-offset: -1;
}
.dv-pane-container {
  height: 100%;
  width: 100%;
}
.dv-pane-container.dv-animated .dv-view {
  /* GPU optimizations for smooth pane animations */
  will-change: transform;
  transform: translate3d(0, 0, 0);
  backface-visibility: hidden;
  transition: transform 0.15s ease-out;
}
.dv-pane-container .dv-view {
  overflow: hidden;
  display: flex;
  flex-direction: column;
  padding: 0px !important;
}
.dv-pane-container .dv-view:not(:first-child)::before {
  background-color: transparent !important;
}
.dv-pane-container .dv-view:not(:first-child) .dv-pane > .dv-pane-header {
  border-top: 1px solid var(--dv-paneview-header-border-color);
}
.dv-pane-container .dv-view .dv-default-header {
  background-color: var(--dv-group-view-background-color);
  color: var(--dv-activegroup-visiblepanel-tab-color);
  display: flex;
  padding: 0px 8px;
  cursor: pointer;
}
.dv-pane-container .dv-view .dv-default-header .dv-pane-header-icon {
  display: flex;
  justify-content: center;
  align-items: center;
}
.dv-pane-container .dv-view .dv-default-header > span {
  padding-left: 8px;
  flex-grow: 1;
}
.dv-pane-container:first-of-type > .dv-pane > .dv-pane-header {
  border-top: none !important;
}
.dv-pane-container .dv-pane {
  display: flex;
  flex-direction: column;
  overflow: hidden;
  height: 100%;
}
.dv-pane-container .dv-pane .dv-pane-header {
  box-sizing: border-box;
  user-select: none;
  position: relative;
  outline: none;
}
.dv-pane-container .dv-pane .dv-pane-header.dv-pane-draggable {
  cursor: pointer;
}
.dv-pane-container .dv-pane .dv-pane-header:focus:before, .dv-pane-container .dv-pane .dv-pane-header:focus-within:before {
  position: absolute;
  top: 0;
  left: 0;
  width: 100%;
  height: 100%;
  z-index: 5;
  content: "";
  pointer-events: none;
  outline: 1px solid;
  outline-width: -1px;
  outline-style: solid;
  outline-offset: -1px;
  outline-color: var(--dv-paneview-active-outline-color);
}
.dv-pane-container .dv-pane .dv-pane-body {
  overflow-y: auto;
  overflow-x: hidden;
  flex-grow: 1;
  position: relative;
  outline: none;
}
.dv-pane-container .dv-pane .dv-pane-body:focus:before, .dv-pane-container .dv-pane .dv-pane-body:focus-within:before {
  position: absolute;
  top: 0;
  left: 0;
  width: 100%;
  height: 100%;
  z-index: 5;
  content: "";
  pointer-events: none;
  outline: 1px solid;
  outline-width: -1px;
  outline-style: solid;
  outline-offset: -1px;
  outline-color: var(--dv-paneview-active-outline-color);
}
.dv-debug .dv-split-view-container .dv-sash-container .dv-sash.dv-enabled {
  background-color: black;
}
.dv-debug .dv-split-view-container .dv-sash-container .dv-sash.dv-disabled {
  background-color: orange;
}
.dv-debug .dv-split-view-container .dv-sash-container .dv-sash.dv-maximum {
  background-color: green;
}
.dv-debug .dv-split-view-container .dv-sash-container .dv-sash.dv-minimum {
  background-color: red;
}

.dv-split-view-container {
  position: relative;
  overflow: hidden;
  height: 100%;
  width: 100%;
}
.dv-split-view-container.dv-splitview-disabled > .dv-sash-container > .dv-sash {
  pointer-events: none;
}
.dv-split-view-container.dv-animation .dv-view,
.dv-split-view-container.dv-animation .dv-sash {
  /* GPU optimizations for smooth animations */
  will-change: transform;
  transform: translate3d(0, 0, 0);
  backface-visibility: hidden;
  transition: transform 0.15s ease-out;
}
.dv-split-view-container.dv-horizontal {
  height: 100%;
}
.dv-split-view-container.dv-horizontal > .dv-sash-container > .dv-sash {
  height: 100%;
  width: 4px;
}
.dv-split-view-container.dv-horizontal > .dv-sash-container > .dv-sash.dv-enabled {
  cursor: ew-resize;
}
.dv-split-view-container.dv-horizontal > .dv-sash-container > .dv-sash.dv-disabled {
  cursor: default;
}
.dv-split-view-container.dv-horizontal > .dv-sash-container > .dv-sash.dv-maximum {
  cursor: w-resize;
}
.dv-split-view-container.dv-horizontal > .dv-sash-container > .dv-sash.dv-minimum {
  cursor: e-resize;
}
.dv-split-view-container.dv-horizontal > .dv-view-container > .dv-view:not(:first-child)::before {
  height: 100%;
  width: 1px;
}
.dv-split-view-container.dv-vertical {
  width: 100%;
}
.dv-split-view-container.dv-vertical > .dv-sash-container > .dv-sash {
  width: 100%;
  height: 4px;
}
.dv-split-view-container.dv-vertical > .dv-sash-container > .dv-sash.dv-enabled {
  cursor: ns-resize;
}
.dv-split-view-container.dv-vertical > .dv-sash-container > .dv-sash.dv-disabled {
  cursor: default;
}
.dv-split-view-container.dv-vertical > .dv-sash-container > .dv-sash.dv-maximum {
  cursor: n-resize;
}
.dv-split-view-container.dv-vertical > .dv-sash-container > .dv-sash.dv-minimum {
  cursor: s-resize;
}
.dv-split-view-container.dv-vertical > .dv-view-container > .dv-view {
  width: 100%;
}
.dv-split-view-container.dv-vertical > .dv-view-container > .dv-view:not(:first-child)::before {
  height: 1px;
  width: 100%;
}
.dv-split-view-container .dv-sash-container {
  height: 100%;
  width: 100%;
  position: absolute;
}
.dv-split-view-container .dv-sash-container .dv-sash {
  position: absolute;
  z-index: 99;
  outline: none;
  user-select: none;
  -webkit-user-select: none;
  -moz-user-select: none;
  -ms-user-select: none;
  touch-action: none;
  background-color: var(--dv-sash-color, transparent);
}
.dv-split-view-container .dv-sash-container .dv-sash:not(.disabled):active, .dv-split-view-container .dv-sash-container .dv-sash:not(.disabled):hover {
  background-color: var(--dv-active-sash-color, transparent);
  transition-property: background-color;
  transition-timing-function: ease-in-out;
  transition-duration: var(--dv-active-sash-transition-duration, 0.1s);
  transition-delay: var(--dv-active-sash-transition-delay, 0.5s);
}
.dv-split-view-container .dv-view-container {
  position: relative;
  height: 100%;
  width: 100%;
}
.dv-split-view-container .dv-view-container .dv-view {
  height: 100%;
  box-sizing: border-box;
  overflow: auto;
  position: absolute;
}
.dv-split-view-container.dv-separator-border .dv-view:not(:first-child)::before {
  content: " ";
  position: absolute;
  top: 0;
  left: 0;
  z-index: 5;
  pointer-events: none;
  background-color: var(--dv-separator-border);
}
.dv-dragged {
  transform: translate3d(0px, 0px, 0px); /* forces tab to be drawn on a separate layer (see https://github.com/microsoft/vscode/issues/18733) */
}

.dv-tab {
  flex-shrink: 0;
}
.dv-tab:focus-within, .dv-tab:focus {
  position: relative;
}
.dv-tab:focus-within::after, .dv-tab:focus::after {
  position: absolute;
  content: "";
  height: 100%;
  width: 100%;
  top: 0px;
  left: 0px;
  pointer-events: none;
  outline: 1px solid var(--dv-tab-divider-color) !important;
  outline-offset: -1px;
  z-index: 5;
}
.dv-tab.dv-tab-dragging .dv-default-tab-action {
  background-color: var(--dv-activegroup-visiblepanel-tab-color);
}
.dv-tab.dv-active-tab .dv-default-tab .dv-default-tab-action {
  visibility: visible;
}
.dv-tab.dv-inactive-tab .dv-default-tab .dv-default-tab-action {
  visibility: hidden;
}
.dv-tab.dv-inactive-tab .dv-default-tab:hover .dv-default-tab-action {
  visibility: visible;
}
.dv-tab .dv-default-tab {
  position: relative;
  height: 100%;
  width: 100%;
  display: flex;
  align-items: center;
  white-space: nowrap;
  text-overflow: ellipsis;
}
.dv-tab .dv-default-tab .dv-default-tab-content {
  flex-grow: 1;
  margin-right: 4px;
}
.dv-tab .dv-default-tab .dv-default-tab-action {
  padding: 4px;
  display: flex;
  align-items: center;
  justify-content: center;
  box-sizing: border-box;
}
.dv-tab .dv-default-tab .dv-default-tab-action:hover {
  border-radius: 2px;
  background-color: var(--dv-icon-hover-background-color);
}
.dv-tabs-overflow-dropdown-default {
  height: 100%;
  color: var(--dv-activegroup-hiddenpanel-tab-color);
  margin: var(--dv-tab-margin);
  display: flex;
  align-items: center;
  flex-shrink: 0;
  padding: 0.25rem 0.5rem;
  cursor: pointer;
}
.dv-tabs-overflow-dropdown-default > span {
  padding-left: 0.25rem;
}
.dv-tabs-overflow-dropdown-default > svg {
  transform: rotate(90deg);
}
.dv-tabs-overflow-dropdown-default:hover {
  border-radius: 2px;
  background-color: var(--dv-icon-hover-background-color);
}
.dv-tabs-container {
  display: flex;
  height: 100%;
  overflow: auto;
  scrollbar-width: thin;
  /* GPU optimizations for smooth scrolling */
  will-change: scroll-position;
  transform: translate3d(0, 0, 0);
  /* Track */
  /* Handle */
}
.dv-tabs-container.dv-tabs-container-vertical {
  width: 100%;
  height: fit-content;
  max-height: 100%;
  writing-mode: vertical-rl;
}
.dv-tabs-container.dv-horizontal .dv-tab:not(:first-child)::before, .dv-tabs-container.dv-vertical .dv-tab:not(:first-child)::before {
  content: " ";
  position: absolute;
  top: 0;
  left: 0;
  z-index: 5;
  pointer-events: none;
  background-color: var(--dv-tab-divider-color);
}
.dv-tabs-container.dv-horizontal .dv-tab:not(:first-child)::before {
  width: 1px;
  height: 100%;
}
.dv-tabs-container.dv-vertical .dv-tab:not(:first-child)::before {
  width: 100%;
  height: 1px;
}
.dv-tabs-container::-webkit-scrollbar {
  height: 3px;
}
.dv-tabs-container::-webkit-scrollbar-track {
  background: transparent;
}
.dv-tabs-container::-webkit-scrollbar-thumb {
  background: var(--dv-tabs-container-scrollbar-color);
}

.dv-scrollable > .dv-tabs-container {
  overflow: hidden;
}

.dv-tab {
  -webkit-user-drag: element;
  outline: none;
  padding: 0.25rem 0.5rem;
  cursor: pointer;
  position: relative;
  box-sizing: border-box;
  font-size: var(--dv-tab-font-size);
  margin: var(--dv-tab-margin);
}
.dv-tab.dv-tab--shifting {
  will-change: margin-left;
  transition: transform var(--dv-transition-duration, 200ms) ease-out, margin-left var(--dv-transition-duration, 200ms) ease-out;
}
.dv-tab.dv-tab--dragging {
  width: 0 !important;
  min-width: 0 !important;
  padding: 0 !important;
  margin: 0 !important;
  overflow: hidden;
  opacity: 0;
  pointer-events: none;
  transition: width var(--dv-transition-duration, 200ms) ease-out, padding var(--dv-transition-duration, 200ms) ease-out, margin var(--dv-transition-duration, 200ms) ease-out, opacity var(--dv-transition-duration, 200ms) ease-out;
}

@media (prefers-reduced-motion: reduce) {
  .dv-tab {
    transition: none !important;
  }
}
.dv-tabs-container-vertical .dv-tab {
  padding: 0.5rem 0.25rem;
}

.dv-tabs-overflow-container {
  flex-direction: column;
  height: unset;
  font-size: var(--dv-tabs-and-actions-container-font-size);
  max-height: min(50vh, 400px);
  overflow-y: auto;
  border: 1px solid var(--dv-tab-divider-color);
  background-color: var(--dv-group-view-background-color);
  /* Scrollbar styling for webkit browsers */
  /* Firefox scrollbar */
  scrollbar-width: thin;
}
.dv-tabs-overflow-container::-webkit-scrollbar {
  width: 6px;
}
.dv-tabs-overflow-container::-webkit-scrollbar-track {
  background: transparent;
}
.dv-tabs-overflow-container::-webkit-scrollbar-thumb {
  background: var(--dv-tabs-container-scrollbar-color);
  border-radius: 3px;
}
.dv-tabs-overflow-container .dv-tab:not(:last-child) {
  border-bottom: 1px solid var(--dv-tab-divider-color);
}
.dv-tabs-overflow-container .dv-active-tab {
  background-color: var(--dv-activegroup-visiblepanel-tab-background-color);
  color: var(--dv-activegroup-visiblepanel-tab-color);
}
.dv-tabs-overflow-container .dv-inactive-tab {
  background-color: var(--dv-activegroup-hiddenpanel-tab-background-color);
  color: var(--dv-activegroup-hiddenpanel-tab-color);
}
.dv-tabs-and-actions-container {
  display: flex;
  background-color: var(--dv-tabs-and-actions-container-background-color);
  flex-shrink: 0;
  box-sizing: border-box;
  height: var(--dv-tabs-and-actions-container-height);
  font-size: var(--dv-tabs-and-actions-container-font-size);
}
.dv-tabs-and-actions-container.dv-single-tab.dv-full-width-single-tab .dv-scrollable {
  flex-grow: 1;
}
.dv-tabs-and-actions-container.dv-single-tab.dv-full-width-single-tab .dv-tabs-container {
  flex-grow: 1;
}
.dv-tabs-and-actions-container.dv-single-tab.dv-full-width-single-tab .dv-tabs-container .dv-tab {
  flex-grow: 1;
  padding: 0px;
}
.dv-tabs-and-actions-container.dv-single-tab.dv-full-width-single-tab .dv-void-container {
  flex-grow: 0;
}
.dv-tabs-and-actions-container .dv-void-container {
  display: flex;
  flex-grow: 1;
}
.dv-tabs-and-actions-container .dv-void-container.dv-draggable {
  cursor: grab;
}
.dv-tabs-and-actions-container .dv-right-actions-container {
  display: flex;
}
.dv-tabs-and-actions-container .dv-right-actions-container.dv-right-actions-container-vertical {
  flex-direction: column;
}
.dv-tabs-and-actions-container.dv-groupview-header-vertical {
  flex-direction: column;
  height: auto;
  width: var(--dv-tabs-and-actions-container-height);
}
.dv-watermark {
  display: flex;
  height: 100%;
}`;At(zt);class Pt{}class ie extends Pt{constructor(e,t,i){super(),this.viewId=e,this.groupId=t,this.panelId=i}}class de{constructor(){}static getInstance(){return de.INSTANCE}hasData(e){return e&&e===this.proto}clearData(e){this.hasData(e)&&(this.proto=void 0,this.data=void 0)}getData(e){if(this.hasData(e))return this.data}setData(e,t){t&&(this.data=e,this.proto=t)}}de.INSTANCE=new de;function B(){const r=de.getInstance();if(r.hasData(ie.prototype))return r.getData(ie.prototype)[0]}var ae;(function(r){r.any=(...e)=>t=>{const i=e.map(n=>n(t));return{dispose:()=>{i.forEach(n=>{n.dispose()})}}}})(ae||(ae={}));class Oe{constructor(){this._defaultPrevented=!1}get defaultPrevented(){return this._defaultPrevented}preventDefault(){this._defaultPrevented=!0}}class kt{constructor(){this._isAccepted=!1}get isAccepted(){return this._isAccepted}accept(){this._isAccepted=!0}}class St{constructor(){this.events=new Map}get size(){return this.events.size}add(e,t){this.events.set(e,t)}delete(e){this.events.delete(e)}clear(){this.events.clear()}}class we{static create(){var e;return new we((e=new Error().stack)!==null&&e!==void 0?e:"")}constructor(e){this.value=e}print(){console.warn("dockview: stacktrace",this.value)}}class Et{constructor(e,t){this.callback=e,this.stacktrace=t}}class p{static setLeakageMonitorEnabled(e){e!==p.ENABLE_TRACKING&&p.MEMORY_LEAK_WATCHER.clear(),p.ENABLE_TRACKING=e}get value(){return this._last}constructor(e){this.options=e,this._listeners=[],this._disposed=!1}get event(){return this._event||(this._event=e=>{var t;!((t=this.options)===null||t===void 0)&&t.replay&&this._last!==void 0&&e(this._last);const i=new Et(e,p.ENABLE_TRACKING?we.create():void 0);return this._listeners.push(i),{dispose:()=>{const n=this._listeners.indexOf(i);n>-1&&this._listeners.splice(n,1)}}},p.ENABLE_TRACKING&&p.MEMORY_LEAK_WATCHER.add(this._event,we.create())),this._event}fire(e){var t;!((t=this.options)===null||t===void 0)&&t.replay&&(this._last=e);for(const i of this._listeners)i.callback(e)}dispose(){this._disposed||(this._disposed=!0,this._listeners.length>0&&(p.ENABLE_TRACKING&&queueMicrotask(()=>{var e;for(const t of this._listeners)console.warn("dockview: stacktrace",(e=t.stacktrace)===null||e===void 0?void 0:e.print())}),this._listeners=[]),p.ENABLE_TRACKING&&this._event&&p.MEMORY_LEAK_WATCHER.delete(this._event))}}p.ENABLE_TRACKING=!1;p.MEMORY_LEAK_WATCHER=new St;function A(r,e,t,i){return r.addEventListener(e,t,i),{dispose:()=>{r.removeEventListener(e,t,i)}}}class Ne{constructor(){this._onFired=new p,this._currentFireCount=0,this._queued=!1,this.onEvent=e=>{const t=this._currentFireCount;return this._onFired.event(()=>{this._currentFireCount>t&&e()})}}fire(){this._currentFireCount++,!this._queued&&(this._queued=!0,queueMicrotask(()=>{this._queued=!1,this._onFired.fire()}))}dispose(){this._onFired.dispose()}}var R;(function(r){r.NONE={dispose:()=>{}};function e(t){return{dispose:()=>{t()}}}r.from=e})(R||(R={}));class z{get isDisposed(){return this._isDisposed}constructor(...e){this._isDisposed=!1,this._disposables=new Set(e)}addDisposables(...e){e.forEach(t=>this._disposables.add(t))}removeDisposable(e){this._disposables.delete(e)}dispose(){this._isDisposed||(this._isDisposed=!0,this._disposables.forEach(e=>e.dispose()),this._disposables.clear())}}class U{constructor(){this._disposable=R.NONE}set value(e){this._disposable&&this._disposable.dispose(),this._disposable=e}dispose(){this._disposable&&(this._disposable.dispose(),this._disposable=R.NONE)}}class It extends z{constructor(e){super(),this._onDidChange=new p,this.onDidChange=this._onDidChange.event,this._value=null,this.addDisposables(this._onDidChange,De(e,t=>{const i=t.target.scrollWidth>t.target.clientWidth,n=t.target.scrollHeight>t.target.clientHeight;this._value={hasScrollX:i,hasScrollY:n},this._onDidChange.fire(this._value)}))}}function De(r,e){const t=new ResizeObserver(i=>{requestAnimationFrame(()=>{const n=i[0];e(n)})});return t.observe(r),{dispose:()=>{t.unobserve(r),t.disconnect()}}}const Q=(r,...e)=>{for(const t of e)r.classList.contains(t)&&r.classList.remove(t)},ee=(r,...e)=>{for(const t of e)r.classList.contains(t)||r.classList.add(t)},b=(r,e,t)=>{const i=r.classList.contains(e);t&&!i&&r.classList.add(e),!t&&i&&r.classList.remove(e)};function Se(r,e){for(;r;){if(r===e)return!0;r=r.parentNode}return!1}function Qe(r){return new Gt(r)}class Gt extends z{constructor(e){super(),this._onDidFocus=new p,this.onDidFocus=this._onDidFocus.event,this._onDidBlur=new p,this.onDidBlur=this._onDidBlur.event,this.addDisposables(this._onDidFocus,this._onDidBlur);let t=Se(document.activeElement,e),i=!1;const n=()=>{i=!1,t||(t=!0,this._onDidFocus.fire())},o=()=>{t&&(i=!0,window.setTimeout(()=>{i&&(i=!1,t=!1,this._onDidBlur.fire())},0))};this._refreshStateHandler=()=>{Se(document.activeElement,e)!==t&&(t?o():n())},this.addDisposables(A(e,"focus",n,!0)),this.addDisposables(A(e,"blur",o,!0))}refreshState(){this._refreshStateHandler()}}const et="dv-quasiPreventDefault";function Tt(r){r[et]=!0}function He(r){return r[et]}function Ot(r,e){const t=Array.from(e);for(const i of t){if(i.href){const o=r.createElement("link");o.href=i.href,o.type=i.type,o.rel="stylesheet",r.head.appendChild(o)}let n=[];try{i.cssRules&&(n=Array.from(i.cssRules).map(o=>o.cssText))}catch{}for(const o of n){const s=r.createElement("style");s.appendChild(r.createTextNode(o)),r.head.appendChild(s)}}}function Ee(r){const{left:e,top:t,width:i,height:n}=r.getBoundingClientRect();return{left:e+window.scrollX,top:t+window.scrollY,width:i,height:n}}function Mt(r){let e=r;for(;e?.parentNode;){if(e.parentNode===document)return!0;e.parentNode instanceof DocumentFragment?e=e.parentNode.host:e=e.parentNode}return!1}function Vt(r,e){r.setAttribute("data-testid",e)}function Lt(r){const e=[];function t(i){if(i.nodeType===Node.ELEMENT_NODE){r.includes(i.tagName)&&e.push(i),i.shadowRoot&&t(i.shadowRoot);for(const n of i.children)t(n)}}return t(document.documentElement),e}function _e(r=document){const e=Lt(["IFRAME","WEBVIEW"]),t=new WeakMap;for(const i of e)t.set(i,i.style.pointerEvents),i.style.pointerEvents="none";return{release:()=>{var i;for(const n of e)n.style.pointerEvents=(i=t.get(n))!==null&&i!==void 0?i:"auto";e.splice(0,e.length)}}}function Wt(r){function e(n){const o=[];for(let s=0;s<n.classList.length;s++)o.push(n.classList.item(s));return o}let t,i=r;for(;i!==null&&(t=e(i).find(n=>n.startsWith("dockview-theme-")),typeof t!="string");)i=i.parentElement;return t}class tt{constructor(e){this.element=e,this._classNames=[]}setClassNames(e){for(const t of this._classNames)b(this.element,t,!1);this._classNames=e.split(" ").filter(t=>t.trim().length>0);for(const t of this._classNames)b(this.element,t,!0)}}const it=100;function Rt(r,e){const t=Ee(r),i=Ee(e);return!(t.left<i.left||t.left+t.width>i.left+i.width||t.top<i.top||t.top+t.height>i.top+i.height)}function Nt(r){const e=new p;let t=r.screenX,i=r.screenY,n;const o=()=>{if(r.closed)return;const s=r.screenX,a=r.screenY;(s!==t||a!==i)&&(clearTimeout(n),n=setTimeout(()=>{e.fire()},it),t=s,i=a),requestAnimationFrame(o)};return o(),e}function Ht(r,e){let t;return new z(A(r,"resize",()=>{clearTimeout(t),t=setTimeout(()=>{e()},it)}))}function Ft(r,e,t={buffer:10}){const i=t.buffer,n=r.getBoundingClientRect(),o=e.getBoundingClientRect();let s=0,a=0;const d=n.left-o.left,l=n.top-o.top,h=n.bottom-o.bottom,c=n.right-o.right;d<i?s=i-d:c>i&&(s=-i-c),l<i?a=i-l:h>i&&(a=-h-i),(s!==0||a!==0)&&(r.style.transform=`translate(${s}px, ${a}px)`)}function Bt(r){let e=r;for(;e&&(e.style.zIndex==="auto"||e.style.zIndex==="");)e=e.parentElement;return e}function re(r){if(r.length===0)throw new Error("Invalid tail call");return[r.slice(0,r.length-1),r[r.length-1]]}function $t(r,e){if(r.length!==e.length)return!1;for(let t=0;t<r.length;t++)if(r[t]!==e[t])return!1;return!0}function ze(r,e){const t=r.indexOf(e);t>-1&&(r.splice(t,1),r.unshift(e))}function me(r,e){const t=r.indexOf(e);t>-1&&(r.splice(t,1),r.push(e))}function Ut(r,e){for(let t=0;t<r.length;t++){const i=r[t];if(e(i))return t}return-1}function Pe(r,e){const t=r.findIndex(i=>i===e);return t>-1?(r.splice(t,1),!0):!1}const E=(r,e,t)=>e>t?e:Math.min(t,Math.max(r,e)),nt=()=>{let r=1;return{next:()=>(r++).toString()}},Y=(r,e)=>{const t=[];if(typeof e!="number"&&(e=r,r=0),r<=e)for(let i=r;i<e;i++)t.push(i);else for(let i=r;i>e;i--)t.push(i);return t};class jt{set size(e){this._size=e}get size(){return this._size}get cachedVisibleSize(){return this._cachedVisibleSize}get visible(){return typeof this._cachedVisibleSize>"u"}get minimumSize(){return this.visible?this.view.minimumSize:0}get viewMinimumSize(){return this.view.minimumSize}get maximumSize(){return this.visible?this.view.maximumSize:0}get viewMaximumSize(){return this.view.maximumSize}get priority(){return this.view.priority}get snap(){return!!this.view.snap}set enabled(e){this.container.style.pointerEvents=e?"":"none"}constructor(e,t,i,n){this.container=e,this.view=t,this.disposable=n,this._cachedVisibleSize=void 0,typeof i=="number"?(this._size=i,this._cachedVisibleSize=void 0,e.classList.add("visible")):(this._size=0,this._cachedVisibleSize=i.cachedVisibleSize)}setVisible(e,t){var i;e!==this.visible&&(e?(this.size=E((i=this._cachedVisibleSize)!==null&&i!==void 0?i:0,this.viewMinimumSize,this.viewMaximumSize),this._cachedVisibleSize=void 0):(this._cachedVisibleSize=typeof t=="number"?t:this.size,this.size=0),this.container.classList.toggle("visible",e),this.view.setVisible&&this.view.setVisible(e))}dispose(){return this.disposable.dispose(),this.view}}var C;(function(r){r.HORIZONTAL="HORIZONTAL",r.VERTICAL="VERTICAL"})(C||(C={}));var j;(function(r){r[r.MAXIMUM=0]="MAXIMUM",r[r.MINIMUM=1]="MINIMUM",r[r.DISABLED=2]="DISABLED",r[r.ENABLED=3]="ENABLED"})(j||(j={}));var W;(function(r){r.Low="low",r.High="high",r.Normal="normal"})(W||(W={}));var K;(function(r){r.Distribute={type:"distribute"};function e(i){return{type:"split",index:i}}r.Split=e;function t(i){return{type:"invisible",cachedVisibleSize:i}}r.Invisible=t})(K||(K={}));class Fe{get contentSize(){return this._contentSize}get size(){return this._size}set size(e){this._size=e}get orthogonalSize(){return this._orthogonalSize}set orthogonalSize(e){this._orthogonalSize=e}get length(){return this.viewItems.length}get proportions(){return this._proportions?[...this._proportions]:void 0}get orientation(){return this._orientation}set orientation(e){this._orientation=e;const t=this.size;this.size=this.orthogonalSize,this.orthogonalSize=t,Q(this.element,"dv-horizontal","dv-vertical"),this.element.classList.add(this.orientation==C.HORIZONTAL?"dv-horizontal":"dv-vertical")}get minimumSize(){return this.viewItems.reduce((e,t)=>e+t.minimumSize,0)}get maximumSize(){return this.length===0?Number.POSITIVE_INFINITY:this.viewItems.reduce((e,t)=>e+t.maximumSize,0)}get startSnappingEnabled(){return this._startSnappingEnabled}set startSnappingEnabled(e){this._startSnappingEnabled!==e&&(this._startSnappingEnabled=e,this.updateSashEnablement())}get endSnappingEnabled(){return this._endSnappingEnabled}set endSnappingEnabled(e){this._endSnappingEnabled!==e&&(this._endSnappingEnabled=e,this.updateSashEnablement())}get disabled(){return this._disabled}set disabled(e){this._disabled=e,b(this.element,"dv-splitview-disabled",e)}get margin(){return this._margin}set margin(e){this._margin=e,b(this.element,"dv-splitview-has-margin",e!==0)}constructor(e,t){var i,n;this.container=e,this.viewItems=[],this.sashes=[],this._size=0,this._orthogonalSize=0,this._contentSize=0,this._proportions=void 0,this._startSnappingEnabled=!0,this._endSnappingEnabled=!0,this._disabled=!1,this._margin=0,this._onDidSashEnd=new p,this.onDidSashEnd=this._onDidSashEnd.event,this._onDidAddView=new p,this.onDidAddView=this._onDidAddView.event,this._onDidRemoveView=new p,this.onDidRemoveView=this._onDidRemoveView.event,this.resize=(o,s,a=this.viewItems.map(x=>x.size),d,l,h=Number.NEGATIVE_INFINITY,c=Number.POSITIVE_INFINITY,v,m)=>{if(o<0||o>this.viewItems.length)return 0;const x=Y(o,-1),u=Y(o+1,this.viewItems.length);if(l)for(const g of l)ze(x,g),ze(u,g);if(d)for(const g of d)me(x,g),me(u,g);const f=x.map(g=>this.viewItems[g]),w=x.map(g=>a[g]),y=u.map(g=>this.viewItems[g]),S=u.map(g=>a[g]),_=x.reduce((g,D)=>g+this.viewItems[D].minimumSize-a[D],0),M=x.reduce((g,D)=>g+this.viewItems[D].maximumSize-a[D],0),P=u.length===0?Number.POSITIVE_INFINITY:u.reduce((g,D)=>g+a[D]-this.viewItems[D].minimumSize,0),k=u.length===0?Number.NEGATIVE_INFINITY:u.reduce((g,D)=>g+a[D]-this.viewItems[D].maximumSize,0),I=Math.max(_,k),N=Math.min(P,M);let G=!1;if(v){const g=this.viewItems[v.index],D=s>=v.limitDelta;G=D!==g.visible,g.setVisible(D,v.size)}if(!G&&m){const g=this.viewItems[m.index],D=s<m.limitDelta;G=D!==g.visible,g.setVisible(D,m.size)}if(G)return this.resize(o,s,a,d,l,h,c);const $=E(s,I,N);let Z=0,V=$;for(let g=0;g<f.length;g++){const D=f[g],L=E(w[g]+V,D.minimumSize,D.maximumSize),ve=L-w[g];Z+=ve,V-=ve,D.size=L}let T=Z;for(let g=0;g<y.length;g++){const D=y[g],L=E(S[g]-T,D.minimumSize,D.maximumSize),ve=L-S[g];T+=ve,D.size=L}return s},this._orientation=(i=t.orientation)!==null&&i!==void 0?i:C.VERTICAL,this.element=this.createContainer(),this.margin=(n=t.margin)!==null&&n!==void 0?n:0,this.proportionalLayout=t.proportionalLayout===void 0?!0:!!t.proportionalLayout,this.viewContainer=this.createViewContainer(),this.sashContainer=this.createSashContainer(),this.element.appendChild(this.sashContainer),this.element.appendChild(this.viewContainer),this.container.appendChild(this.element),this.style(t.styles),t.descriptor&&(this._size=t.descriptor.size,t.descriptor.views.forEach((o,s)=>{const a=o.visible===void 0||o.visible?o.size:{type:"invisible",cachedVisibleSize:o.size},d=o.view;this.addView(d,a,s,!0)}),this._contentSize=this.viewItems.reduce((o,s)=>o+s.size,0),this.saveProportions())}style(e){e?.separatorBorder==="transparent"?(Q(this.element,"dv-separator-border"),this.element.style.removeProperty("--dv-separator-border")):(ee(this.element,"dv-separator-border"),e?.separatorBorder&&this.element.style.setProperty("--dv-separator-border",e.separatorBorder))}isViewVisible(e){if(e<0||e>=this.viewItems.length)throw new Error("Index out of bounds");return this.viewItems[e].visible}setViewVisible(e,t){if(e<0||e>=this.viewItems.length)throw new Error("Index out of bounds");const i=this.viewItems[e];i.setVisible(t,i.size),this.distributeEmptySpace(e),this.layoutViews(),this.saveProportions()}getViewSize(e){return e<0||e>=this.viewItems.length?-1:this.viewItems[e].size}resizeView(e,t){if(e<0||e>=this.viewItems.length)return;const i=Y(this.viewItems.length).filter(a=>a!==e),n=[...i.filter(a=>this.viewItems[a].priority===W.Low),e],o=i.filter(a=>this.viewItems[a].priority===W.High),s=this.viewItems[e];t=Math.round(t),t=E(t,s.minimumSize,Math.min(s.maximumSize,this._size)),s.size=t,this.relayout(n,o)}getViews(){return this.viewItems.map(e=>e.view)}onDidChange(e,t){const i=this.viewItems.indexOf(e);if(i<0||i>=this.viewItems.length)return;t=typeof t=="number"?t:e.size,t=E(t,e.minimumSize,e.maximumSize),e.size=t;const n=Y(this.viewItems.length).filter(a=>a!==i),o=[...n.filter(a=>this.viewItems[a].priority===W.Low),i],s=n.filter(a=>this.viewItems[a].priority===W.High);this.relayout([...o,i],s)}addView(e,t={type:"distribute"},i=this.viewItems.length,n){const o=document.createElement("div");o.className="dv-view",o.appendChild(e.element);let s;typeof t=="number"?s=t:t.type==="split"?s=this.getViewSize(t.index)/2:t.type==="invisible"?s={cachedVisibleSize:t.cachedVisibleSize}:s=e.minimumSize;const a=e.onDidChange(l=>this.onDidChange(d,l.size)),d=new jt(o,e,s,{dispose:()=>{a.dispose(),this.viewContainer.removeChild(o)}});if(i===this.viewItems.length?this.viewContainer.appendChild(o):this.viewContainer.insertBefore(o,this.viewContainer.children.item(i)),this.viewItems.splice(i,0,d),this.viewItems.length>1){const l=document.createElement("div");l.className="dv-sash";const h=v=>{for(const g of this.viewItems)g.enabled=!1;const m=_e(),x=this._orientation===C.HORIZONTAL?v.clientX:v.clientY,u=Ut(this.sashes,g=>g.container===l),f=this.viewItems.map(g=>g.size);let w,y;const S=Y(u,-1),_=Y(u+1,this.viewItems.length),M=S.reduce((g,D)=>g+(this.viewItems[D].minimumSize-f[D]),0),P=S.reduce((g,D)=>g+(this.viewItems[D].viewMaximumSize-f[D]),0),k=_.length===0?Number.POSITIVE_INFINITY:_.reduce((g,D)=>g+(f[D]-this.viewItems[D].minimumSize),0),I=_.length===0?Number.NEGATIVE_INFINITY:_.reduce((g,D)=>g+(f[D]-this.viewItems[D].viewMaximumSize),0),N=Math.max(M,I),G=Math.min(k,P),$=this.findFirstSnapIndex(S),Z=this.findFirstSnapIndex(_);if(typeof $=="number"){const g=this.viewItems[$],D=Math.floor(g.viewMinimumSize/2);w={index:$,limitDelta:g.visible?N-D:N+D,size:g.size}}if(typeof Z=="number"){const g=this.viewItems[Z],D=Math.floor(g.viewMinimumSize/2);y={index:Z,limitDelta:g.visible?G+D:G-D,size:g.size}}const V=g=>{const L=(this._orientation===C.HORIZONTAL?g.clientX:g.clientY)-x;this.resize(u,L,f,void 0,void 0,N,G,w,y),this.distributeEmptySpace(),this.layoutViews()},T=()=>{for(const g of this.viewItems)g.enabled=!0;m.release(),this.saveProportions(),document.removeEventListener("pointermove",V),document.removeEventListener("pointerup",T),document.removeEventListener("pointercancel",T),document.removeEventListener("contextmenu",T),this._onDidSashEnd.fire(void 0)};document.addEventListener("pointermove",V),document.addEventListener("pointerup",T),document.addEventListener("pointercancel",T),document.addEventListener("contextmenu",T)};l.addEventListener("pointerdown",h);const c={container:l,disposable:()=>{l.removeEventListener("pointerdown",h),this.sashContainer.removeChild(l)}};this.sashContainer.appendChild(l),this.sashes.push(c)}n||this.relayout([i]),!n&&typeof t!="number"&&t.type==="distribute"&&this.distributeViewSizes(),this._onDidAddView.fire(e)}distributeViewSizes(){const e=[];let t=0;for(const a of this.viewItems)a.maximumSize-a.minimumSize>0&&(e.push(a),t+=a.size);const i=Math.floor(t/e.length);for(const a of e)a.size=E(i,a.minimumSize,a.maximumSize);const n=Y(this.viewItems.length),o=n.filter(a=>this.viewItems[a].priority===W.Low),s=n.filter(a=>this.viewItems[a].priority===W.High);this.relayout(o,s)}removeView(e,t,i=!1){const n=this.viewItems.splice(e,1)[0];if(n.dispose(),this.viewItems.length>=1){const o=Math.max(e-1,0);this.sashes.splice(o,1)[0].disposable()}return i||this.relayout(),t&&t.type==="distribute"&&this.distributeViewSizes(),this._onDidRemoveView.fire(n.view),n.view}getViewCachedVisibleSize(e){if(e<0||e>=this.viewItems.length)throw new Error("Index out of bounds");return this.viewItems[e].cachedVisibleSize}moveView(e,t){const i=this.getViewCachedVisibleSize(e),n=typeof i>"u"?this.getViewSize(e):K.Invisible(i),o=this.removeView(e,void 0,!0);this.addView(o,n,t)}layout(e,t){const i=Math.max(this.size,this._contentSize);if(this.size=e,this.orthogonalSize=t,this.proportions){let n=0;for(let o=0;o<this.viewItems.length;o++){const s=this.viewItems[o],a=this.proportions[o];typeof a=="number"?n+=a:e-=s.size}for(let o=0;o<this.viewItems.length;o++){const s=this.viewItems[o],a=this.proportions[o];typeof a=="number"&&n>0&&(s.size=E(Math.round(a*e/n),s.minimumSize,s.maximumSize))}}else{const n=Y(this.viewItems.length),o=n.filter(a=>this.viewItems[a].priority===W.Low),s=n.filter(a=>this.viewItems[a].priority===W.High);this.resize(this.viewItems.length-1,e-i,void 0,o,s)}this.distributeEmptySpace(),this.layoutViews()}relayout(e,t){const i=this.viewItems.reduce((n,o)=>n+o.size,0);this.resize(this.viewItems.length-1,this._size-i,void 0,e,t),this.distributeEmptySpace(),this.layoutViews(),this.saveProportions()}distributeEmptySpace(e){const t=this.viewItems.reduce((a,d)=>a+d.size,0);let i=this.size-t;const n=Y(this.viewItems.length-1,-1),o=n.filter(a=>this.viewItems[a].priority===W.Low),s=n.filter(a=>this.viewItems[a].priority===W.High);for(const a of s)ze(n,a);for(const a of o)me(n,a);typeof e=="number"&&me(n,e);for(let a=0;i!==0&&a<n.length;a++){const d=this.viewItems[n[a]],l=E(d.size+i,d.minimumSize,d.maximumSize),h=l-d.size;i-=h,d.size=l}}saveProportions(){this.proportionalLayout&&this._contentSize>0&&(this._proportions=this.viewItems.map(e=>e.visible?e.size/this._contentSize:void 0))}layoutViews(){if(this._contentSize=this.viewItems.reduce((d,l)=>d+l.size,0),this.updateSashEnablement(),this.viewItems.length===0)return;const e=this.viewItems.filter(d=>d.visible),t=Math.max(0,e.length-1),i=this.margin*t/Math.max(1,e.length);let n=0;const o=[],s=4,a=this.viewItems.reduce((d,l,h)=>{const c=l.visible?1:0;return h===0?d.push(c):d.push(d[h-1]+c),d},[]);this.viewItems.forEach((d,l)=>{n+=this.viewItems[l].size,o.push(n);const h=d.visible?d.size-i:0,c=Math.max(0,a[l]-1),v=l===0||c===0?0:o[l-1]+c/t*i;if(l<this.viewItems.length-1){const m=d.visible?v+h-s/2+this.margin/2:v;this._orientation===C.HORIZONTAL&&(this.sashes[l].container.style.left=`${m}px`,this.sashes[l].container.style.top="0px"),this._orientation===C.VERTICAL&&(this.sashes[l].container.style.left="0px",this.sashes[l].container.style.top=`${m}px`)}this._orientation===C.HORIZONTAL&&(d.container.style.width=`${h}px`,d.container.style.left=`${v}px`,d.container.style.top="",d.container.style.height=""),this._orientation===C.VERTICAL&&(d.container.style.height=`${h}px`,d.container.style.top=`${v}px`,d.container.style.width="",d.container.style.left=""),d.view.layout(d.size-i,this._orthogonalSize)})}findFirstSnapIndex(e){for(const t of e){const i=this.viewItems[t];if(i.visible&&i.snap)return t}for(const t of e){const i=this.viewItems[t];if(i.visible&&i.maximumSize-i.minimumSize>0)return;if(!i.visible&&i.snap)return t}}updateSashEnablement(){let e=!1;const t=this.viewItems.map(d=>e=d.size-d.minimumSize>0||e);e=!1;const i=this.viewItems.map(d=>e=d.maximumSize-d.size>0||e),n=[...this.viewItems].reverse();e=!1;const o=n.map(d=>e=d.size-d.minimumSize>0||e).reverse();e=!1;const s=n.map(d=>e=d.maximumSize-d.size>0||e).reverse();let a=0;for(let d=0;d<this.sashes.length;d++){const l=this.sashes[d],h=this.viewItems[d];a+=h.size;const c=!(t[d]&&s[d+1]),v=!(i[d]&&o[d+1]);if(c&&v){const m=Y(d,-1),x=Y(d+1,this.viewItems.length),u=this.findFirstSnapIndex(m),f=this.findFirstSnapIndex(x),w=typeof u=="number"&&!this.viewItems[u].visible,y=typeof f=="number"&&!this.viewItems[f].visible;w&&o[d]&&(a>0||this.startSnappingEnabled)?this.updateSash(l,j.MINIMUM):y&&t[d]&&(a<this._contentSize||this.endSnappingEnabled)?this.updateSash(l,j.MAXIMUM):this.updateSash(l,j.DISABLED)}else c&&!v?this.updateSash(l,j.MINIMUM):!c&&v?this.updateSash(l,j.MAXIMUM):this.updateSash(l,j.ENABLED)}}updateSash(e,t){b(e.container,"dv-disabled",t===j.DISABLED),b(e.container,"dv-enabled",t===j.ENABLED),b(e.container,"dv-maximum",t===j.MAXIMUM),b(e.container,"dv-minimum",t===j.MINIMUM)}createViewContainer(){const e=document.createElement("div");return e.className="dv-view-container",e}createSashContainer(){const e=document.createElement("div");return e.className="dv-sash-container",e}createContainer(){const e=document.createElement("div"),t=this._orientation===C.HORIZONTAL?"dv-horizontal":"dv-vertical";return e.className=`dv-split-view-container ${t}`,e}dispose(){this._onDidSashEnd.dispose(),this._onDidAddView.dispose(),this._onDidRemoveView.dispose();for(let e=0;e<this.element.children.length;e++)if(this.element.children.item(e)===this.element){this.element.removeChild(this.element);break}for(const e of this.viewItems)e.dispose();this.element.remove()}}class H{get minimumWidth(){return this.view.minimumWidth}get maximumWidth(){return this.view.maximumWidth}get minimumHeight(){return this.view.minimumHeight}get maximumHeight(){return this.view.maximumHeight}get priority(){return this.view.priority}get snap(){return this.view.snap}get minimumSize(){return this.orientation===C.HORIZONTAL?this.minimumHeight:this.minimumWidth}get maximumSize(){return this.orientation===C.HORIZONTAL?this.maximumHeight:this.maximumWidth}get minimumOrthogonalSize(){return this.orientation===C.HORIZONTAL?this.minimumWidth:this.minimumHeight}get maximumOrthogonalSize(){return this.orientation===C.HORIZONTAL?this.maximumWidth:this.maximumHeight}get orthogonalSize(){return this._orthogonalSize}get size(){return this._size}get element(){return this.view.element}get width(){return this.orientation===C.HORIZONTAL?this.orthogonalSize:this.size}get height(){return this.orientation===C.HORIZONTAL?this.size:this.orthogonalSize}constructor(e,t,i,n=0){this.view=e,this.orientation=t,this._onDidChange=new p,this.onDidChange=this._onDidChange.event,this._orthogonalSize=i,this._size=n,this._disposable=this.view.onDidChange(o=>{o?this._onDidChange.fire({size:this.orientation===C.VERTICAL?o.width:o.height,orthogonalSize:this.orientation===C.VERTICAL?o.height:o.width}):this._onDidChange.fire({})})}setVisible(e){this.view.setVisible&&this.view.setVisible(e)}layout(e,t){this._size=e,this._orthogonalSize=t,this.view.layout(this.width,this.height)}dispose(){this._onDidChange.dispose(),this._disposable.dispose()}}class O extends z{get width(){return this.orientation===C.HORIZONTAL?this.size:this.orthogonalSize}get height(){return this.orientation===C.HORIZONTAL?this.orthogonalSize:this.size}get minimumSize(){return this.children.length===0?0:Math.max(...this.children.map((e,t)=>this.splitview.isViewVisible(t)?e.minimumOrthogonalSize:0))}get maximumSize(){return Math.min(...this.children.map((e,t)=>this.splitview.isViewVisible(t)?e.maximumOrthogonalSize:Number.POSITIVE_INFINITY))}get minimumOrthogonalSize(){return this.splitview.minimumSize}get maximumOrthogonalSize(){return this.splitview.maximumSize}get orthogonalSize(){return this._orthogonalSize}get size(){return this._size}get minimumWidth(){return this.orientation===C.HORIZONTAL?this.minimumOrthogonalSize:this.minimumSize}get minimumHeight(){return this.orientation===C.HORIZONTAL?this.minimumSize:this.minimumOrthogonalSize}get maximumWidth(){return this.orientation===C.HORIZONTAL?this.maximumOrthogonalSize:this.maximumSize}get maximumHeight(){return this.orientation===C.HORIZONTAL?this.maximumSize:this.maximumOrthogonalSize}get priority(){if(this.children.length===0)return W.Normal;const e=this.children.map(t=>typeof t.priority>"u"?W.Normal:t.priority);return e.some(t=>t===W.High)?W.High:e.some(t=>t===W.Low)?W.Low:W.Normal}get disabled(){return this.splitview.disabled}set disabled(e){this.splitview.disabled=e}get margin(){return this.splitview.margin}set margin(e){this.splitview.margin=e,this.children.forEach(t=>{t instanceof O&&(t.margin=e)})}constructor(e,t,i,n,o,s,a,d){if(super(),this.orientation=e,this.proportionalLayout=t,this.styles=i,this._childrenDisposable=R.NONE,this.children=[],this._onDidChange=new p,this.onDidChange=this._onDidChange.event,this._onDidVisibilityChange=new p,this.onDidVisibilityChange=this._onDidVisibilityChange.event,this._orthogonalSize=o,this._size=n,this.element=document.createElement("div"),this.element.className="dv-branch-node",!d)this.splitview=new Fe(this.element,{orientation:this.orientation,proportionalLayout:t,styles:i,margin:a}),this.splitview.layout(this.size,this.orthogonalSize);else{const l={views:d.map(h=>({view:h.node,size:h.node.size,visible:h.node instanceof H&&h.visible!==void 0?h.visible:!0})),size:this.orthogonalSize};this.children=d.map(h=>h.node),this.splitview=new Fe(this.element,{orientation:this.orientation,descriptor:l,proportionalLayout:t,styles:i,margin:a})}this.disabled=s,this.addDisposables(this._onDidChange,this._onDidVisibilityChange,this.splitview.onDidSashEnd(()=>{this._onDidChange.fire({})})),this.setupChildrenEvents()}setVisible(e){}isChildVisible(e){if(e<0||e>=this.children.length)throw new Error("Invalid index");return this.splitview.isViewVisible(e)}setChildVisible(e,t){if(e<0||e>=this.children.length)throw new Error("Invalid index");if(this.splitview.isViewVisible(e)===t)return;const i=this.splitview.contentSize===0;this.splitview.setViewVisible(e,t);const n=this.splitview.contentSize===0;(t&&i||!t&&n)&&this._onDidVisibilityChange.fire({visible:t})}moveChild(e,t){if(e===t)return;if(e<0||e>=this.children.length)throw new Error("Invalid from index");e<t&&t--,this.splitview.moveView(e,t);const i=this._removeChild(e);this._addChild(i,t)}getChildSize(e){if(e<0||e>=this.children.length)throw new Error("Invalid index");return this.splitview.getViewSize(e)}resizeChild(e,t){if(e<0||e>=this.children.length)throw new Error("Invalid index");this.splitview.resizeView(e,t)}layout(e,t){this._size=t,this._orthogonalSize=e,this.splitview.layout(t,e)}addChild(e,t,i,n){if(i<0||i>this.children.length)throw new Error("Invalid index");this.splitview.addView(e,t,i,n),this._addChild(e,i)}getChildCachedVisibleSize(e){if(e<0||e>=this.children.length)throw new Error("Invalid index");return this.splitview.getViewCachedVisibleSize(e)}removeChild(e,t){if(e<0||e>=this.children.length)throw new Error("Invalid index");return this.splitview.removeView(e,t),this._removeChild(e)}_addChild(e,t){this.children.splice(t,0,e),this.setupChildrenEvents()}_removeChild(e){const[t]=this.children.splice(e,1);return this.setupChildrenEvents(),t}setupChildrenEvents(){this._childrenDisposable.dispose(),this._childrenDisposable=new z(ae.any(...this.children.map(e=>e.onDidChange))(e=>{this._onDidChange.fire({size:e.orthogonalSize})}),...this.children.map((e,t)=>e instanceof O?e.onDidVisibilityChange(({visible:i})=>{this.setChildVisible(t,i)}):R.NONE))}dispose(){this._childrenDisposable.dispose(),this.splitview.dispose(),this.children.forEach(e=>e.dispose()),super.dispose()}}function Ie(r,e){if(r instanceof H)return r;if(r instanceof O)return Ie(r.children[e?r.children.length-1:0],e);throw new Error("invalid node")}function ot(r,e,t){if(r instanceof O){const i=new O(r.orientation,r.proportionalLayout,r.styles,e,t,r.disabled,r.margin);for(let n=r.children.length-1;n>=0;n--){const o=r.children[n];i.addChild(ot(o,o.size,o.orthogonalSize),o.size,0,!0)}return i}else return new H(r.view,r.orientation,t)}function Ge(r,e,t){if(r instanceof O){const i=new O(J(r.orientation),r.proportionalLayout,r.styles,e,t,r.disabled,r.margin);let n=0;for(let o=r.children.length-1;o>=0;o--){const s=r.children[o],a=s instanceof O?s.orthogonalSize:s.size;let d=r.size===0?0:Math.round(e*a/r.size);n+=d,o===0&&(d+=e-n),i.addChild(Ge(s,t,d),d,0,!0)}return i}else return new H(r.view,J(r.orientation),t)}function Zt(r){const e=r.parentElement;if(!e)throw new Error("Invalid grid element");let t=e.firstElementChild,i=0;for(;t!==r&&t!==e.lastElementChild&&t;)t=t.nextElementSibling,i++;return i}function F(r){const e=r.parentElement;if(!e)throw new Error("Invalid grid element");if(/\bdv-grid-view\b/.test(e.className))return[];const t=Zt(e),i=e.parentElement.parentElement.parentElement;return[...F(i),t]}function le(r,e,t){const i=Xt(r,e),n=Yt(t);if(i===n){const[o,s]=re(e);let a=s;return(t==="right"||t==="bottom")&&(a+=1),[...o,a]}else{const o=t==="right"||t==="bottom"?1:0;return[...e,o]}}function Yt(r){return r==="top"||r==="bottom"?C.VERTICAL:C.HORIZONTAL}function Xt(r,e){return e.length%2===0?J(r):r}const J=r=>r===C.HORIZONTAL?C.VERTICAL:C.HORIZONTAL;function Jt(r){return!!r.children}const Te=(r,e)=>{const t=e===C.VERTICAL?r.box.width:r.box.height;return Jt(r)?{type:"branch",data:r.children.map(i=>Te(i,J(e))),size:t}:typeof r.cachedVisibleSize=="number"?{type:"leaf",data:r.view.toJSON(),size:r.cachedVisibleSize,visible:!1}:{type:"leaf",data:r.view.toJSON(),size:t}};class qt{get length(){return this._root?this._root.children.length:0}get orientation(){return this.root.orientation}set orientation(e){if(this.root.orientation===e)return;const{size:t,orthogonalSize:i}=this.root;this.root=Ge(this.root,i,t),this.root.layout(t,i)}get width(){return this.root.width}get height(){return this.root.height}get minimumWidth(){return this.root.minimumWidth}get minimumHeight(){return this.root.minimumHeight}get maximumWidth(){return this.root.maximumHeight}get maximumHeight(){return this.root.maximumHeight}get locked(){return this._locked}set locked(e){this._locked=e;const t=[this.root];for(;t.length>0;){const i=t.pop();i instanceof O&&(i.disabled=e,t.push(...i.children))}}get margin(){return this._margin}set margin(e){this._margin=e,this.root.margin=e}maximizedView(){var e;return(e=this._maximizedNode)===null||e===void 0?void 0:e.leaf.view}hasMaximizedView(){return this._maximizedNode!==void 0}maximizeView(e){var t;const i=F(e.element),[n,o]=this.getNode(i);if(!(o instanceof H)||((t=this._maximizedNode)===null||t===void 0?void 0:t.leaf)===o)return;this.hasMaximizedView()&&this.exitMaximizedView(),Te(this.getView(),this.orientation);const s=[];function a(d,l){for(let h=0;h<d.children.length;h++){const c=d.children[h];c instanceof H?c!==l&&(d.isChildVisible(h)?d.setChildVisible(h,!1):s.push(c)):a(c,l)}}a(this.root,o),this._maximizedNode={leaf:o,hiddenOnMaximize:s},this._onDidMaximizedNodeChange.fire({view:o.view,isMaximized:!0})}exitMaximizedView(){if(!this._maximizedNode)return;const e=this._maximizedNode.hiddenOnMaximize;function t(n){for(let o=n.children.length-1;o>=0;o--){const s=n.children[o];s instanceof H?e.includes(s)||n.setChildVisible(o,!0):t(s)}}t(this.root);const i=this._maximizedNode.leaf;this._maximizedNode=void 0,this._onDidMaximizedNodeChange.fire({view:i.view,isMaximized:!1})}serialize(){const e=this.maximizedView();let t;e&&(t=F(e.element)),this.hasMaximizedView()&&this.exitMaximizedView();const n={root:Te(this.getView(),this.orientation),width:this.width,height:this.height,orientation:this.orientation};return t&&(n.maximizedNode={location:t}),e&&this.maximizeView(e),n}dispose(){this.disposable.dispose(),this._onDidChange.dispose(),this._onDidMaximizedNodeChange.dispose(),this._onDidViewVisibilityChange.dispose(),this.root.dispose(),this._maximizedNode=void 0,this.element.remove()}clear(){const e=this.root.orientation;this.root=new O(e,this.proportionalLayout,this.styles,this.root.size,this.root.orthogonalSize,this.locked,this.margin)}deserialize(e,t){const i=e.orientation,n=i===C.VERTICAL?e.height:e.width;if(this._deserialize(e.root,i,t,n),this.layout(e.width,e.height),e.maximizedNode){const o=e.maximizedNode.location,[s,a]=this.getNode(o);if(!(a instanceof H))return;this.maximizeView(a.view)}}_deserialize(e,t,i,n){this.root=this._deserializeNode(e,t,i,n)}_deserializeNode(e,t,i,n){var o;let s;if(e.type==="branch"){const d=e.data.map(l=>({node:this._deserializeNode(l,J(t),i,e.size),visible:l.visible}));s=new O(t,this.proportionalLayout,this.styles,e.size,n,this.locked,this.margin,d)}else{const a=i.fromJSON(e);typeof e.visible=="boolean"&&((o=a.setVisible)===null||o===void 0||o.call(a,e.visible)),s=new H(a,t,n,e.size)}return s}get root(){return this._root}set root(e){const t=this._root;t&&(t.dispose(),this._maximizedNode=void 0,this.element.removeChild(t.element)),this._root=e,this.element.appendChild(this._root.element),this.disposable.value=this._root.onDidChange(i=>{this._onDidChange.fire(i)})}normalize(){if(!this._root||this._root.children.length!==1)return;const e=this.root,t=e.children[0];if(t instanceof H)return;e.element.remove();const i=e.removeChild(0);e.dispose(),i.dispose(),this._root=ot(t,t.size,t.orthogonalSize),this.element.appendChild(this._root.element),this.disposable.value=this._root.onDidChange(n=>{this._onDidChange.fire(n)})}insertOrthogonalSplitviewAtRoot(){if(!this._root)return;const e=this.root;if(e.element.remove(),this._root=new O(J(e.orientation),this.proportionalLayout,this.styles,this.root.orthogonalSize,this.root.size,this.locked,this.margin),e.children.length!==0)if(e.children.length===1){const t=e.children[0];e.removeChild(0).dispose(),e.dispose(),this._root.addChild(Ge(t,t.orthogonalSize,t.size),K.Distribute,0)}else this._root.addChild(e,K.Distribute,0);this.element.appendChild(this._root.element),this.disposable.value=this._root.onDidChange(t=>{this._onDidChange.fire(t)})}next(e){return this.progmaticSelect(e)}previous(e){return this.progmaticSelect(e,!0)}getView(e){const t=e?this.getNode(e)[1]:this.root;return this._getViews(t,this.orientation)}_getViews(e,t,i){const n={height:e.height,width:e.width};if(e instanceof H)return{box:n,view:e.view,cachedVisibleSize:i};const o=[];for(let s=0;s<e.children.length;s++){const a=e.children[s],d=e.getChildCachedVisibleSize(s);o.push(this._getViews(a,J(t),d))}return{box:n,children:o}}progmaticSelect(e,t=!1){const[i,n]=this.getNode(e);if(!(n instanceof H))throw new Error("invalid location");for(let o=i.length-1;o>-1;o--){const s=i[o],a=e[o]||0;if(t?a-1>-1:a+1<s.children.length)return Ie(s.children[t?a-1:a+1],t)}return Ie(this.root,t)}constructor(e,t,i,n,o){this.proportionalLayout=e,this.styles=t,this._locked=!1,this._margin=0,this._maximizedNode=void 0,this.disposable=new U,this._onDidChange=new p,this.onDidChange=this._onDidChange.event,this._onDidViewVisibilityChange=new p,this.onDidViewVisibilityChange=this._onDidViewVisibilityChange.event,this._onDidMaximizedNodeChange=new p,this.onDidMaximizedNodeChange=this._onDidMaximizedNodeChange.event,this.element=document.createElement("div"),this.element.className="dv-grid-view",this._locked=n??!1,this._margin=o??0,this.root=new O(i,e,t,0,0,this.locked,this.margin)}isViewVisible(e){const[t,i]=re(e),[,n]=this.getNode(t);if(!(n instanceof O))throw new Error("Invalid from location");return n.isChildVisible(i)}setViewVisible(e,t){this.hasMaximizedView()&&this.exitMaximizedView();const[i,n]=re(e),[,o]=this.getNode(i);if(!(o instanceof O))throw new Error("Invalid from location");this._onDidViewVisibilityChange.fire(),o.setChildVisible(n,t)}moveView(e,t,i){this.hasMaximizedView()&&this.exitMaximizedView();const[,n]=this.getNode(e);if(!(n instanceof O))throw new Error("Invalid location");n.moveChild(t,i)}addView(e,t,i){this.hasMaximizedView()&&this.exitMaximizedView();const[n,o]=re(i),[s,a]=this.getNode(n);if(a instanceof O){const d=new H(e,J(a.orientation),a.orthogonalSize);a.addChild(d,t,o)}else{const[d,...l]=[...s].reverse(),[h,...c]=[...n].reverse();let v=0;const m=d.getChildCachedVisibleSize(h);typeof m=="number"&&(v=K.Invisible(m)),d.removeChild(h).dispose();const u=new O(a.orientation,this.proportionalLayout,this.styles,a.size,a.orthogonalSize,this.locked,this.margin);d.addChild(u,a.size,h);const f=new H(a.view,d.orientation,a.size);u.addChild(f,v,0),typeof t!="number"&&t.type==="split"&&(t={type:"split",index:0});const w=new H(e,d.orientation,a.size);u.addChild(w,t,o)}}remove(e,t){const i=F(e.element);return this.removeView(i,t)}removeView(e,t){this.hasMaximizedView()&&this.exitMaximizedView();const[i,n]=re(e),[o,s]=this.getNode(i);if(!(s instanceof O))throw new Error("Invalid location");const a=s.children[n];if(!(a instanceof H))throw new Error("Invalid location");if(s.removeChild(n,t),a.dispose(),s.children.length!==1)return a.view;const d=s.children[0];if(o.length===0)return d instanceof H||(s.removeChild(0,t),this.root=d),a.view;const[l,...h]=[...o].reverse(),[c,...v]=[...i].reverse(),m=s.isChildVisible(0);s.removeChild(0,t);const x=l.children.map((u,f)=>l.getChildSize(f));if(l.removeChild(c,t).dispose(),d instanceof O){x.splice(c,1,...d.children.map(u=>u.size));for(let u=0;u<d.children.length;u++){const f=d.children[u];l.addChild(f,f.size,c+u)}for(;d.children.length>0;)d.removeChild(0)}else{const u=new H(d.view,J(d.orientation),d.size),f=m?d.orthogonalSize:K.Invisible(d.orthogonalSize);l.addChild(u,f,c)}d.dispose();for(let u=0;u<x.length;u++)l.resizeChild(u,x[u]);return a.view}layout(e,t){const[i,n]=this.root.orientation===C.HORIZONTAL?[t,e]:[e,t];this.root.layout(i,n)}getNode(e,t=this.root,i=[]){if(e.length===0)return[i,t];if(!(t instanceof O))throw new Error("Invalid location");const[n,...o]=e;if(n<0||n>=t.children.length)throw new Error("Invalid location");const s=t.children[n];return i.push(t),this.getNode(o,s,i)}}class Kt extends z{get element(){return this._element}get disableResizing(){return this._disableResizing}set disableResizing(e){this._disableResizing=e}constructor(e,t=!1){super(),this._disableResizing=t,this._element=e,this.addDisposables(De(this._element,i=>{if(this.isDisposed||this.disableResizing||!this._element.offsetParent||!Mt(this._element))return;const{width:n,height:o}=i.contentRect;this.layout(n,o)}))}}const Qt=nt();function Be(r){switch(r){case"left":return"left";case"right":return"right";case"above":return"top";case"below":return"bottom";default:return"center"}}class ei extends Kt{get id(){return this._id}get size(){return this._groups.size}get groups(){return Array.from(this._groups.values()).map(e=>e.value)}get width(){return this.gridview.width}get height(){return this.gridview.height}get minimumHeight(){return this.gridview.minimumHeight}get maximumHeight(){return this.gridview.maximumHeight}get minimumWidth(){return this.gridview.minimumWidth}get maximumWidth(){return this.gridview.maximumWidth}get activeGroup(){return this._activeGroup}get locked(){return this.gridview.locked}set locked(e){this.gridview.locked=e}constructor(e,t){var i;super(document.createElement("div"),t.disableAutoResizing),this._id=Qt.next(),this._groups=new Map,this._onDidRemove=new p,this.onDidRemove=this._onDidRemove.event,this._onDidAdd=new p,this.onDidAdd=this._onDidAdd.event,this._onDidMaximizedChange=new p,this.onDidMaximizedChange=this._onDidMaximizedChange.event,this._onDidActiveChange=new p,this.onDidActiveChange=this._onDidActiveChange.event,this._bufferOnDidLayoutChange=new Ne,this.onDidLayoutChange=this._bufferOnDidLayoutChange.onEvent,this._onDidViewVisibilityChangeMicroTaskQueue=new Ne,this.onDidViewVisibilityChangeMicroTaskQueue=this._onDidViewVisibilityChangeMicroTaskQueue.onEvent,this.element.style.height="100%",this.element.style.width="100%",this._classNames=new tt(this.element),this._classNames.setClassNames((i=t.className)!==null&&i!==void 0?i:""),e.appendChild(this.element),this.gridview=new qt(!!t.proportionalLayout,t.styles,t.orientation,t.locked,t.margin),this.gridview.locked=!!t.locked,this.element.appendChild(this.gridview.element),this.layout(0,0,!0),this.addDisposables(this.gridview.onDidMaximizedNodeChange(n=>{this._onDidMaximizedChange.fire({panel:n.view,isMaximized:n.isMaximized})}),this.gridview.onDidViewVisibilityChange(()=>this._onDidViewVisibilityChangeMicroTaskQueue.fire()),this.onDidViewVisibilityChangeMicroTaskQueue(()=>{this.layout(this.width,this.height,!0)}),R.from(()=>{var n;(n=this.element.parentElement)===null||n===void 0||n.removeChild(this.element)}),this.gridview.onDidChange(()=>{this._bufferOnDidLayoutChange.fire()}),ae.any(this.onDidAdd,this.onDidRemove,this.onDidActiveChange)(()=>{this._bufferOnDidLayoutChange.fire()}),this._onDidMaximizedChange,this._onDidViewVisibilityChangeMicroTaskQueue,this._bufferOnDidLayoutChange)}setVisible(e,t){this.gridview.setViewVisible(F(e.element),t),this._bufferOnDidLayoutChange.fire()}isVisible(e){return this.gridview.isViewVisible(F(e.element))}updateOptions(e){var t,i,n,o;e.proportionalLayout,e.orientation&&(this.gridview.orientation=e.orientation),"disableResizing"in e&&(this.disableResizing=(t=e.disableAutoResizing)!==null&&t!==void 0?t:!1),"locked"in e&&(this.locked=(i=e.locked)!==null&&i!==void 0?i:!1),"margin"in e&&(this.gridview.margin=(n=e.margin)!==null&&n!==void 0?n:0),"className"in e&&this._classNames.setClassNames((o=e.className)!==null&&o!==void 0?o:"")}maximizeGroup(e){this.gridview.maximizeView(e),this.doSetGroupActive(e)}isMaximizedGroup(e){return this.gridview.maximizedView()===e}exitMaximizedGroup(){this.gridview.exitMaximizedView()}hasMaximizedGroup(){return this.gridview.hasMaximizedView()}doAddGroup(e,t=[0],i){this.gridview.addView(e,i??K.Distribute,t),this._onDidAdd.fire(e)}doRemoveGroup(e,t){if(!this._groups.has(e.id))throw new Error("invalid operation");const i=this._groups.get(e.id),n=this.gridview.remove(e,K.Distribute);if(i&&!t?.skipDispose&&(i.disposable.dispose(),i.value.dispose(),this._groups.delete(e.id),this._onDidRemove.fire(e)),!t?.skipActive&&this._activeGroup===e){const o=Array.from(this._groups.values());this.doSetGroupActive(o.length>0?o[0].value:void 0)}return n}getPanel(e){var t;return(t=this._groups.get(e))===null||t===void 0?void 0:t.value}doSetGroupActive(e){this._activeGroup!==e&&(this._activeGroup&&this._activeGroup.setActive(!1),e&&e.setActive(!0),this._activeGroup=e,this._onDidActiveChange.fire(e))}removeGroup(e){this.doRemoveGroup(e)}moveToNext(e){var t;if(e||(e={}),!e.group){if(!this.activeGroup)return;e.group=this.activeGroup}const i=F(e.group.element),n=(t=this.gridview.next(i))===null||t===void 0?void 0:t.view;this.doSetGroupActive(n)}moveToPrevious(e){var t;if(e||(e={}),!e.group){if(!this.activeGroup)return;e.group=this.activeGroup}const i=F(e.group.element),n=(t=this.gridview.previous(i))===null||t===void 0?void 0:t.view;this.doSetGroupActive(n)}layout(e,t,i){(i||e!==this.width||t!==this.height)&&(this.gridview.element.style.height=`${t}px`,this.gridview.element.style.width=`${e}px`,this.gridview.layout(e,t))}dispose(){this._onDidActiveChange.dispose(),this._onDidAdd.dispose(),this._onDidRemove.dispose();for(const e of this.groups)e.dispose();this.gridview.dispose(),super.dispose()}}class xe{get id(){return this.component.id}get width(){return this.component.width}get height(){return this.component.height}get minimumHeight(){return this.component.minimumHeight}get maximumHeight(){return this.component.maximumHeight}get minimumWidth(){return this.component.minimumWidth}get maximumWidth(){return this.component.maximumWidth}get size(){return this.component.size}get totalPanels(){return this.component.totalPanels}get onDidActiveGroupChange(){return this.component.onDidActiveGroupChange}get onDidAddGroup(){return this.component.onDidAddGroup}get onDidRemoveGroup(){return this.component.onDidRemoveGroup}get onDidActivePanelChange(){return this.component.onDidActivePanelChange}get onDidAddPanel(){return this.component.onDidAddPanel}get onDidRemovePanel(){return this.component.onDidRemovePanel}get onDidMovePanel(){return this.component.onDidMovePanel}get onDidLayoutFromJSON(){return this.component.onDidLayoutFromJSON}get onDidLayoutChange(){return this.component.onDidLayoutChange}get onDidDrop(){return this.component.onDidDrop}get onWillDrop(){return this.component.onWillDrop}get onWillShowOverlay(){return this.component.onWillShowOverlay}get onWillDragGroup(){return this.component.onWillDragGroup}get onWillDragPanel(){return this.component.onWillDragPanel}get onUnhandledDragOverEvent(){return this.component.onUnhandledDragOverEvent}get onDidPopoutGroupSizeChange(){return this.component.onDidPopoutGroupSizeChange}get onDidPopoutGroupPositionChange(){return this.component.onDidPopoutGroupPositionChange}get onDidOpenPopoutWindowFail(){return this.component.onDidOpenPopoutWindowFail}get panels(){return this.component.panels}get groups(){return this.component.groups}get activePanel(){return this.component.activePanel}get activeGroup(){return this.component.activeGroup}constructor(e){this.component=e}focus(){this.component.focus()}getPanel(e){return this.component.getGroupPanel(e)}layout(e,t,i=!1){this.component.layout(e,t,i)}addPanel(e){return this.component.addPanel(e)}removePanel(e){this.component.removePanel(e)}addGroup(e){return this.component.addGroup(e)}closeAllGroups(){return this.component.closeAllGroups()}removeGroup(e){this.component.removeGroup(e)}getGroup(e){return this.component.getPanel(e)}addFloatingGroup(e,t){return this.component.addFloatingGroup(e,t)}fromJSON(e,t){this.component.fromJSON(e,t)}toJSON(){return this.component.toJSON()}clear(){this.component.clear()}moveToNext(e){this.component.moveToNext(e)}moveToPrevious(e){this.component.moveToPrevious(e)}maximizeGroup(e){this.component.maximizeGroup(e.group)}hasMaximizedGroup(){return this.component.hasMaximizedGroup()}exitMaximizedGroup(){this.component.exitMaximizedGroup()}get onDidMaximizedGroupChange(){return this.component.onDidMaximizedGroupChange}addPopoutGroup(e,t){return this.component.addPopoutGroup(e,t)}updateOptions(e){this.component.updateOptions(e)}dispose(){this.component.dispose()}}class st extends z{constructor(e,t){super(),this.el=e,this.disabled=t,this.dataDisposable=new U,this.pointerEventsDisposable=new U,this._onDragStart=new p,this.onDragStart=this._onDragStart.event,this.addDisposables(this._onDragStart,this.dataDisposable,this.pointerEventsDisposable),this.configure()}setDisabled(e){this.disabled=e}isCancelled(e){return!1}configure(){this.addDisposables(this._onDragStart,A(this.el,"dragstart",e=>{if(e.defaultPrevented||this.isCancelled(e)||this.disabled){e.preventDefault();return}const t=_e();this.pointerEventsDisposable.value={dispose:()=>{t.release()}},this.el.classList.add("dv-dragged"),setTimeout(()=>this.el.classList.remove("dv-dragged"),0),this.dataDisposable.value=this.getData(e),this._onDragStart.fire(e),e.dataTransfer&&(e.dataTransfer.effectAllowed="move",e.dataTransfer.items.length>0||e.dataTransfer.setData("text/plain",""))}),A(this.el,"dragend",()=>{this.pointerEventsDisposable.dispose(),setTimeout(()=>{this.dataDisposable.dispose()},0)}))}}class rt extends z{constructor(e,t){super(),this.element=e,this.callbacks=t,this.target=null,this.registerListeners()}onDragEnter(e){this.target=e.target,this.callbacks.onDragEnter(e)}onDragOver(e){e.preventDefault(),this.callbacks.onDragOver&&this.callbacks.onDragOver(e)}onDragLeave(e){this.target===e.target&&(this.target=null,this.callbacks.onDragLeave(e))}onDragEnd(e){this.target=null,this.callbacks.onDragEnd(e)}onDrop(e){this.callbacks.onDrop(e)}registerListeners(){this.addDisposables(A(this.element,"dragenter",e=>{this.onDragEnter(e)},!0)),this.addDisposables(A(this.element,"dragover",e=>{this.onDragOver(e)},!0)),this.addDisposables(A(this.element,"dragleave",e=>{this.onDragLeave(e)})),this.addDisposables(A(this.element,"dragend",e=>{this.onDragEnd(e)})),this.addDisposables(A(this.element,"drop",e=>{this.onDrop(e)}))}}function ti(r,e){const{top:t,left:i,width:n,height:o}=e,s=`${Math.round(t)}px`,a=`${Math.round(i)}px`,d=`${Math.round(n)}px`,l=`${Math.round(o)}px`;r.style.top=s,r.style.left=a,r.style.width=d,r.style.height=l,r.style.visibility="visible",(!r.style.transform||r.style.transform==="")&&(r.style.transform="translate3d(0, 0, 0)")}function ii(r,e){const{top:t,left:i,width:n,height:o}=e;r.style.top=t,r.style.left=i,r.style.width=n,r.style.height=o,r.style.visibility="visible",(!r.style.transform||r.style.transform==="")&&(r.style.transform="translate3d(0, 0, 0)")}function ni(r,e){const{top:t,left:i,width:n,height:o}=e,s=`${Math.round(t)}px`,a=`${Math.round(i)}px`,d=`${Math.round(n)}px`,l=`${Math.round(o)}px`;return r.style.top!==s||r.style.left!==a||r.style.width!==d||r.style.height!==l}class oi extends Oe{get nativeEvent(){return this.options.nativeEvent}get position(){return this.options.position}constructor(e){super(),this.options=e}}function $e(r){switch(r){case"above":return"top";case"below":return"bottom";case"left":return"left";case"right":return"right";case"within":return"center";default:throw new Error(`invalid direction '${r}'`)}}function si(r){switch(r){case"top":return"above";case"bottom":return"below";case"left":return"left";case"right":return"right";case"center":return"within";default:throw new Error(`invalid position '${r}'`)}}const ri={value:20,type:"percentage"},ai={value:50,type:"percentage"},di=100,li=100;class q extends z{get disabled(){return this._disabled}set disabled(e){this._disabled=e}get state(){return this._state}constructor(e,t){super(),this.element=e,this.options=t,this._onDrop=new p,this.onDrop=this._onDrop.event,this._onWillShowOverlay=new p,this.onWillShowOverlay=this._onWillShowOverlay.event,this._disabled=!1,this._acceptedTargetZonesSet=new Set(this.options.acceptedTargetZones),this.dnd=new rt(this.element,{onDragEnter:()=>{var i,n,o;(o=(n=(i=this.options).getOverrideTarget)===null||n===void 0?void 0:n.call(i))===null||o===void 0||o.getElements()},onDragOver:i=>{var n,o,s,a,d,l,h;q.ACTUAL_TARGET=this;const c=(o=(n=this.options).getOverrideTarget)===null||o===void 0?void 0:o.call(n);if(this._acceptedTargetZonesSet.size===0){if(c)return;this.removeDropTarget();return}const v=(d=(a=(s=this.options).getOverlayOutline)===null||a===void 0?void 0:a.call(s))!==null&&d!==void 0?d:this.element,m=v.offsetWidth,x=v.offsetHeight;if(m===0||x===0)return;const u=i.currentTarget.getBoundingClientRect(),f=((l=i.clientX)!==null&&l!==void 0?l:0)-u.left,w=((h=i.clientY)!==null&&h!==void 0?h:0)-u.top,y=this.calculateQuadrant(this._acceptedTargetZonesSet,f,w,m,x);if(this.isAlreadyUsed(i)||y===null){this.removeDropTarget();return}if(!this.options.canDisplayOverlay(i,y)){if(c)return;this.removeDropTarget();return}const S=new oi({nativeEvent:i,position:y});if(this._onWillShowOverlay.fire(S),S.defaultPrevented){this.removeDropTarget();return}this.markAsUsed(i),c||this.targetElement||(this.targetElement=document.createElement("div"),this.targetElement.className="dv-drop-target-dropzone",this.overlayElement=document.createElement("div"),this.overlayElement.className="dv-drop-target-selection",this._state="center",this.targetElement.appendChild(this.overlayElement),v.classList.add("dv-drop-target"),v.append(this.targetElement)),this.toggleClasses(y,m,x),this._state=y},onDragLeave:()=>{var i,n;!((n=(i=this.options).getOverrideTarget)===null||n===void 0)&&n.call(i)||this.removeDropTarget()},onDragEnd:i=>{var n,o;const s=(o=(n=this.options).getOverrideTarget)===null||o===void 0?void 0:o.call(n);s&&q.ACTUAL_TARGET===this&&this._state&&(i.stopPropagation(),this._onDrop.fire({position:this._state,nativeEvent:i})),this.removeDropTarget(),s?.clear()},onDrop:i=>{var n,o,s;i.preventDefault();const a=this._state;this.removeDropTarget(),(s=(o=(n=this.options).getOverrideTarget)===null||o===void 0?void 0:o.call(n))===null||s===void 0||s.clear(),a&&(i.stopPropagation(),this._onDrop.fire({position:a,nativeEvent:i}))}}),this.addDisposables(this._onDrop,this._onWillShowOverlay,this.dnd)}setTargetZones(e){this._acceptedTargetZonesSet=new Set(e)}setOverlayModel(e){this.options.overlayModel=e}dispose(){this.removeDropTarget(),super.dispose()}markAsUsed(e){e[q.USED_EVENT_ID]=!0}isAlreadyUsed(e){const t=e[q.USED_EVENT_ID];return typeof t=="boolean"&&t}toggleClasses(e,t,i){var n,o,s,a,d,l,h;const c=(o=(n=this.options).getOverrideTarget)===null||o===void 0?void 0:o.call(n);if(!c&&!this.overlayElement)return;const v=t<di,m=i<li,x=e==="left",u=e==="right",f=e==="top",w=e==="bottom",y=!v&&u,S=!v&&x,_=!m&&f,M=!m&&w;let P=1;const k=(a=(s=this.options.overlayModel)===null||s===void 0?void 0:s.size)!==null&&a!==void 0?a:ai;if(k.type==="percentage"?P=E(k.value,0,100)/100:((y||S)&&(P=E(0,k.value,t)/t),(_||M)&&(P=E(0,k.value,i)/i)),c){const N=(h=(l=(d=this.options).getOverlayOutline)===null||l===void 0?void 0:l.call(d))!==null&&h!==void 0?h:this.element,G=N.getBoundingClientRect(),$=c.getElements(void 0,N),Z=$.root,V=$.overlay,T=Z.getBoundingClientRect(),g=G.top-T.top,D=G.left-T.left,L={top:g,left:D,width:t,height:i};if(y?(L.left=D+t*(1-P),L.width=t*P):S?L.width=t*P:_?L.height=i*P:M&&(L.top=g+i*(1-P),L.height=i*P),v&&x&&(L.width=4),v&&u&&(L.left=D+t-4,L.width=4),!ni(V,L))return;ti(V,L),V.className=`dv-drop-target-anchor${this.options.className?` ${this.options.className}`:""}`,b(V,"dv-drop-target-left",x),b(V,"dv-drop-target-right",u),b(V,"dv-drop-target-top",f),b(V,"dv-drop-target-bottom",w),b(V,"dv-drop-target-center",e==="center"),$.changed&&(b(V,"dv-drop-target-anchor-container-changed",!0),setTimeout(()=>{b(V,"dv-drop-target-anchor-container-changed",!1)},10));return}if(!this.overlayElement)return;const I={top:"0px",left:"0px",width:"100%",height:"100%"};y?(I.left=`${100*(1-P)}%`,I.width=`${100*P}%`):S?I.width=`${100*P}%`:_?I.height=`${100*P}%`:M&&(I.top=`${100*(1-P)}%`,I.height=`${100*P}%`),ii(this.overlayElement,I),b(this.overlayElement,"dv-drop-target-small-vertical",m),b(this.overlayElement,"dv-drop-target-small-horizontal",v),b(this.overlayElement,"dv-drop-target-left",x),b(this.overlayElement,"dv-drop-target-right",u),b(this.overlayElement,"dv-drop-target-top",f),b(this.overlayElement,"dv-drop-target-bottom",w),b(this.overlayElement,"dv-drop-target-center",e==="center")}calculateQuadrant(e,t,i,n,o){var s,a;const d=(a=(s=this.options.overlayModel)===null||s===void 0?void 0:s.activationSize)!==null&&a!==void 0?a:ri;return d.type==="percentage"?hi(e,t,i,n,o,d.value):ci(e,t,i,n,o,d.value)}removeDropTarget(){var e;this.targetElement&&(this._state=void 0,(e=this.targetElement.parentElement)===null||e===void 0||e.classList.remove("dv-drop-target"),this.targetElement.remove(),this.targetElement=void 0,this.overlayElement=void 0)}}q.USED_EVENT_ID="__dockview_droptarget_event_is_used__";function hi(r,e,t,i,n,o){const s=100*e/i,a=100*t/n;return r.has("left")&&s<o?"left":r.has("right")&&s>100-o?"right":r.has("top")&&a<o?"top":r.has("bottom")&&a>100-o?"bottom":r.has("center")?"center":null}function ci(r,e,t,i,n,o){return r.has("left")&&e<o?"left":r.has("right")&&e>i-o?"right":r.has("top")&&t<o?"top":r.has("bottom")&&t>n-o?"bottom":r.has("center")?"center":null}class at extends Oe{constructor(){super()}}class pi extends z{get isFocused(){return this._isFocused}get isActive(){return this._isActive}get isVisible(){return this._isVisible}get width(){return this._width}get height(){return this._height}constructor(e,t){super(),this.id=e,this.component=t,this._isFocused=!1,this._isActive=!1,this._isVisible=!0,this._width=0,this._height=0,this._parameters={},this.panelUpdatesDisposable=new U,this._onDidDimensionChange=new p,this.onDidDimensionsChange=this._onDidDimensionChange.event,this._onDidChangeFocus=new p,this.onDidFocusChange=this._onDidChangeFocus.event,this._onWillFocus=new p,this.onWillFocus=this._onWillFocus.event,this._onDidVisibilityChange=new p,this.onDidVisibilityChange=this._onDidVisibilityChange.event,this._onWillVisibilityChange=new p,this.onWillVisibilityChange=this._onWillVisibilityChange.event,this._onDidActiveChange=new p,this.onDidActiveChange=this._onDidActiveChange.event,this._onActiveChange=new p,this.onActiveChange=this._onActiveChange.event,this._onDidParametersChange=new p,this.onDidParametersChange=this._onDidParametersChange.event,this.addDisposables(this.onDidFocusChange(i=>{this._isFocused=i.isFocused}),this.onDidActiveChange(i=>{this._isActive=i.isActive}),this.onDidVisibilityChange(i=>{this._isVisible=i.isVisible}),this.onDidDimensionsChange(i=>{this._width=i.width,this._height=i.height}),this.panelUpdatesDisposable,this._onDidDimensionChange,this._onDidChangeFocus,this._onDidVisibilityChange,this._onDidActiveChange,this._onWillFocus,this._onActiveChange,this._onWillFocus,this._onWillVisibilityChange,this._onDidParametersChange)}getParameters(){return this._parameters}initialize(e){this.panelUpdatesDisposable.value=this._onDidParametersChange.event(t=>{this._parameters=t,e.update({params:t})})}setVisible(e){this._onWillVisibilityChange.fire({isVisible:e})}setActive(){this._onActiveChange.fire()}updateParameters(e){this._onDidParametersChange.fire(e)}}class ui extends z{get element(){return this._element}get width(){return this._width}get height(){return this._height}get params(){var e;return(e=this._params)===null||e===void 0?void 0:e.params}constructor(e,t,i){super(),this.id=e,this.component=t,this.api=i,this._height=0,this._width=0,this._element=document.createElement("div"),this._element.tabIndex=-1,this._element.style.outline="none",this._element.style.height="100%",this._element.style.width="100%",this._element.style.overflow="hidden";const n=Qe(this._element);this.addDisposables(this.api,n.onDidFocus(()=>{this.api._onDidChangeFocus.fire({isFocused:!0})}),n.onDidBlur(()=>{this.api._onDidChangeFocus.fire({isFocused:!1})}),n)}focus(){const e=new at;this.api._onWillFocus.fire(e),!e.defaultPrevented&&this._element.focus()}layout(e,t){this._width=e,this._height=t,this.api._onDidDimensionChange.fire({width:e,height:t}),this.part&&this._params&&this.part.update(this._params.params)}init(e){this._params=e,this.part=this.getComponent()}update(e){var t,i;this._params=Object.assign(Object.assign({},this._params),{params:Object.assign(Object.assign({},(t=this._params)===null||t===void 0?void 0:t.params),e.params)});for(const n of Object.keys(e.params))e.params[n]===void 0&&delete this._params.params[n];(i=this.part)===null||i===void 0||i.update({params:this._params.params})}toJSON(){var e,t;const i=(t=(e=this._params)===null||e===void 0?void 0:e.params)!==null&&t!==void 0?t:{};return{id:this.id,component:this.component,params:Object.keys(i).length>0?i:void 0}}dispose(){var e;this.api.dispose(),(e=this.part)===null||e===void 0||e.dispose(),super.dispose()}}class vi extends z{get element(){return this._element}constructor(e,t){super(),this.accessor=e,this.group=t,this.disposable=new U,this._onDidFocus=new p,this.onDidFocus=this._onDidFocus.event,this._onDidBlur=new p,this.onDidBlur=this._onDidBlur.event,this._element=document.createElement("div"),this._element.className="dv-content-container",this._element.tabIndex=-1,this.addDisposables(this._onDidFocus,this._onDidBlur);const i=t.dropTargetContainer;this.dropTarget=new q(this.element,{getOverlayOutline:()=>{var n;return((n=e.options.theme)===null||n===void 0?void 0:n.dndPanelOverlay)==="group"?this.element.parentElement:null},className:"dv-drop-target-content",acceptedTargetZones:["top","bottom","left","right","center"],canDisplayOverlay:(n,o)=>{if(this.group.locked==="no-drop-target"||this.group.locked&&o==="center")return!1;const s=B();return!s&&n.shiftKey&&this.group.location.type!=="floating"?!1:s&&s.viewId===this.accessor.id?!0:this.group.canDisplayOverlay(n,o,"content")},getOverrideTarget:i?()=>i.model:void 0}),this.addDisposables(this.dropTarget)}show(){this.element.style.display=""}hide(){this.element.style.display="none"}renderPanel(e,t={asActive:!0}){const i=t.asActive||this.panel&&this.group.isPanelActive(this.panel);this.panel&&this.panel.view.content.element.parentElement===this._element&&this._element.removeChild(this.panel.view.content.element),this.panel=e;let n;switch(e.api.renderer){case"onlyWhenVisible":this.group.renderContainer.detatch(e),this.panel&&i&&this._element.appendChild(this.panel.view.content.element),n=this._element;break;case"always":e.view.content.element.parentElement===this._element&&this._element.removeChild(e.view.content.element),n=this.group.renderContainer.attach({panel:e,referenceContainer:this});break;default:throw new Error(`dockview: invalid renderer type '${e.api.renderer}'`)}if(i){const o=Qe(n);this.focusTracker=o;const s=new z;s.addDisposables(o,o.onDidFocus(()=>this._onDidFocus.fire()),o.onDidBlur(()=>this._onDidBlur.fire())),this.disposable.value=s}}openPanel(e){this.panel!==e&&this.renderPanel(e)}layout(e,t){}closePanel(){var e;this.panel&&this.panel.api.renderer==="onlyWhenVisible"&&((e=this.panel.view.content.element.parentElement)===null||e===void 0||e.removeChild(this.panel.view.content.element)),this.panel=void 0}dispose(){this.disposable.dispose(),super.dispose()}refreshFocusState(){var e;!((e=this.focusTracker)===null||e===void 0)&&e.refreshState&&this.focusTracker.refreshState()}}function dt(r,e,t){var i,n;ee(e,"dv-dragged"),e.style.top="-9999px",document.body.appendChild(e),r.setDragImage(e,(i=t?.x)!==null&&i!==void 0?i:0,(n=t?.y)!==null&&n!==void 0?n:0),setTimeout(()=>{Q(e,"dv-dragged"),e.remove()},0)}class mi extends st{constructor(e,t,i,n,o){super(e,o),this.accessor=t,this.group=i,this.panel=n,this.panelTransfer=de.getInstance()}getData(e){return this.panelTransfer.setData([new ie(this.accessor.id,this.group.id,this.panel.id)],ie.prototype),{dispose:()=>{this.panelTransfer.clearData(ie.prototype)}}}}class gi extends z{get element(){return this._element}constructor(e,t,i){super(),this.panel=e,this.accessor=t,this.group=i,this.content=void 0,this._onPointDown=new p,this.onPointerDown=this._onPointDown.event,this._onDropped=new p,this.onDrop=this._onDropped.event,this._onDragStart=new p,this.onDragStart=this._onDragStart.event,this._onDragEnd=new p,this.onDragEnd=this._onDragEnd.event,this._element=document.createElement("div"),this._element.className="dv-tab",this._element.tabIndex=0,this._element.draggable=!this.accessor.options.disableDnd,b(this.element,"dv-inactive-tab",!0),this.dragHandler=new mi(this._element,this.accessor,this.group,this.panel,!!this.accessor.options.disableDnd),this.dropTarget=new q(this._element,{acceptedTargetZones:["left","right"],overlayModel:{activationSize:{value:50,type:"percentage"}},canDisplayOverlay:(n,o)=>{if(this.group.locked)return!1;const s=B();return s&&this.accessor.id===s.viewId?!(this.accessor.options.tabAnimation==="smooth"&&s.groupId===this.group.id):this.group.model.canDisplayOverlay(n,o,"tab")},getOverrideTarget:()=>{var n;return(n=i.model.dropTargetContainer)===null||n===void 0?void 0:n.model}}),this.onWillShowOverlay=this.dropTarget.onWillShowOverlay,this.addDisposables(this._onPointDown,this._onDropped,this._onDragStart,this._onDragEnd,this.dragHandler.onDragStart(n=>{if(n.dataTransfer){const o=getComputedStyle(this.element),s=this.element.cloneNode(!0);Array.from(o).forEach(a=>s.style.setProperty(a,o.getPropertyValue(a),o.getPropertyPriority(a))),s.style.position="absolute",dt(n.dataTransfer,s,{y:-10,x:30})}this._onDragStart.fire(n),this.accessor.options.tabAnimation==="smooth"&&requestAnimationFrame(()=>{b(this.element,"dv-tab--dragging",!0)})}),A(this._element,"dragend",n=>{b(this.element,"dv-tab--dragging",!1),this._onDragEnd.fire(n)}),this.dragHandler,A(this._element,"pointerdown",n=>{this._onPointDown.fire(n)}),this.dropTarget.onDrop(n=>{this._onDropped.fire(n)}),this.dropTarget)}setActive(e){b(this.element,"dv-active-tab",e),b(this.element,"dv-inactive-tab",!e)}setContent(e){this.content&&this._element.removeChild(this.content.element),this.content=e,this._element.appendChild(this.content.element)}updateDragAndDropState(){this._element.draggable=!this.accessor.options.disableDnd,this.dragHandler.setDisabled(!!this.accessor.options.disableDnd)}dispose(){super.dispose()}}class ye{get kind(){return this.options.kind}get nativeEvent(){return this.event.nativeEvent}get position(){return this.event.position}get defaultPrevented(){return this.event.defaultPrevented}get panel(){return this.options.panel}get api(){return this.options.api}get group(){return this.options.group}preventDefault(){this.event.preventDefault()}getData(){return this.options.getData()}constructor(e,t){this.event=e,this.options=t}}class fi extends st{constructor(e,t,i,n){super(e,n),this.accessor=t,this.group=i,this.panelTransfer=de.getInstance(),this.addDisposables(A(e,"pointerdown",o=>{o.shiftKey&&Tt(o)},!0))}isCancelled(e){return this.group.api.location.type==="floating"&&!e.shiftKey}getData(e){const t=e.dataTransfer;this.panelTransfer.setData([new ie(this.accessor.id,this.group.id,null)],ie.prototype);const i=window.getComputedStyle(this.el),n=i.getPropertyValue("--dv-activegroup-visiblepanel-tab-background-color"),o=i.getPropertyValue("--dv-activegroup-visiblepanel-tab-color");if(t){const s=document.createElement("div");s.style.backgroundColor=n,s.style.color=o,s.style.padding="2px 8px",s.style.height="24px",s.style.fontSize="11px",s.style.lineHeight="20px",s.style.borderRadius="12px",s.style.position="absolute",s.style.pointerEvents="none",s.style.top="-9999px",s.textContent=`Multiple Panels (${this.group.size})`,dt(t,s,{y:-10,x:30})}return{dispose:()=>{this.panelTransfer.clearData(ie.prototype)}}}}class bi extends z{get element(){return this._element}constructor(e,t){super(),this.accessor=e,this.group=t,this._onDrop=new p,this.onDrop=this._onDrop.event,this._onDragStart=new p,this.onDragStart=this._onDragStart.event,this._element=document.createElement("div"),this._element.className="dv-void-container",this._element.draggable=!this.accessor.options.disableDnd,b(this._element,"dv-draggable",!this.accessor.options.disableDnd),this.addDisposables(this._onDrop,this._onDragStart,A(this._element,"pointerdown",()=>{this.accessor.doSetGroupActive(this.group)})),this.handler=new fi(this._element,e,t,!!this.accessor.options.disableDnd),this.dropTarget=new q(this._element,{acceptedTargetZones:["center"],canDisplayOverlay:(i,n)=>{const o=B();return o&&this.accessor.id===o.viewId?!0:t.model.canDisplayOverlay(i,n,"header_space")},getOverrideTarget:()=>{var i;return(i=t.model.dropTargetContainer)===null||i===void 0?void 0:i.model}}),this.onWillShowOverlay=this.dropTarget.onWillShowOverlay,this.addDisposables(this.handler,this.handler.onDragStart(i=>{this._onDragStart.fire(i)}),this.dropTarget.onDrop(i=>{this._onDrop.fire(i)}),this.dropTarget)}updateDragAndDropState(){this._element.draggable=!this.accessor.options.disableDnd,b(this._element,"dv-draggable",!this.accessor.options.disableDnd),this.handler.setDisabled(!!this.accessor.options.disableDnd)}}class Ce extends z{get element(){return this._element}get orientation(){return this._orientation}set orientation(e){this._orientation!==e&&(this._scrollOffset=0,this._orientation=e,Q(this._scrollbar,"dv-scrollbar-vertical","dv-scrollbar-horizontal"),e==="vertical"?ee(this._scrollbar,"dv-scrollbar-vertical"):ee(this._scrollbar,"dv-scrollbar-horizontal"))}constructor(e){super(),this.scrollableElement=e,this._scrollOffset=0,this._orientation="horizontal",this._element=document.createElement("div"),this._element.className="dv-scrollable",this._scrollbar=document.createElement("div"),this._scrollbar.className="dv-scrollbar dv-scrollbar-horizontal",this.element.appendChild(e),this.element.appendChild(this._scrollbar),this.addDisposables(A(this.element,"wheel",t=>{this._scrollOffset+=t.deltaY*Ce.MouseWheelSpeed,this.calculateScrollbarStyles()}),A(this._scrollbar,"pointerdown",t=>{t.preventDefault(),b(this.element,"dv-scrollable-scrolling",!0);const i=this._orientation==="horizontal"?t.clientX:t.clientY,n=this._scrollOffset,o=a=>{const d=this._orientation==="horizontal"?a.clientX-i:a.clientY-i,l=this._orientation==="horizontal"?this.element.clientWidth:this.element.clientHeight,h=this._orientation==="horizontal"?this.scrollableElement.scrollWidth:this.scrollableElement.scrollHeight,c=l/h;this._scrollOffset=n+d/c,this.calculateScrollbarStyles()},s=()=>{b(this.element,"dv-scrollable-scrolling",!1),document.removeEventListener("pointermove",o),document.removeEventListener("pointerup",s),document.removeEventListener("pointercancel",s)};document.addEventListener("pointermove",o),document.addEventListener("pointerup",s),document.addEventListener("pointercancel",s)}),A(this.element,"scroll",()=>{this.calculateScrollbarStyles()}),A(this.scrollableElement,"scroll",()=>{this._scrollOffset=this._orientation==="horizontal"?this.scrollableElement.scrollLeft:this.scrollableElement.scrollTop,this.calculateScrollbarStyles()}),De(this.element,()=>{b(this.element,"dv-scrollable-resizing",!0),this._animationTimer&&clearTimeout(this._animationTimer),this._animationTimer=setTimeout(()=>{clearTimeout(this._animationTimer),b(this.element,"dv-scrollable-resizing",!1)},500),this.calculateScrollbarStyles()}))}calculateScrollbarStyles(){const e=this._orientation==="horizontal"?this.element.clientWidth:this.element.clientHeight,t=this._orientation==="horizontal"?this.scrollableElement.scrollWidth:this.scrollableElement.scrollHeight;if(t>e){const n=e*(e/t);this._orientation==="horizontal"?(this._scrollbar.style.width=`${n}px`,this._scrollbar.style.height=""):(this._scrollbar.style.height=`${n}px`,this._scrollbar.style.width=""),this._scrollOffset=E(this._scrollOffset,0,t-e),this._orientation==="horizontal"?this.scrollableElement.scrollLeft=this._scrollOffset:this.scrollableElement.scrollTop=this._scrollOffset;const o=this._scrollOffset/(t-e);this._orientation==="horizontal"?(this._scrollbar.style.left=`${(e-n)*o}px`,this._scrollbar.style.top=""):(this._scrollbar.style.top=`${(e-n)*o}px`,this._scrollbar.style.left="")}else this._orientation==="horizontal"?(this._scrollbar.style.width="0px",this._scrollbar.style.left="0px"):(this._scrollbar.style.height="0px",this._scrollbar.style.top="0px"),this._scrollOffset=0}}Ce.MouseWheelSpeed=1;class wi extends z{get showTabsOverflowControl(){return this._showTabsOverflowControl}set showTabsOverflowControl(e){if(this._showTabsOverflowControl!=e&&(this._showTabsOverflowControl=e,e)){const t=new It(this._tabsList);this._observerDisposable.value=new z(t,t.onDidChange(i=>{const n=i.hasScrollX||i.hasScrollY;this.toggleDropdown({reset:!n})}),A(this._tabsList,"scroll",()=>{this.toggleDropdown({reset:!1})}))}}get element(){return this._element}get panels(){return this._tabs.map(e=>e.value.panel.id)}get size(){return this._tabs.length}get tabs(){return this._tabs.map(e=>e.value)}get direction(){return this._direction}set direction(e){this._direction!==e&&(this._direction=e,this._scrollbar&&(this._scrollbar.orientation=e),Q(this._tabsList,"dv-horizontal","dv-vertical"),e==="vertical"?ee(this._tabsList,"dv-tabs-container-vertical","dv-vertical"):(Q(this._tabsList,"dv-tabs-container-vertical"),ee(this._tabsList,"dv-horizontal")))}constructor(e,t,i){super(),this.group=e,this.accessor=t,this._observerDisposable=new U,this._scrollbar=null,this._tabs=[],this.selectedIndex=-1,this._showTabsOverflowControl=!1,this._direction="horizontal",this._animState=null,this._onTabDragStart=new p,this.onTabDragStart=this._onTabDragStart.event,this._onDrop=new p,this.onDrop=this._onDrop.event,this._onWillShowOverlay=new p,this.onWillShowOverlay=this._onWillShowOverlay.event,this._onOverflowTabsChange=new p,this.onOverflowTabsChange=this._onOverflowTabsChange.event,this._tabsList=document.createElement("div"),this._tabsList.className="dv-tabs-container",this.showTabsOverflowControl=i.showTabsOverflowControl,t.options.scrollbars==="native"?this._element=this._tabsList:(this._scrollbar=new Ce(this._tabsList),this._scrollbar.orientation=this.direction,this._element=this._scrollbar.element,this.addDisposables(this._scrollbar)),this.addDisposables(this._onOverflowTabsChange,this._observerDisposable,this._onWillShowOverlay,this._onDrop,this._onTabDragStart,A(this.element,"pointerdown",n=>{if(n.defaultPrevented)return;n.button===0&&this.accessor.doSetGroupActive(this.group)}),A(this._tabsList,"dragover",n=>{if(!this._animState){if(this.accessor.options.tabAnimation!=="smooth"||this.accessor.options.disableDnd)return;const o=B();if(o&&o.panelId&&o.groupId!==this.group.id)this._animState={sourceTabId:o.panelId,sourceIndex:-1,tabPositions:this.snapshotTabPositions(),currentInsertionIndex:null};else return}this.handleDragOver(n)},!0),A(this._tabsList,"dragleave",n=>{this._animState&&(n.relatedTarget&&this._tabsList.contains(n.relatedTarget)||(this.resetTabTransforms(),this._animState&&(this._animState.sourceIndex===-1?this._animState=null:this._animState.currentInsertionIndex=null)))},!0),A(this._tabsList,"dragend",()=>{this.resetDragAnimation()}),A(this._tabsList,"drop",n=>{if(this.accessor.options.tabAnimation!=="smooth"||!this._animState||this._animState.currentInsertionIndex===null)return;n.stopPropagation(),n.preventDefault();const o=this._animState;this._animState=null;const s=o.currentInsertionIndex,a=o.sourceIndex,d=s-(a!==-1&&a<s?1:0);if(d===a){this.resetTabTransforms();return}const l=this.snapshotTabPositions();this.resetTabTransforms(),this._onDrop.fire({event:n,index:d}),this.runFlipAnimation(l,o.sourceTabId,o.sourceIndex===-1,{from:Math.min(a,d),to:Math.max(a,d)})},!0),R.from(()=>{this.resetDragAnimation();for(const{value:n,disposable:o}of this._tabs)o.dispose(),n.dispose();this._tabs=[]}))}indexOf(e){return this._tabs.findIndex(t=>t.value.panel.id===e)}isActive(e){return this.selectedIndex>-1&&this._tabs[this.selectedIndex].value===e}setActivePanel(e){let t=0;for(const i of this._tabs){const n=e.id===i.value.panel.id;if(i.value.setActive(n),n){const o=i.value.element,s=o.parentElement;(t<s.scrollLeft||t+o.clientWidth>s.scrollLeft+s.clientWidth)&&(s.scrollLeft=t)}t+=i.value.element.clientWidth}}openPanel(e,t=this._tabs.length){if(this._tabs.find(s=>s.value.panel.id===e.id))return;const i=new gi(e,this.accessor,this.group);i.setContent(e.view.tab);const n=new z(i.onDragStart(s=>{this._onTabDragStart.fire({nativeEvent:s,panel:e}),this.accessor.options.tabAnimation==="smooth"&&(this._animState={sourceTabId:e.id,sourceIndex:this._tabs.findIndex(a=>a.value===i),tabPositions:this.snapshotTabPositions(),currentInsertionIndex:null})}),i.onPointerDown(s=>{if(s.defaultPrevented)return;const a=!this.accessor.options.disableFloatingGroups,d=this.group.api.location.type==="floating"&&this.size===1;if(a&&!d&&s.shiftKey){s.preventDefault();const l=this.accessor.getGroupPanel(i.panel.id),{top:h,left:c}=i.element.getBoundingClientRect(),{top:v,left:m}=this.accessor.element.getBoundingClientRect();this.accessor.addFloatingGroup(l,{x:c-m,y:h-v,inDragMode:!0});return}s.button===0&&this.group.activePanel!==e&&this.group.model.openPanel(e)}),i.onDrop(s=>{const a=this._animState;this._animState=null;const d=this._tabs.findIndex(l=>l.value===i);if(a){const l=this.snapshotTabPositions();this.resetTabTransforms(),this._onDrop.fire({event:s.nativeEvent,index:d}),this.runFlipAnimation(l,a.sourceTabId,a.sourceIndex===-1,a.sourceIndex!==-1?{from:Math.min(a.sourceIndex,d),to:Math.max(a.sourceIndex,d)}:void 0)}else this._onDrop.fire({event:s.nativeEvent,index:d})}),i.onWillShowOverlay(s=>{this._onWillShowOverlay.fire(new ye(s,{kind:"tab",panel:this.group.activePanel,api:this.accessor.api,group:this.group,getData:B}))})),o={value:i,disposable:n};this.addTab(o,t),this._animState&&(this._animState.tabPositions=this.snapshotTabPositions(),this.applyDragOverTransforms())}delete(e){var t;((t=this._animState)===null||t===void 0?void 0:t.sourceTabId)===e&&(this.resetTabTransforms(),this._animState=null);const i=this.indexOf(e),n=this._tabs.splice(i,1)[0],{value:o,disposable:s}=n;s.dispose(),o.dispose(),o.element.remove(),this._animState&&(this._animState.tabPositions=this.snapshotTabPositions(),this.applyDragOverTransforms())}addTab(e,t=this._tabs.length){if(t<0||t>this._tabs.length)throw new Error("invalid location");this._tabsList.insertBefore(e.value.element,this._tabsList.children[t]),this._tabs=[...this._tabs.slice(0,t),e,...this._tabs.slice(t)],this.selectedIndex<0&&(this.selectedIndex=t)}toggleDropdown(e){const t=e.reset?[]:this._tabs.filter(i=>!Rt(i.value.element,this._tabsList)).map(i=>i.value.panel.id);this._onOverflowTabsChange.fire({tabs:t,reset:e.reset})}updateDragAndDropState(){for(const e of this._tabs)e.value.updateDragAndDropState()}snapshotTabPositions(){const e=new Map;for(const t of this._tabs)e.set(t.value.panel.id,t.value.element.getBoundingClientRect());return e}getAverageTabWidth(){if(this._tabs.length===0)return 0;let e=0;for(const t of this._tabs)e+=t.value.element.getBoundingClientRect().width;return e/this._tabs.length}handleDragOver(e){if(!this._animState)return;const t=e.clientX;let i=null;for(let n=0;n<this._tabs.length;n++){const o=this._tabs[n].value;if(o.panel.id===this._animState.sourceTabId)continue;const s=o.element.getBoundingClientRect(),a=s.left+s.width/2;if(t<a){i=n;break}i=n+1}i!==this._animState.currentInsertionIndex&&(this._animState.currentInsertionIndex=i,this.applyDragOverTransforms())}applyDragOverTransforms(){if(!this._animState||this._animState.currentInsertionIndex===null){this.resetTabTransforms();return}const e=this._animState.currentInsertionIndex,t=this._animState.tabPositions.get(this._animState.sourceTabId),i=t?t.width:this.getAverageTabWidth();let n=!1;for(let o=0;o<this._tabs.length;o++){const s=this._tabs[o].value;if(s.panel.id!==this._animState.sourceTabId)if(!n&&o>=e)s.element.style.marginLeft=`${i}px`,b(s.element,"dv-tab--shifting",!0),n=!0;else if(s.element.style.marginLeft){s.element.style.marginLeft="0px",b(s.element,"dv-tab--shifting",!0);const a=()=>{s.element.style.removeProperty("margin-left"),b(s.element,"dv-tab--shifting",!1),s.element.removeEventListener("transitionend",a)};s.element.addEventListener("transitionend",a)}else b(s.element,"dv-tab--shifting",!1)}}resetTabTransforms(){for(const e of this._tabs)e.value.element.style.removeProperty("margin-left"),e.value.element.style.removeProperty("transform"),b(e.value.element,"dv-tab--shifting",!1)}resetDragAnimation(){this.resetTabTransforms(),this._animState=null;for(const e of this._tabs)b(e.value.element,"dv-tab--dragging",!1)}runFlipAnimation(e,t,i=!1,n){let o=!1;for(let s=0;s<this._tabs.length;s++){const a=this._tabs[s],d=a.value.panel.id;if(d===t){if(i){const v=a.value.element.getBoundingClientRect();a.value.element.style.transform=`translateX(${v.width}px)`,b(a.value.element,"dv-tab--shifting",!0),o=!0}continue}if(n!==void 0&&(s<n.from||s>n.to))continue;const l=e.get(d);if(!l)continue;const h=a.value.element.getBoundingClientRect(),c=l.left-h.left;Math.abs(c)<1||(a.value.element.style.transform=`translateX(${c}px)`,b(a.value.element,"dv-tab--shifting",!0),o=!0)}o&&requestAnimationFrame(()=>{for(const a of this._tabs)a.value.element.style.transform&&(a.value.element.style.transform="");const s=a=>{if(a.propertyName==="transform"){this._tabsList.removeEventListener("transitionend",s);for(const d of this._tabs)b(d.value.element,"dv-tab--shifting",!1)}};this._tabsList.addEventListener("transitionend",s)})}}const lt=r=>{const e=document.createElementNS("http://www.w3.org/2000/svg","svg");e.setAttributeNS(null,"height",r.height),e.setAttributeNS(null,"width",r.width),e.setAttributeNS(null,"viewBox",r.viewbox),e.setAttributeNS(null,"aria-hidden","false"),e.setAttributeNS(null,"focusable","false"),e.classList.add("dv-svg");const t=document.createElementNS("http://www.w3.org/2000/svg","path");return t.setAttributeNS(null,"d",r.path),e.appendChild(t),e},_i=()=>lt({width:"11",height:"11",viewbox:"0 0 28 28",path:"M2.1 27.3L0 25.2L11.55 13.65L0 2.1L2.1 0L13.65 11.55L25.2 0L27.3 2.1L15.75 13.65L27.3 25.2L25.2 27.3L13.65 15.75L2.1 27.3Z"}),xi=()=>lt({width:"11",height:"11",viewbox:"0 0 15 25",path:"M2.15 24.1L0 21.95L9.9 12.05L0 2.15L2.15 0L14.2 12.05L2.15 24.1Z"});function Di(){const r=document.createElement("div");r.className="dv-tabs-overflow-dropdown-default";const e=document.createElement("span");e.textContent="";const t=xi();return r.appendChild(t),r.appendChild(e),{element:r,update:i=>{e.textContent=`${i.tabs}`}}}class yi extends z{get onTabDragStart(){return this.tabs.onTabDragStart}get panels(){return this.tabs.panels}get size(){return this.tabs.size}get hidden(){return this._hidden}set hidden(e){this._hidden=e,this.element.style.display=e?"none":""}get direction(){return this._direction}set direction(e){this._direction=e,e==="vertical"?(ee(this._element,"dv-groupview-header-vertical"),ee(this.rightActionsContainer,"dv-right-actions-container-vertical"),this.tabs.direction=e):(Q(this._element,"dv-groupview-header-vertical"),Q(this.rightActionsContainer,"dv-right-actions-container-vertical"),this.tabs.direction=e)}get element(){return this._element}constructor(e,t){super(),this.accessor=e,this.group=t,this._hidden=!1,this._direction="horizontal",this.dropdownPart=null,this._overflowTabs=[],this._dropdownDisposable=new U,this._onDrop=new p,this.onDrop=this._onDrop.event,this._onGroupDragStart=new p,this.onGroupDragStart=this._onGroupDragStart.event,this._onWillShowOverlay=new p,this.onWillShowOverlay=this._onWillShowOverlay.event,this._element=document.createElement("div"),this._element.className="dv-tabs-and-actions-container",b(this._element,"dv-full-width-single-tab",this.accessor.options.singleTabMode==="fullwidth"),this.rightActionsContainer=document.createElement("div"),this.rightActionsContainer.className="dv-right-actions-container",this.leftActionsContainer=document.createElement("div"),this.leftActionsContainer.className="dv-left-actions-container",this.preActionsContainer=document.createElement("div"),this.preActionsContainer.className="dv-pre-actions-container",this.tabs=new wi(t,e,{showTabsOverflowControl:!e.options.disableTabsOverflowList}),this.voidContainer=new bi(this.accessor,this.group),this._element.appendChild(this.preActionsContainer),this._element.appendChild(this.tabs.element),this._element.appendChild(this.leftActionsContainer),this._element.appendChild(this.voidContainer.element),this._element.appendChild(this.rightActionsContainer),this.addDisposables(this.tabs.onDrop(i=>this._onDrop.fire(i)),this.tabs.onWillShowOverlay(i=>this._onWillShowOverlay.fire(i)),e.onDidOptionsChange(()=>{this.tabs.showTabsOverflowControl=!e.options.disableTabsOverflowList}),this.tabs.onOverflowTabsChange(i=>{this.toggleDropdown(i)}),this.tabs,this._onWillShowOverlay,this._onDrop,this._onGroupDragStart,this.voidContainer,this.voidContainer.onDragStart(i=>{this._onGroupDragStart.fire({nativeEvent:i,group:this.group})}),this.voidContainer.onDrop(i=>{this._onDrop.fire({event:i.nativeEvent,index:this.tabs.size})}),this.voidContainer.onWillShowOverlay(i=>{this._onWillShowOverlay.fire(new ye(i,{kind:"header_space",panel:this.group.activePanel,api:this.accessor.api,group:this.group,getData:B}))}),A(this.voidContainer.element,"pointerdown",i=>{if(i.defaultPrevented)return;if(!this.accessor.options.disableFloatingGroups&&i.shiftKey&&this.group.api.location.type!=="floating"){i.preventDefault();const{top:o,left:s}=this.element.getBoundingClientRect(),{top:a,left:d}=this.accessor.element.getBoundingClientRect();this.accessor.addFloatingGroup(this.group,{x:s-d+20,y:o-a+20,inDragMode:!0})}}))}show(){this.hidden||(this.element.style.display="")}hide(){this._element.style.display="none"}setRightActionsElement(e){this.rightActions!==e&&(this.rightActions&&(this.rightActions.remove(),this.rightActions=void 0),e&&(this.rightActionsContainer.appendChild(e),this.rightActions=e))}setLeftActionsElement(e){this.leftActions!==e&&(this.leftActions&&(this.leftActions.remove(),this.leftActions=void 0),e&&(this.leftActionsContainer.appendChild(e),this.leftActions=e))}setPrefixActionsElement(e){this.preActions!==e&&(this.preActions&&(this.preActions.remove(),this.preActions=void 0),e&&(this.preActionsContainer.appendChild(e),this.preActions=e))}isActive(e){return this.tabs.isActive(e)}indexOf(e){return this.tabs.indexOf(e)}setActive(e){}delete(e){this.tabs.delete(e),this.updateClassnames()}setActivePanel(e){this.tabs.setActivePanel(e)}openPanel(e,t=this.tabs.size){this.tabs.openPanel(e,t),this.updateClassnames()}closePanel(e){this.delete(e.id)}updateClassnames(){b(this._element,"dv-single-tab",this.size===1)}toggleDropdown(e){const t=e.reset?[]:e.tabs;if(this._overflowTabs=t,this._overflowTabs.length>0&&this.dropdownPart){this.dropdownPart.update({tabs:t.length});return}if(this._overflowTabs.length===0){this._dropdownDisposable.dispose();return}const i=document.createElement("div");i.className="dv-tabs-overflow-dropdown-root";const n=Di();n.update({tabs:t.length}),this.dropdownPart=n,i.appendChild(n.element),this.rightActionsContainer.prepend(i),this._dropdownDisposable.value=new z(R.from(()=>{var o,s;i.remove(),(s=(o=this.dropdownPart)===null||o===void 0?void 0:o.dispose)===null||s===void 0||s.call(o),this.dropdownPart=null}),A(i,"pointerdown",o=>{o.preventDefault()},{capture:!0}),A(i,"click",o=>{const s=document.createElement("div");s.style.overflow="auto",s.className="dv-tabs-overflow-container";for(const d of this.tabs.tabs.filter(l=>this._overflowTabs.includes(l.panel.id))){const l=this.group.panels.find(m=>m===d.panel),c=l.view.createTabRenderer("headerOverflow").element,v=document.createElement("div");b(v,"dv-tab",!0),b(v,"dv-active-tab",l.api.isActive),b(v,"dv-inactive-tab",!l.api.isActive),v.addEventListener("click",m=>{this.accessor.popupService.close(),!m.defaultPrevented&&(d.element.scrollIntoView(),d.panel.api.setActive())}),v.appendChild(c),s.appendChild(v)}const a=Bt(i);this.accessor.popupService.openPopover(s,{x:o.clientX,y:o.clientY,zIndex:a?.style.zIndex?`calc(${a.style.zIndex} * 2)`:void 0})}))}updateDragAndDropState(){this.tabs.updateDragAndDropState(),this.voidContainer.updateDragAndDropState()}}class ht extends kt{constructor(e,t,i,n,o){super(),this.nativeEvent=e,this.target=t,this.position=i,this.getData=n,this.group=o}}const Ue=Object.keys({disableAutoResizing:void 0,hideBorders:void 0,singleTabMode:void 0,disableFloatingGroups:void 0,floatingGroupBounds:void 0,popoutUrl:void 0,defaultRenderer:void 0,defaultHeaderPosition:void 0,debug:void 0,rootOverlayModel:void 0,locked:void 0,disableDnd:void 0,className:void 0,noPanelsOverlay:void 0,dndEdges:void 0,theme:void 0,disableTabsOverflowList:void 0,scrollbars:void 0,tabAnimation:void 0});function Ci(r){return!!r.referencePanel}function Ai(r){return!!r.referenceGroup}function zi(r){return!!r.referencePanel}function Pi(r){return!!r.referenceGroup}class Me extends Oe{get nativeEvent(){return this.options.nativeEvent}get position(){return this.options.position}get panel(){return this.options.panel}get group(){return this.options.group}get api(){return this.options.api}constructor(e){super(),this.options=e}getData(){return this.options.getData()}}class ct extends Me{get kind(){return this._kind}constructor(e){super(e),this._kind=e.kind}}class ki extends z{get element(){throw new Error("dockview: not supported")}get activePanel(){return this._activePanel}get locked(){return this._locked}set locked(e){this._locked=e,b(this.container,"dv-locked-groupview",e==="no-drop-target"||e)}get isActive(){return this._isGroupActive}get panels(){return this._panels}get size(){return this._panels.length}get isEmpty(){return this._panels.length===0}get hasWatermark(){return!!(this.watermark&&this.container.contains(this.watermark.element))}get header(){return this.tabsContainer}get isContentFocused(){return document.activeElement?Se(document.activeElement,this.contentContainer.element):!1}get headerPosition(){var e;return(e=this._headerPosition)!==null&&e!==void 0?e:"top"}set headerPosition(e){var t;this._headerPosition=e,Q(this.container,"dv-groupview-header-top","dv-groupview-header-bottom","dv-groupview-header-left","dv-groupview-header-right"),ee(this.container,`dv-groupview-header-${e}`);const i=e==="top"||e==="bottom"?"horizontal":"vertical";this.tabsContainer.direction=i,this.header.direction=i,!((t=this._activePanel)===null||t===void 0)&&t.layout&&this._activePanel.layout(this._width,this._height),(this._leftHeaderActions||this._rightHeaderActions||this._prefixHeaderActions)&&this.updateHeaderActions()}get location(){return this._location}set location(e){switch(this._location=e,b(this.container,"dv-groupview-floating",!1),b(this.container,"dv-groupview-popout",!1),e.type){case"grid":this.contentContainer.dropTarget.setTargetZones(["top","bottom","left","right","center"]);break;case"floating":this.contentContainer.dropTarget.setTargetZones(["center"]),this.contentContainer.dropTarget.setTargetZones(e?["center"]:["top","bottom","left","right","center"]),b(this.container,"dv-groupview-floating",!0);break;case"popout":this.contentContainer.dropTarget.setTargetZones(["center"]),b(this.container,"dv-groupview-popout",!0);break}this.groupPanel.api._onDidLocationChange.fire({location:this.location})}constructor(e,t,i,n,o){var s,a;super(),this.container=e,this.accessor=t,this.id=i,this.options=n,this.groupPanel=o,this._isGroupActive=!1,this._locked=!1,this._rightHeaderActionsDisposable=new U,this._leftHeaderActionsDisposable=new U,this._prefixHeaderActionsDisposable=new U,this._location={type:"grid"},this.mostRecentlyUsed=[],this._overwriteRenderContainer=null,this._overwriteDropTargetContainer=null,this._onDidChange=new p,this.onDidChange=this._onDidChange.event,this._width=0,this._height=0,this._panels=[],this._panelDisposables=new Map,this._onMove=new p,this.onMove=this._onMove.event,this._onDidDrop=new p,this.onDidDrop=this._onDidDrop.event,this._onWillDrop=new p,this.onWillDrop=this._onWillDrop.event,this._onWillShowOverlay=new p,this.onWillShowOverlay=this._onWillShowOverlay.event,this._onTabDragStart=new p,this.onTabDragStart=this._onTabDragStart.event,this._onGroupDragStart=new p,this.onGroupDragStart=this._onGroupDragStart.event,this._onDidAddPanel=new p,this.onDidAddPanel=this._onDidAddPanel.event,this._onDidPanelTitleChange=new p,this.onDidPanelTitleChange=this._onDidPanelTitleChange.event,this._onDidPanelParametersChange=new p,this.onDidPanelParametersChange=this._onDidPanelParametersChange.event,this._onDidRemovePanel=new p,this.onDidRemovePanel=this._onDidRemovePanel.event,this._onDidActivePanelChange=new p,this.onDidActivePanelChange=this._onDidActivePanelChange.event,this._onUnhandledDragOverEvent=new p,this.onUnhandledDragOverEvent=this._onUnhandledDragOverEvent.event,b(this.container,"dv-groupview",!0),this._api=new xe(this.accessor),this.tabsContainer=new yi(this.accessor,this.groupPanel),this.contentContainer=new vi(this.accessor,this),e.append(this.tabsContainer.element,this.contentContainer.element),this.header.hidden=!!n.hideHeader,this.locked=(s=n.locked)!==null&&s!==void 0?s:!1,this.headerPosition=(a=n.headerPosition)!==null&&a!==void 0?a:t.defaultHeaderPosition,this.addDisposables(this._onTabDragStart,this._onGroupDragStart,this._onWillShowOverlay,this._rightHeaderActionsDisposable,this._leftHeaderActionsDisposable,this._prefixHeaderActionsDisposable,this.tabsContainer.onTabDragStart(d=>{this._onTabDragStart.fire(d)}),this.tabsContainer.onGroupDragStart(d=>{this._onGroupDragStart.fire(d)}),this.tabsContainer.onDrop(d=>{this.handleDropEvent("header",d.event,"center",d.index)}),this.contentContainer.onDidFocus(()=>{this.accessor.doSetGroupActive(this.groupPanel)}),this.contentContainer.onDidBlur(()=>{}),this.contentContainer.dropTarget.onDrop(d=>{this.handleDropEvent("content",d.nativeEvent,d.position)}),this.tabsContainer.onWillShowOverlay(d=>{this._onWillShowOverlay.fire(d)}),this.contentContainer.dropTarget.onWillShowOverlay(d=>{this._onWillShowOverlay.fire(new ye(d,{kind:"content",panel:this.activePanel,api:this._api,group:this.groupPanel,getData:B}))}),this._onMove,this._onDidChange,this._onDidDrop,this._onWillDrop,this._onDidAddPanel,this._onDidRemovePanel,this._onDidActivePanelChange,this._onUnhandledDragOverEvent,this._onDidPanelTitleChange,this._onDidPanelParametersChange)}focusContent(){this.contentContainer.element.focus()}set renderContainer(e){this.panels.forEach(t=>{this.renderContainer.detatch(t)}),this._overwriteRenderContainer=e,this.panels.forEach(t=>{this.rerender(t)})}get renderContainer(){var e;return(e=this._overwriteRenderContainer)!==null&&e!==void 0?e:this.accessor.overlayRenderContainer}set dropTargetContainer(e){this._overwriteDropTargetContainer=e}get dropTargetContainer(){var e;return(e=this._overwriteDropTargetContainer)!==null&&e!==void 0?e:this.accessor.rootDropTargetContainer}initialize(){this.options.panels&&this.options.panels.forEach(e=>{this.doAddPanel(e)}),this.options.activePanel&&this.openPanel(this.options.activePanel),this.setActive(this.isActive,!0),this.updateContainer(),this.updateHeaderActions()}updateHeaderActions(){this.accessor.options.createRightHeaderActionComponent?(this._rightHeaderActions=this.accessor.options.createRightHeaderActionComponent(this.groupPanel),this._rightHeaderActionsDisposable.value=this._rightHeaderActions,this._rightHeaderActions.init({containerApi:this._api,api:this.groupPanel.api,group:this.groupPanel}),this.tabsContainer.setRightActionsElement(this._rightHeaderActions.element)):(this._rightHeaderActions=void 0,this._rightHeaderActionsDisposable.dispose(),this.tabsContainer.setRightActionsElement(void 0)),this.accessor.options.createLeftHeaderActionComponent?(this._leftHeaderActions=this.accessor.options.createLeftHeaderActionComponent(this.groupPanel),this._leftHeaderActionsDisposable.value=this._leftHeaderActions,this._leftHeaderActions.init({containerApi:this._api,api:this.groupPanel.api,group:this.groupPanel}),this.tabsContainer.setLeftActionsElement(this._leftHeaderActions.element)):(this._leftHeaderActions=void 0,this._leftHeaderActionsDisposable.dispose(),this.tabsContainer.setLeftActionsElement(void 0)),this.accessor.options.createPrefixHeaderActionComponent?(this._prefixHeaderActions=this.accessor.options.createPrefixHeaderActionComponent(this.groupPanel),this._prefixHeaderActionsDisposable.value=this._prefixHeaderActions,this._prefixHeaderActions.init({containerApi:this._api,api:this.groupPanel.api,group:this.groupPanel}),this.tabsContainer.setPrefixActionsElement(this._prefixHeaderActions.element)):(this._prefixHeaderActions=void 0,this._prefixHeaderActionsDisposable.dispose(),this.tabsContainer.setPrefixActionsElement(void 0))}rerender(e){this.contentContainer.renderPanel(e,{asActive:!1})}indexOf(e){return this.tabsContainer.indexOf(e.id)}toJSON(){var e;const t={views:this.tabsContainer.panels,activeView:(e=this._activePanel)===null||e===void 0?void 0:e.id,id:this.id};return this.locked!==!1&&(t.locked=this.locked),this.header.hidden&&(t.hideHeader=!0),this.headerPosition!=="top"&&(t.headerPosition=this.headerPosition),t}moveToNext(e){e||(e={}),e.panel||(e.panel=this.activePanel);const t=e.panel?this.panels.indexOf(e.panel):-1;let i;if(t<this.panels.length-1)i=t+1;else if(!e.suppressRoll)i=0;else return;this.openPanel(this.panels[i])}moveToPrevious(e){if(e||(e={}),e.panel||(e.panel=this.activePanel),!e.panel)return;const t=this.panels.indexOf(e.panel);let i;if(t>0)i=t-1;else if(!e.suppressRoll)i=this.panels.length-1;else return;this.openPanel(this.panels[i])}containsPanel(e){return this.panels.includes(e)}init(e){}update(e){}focus(){var e;(e=this._activePanel)===null||e===void 0||e.focus()}openPanel(e,t={}){(typeof t.index!="number"||t.index>this.panels.length)&&(t.index=this.panels.length);const i=!!t.skipSetActive;if(e.updateParentGroup(this.groupPanel,{skipSetActive:t.skipSetActive}),this.doAddPanel(e,t.index,{skipSetActive:i}),this._activePanel===e){this.contentContainer.renderPanel(e,{asActive:!0});return}i||this.doSetActivePanel(e),t.skipSetGroupActive||this.accessor.doSetGroupActive(this.groupPanel),t.skipSetActive||this.updateContainer()}removePanel(e,t={skipSetActive:!1}){const i=typeof e=="string"?e:e.id,n=this._panels.find(o=>o.id===i);if(!n)throw new Error("invalid operation");return this._removePanel(n,t)}closeAllPanels(){if(this.panels.length>0){const e=[...this.panels];for(const t of e)this.doClose(t)}else this.accessor.removeGroup(this.groupPanel)}closePanel(e){this.doClose(e)}doClose(e){const t=this.panels.length===1&&this.accessor.groups.length===1;this.accessor.removePanel(e,t&&this.accessor.options.noPanelsOverlay==="emptyGroup"?{removeEmptyGroup:!1}:void 0)}isPanelActive(e){return this._activePanel===e}updateActions(e){this.tabsContainer.setRightActionsElement(e)}setActive(e,t=!1){!t&&this.isActive===e||(this._isGroupActive=e,b(this.container,"dv-active-group",e),b(this.container,"dv-inactive-group",!e),this.tabsContainer.setActive(this.isActive),!this._activePanel&&this.panels.length>0&&this.doSetActivePanel(this.panels[0]),this.updateContainer())}layout(e,t){var i;this._width=e,this._height=t,this.contentContainer.layout(this._width,this._height),!((i=this._activePanel)===null||i===void 0)&&i.layout&&this._activePanel.layout(this._width,this._height)}_removePanel(e,t){const i=this._activePanel===e;if(this.doRemovePanel(e),i&&this.panels.length>0){const n=this.mostRecentlyUsed[0];this.openPanel(n,{skipSetActive:t.skipSetActive,skipSetGroupActive:t.skipSetActiveGroup})}return this._activePanel&&this.panels.length===0&&this.doSetActivePanel(void 0),t.skipSetActive||this.updateContainer(),e}doRemovePanel(e){const t=this.panels.indexOf(e);if(this._activePanel===e&&this.contentContainer.closePanel(),this.tabsContainer.delete(e.id),this._panels.splice(t,1),this.mostRecentlyUsed.includes(e)){const n=this.mostRecentlyUsed.indexOf(e);this.mostRecentlyUsed.splice(n,1)}const i=this._panelDisposables.get(e.id);i&&(i.dispose(),this._panelDisposables.delete(e.id)),this._onDidRemovePanel.fire({panel:e})}doAddPanel(e,t=this.panels.length,i={skipSetActive:!1}){const o=this._panels.indexOf(e)>-1;this.tabsContainer.show(),this.contentContainer.show(),this.tabsContainer.openPanel(e,t),i.skipSetActive?e.api.renderer==="always"&&this.contentContainer.renderPanel(e,{asActive:!1}):this.contentContainer.openPanel(e),!o&&(this.updateMru(e),this.panels.splice(t,0,e),this._panelDisposables.set(e.id,new z(e.api.onDidTitleChange(s=>this._onDidPanelTitleChange.fire(s)),e.api.onDidParametersChange(s=>this._onDidPanelParametersChange.fire(s)))),this._onDidAddPanel.fire({panel:e}))}doSetActivePanel(e){this._activePanel!==e&&(this._activePanel=e,e&&(this.tabsContainer.setActivePanel(e),this.contentContainer.openPanel(e),e.layout(this._width,this._height),this.updateMru(e),this.contentContainer.refreshFocusState(),this._onDidActivePanelChange.fire({panel:e})))}updateMru(e){this.mostRecentlyUsed.includes(e)&&this.mostRecentlyUsed.splice(this.mostRecentlyUsed.indexOf(e),1),this.mostRecentlyUsed=[e,...this.mostRecentlyUsed]}updateContainer(){var e,t;if(this.panels.forEach(i=>i.runEvents()),this.isEmpty&&!this.watermark){const i=this.accessor.createWatermarkComponent();i.init({containerApi:this._api,group:this.groupPanel}),this.watermark=i,A(this.watermark.element,"pointerdown",()=>{this.isActive||this.accessor.doSetGroupActive(this.groupPanel)}),this.contentContainer.element.appendChild(this.watermark.element)}!this.isEmpty&&this.watermark&&(this.watermark.element.remove(),(t=(e=this.watermark).dispose)===null||t===void 0||t.call(e),this.watermark=void 0)}canDisplayOverlay(e,t,i){const n=new ht(e,i,t,B,this.accessor.getPanel(this.id));return this._onUnhandledDragOverEvent.fire(n),n.isAccepted}handleDropEvent(e,t,i,n){if(this.locked==="no-drop-target")return;function o(){switch(e){case"header":return typeof n=="number"?"tab":"header_space";case"content":return"content"}}const s=typeof n=="number"?this.panels[n]:void 0,a=new ct({nativeEvent:t,position:i,panel:s,getData:()=>B(),kind:o(),group:this.groupPanel,api:this._api});if(this._onWillDrop.fire(a),a.defaultPrevented)return;const d=B();if(d&&d.viewId===this.accessor.id){if(e==="content"&&d.groupId===this.id&&(i==="center"||d.panelId===null)||e==="header"&&d.groupId===this.id&&d.panelId===null)return;if(d.panelId===null){const{groupId:m}=d;this._onMove.fire({target:i,groupId:m,index:n});return}if(this.tabsContainer.indexOf(d.panelId)!==-1&&this.tabsContainer.size===1)return;const{groupId:h,panelId:c}=d;if(this.id===h&&!i&&this.tabsContainer.indexOf(c)===n)return;this._onMove.fire({target:i,groupId:d.groupId,itemId:d.panelId,index:n})}else this._onDidDrop.fire(new Me({nativeEvent:t,position:i,panel:s,getData:()=>B(),group:this.groupPanel,api:this._api}))}updateDragAndDropState(){this.tabsContainer.updateDragAndDropState()}dispose(){var e,t,i;super.dispose(),(e=this.watermark)===null||e===void 0||e.element.remove(),(i=(t=this.watermark)===null||t===void 0?void 0:t.dispose)===null||i===void 0||i.call(t),this.watermark=void 0;for(const n of this.panels)n.dispose();this.tabsContainer.dispose(),this.contentContainer.dispose()}}class Ve extends pi{constructor(e,t,i){super(e,t),this._onDidConstraintsChangeInternal=new p,this.onDidConstraintsChangeInternal=this._onDidConstraintsChangeInternal.event,this._onDidConstraintsChange=new p,this.onDidConstraintsChange=this._onDidConstraintsChange.event,this._onDidSizeChange=new p,this.onDidSizeChange=this._onDidSizeChange.event,this.addDisposables(this._onDidConstraintsChangeInternal,this._onDidConstraintsChange,this._onDidSizeChange),i&&this.initialize(i)}setConstraints(e){this._onDidConstraintsChangeInternal.fire(e)}setSize(e){this._onDidSizeChange.fire(e)}}class Si extends ui{get priority(){return this._priority}get snap(){return this._snap}get minimumWidth(){return this.__minimumWidth()}get minimumHeight(){return this.__minimumHeight()}get maximumHeight(){return this.__maximumHeight()}get maximumWidth(){return this.__maximumWidth()}__minimumWidth(){const e=typeof this._minimumWidth=="function"?this._minimumWidth():this._minimumWidth;return e!==this._evaluatedMinimumWidth&&(this._evaluatedMinimumWidth=e,this.updateConstraints()),e}__maximumWidth(){const e=typeof this._maximumWidth=="function"?this._maximumWidth():this._maximumWidth;return e!==this._evaluatedMaximumWidth&&(this._evaluatedMaximumWidth=e,this.updateConstraints()),e}__minimumHeight(){const e=typeof this._minimumHeight=="function"?this._minimumHeight():this._minimumHeight;return e!==this._evaluatedMinimumHeight&&(this._evaluatedMinimumHeight=e,this.updateConstraints()),e}__maximumHeight(){const e=typeof this._maximumHeight=="function"?this._maximumHeight():this._maximumHeight;return e!==this._evaluatedMaximumHeight&&(this._evaluatedMaximumHeight=e,this.updateConstraints()),e}get isActive(){return this.api.isActive}get isVisible(){return this.api.isVisible}constructor(e,t,i,n){super(e,t,n??new Ve(e,t)),this._evaluatedMinimumWidth=0,this._evaluatedMaximumWidth=Number.MAX_SAFE_INTEGER,this._evaluatedMinimumHeight=0,this._evaluatedMaximumHeight=Number.MAX_SAFE_INTEGER,this._minimumWidth=0,this._minimumHeight=0,this._maximumWidth=Number.MAX_SAFE_INTEGER,this._maximumHeight=Number.MAX_SAFE_INTEGER,this._snap=!1,this._onDidChange=new p,this.onDidChange=this._onDidChange.event,typeof i?.minimumWidth=="number"&&(this._minimumWidth=i.minimumWidth),typeof i?.maximumWidth=="number"&&(this._maximumWidth=i.maximumWidth),typeof i?.minimumHeight=="number"&&(this._minimumHeight=i.minimumHeight),typeof i?.maximumHeight=="number"&&(this._maximumHeight=i.maximumHeight),this.api.initialize(this),this.addDisposables(this.api.onWillVisibilityChange(o=>{const{isVisible:s}=o,{accessor:a}=this._params;a.setVisible(this,s)}),this.api.onActiveChange(()=>{const{accessor:o}=this._params;o.doSetGroupActive(this)}),this.api.onDidConstraintsChangeInternal(o=>{(typeof o.minimumWidth=="number"||typeof o.minimumWidth=="function")&&(this._minimumWidth=o.minimumWidth),(typeof o.minimumHeight=="number"||typeof o.minimumHeight=="function")&&(this._minimumHeight=o.minimumHeight),(typeof o.maximumWidth=="number"||typeof o.maximumWidth=="function")&&(this._maximumWidth=o.maximumWidth),(typeof o.maximumHeight=="number"||typeof o.maximumHeight=="function")&&(this._maximumHeight=o.maximumHeight)}),this.api.onDidSizeChange(o=>{this._onDidChange.fire({height:o.height,width:o.width})}),this._onDidChange)}setVisible(e){this.api._onDidVisibilityChange.fire({isVisible:e})}setActive(e){this.api._onDidActiveChange.fire({isActive:e})}init(e){e.maximumHeight&&(this._maximumHeight=e.maximumHeight),e.minimumHeight&&(this._minimumHeight=e.minimumHeight),e.maximumWidth&&(this._maximumWidth=e.maximumWidth),e.minimumWidth&&(this._minimumWidth=e.minimumWidth),this._priority=e.priority,this._snap=!!e.snap,super.init(e),typeof e.isVisible=="boolean"&&this.setVisible(e.isVisible)}updateConstraints(){this.api._onDidConstraintsChange.fire({minimumWidth:this._evaluatedMinimumWidth,maximumWidth:this._evaluatedMaximumWidth,minimumHeight:this._evaluatedMinimumHeight,maximumHeight:this._evaluatedMaximumHeight})}toJSON(){const e=super.toJSON(),t=n=>n===Number.MAX_SAFE_INTEGER?void 0:n,i=n=>n<=0?void 0:n;return Object.assign(Object.assign({},e),{minimumHeight:i(this.minimumHeight),maximumHeight:t(this.maximumHeight),minimumWidth:i(this.minimumWidth),maximumWidth:t(this.maximumWidth),snap:this.snap,priority:this.priority})}}const oe="dockview: DockviewGroupPanelApiImpl not initialized";class Ei extends Ve{get location(){if(!this._group)throw new Error(oe);return this._group.model.location}constructor(e,t){super(e,"__dockviewgroup__"),this.accessor=t,this._onDidLocationChange=new p,this.onDidLocationChange=this._onDidLocationChange.event,this._onDidActivePanelChange=new p,this.onDidActivePanelChange=this._onDidActivePanelChange.event,this.addDisposables(this._onDidLocationChange,this._onDidActivePanelChange,this._onDidVisibilityChange.event(i=>{i.isVisible&&this._pendingSize&&(super.setSize(this._pendingSize),this._pendingSize=void 0)}))}setSize(e){this._pendingSize=Object.assign({},e),super.setSize(e)}close(){if(this._group)return this.accessor.removeGroup(this._group)}getWindow(){return this.location.type==="popout"?this.location.getWindow():window}setHeaderPosition(e){if(!this._group)throw new Error(oe);this._group.model.headerPosition=e}getHeaderPosition(){if(!this._group)throw new Error(oe);return this._group.model.headerPosition}moveTo(e){var t,i,n,o;if(!this._group)throw new Error(oe);const s=(t=e.group)!==null&&t!==void 0?t:this.accessor.addGroup({direction:si((i=e.position)!==null&&i!==void 0?i:"right"),skipSetActive:(n=e.skipSetActive)!==null&&n!==void 0?n:!1});this.accessor.moveGroupOrPanel({from:{groupId:this._group.id},to:{group:s,position:e.group&&(o=e.position)!==null&&o!==void 0?o:"center",index:e.index},skipSetActive:e.skipSetActive})}maximize(){if(!this._group)throw new Error(oe);this.location.type==="grid"&&this.accessor.maximizeGroup(this._group)}isMaximized(){if(!this._group)throw new Error(oe);return this.accessor.isMaximizedGroup(this._group)}exitMaximized(){if(!this._group)throw new Error(oe);this.isMaximized()&&this.accessor.exitMaximizedGroup()}initialize(e){this._group=e}}const Ii=100,Gi=100;class je extends Si{get minimumWidth(){var e;if(typeof this._explicitConstraints.minimumWidth=="number")return this._explicitConstraints.minimumWidth;const t=(e=this.activePanel)===null||e===void 0?void 0:e.minimumWidth;return typeof t=="number"?t:super.__minimumWidth()}get minimumHeight(){var e;if(typeof this._explicitConstraints.minimumHeight=="number")return this._explicitConstraints.minimumHeight;const t=(e=this.activePanel)===null||e===void 0?void 0:e.minimumHeight;return typeof t=="number"?t:super.__minimumHeight()}get maximumWidth(){var e;if(typeof this._explicitConstraints.maximumWidth=="number")return this._explicitConstraints.maximumWidth;const t=(e=this.activePanel)===null||e===void 0?void 0:e.maximumWidth;return typeof t=="number"?t:super.__maximumWidth()}get maximumHeight(){var e;if(typeof this._explicitConstraints.maximumHeight=="number")return this._explicitConstraints.maximumHeight;const t=(e=this.activePanel)===null||e===void 0?void 0:e.maximumHeight;return typeof t=="number"?t:super.__maximumHeight()}get panels(){return this._model.panels}get activePanel(){return this._model.activePanel}get size(){return this._model.size}get model(){return this._model}get locked(){return this._model.locked}set locked(e){this._model.locked=e}get header(){return this._model.header}constructor(e,t,i){var n,o,s,a,d,l;super(t,"groupview_default",{minimumHeight:(o=(n=i.constraints)===null||n===void 0?void 0:n.minimumHeight)!==null&&o!==void 0?o:Gi,minimumWidth:(a=(s=i.constraints)===null||s===void 0?void 0:s.minimumWidth)!==null&&a!==void 0?a:Ii,maximumHeight:(d=i.constraints)===null||d===void 0?void 0:d.maximumHeight,maximumWidth:(l=i.constraints)===null||l===void 0?void 0:l.maximumWidth},new Ei(t,e)),this._explicitConstraints={},this.api.initialize(this),this._model=new ki(this.element,e,t,i,this),this.addDisposables(this.model.onDidActivePanelChange(h=>{this.api._onDidActivePanelChange.fire(h)}),this.api.onDidConstraintsChangeInternal(h=>{h.minimumWidth!==void 0&&(this._explicitConstraints.minimumWidth=typeof h.minimumWidth=="function"?h.minimumWidth():h.minimumWidth),h.minimumHeight!==void 0&&(this._explicitConstraints.minimumHeight=typeof h.minimumHeight=="function"?h.minimumHeight():h.minimumHeight),h.maximumWidth!==void 0&&(this._explicitConstraints.maximumWidth=typeof h.maximumWidth=="function"?h.maximumWidth():h.maximumWidth),h.maximumHeight!==void 0&&(this._explicitConstraints.maximumHeight=typeof h.maximumHeight=="function"?h.maximumHeight():h.maximumHeight)}))}focus(){this.api.isActive||this.api.setActive(),super.focus()}initialize(){this._model.initialize()}setActive(e){super.setActive(e),this.model.setActive(e)}layout(e,t){super.layout(e,t),this.model.layout(e,t)}getComponent(){return this._model}toJSON(){return this.model.toJSON()}}const Ti={className:"dockview-theme-abyss"};class Oi extends Ve{get location(){return this.group.api.location}get title(){return this.panel.title}get isGroupActive(){return this.group.isActive}get renderer(){return this.panel.renderer}set group(e){const t=this._group;this._group!==e&&(this._group=e,this._onDidGroupChange.fire({}),this.setupGroupEventListeners(t),this._onDidLocationChange.fire({location:this.group.api.location}))}get group(){return this._group}get tabComponent(){return this._tabComponent}constructor(e,t,i,n,o){super(e.id,n),this.panel=e,this.accessor=i,this._onDidTitleChange=new p,this.onDidTitleChange=this._onDidTitleChange.event,this._onDidActiveGroupChange=new p,this.onDidActiveGroupChange=this._onDidActiveGroupChange.event,this._onDidGroupChange=new p,this.onDidGroupChange=this._onDidGroupChange.event,this._onDidRendererChange=new p,this.onDidRendererChange=this._onDidRendererChange.event,this._onDidLocationChange=new p,this.onDidLocationChange=this._onDidLocationChange.event,this.groupEventsDisposable=new U,this._tabComponent=o,this.initialize(e),this._group=t,this.setupGroupEventListeners(),this.addDisposables(this.groupEventsDisposable,this._onDidRendererChange,this._onDidTitleChange,this._onDidGroupChange,this._onDidActiveGroupChange,this._onDidLocationChange)}getWindow(){return this.group.api.getWindow()}moveTo(e){var t,i;this.accessor.moveGroupOrPanel({from:{groupId:this._group.id,panelId:this.panel.id},to:{group:(t=e.group)!==null&&t!==void 0?t:this._group,position:e.group&&(i=e.position)!==null&&i!==void 0?i:"center",index:e.index},skipSetActive:e.skipSetActive})}setTitle(e){this.panel.setTitle(e)}setRenderer(e){this.panel.setRenderer(e)}close(){this.group.model.closePanel(this.panel)}maximize(){this.group.api.maximize()}isMaximized(){return this.group.api.isMaximized()}exitMaximized(){this.group.api.exitMaximized()}setupGroupEventListeners(e){var t;let i=(t=e?.isActive)!==null&&t!==void 0?t:!1;this.groupEventsDisposable.value=new z(this.group.api.onDidVisibilityChange(n=>{const o=!n.isVisible&&this.isVisible,s=n.isVisible&&!this.isVisible,a=this.group.model.isPanelActive(this.panel);(o||s&&a)&&this._onDidVisibilityChange.fire(n)}),this.group.api.onDidLocationChange(n=>{this.group===this.panel.group&&this._onDidLocationChange.fire(n)}),this.group.api.onDidActiveChange(()=>{this.group===this.panel.group&&i!==this.isGroupActive&&(i=this.isGroupActive,this._onDidActiveGroupChange.fire({isActive:this.isGroupActive}))}))}}class ce extends z{get params(){return this._params}get title(){return this._title}get group(){return this._group}get renderer(){var e;return(e=this._renderer)!==null&&e!==void 0?e:this.accessor.renderer}get minimumWidth(){return this._minimumWidth}get minimumHeight(){return this._minimumHeight}get maximumWidth(){return this._maximumWidth}get maximumHeight(){return this._maximumHeight}constructor(e,t,i,n,o,s,a,d){super(),this.id=e,this.accessor=n,this.containerApi=o,this.view=a,this._renderer=d.renderer,this._group=s,this._minimumWidth=d.minimumWidth,this._minimumHeight=d.minimumHeight,this._maximumWidth=d.maximumWidth,this._maximumHeight=d.maximumHeight,this.api=new Oi(this,this._group,n,t,i),this.addDisposables(this.api.onActiveChange(()=>{n.setActivePanel(this)}),this.api.onDidSizeChange(l=>{this.group.api.setSize(l)}),this.api.onDidRendererChange(()=>{this.group.model.rerender(this)}))}init(e){this._params=e.params,this.view.init(Object.assign(Object.assign({},e),{api:this.api,containerApi:this.containerApi})),this.setTitle(e.title)}focus(){const e=new at;this.api._onWillFocus.fire(e),!e.defaultPrevented&&(this.api.isActive||this.api.setActive())}toJSON(){return{id:this.id,contentComponent:this.view.contentComponent,tabComponent:this.view.tabComponent,params:Object.keys(this._params||{}).length>0?this._params:void 0,title:this.title,renderer:this._renderer,minimumHeight:this._minimumHeight,maximumHeight:this._maximumHeight,minimumWidth:this._minimumWidth,maximumWidth:this._maximumWidth}}setTitle(e){e!==this.title&&(this._title=e,this.api._onDidTitleChange.fire({title:e}))}setRenderer(e){e!==this.renderer&&(this._renderer=e,this.api._onDidRendererChange.fire({renderer:e}))}update(e){var t;this._params=Object.assign(Object.assign({},(t=this._params)!==null&&t!==void 0?t:{}),e.params);for(const i of Object.keys(e.params))e.params[i]===void 0&&delete this._params[i];this.view.update({params:this._params})}updateFromStateModel(e){var t,i,n;this._maximumHeight=e.maximumHeight,this._minimumHeight=e.minimumHeight,this._maximumWidth=e.maximumWidth,this._minimumWidth=e.minimumWidth,this.update({params:(t=e.params)!==null&&t!==void 0?t:{}}),this.setTitle((i=e.title)!==null&&i!==void 0?i:this.id),this.setRenderer((n=e.renderer)!==null&&n!==void 0?n:this.accessor.renderer)}updateParentGroup(e,t){this._group=e,this.api.group=this._group;const i=this._group.model.isPanelActive(this),n=this.group.api.isActive&&i;t?.skipSetActive||this.api.isActive!==n&&this.api._onDidActiveChange.fire({isActive:this.group.api.isActive&&i}),this.api.isVisible!==i&&this.api._onDidVisibilityChange.fire({isVisible:i})}runEvents(){const e=this._group.model.isPanelActive(this),t=this.group.api.isActive&&e;this.api.isActive!==t&&this.api._onDidActiveChange.fire({isActive:this.group.api.isActive&&e}),this.api.isVisible!==e&&this.api._onDidVisibilityChange.fire({isVisible:e})}layout(e,t){this.api._onDidDimensionChange.fire({width:e,height:t}),this.view.layout(e,t)}dispose(){this.api.dispose(),this.view.dispose()}}class Ze extends z{get element(){return this._element}constructor(){super(),this._element=document.createElement("div"),this._element.className="dv-default-tab",this._content=document.createElement("div"),this._content.className="dv-default-tab-content",this.action=document.createElement("div"),this.action.className="dv-default-tab-action",this.action.appendChild(_i()),this._element.appendChild(this._content),this._element.appendChild(this.action),this.render()}init(e){this._title=e.title,this.addDisposables(e.api.onDidTitleChange(t=>{this._title=t.title,this.render()}),A(this.action,"pointerdown",t=>{t.preventDefault()}),A(this.action,"click",t=>{t.defaultPrevented||(t.preventDefault(),e.api.close())})),this.render()}render(){var e;this._content.textContent!==this._title&&(this._content.textContent=(e=this._title)!==null&&e!==void 0?e:"")}}class pt{get content(){return this._content}get tab(){return this._tab}constructor(e,t,i,n){this.accessor=e,this.id=t,this.contentComponent=i,this.tabComponent=n,this._content=this.createContentComponent(this.id,i),this._tab=this.createTabComponent(this.id,n)}createTabRenderer(e){var t;const i=this.createTabComponent(this.id,this.tabComponent);return this._params&&i.init(Object.assign(Object.assign({},this._params),{tabLocation:e})),this._updateEvent&&((t=i.update)===null||t===void 0||t.call(i,this._updateEvent)),i}init(e){this._params=e,this.content.init(e),this.tab.init(Object.assign(Object.assign({},e),{tabLocation:"header"}))}layout(e,t){var i,n;(n=(i=this.content).layout)===null||n===void 0||n.call(i,e,t)}update(e){var t,i,n,o;this._updateEvent=e,(i=(t=this.content).update)===null||i===void 0||i.call(t,e),(o=(n=this.tab).update)===null||o===void 0||o.call(n,e)}dispose(){var e,t,i,n;(t=(e=this.content).dispose)===null||t===void 0||t.call(e),(n=(i=this.tab).dispose)===null||n===void 0||n.call(i)}createContentComponent(e,t){return this.accessor.options.createComponent({id:e,name:t})}createTabComponent(e,t){const i=t??this.accessor.options.defaultTabComponent;if(i){if(this.accessor.options.createTabComponent){const n=this.accessor.options.createTabComponent({id:e,name:i});return n||new Ze}console.warn(`dockview: tabComponent '${t}' was not found. falling back to the default tab.`)}return new Ze}}class Mi{constructor(e){this.accessor=e}fromJSON(e,t){var i,n;const o=e.id,s=e.params,a=e.title,d=e.view,l=d?d.content.id:(i=e.contentComponent)!==null&&i!==void 0?i:"unknown",h=d?(n=d.tab)===null||n===void 0?void 0:n.id:e.tabComponent,c=new pt(this.accessor,o,l,h),v=new ce(o,l,h,this.accessor,new xe(this.accessor),t,c,{renderer:e.renderer,minimumWidth:e.minimumWidth,minimumHeight:e.minimumHeight,maximumWidth:e.maximumWidth,maximumHeight:e.maximumHeight});return v.init({title:a??o,params:s??{}}),v}}class Vi extends z{get element(){return this._element}constructor(){super(),this._element=document.createElement("div"),this._element.className="dv-watermark"}init(e){}}class Li{constructor(){this._orderedList=[]}push(e){this._orderedList=[...this._orderedList.filter(t=>t!==e),e],this.update()}destroy(e){this._orderedList=this._orderedList.filter(t=>t!==e),this.update()}update(){for(let e=0;e<this._orderedList.length;e++)this._orderedList[e].setAttribute("aria-level",`${e}`),this._orderedList[e].style.zIndex=`calc(var(--dv-overlay-z-index, 999) + ${e*2})`}}const ge=new Li;class X extends z{set minimumInViewportWidth(e){this.options.minimumInViewportWidth=e}set minimumInViewportHeight(e){this.options.minimumInViewportHeight=e}get element(){return this._element}get isVisible(){return this._isVisible}constructor(e){super(),this.options=e,this._element=document.createElement("div"),this._onDidChange=new p,this.onDidChange=this._onDidChange.event,this._onDidChangeEnd=new p,this.onDidChangeEnd=this._onDidChangeEnd.event,this.addDisposables(this._onDidChange,this._onDidChangeEnd),this._element.className="dv-resize-container",this._isVisible=!0,this.setupResize("top"),this.setupResize("bottom"),this.setupResize("left"),this.setupResize("right"),this.setupResize("topleft"),this.setupResize("topright"),this.setupResize("bottomleft"),this.setupResize("bottomright"),this._element.appendChild(this.options.content),this.options.container.appendChild(this._element),this.setBounds(Object.assign(Object.assign(Object.assign(Object.assign({height:this.options.height,width:this.options.width},"top"in this.options&&{top:this.options.top}),"bottom"in this.options&&{bottom:this.options.bottom}),"left"in this.options&&{left:this.options.left}),"right"in this.options&&{right:this.options.right})),ge.push(this._element)}setVisible(e){e!==this.isVisible&&(this._isVisible=e,b(this.element,"dv-hidden",!this.isVisible))}bringToFront(){ge.push(this._element)}setBounds(e={}){typeof e.height=="number"&&(this._element.style.height=`${e.height}px`),typeof e.width=="number"&&(this._element.style.width=`${e.width}px`),"top"in e&&typeof e.top=="number"&&(this._element.style.top=`${e.top}px`,this._element.style.bottom="auto",this.verticalAlignment="top"),"bottom"in e&&typeof e.bottom=="number"&&(this._element.style.bottom=`${e.bottom}px`,this._element.style.top="auto",this.verticalAlignment="bottom"),"left"in e&&typeof e.left=="number"&&(this._element.style.left=`${e.left}px`,this._element.style.right="auto",this.horiziontalAlignment="left"),"right"in e&&typeof e.right=="number"&&(this._element.style.right=`${e.right}px`,this._element.style.left="auto",this.horiziontalAlignment="right");const t=this.options.container.getBoundingClientRect(),i=this._element.getBoundingClientRect(),n=Math.max(0,this.getMinimumWidth(i.width)),o=Math.max(0,this.getMinimumHeight(i.height));if(this.verticalAlignment==="top"){const s=E(i.top-t.top,-o,Math.max(0,t.height-i.height+o));this._element.style.top=`${s}px`,this._element.style.bottom="auto"}if(this.verticalAlignment==="bottom"){const s=E(t.bottom-i.bottom,-o,Math.max(0,t.height-i.height+o));this._element.style.bottom=`${s}px`,this._element.style.top="auto"}if(this.horiziontalAlignment==="left"){const s=E(i.left-t.left,-n,Math.max(0,t.width-i.width+n));this._element.style.left=`${s}px`,this._element.style.right="auto"}if(this.horiziontalAlignment==="right"){const s=E(t.right-i.right,-n,Math.max(0,t.width-i.width+n));this._element.style.right=`${s}px`,this._element.style.left="auto"}this._onDidChange.fire()}toJSON(){const e=this.options.container.getBoundingClientRect(),t=this._element.getBoundingClientRect(),i={};return this.verticalAlignment==="top"?i.top=parseFloat(this._element.style.top):this.verticalAlignment==="bottom"?i.bottom=parseFloat(this._element.style.bottom):i.top=t.top-e.top,this.horiziontalAlignment==="left"?i.left=parseFloat(this._element.style.left):this.horiziontalAlignment==="right"?i.right=parseFloat(this._element.style.right):i.left=t.left-e.left,i.width=t.width,i.height=t.height,i}setupDrag(e,t={inDragMode:!1}){const i=new U,n=()=>{let o=null;const s=_e();i.value=new z({dispose:()=>{s.release()}},A(window,"pointermove",a=>{const d=this.options.container.getBoundingClientRect(),l=a.clientX-d.left,h=a.clientY-d.top;b(this._element,"dv-resize-container-dragging",!0);const c=this._element.getBoundingClientRect();o===null&&(o={x:a.clientX-c.left,y:a.clientY-c.top});const v=Math.max(0,this.getMinimumWidth(c.width)),m=Math.max(0,this.getMinimumHeight(c.height)),x=E(h-o.y,-m,Math.max(0,d.height-c.height+m)),u=E(o.y-h+d.height-c.height,-m,Math.max(0,d.height-c.height+m)),f=E(l-o.x,-v,Math.max(0,d.width-c.width+v)),w=E(o.x-l+d.width-c.width,-v,Math.max(0,d.width-c.width+v)),y={};x<=u?y.top=x:y.bottom=u,f<=w?y.left=f:y.right=w,this.setBounds(y)}),A(window,"pointerup",()=>{b(this._element,"dv-resize-container-dragging",!1),i.dispose(),this._onDidChangeEnd.fire()}))};this.addDisposables(i,A(e,"pointerdown",o=>{if(o.defaultPrevented){o.preventDefault();return}He(o)||n()}),A(this.options.content,"pointerdown",o=>{o.defaultPrevented||He(o)||o.shiftKey&&n()}),A(this.options.content,"pointerdown",()=>{ge.push(this._element)},!0)),t.inDragMode&&n()}setupResize(e){const t=document.createElement("div");t.className=`dv-resize-handle-${e}`,this._element.appendChild(t);const i=new U;this.addDisposables(i,A(t,"pointerdown",n=>{n.preventDefault();let o=null;const s=_e();i.value=new z(A(window,"pointermove",a=>{const d=this.options.container.getBoundingClientRect(),l=this._element.getBoundingClientRect(),h=a.clientY-d.top,c=a.clientX-d.left;o===null&&(o={originalY:h,originalHeight:l.height,originalX:c,originalWidth:l.width});let v,m,x,u,f,w;const y=()=>{const k=o.originalY+o.originalHeight>d.height?Math.max(0,d.height-X.MINIMUM_HEIGHT):Math.max(0,o.originalY+o.originalHeight-X.MINIMUM_HEIGHT);v=E(h,0,k),x=o.originalY+o.originalHeight-v,m=d.height-v-x},S=()=>{v=o.originalY-o.originalHeight;const k=v<0&&typeof this.options.minimumInViewportHeight=="number"?-v+this.options.minimumInViewportHeight:X.MINIMUM_HEIGHT,I=d.height-Math.max(0,v);x=E(h-v,k,I),m=d.height-v-x},_=()=>{const k=o.originalX+o.originalWidth>d.width?Math.max(0,d.width-X.MINIMUM_WIDTH):Math.max(0,o.originalX+o.originalWidth-X.MINIMUM_WIDTH);u=E(c,0,k),w=o.originalX+o.originalWidth-u,f=d.width-u-w},M=()=>{u=o.originalX-o.originalWidth;const k=u<0&&typeof this.options.minimumInViewportWidth=="number"?-u+this.options.minimumInViewportWidth:X.MINIMUM_WIDTH,I=d.width-Math.max(0,u);w=E(c-u,k,I),f=d.width-u-w};switch(e){case"top":y();break;case"bottom":S();break;case"left":_();break;case"right":M();break;case"topleft":y(),_();break;case"topright":y(),M();break;case"bottomleft":S(),_();break;case"bottomright":S(),M();break}const P={};v<=m?P.top=v:P.bottom=m,u<=f?P.left=u:P.right=f,P.height=x,P.width=w,this.setBounds(P)}),{dispose:()=>{s.release()}},A(window,"pointerup",()=>{i.dispose(),this._onDidChangeEnd.fire()}))}))}getMinimumWidth(e){return typeof this.options.minimumInViewportWidth=="number"?e-this.options.minimumInViewportWidth:0}getMinimumHeight(e){return typeof this.options.minimumInViewportHeight=="number"?e-this.options.minimumInViewportHeight:0}dispose(){ge.destroy(this._element),this._element.remove(),super.dispose()}}X.MINIMUM_HEIGHT=20;X.MINIMUM_WIDTH=20;class Wi extends z{constructor(e,t){super(),this.group=e,this.overlay=t,this.addDisposables(t)}position(e){this.overlay.setBounds(e)}}const fe=100,te={left:100,top:100,width:300,height:300},Ri=100;class Ni{constructor(){this.cache=new Map,this.currentFrameId=0,this.rafId=null}getPosition(e){const t=this.cache.get(e);if(t&&t.frameId===this.currentFrameId)return t.rect;this.scheduleFrameUpdate();const i=Ee(e);return this.cache.set(e,{rect:i,frameId:this.currentFrameId}),i}invalidate(){this.currentFrameId++}scheduleFrameUpdate(){this.rafId||(this.rafId=requestAnimationFrame(()=>{this.currentFrameId++,this.rafId=null}))}}function Hi(){const r=document.createElement("div");return r.tabIndex=-1,r}class Ye extends z{constructor(e,t){super(),this.element=e,this.accessor=t,this.map={},this._disposed=!1,this.positionCache=new Ni,this.pendingUpdates=new Set,this.addDisposables(R.from(()=>{for(const i of Object.values(this.map))i.disposable.dispose(),i.destroy.dispose();this._disposed=!0}))}updateAllPositions(){if(!this._disposed){this.positionCache.invalidate();for(const e of Object.values(this.map))e.panel.api.isVisible&&e.resize&&e.resize()}}detatch(e){if(this.map[e.api.id]){const{disposable:t,destroy:i}=this.map[e.api.id];return t.dispose(),i.dispose(),delete this.map[e.api.id],!0}return!1}attach(e){const{panel:t,referenceContainer:i}=e;if(!this.map[t.api.id]){const h=Hi();h.className="dv-render-overlay",h.style.visibility="hidden",this.map[t.api.id]={panel:t,disposable:R.NONE,destroy:R.NONE,element:h}}const n=this.map[t.api.id].element;t.view.content.element.parentElement!==n&&n.appendChild(t.view.content.element),n.parentElement!==this.element&&this.element.appendChild(n);const o=()=>{const h=t.api.id;this.pendingUpdates.has(h)||(this.pendingUpdates.add(h),requestAnimationFrame(()=>{if(this.pendingUpdates.delete(h),this.isDisposed||!this.map[h])return;const c=this.positionCache.getPosition(i.element),v=this.positionCache.getPosition(this.element),m=c.left-v.left,x=c.top-v.top,u=c.width,f=c.height;n.style.left=`${m}px`,n.style.top=`${x}px`,n.style.width=`${u}px`,n.style.height=`${f}px`,n.style.visibility==="hidden"&&(n.style.visibility=""),b(n,"dv-render-overlay-float",t.group.api.location.type==="floating")}))},s=()=>{t.api.isVisible&&(this.positionCache.invalidate(),o()),n.style.display=t.api.isVisible?"":"none"},a=new U,d=()=>{t.api.location.type==="floating"?queueMicrotask(()=>{const h=this.accessor.floatingGroups.find(x=>x.group===t.api.group);if(!h)return;const c=h.overlay.element,v=()=>{const x=Number(c.getAttribute("aria-level"));n.style.zIndex=`calc(var(--dv-overlay-z-index, 999) + ${x*2+1})`},m=new MutationObserver(()=>{v()});a.value=R.from(()=>m.disconnect()),m.observe(c,{attributeFilter:["aria-level"],attributes:!0}),v()}):n.style.zIndex=""},l=new z(a,new rt(n,{onDragEnd:h=>{i.dropTarget.dnd.onDragEnd(h)},onDragEnter:h=>{i.dropTarget.dnd.onDragEnter(h)},onDragLeave:h=>{i.dropTarget.dnd.onDragLeave(h)},onDrop:h=>{i.dropTarget.dnd.onDrop(h)},onDragOver:h=>{i.dropTarget.dnd.onDragOver(h)}}),t.api.onDidVisibilityChange(()=>{s()}),t.api.onDidDimensionsChange(()=>{t.api.isVisible&&o()}),t.api.onDidLocationChange(()=>{d()}));return this.map[t.api.id].destroy=R.from(()=>{var h;t.view.content.element.parentElement===n&&n.removeChild(t.view.content.element),(h=n.parentElement)===null||h===void 0||h.removeChild(n)}),d(),queueMicrotask(()=>{this.isDisposed||s()}),this.map[t.api.id].disposable.dispose(),this.map[t.api.id].disposable=l,this.map[t.api.id].resize=o,n}}function Fi(r,e,t,i){function n(o){return o instanceof t?o:new t(function(s){s(o)})}return new(t||(t=Promise))(function(o,s){function a(h){try{l(i.next(h))}catch(c){s(c)}}function d(h){try{l(i.throw(h))}catch(c){s(c)}}function l(h){h.done?o(h.value):n(h.value).then(a,d)}l((i=i.apply(r,[])).next())})}class Bi extends z{get window(){var e,t;return(t=(e=this._window)===null||e===void 0?void 0:e.value)!==null&&t!==void 0?t:null}constructor(e,t,i){super(),this.target=e,this.className=t,this.options=i,this._onWillClose=new p,this.onWillClose=this._onWillClose.event,this._onDidClose=new p,this.onDidClose=this._onDidClose.event,this._window=null,this.addDisposables(this._onWillClose,this._onDidClose,{dispose:()=>{this.close()}})}dimensions(){if(!this._window)return null;const e=this._window.value.screenX,t=this._window.value.screenY,i=this._window.value.innerWidth,n=this._window.value.innerHeight;return{top:t,left:e,width:i,height:n}}close(){var e,t;this._window&&(this._onWillClose.fire(),(t=(e=this.options).onWillClose)===null||t===void 0||t.call(e,{id:this.target,window:this._window.value}),this._window.disposable.dispose(),this._window=null,this._onDidClose.fire())}open(){var e,t;return Fi(this,void 0,void 0,function*(){if(this._window)throw new Error("instance of popout window is already open");const i=`${this.options.url}`,n=Object.entries({top:this.options.top,left:this.options.left,width:this.options.width,height:this.options.height}).map(([d,l])=>`${d}=${l}`).join(","),o=window.open(i,this.target,n);if(!o)return null;const s=new z;this._window={value:o,disposable:s},s.addDisposables(R.from(()=>{o.close()}),A(window,"beforeunload",()=>{this.close()}));const a=this.createPopoutWindowContainer();return this.className&&a.classList.add(this.className),(t=(e=this.options).onDidOpen)===null||t===void 0||t.call(e,{id:this.target,window:o}),new Promise((d,l)=>{o.addEventListener("unload",h=>{}),o.addEventListener("load",()=>{try{const h=o.document;h.title=document.title,h.body.appendChild(a),Ot(h,window.document.styleSheets),A(o,"beforeunload",()=>{this.close()}),d(a)}catch(h){l(h)}})})})}createPopoutWindowContainer(){const e=document.createElement("div");return e.classList.add("dv-popout-window"),e.id="dv-popout-window",e.style.position="absolute",e.style.width="100%",e.style.height="100%",e.style.top="0px",e.style.left="0px",e}}class $i extends z{constructor(e){super(),this.accessor=e,this.init()}init(){const e=new Set,t=new Set;this.addDisposables(this.accessor.onDidAddPanel(i=>{if(e.has(i.api.id))throw new Error(`dockview: Invalid event sequence. [onDidAddPanel] called for panel ${i.api.id} but panel already exists`);e.add(i.api.id)}),this.accessor.onDidRemovePanel(i=>{if(e.has(i.api.id))e.delete(i.api.id);else throw new Error(`dockview: Invalid event sequence. [onDidRemovePanel] called for panel ${i.api.id} but panel does not exists`)}),this.accessor.onDidAddGroup(i=>{if(t.has(i.api.id))throw new Error(`dockview: Invalid event sequence. [onDidAddGroup] called for group ${i.api.id} but group already exists`);t.add(i.api.id)}),this.accessor.onDidRemoveGroup(i=>{if(t.has(i.api.id))t.delete(i.api.id);else throw new Error(`dockview: Invalid event sequence. [onDidRemoveGroup] called for group ${i.api.id} but group does not exists`)}))}}class Ui extends z{constructor(e){super(),this.root=e,this._active=null,this._activeDisposable=new U,this._element=document.createElement("div"),this._element.className="dv-popover-anchor",this._element.style.position="relative",this.root.prepend(this._element),this.addDisposables(R.from(()=>{this.close()}),this._activeDisposable)}openPopover(e,t){var i;this.close();const n=document.createElement("div");n.style.position="absolute",n.style.zIndex=(i=t.zIndex)!==null&&i!==void 0?i:"var(--dv-overlay-z-index)",n.appendChild(e);const o=this._element.getBoundingClientRect(),s=o.left,a=o.top;n.style.top=`${t.y-a}px`,n.style.left=`${t.x-s}px`,this._element.appendChild(n),this._active=n,this._activeDisposable.value=new z(A(window,"pointerdown",d=>{var l;const h=d.target;if(!(h instanceof HTMLElement))return;let c=h;for(;c&&c!==n;)c=(l=c?.parentElement)!==null&&l!==void 0?l:null;c||this.close()}),A(window,"resize",()=>{this.close()})),requestAnimationFrame(()=>{Ft(n,this.root)})}close(){this._active&&(this._active.remove(),this._activeDisposable.dispose(),this._active=null)}}class Xe extends z{get disabled(){return this._disabled}set disabled(e){var t;this.disabled!==e&&(this._disabled=e,e&&((t=this.model)===null||t===void 0||t.clear()))}get model(){if(!this.disabled)return{clear:()=>{var e;this._model&&((e=this._model.root.parentElement)===null||e===void 0||e.removeChild(this._model.root)),this._model=void 0},exists:()=>!!this._model,getElements:(e,t)=>{const i=this._outline!==t;if(this._outline=t,this._model)return this._model.changed=i,this._model;const n=this.createContainer(),o=this.createAnchor();if(this._model={root:n,overlay:o,changed:i},n.appendChild(o),this.element.appendChild(n),e?.target instanceof HTMLElement){const s=e.target.getBoundingClientRect(),a=this.element.getBoundingClientRect();o.style.left=`${s.left-a.left}px`,o.style.top=`${s.top-a.top}px`}return this._model}}}constructor(e,t){super(),this.element=e,this._disabled=!1,this._disabled=t.disabled,this.addDisposables(R.from(()=>{var i;(i=this.model)===null||i===void 0||i.clear()}))}createContainer(){const e=document.createElement("div");return e.className="dv-drop-target-container",e}createAnchor(){const e=document.createElement("div");return e.className="dv-drop-target-anchor",e.style.visibility="hidden",e}}const Je={activationSize:{type:"pixels",value:10},size:{type:"pixels",value:20}};function be(r){const e=r.from.activePanel;[...r.from.panels].map(i=>{const n=r.from.model.removePanel(i);return r.from.model.renderContainer.detatch(i),n}).forEach(i=>{r.to.model.openPanel(i,{skipSetActive:e!==i,skipSetGroupActive:!0})})}class ji extends ei{get orientation(){return this.gridview.orientation}get totalPanels(){return this.panels.length}get panels(){return this.groups.flatMap(e=>e.panels)}get options(){return this._options}get activePanel(){const e=this.activeGroup;if(e)return e.activePanel}get renderer(){var e;return(e=this.options.defaultRenderer)!==null&&e!==void 0?e:"onlyWhenVisible"}get defaultHeaderPosition(){var e;return(e=this.options.defaultHeaderPosition)!==null&&e!==void 0?e:"top"}get api(){return this._api}get floatingGroups(){return this._floatingGroups}get popoutRestorationPromise(){return this._popoutRestorationPromise}constructor(e,t){var i,n,o;super(e,{proportionalLayout:!0,orientation:C.HORIZONTAL,styles:t.hideBorders?{separatorBorder:"transparent"}:void 0,disableAutoResizing:t.disableAutoResizing,locked:t.locked,margin:(n=(i=t.theme)===null||i===void 0?void 0:i.gap)!==null&&n!==void 0?n:0,className:t.className}),this.nextGroupId=nt(),this._deserializer=new Mi(this),this._watermark=null,this._onWillDragPanel=new p,this.onWillDragPanel=this._onWillDragPanel.event,this._onWillDragGroup=new p,this.onWillDragGroup=this._onWillDragGroup.event,this._onDidDrop=new p,this.onDidDrop=this._onDidDrop.event,this._onWillDrop=new p,this.onWillDrop=this._onWillDrop.event,this._onWillShowOverlay=new p,this.onWillShowOverlay=this._onWillShowOverlay.event,this._onUnhandledDragOverEvent=new p,this.onUnhandledDragOverEvent=this._onUnhandledDragOverEvent.event,this._onDidRemovePanel=new p,this.onDidRemovePanel=this._onDidRemovePanel.event,this._onDidAddPanel=new p,this.onDidAddPanel=this._onDidAddPanel.event,this._onDidPopoutGroupSizeChange=new p,this.onDidPopoutGroupSizeChange=this._onDidPopoutGroupSizeChange.event,this._onDidPopoutGroupPositionChange=new p,this.onDidPopoutGroupPositionChange=this._onDidPopoutGroupPositionChange.event,this._onDidOpenPopoutWindowFail=new p,this.onDidOpenPopoutWindowFail=this._onDidOpenPopoutWindowFail.event,this._onDidLayoutFromJSON=new p,this.onDidLayoutFromJSON=this._onDidLayoutFromJSON.event,this._onDidActivePanelChange=new p({replay:!0}),this.onDidActivePanelChange=this._onDidActivePanelChange.event,this._onDidMovePanel=new p,this.onDidMovePanel=this._onDidMovePanel.event,this._onDidMaximizedGroupChange=new p,this.onDidMaximizedGroupChange=this._onDidMaximizedGroupChange.event,this._floatingGroups=[],this._popoutGroups=[],this._popoutRestorationPromise=Promise.resolve(),this._onDidRemoveGroup=new p,this.onDidRemoveGroup=this._onDidRemoveGroup.event,this._onDidAddGroup=new p,this.onDidAddGroup=this._onDidAddGroup.event,this._onDidOptionsChange=new p,this.onDidOptionsChange=this._onDidOptionsChange.event,this._onDidActiveGroupChange=new p,this.onDidActiveGroupChange=this._onDidActiveGroupChange.event,this._moving=!1,this._options=t,this.popupService=new Ui(this.element),this._themeClassnames=new tt(this.element),this._api=new xe(this),this.rootDropTargetContainer=new Xe(this.element,{disabled:!0}),this.overlayRenderContainer=new Ye(this.gridview.element,this),this._rootDropTarget=new q(this.element,{className:"dv-drop-target-edge",canDisplayOverlay:(s,a)=>{const d=B();if(d)return d.viewId!==this.id?!1:a==="center"?this.gridview.length===0:!0;if(a==="center"&&this.gridview.length!==0)return!1;const l=new ht(s,"edge",a,B);return this._onUnhandledDragOverEvent.fire(l),l.isAccepted},acceptedTargetZones:["top","bottom","left","right","center"],overlayModel:(o=t.rootOverlayModel)!==null&&o!==void 0?o:Je,getOverrideTarget:()=>{var s;return(s=this.rootDropTargetContainer)===null||s===void 0?void 0:s.model}}),this.updateDropTargetModel(t),b(this.gridview.element,"dv-dockview",!0),b(this.element,"dv-debug",!!t.debug),this.updateTheme(),this.updateWatermark(),t.debug&&this.addDisposables(new $i(this)),this.addDisposables(this.rootDropTargetContainer,this.overlayRenderContainer,this._onWillDragPanel,this._onWillDragGroup,this._onWillShowOverlay,this._onDidActivePanelChange,this._onDidAddPanel,this._onDidRemovePanel,this._onDidLayoutFromJSON,this._onDidDrop,this._onWillDrop,this._onDidMovePanel,this._onDidMovePanel.event(()=>{this.debouncedUpdateAllPositions()}),this._onDidAddGroup,this._onDidRemoveGroup,this._onDidActiveGroupChange,this._onUnhandledDragOverEvent,this._onDidMaximizedGroupChange,this._onDidOptionsChange,this._onDidPopoutGroupSizeChange,this._onDidPopoutGroupPositionChange,this._onDidOpenPopoutWindowFail,this.onDidViewVisibilityChangeMicroTaskQueue(()=>{this.updateWatermark()}),this.onDidAdd(s=>{this._moving||this._onDidAddGroup.fire(s)}),this.onDidRemove(s=>{this._moving||this._onDidRemoveGroup.fire(s)}),this.onDidActiveChange(s=>{this._moving||this._onDidActiveGroupChange.fire(s)}),this.onDidMaximizedChange(s=>{this._onDidMaximizedGroupChange.fire({group:s.panel,isMaximized:s.isMaximized})}),ae.any(this.onDidAdd,this.onDidRemove)(()=>{this.updateWatermark()}),ae.any(this.onDidAddPanel,this.onDidRemovePanel,this.onDidAddGroup,this.onDidRemove,this.onDidMovePanel,this.onDidActivePanelChange,this.onDidPopoutGroupPositionChange,this.onDidPopoutGroupSizeChange)(()=>{this._bufferOnDidLayoutChange.fire()}),R.from(()=>{for(const s of[...this._floatingGroups])s.dispose();for(const s of[...this._popoutGroups])s.disposable.dispose()}),this._rootDropTarget,this._rootDropTarget.onWillShowOverlay(s=>{this.gridview.length>0&&s.position==="center"||this._onWillShowOverlay.fire(new ye(s,{kind:"edge",panel:void 0,api:this._api,group:void 0,getData:B}))}),this._rootDropTarget.onDrop(s=>{var a;const d=new ct({nativeEvent:s.nativeEvent,position:s.position,panel:void 0,api:this._api,group:void 0,getData:B,kind:"edge"});if(this._onWillDrop.fire(d),d.defaultPrevented)return;const l=B();l?this.moveGroupOrPanel({from:{groupId:l.groupId,panelId:(a=l.panelId)!==null&&a!==void 0?a:void 0},to:{group:this.orthogonalize(s.position),position:"center"}}):this._onDidDrop.fire(new Me({nativeEvent:s.nativeEvent,position:s.position,panel:void 0,api:this._api,group:void 0,getData:B}))}),this._rootDropTarget)}setVisible(e,t){switch(e.api.location.type){case"grid":super.setVisible(e,t);break;case"floating":{const i=this.floatingGroups.find(n=>n.group===e);i&&(i.overlay.setVisible(t),e.api._onDidVisibilityChange.fire({isVisible:t}));break}case"popout":console.warn("dockview: You cannot hide a group that is in a popout window");break}}addPopoutGroup(e,t){var i,n,o,s,a;if(e instanceof ce&&e.group.size===1)return this.addPopoutGroup(e.group,t);const d=Wt(this.gridview.element),l=this.element;function h(){return t?.position?t.position:e instanceof je?e.element.getBoundingClientRect():e.group?e.group.element.getBoundingClientRect():l.getBoundingClientRect()}const c=h(),v=(n=(i=t?.overridePopoutGroup)===null||i===void 0?void 0:i.id)!==null&&n!==void 0?n:this.getNextGroupId(),m=new Bi(`${this.id}-${v}`,d??"",{url:(a=(o=t?.popoutUrl)!==null&&o!==void 0?o:(s=this.options)===null||s===void 0?void 0:s.popoutUrl)!==null&&a!==void 0?a:"/popout.html",left:window.screenX+c.left,top:window.screenY+c.top,width:c.width,height:c.height,onDidOpen:t?.onDidOpen,onWillClose:t?.onWillClose}),x=new z(m,m.onDidClose(()=>{x.dispose()}));return m.open().then(u=>{var f;if(m.isDisposed)return!1;const w=t?.referenceGroup?t.referenceGroup:e instanceof ce?e.group:e,y=e.api.location.type,S=w.element.parentElement!==null;let _;if(S?t?.overridePopoutGroup?_=t.overridePopoutGroup:(_=this.createGroup({id:v}),u&&this._onDidAddGroup.fire(_)):_=w,u===null)return console.error("dockview: failed to create popout. perhaps you need to allow pop-ups for this website"),x.dispose(),this._onDidOpenPopoutWindowFail.fire(),this.movingLock(()=>be({from:_,to:w})),w.api.isVisible||w.api.setVisible(!0),!1;const M=document.createElement("div");M.className="dv-overlay-render-container";const P=new Ye(M,this);_.model.renderContainer=P,_.layout(m.window.innerWidth,m.window.innerHeight);let k;if(!t?.overridePopoutGroup&&S)if(e instanceof ce)this.movingLock(()=>{const T=w.model.removePanel(e);_.model.openPanel(T)});else switch(this.movingLock(()=>be({from:w,to:_})),y){case"grid":w.api.setVisible(!1);break;case"floating":case"popout":k=(f=this._floatingGroups.find(T=>T.group.api.id===e.api.id))===null||f===void 0?void 0:f.overlay.toJSON(),this.removeGroup(w);break}u.classList.add("dv-dockview"),u.style.overflow="hidden",u.appendChild(M),u.appendChild(_.element);const I=document.createElement("div"),N=new Xe(I,{disabled:this.rootDropTargetContainer.disabled});u.appendChild(I),_.model.dropTargetContainer=N,_.model.location={type:"popout",getWindow:()=>m.window,popoutUrl:t?.popoutUrl},S&&e.api.location.type==="grid"&&e.api.setVisible(!1),this.doSetGroupAndPanelActive(_),x.addDisposables(_.api.onDidActiveChange(T=>{var g;T.isActive&&((g=m.window)===null||g===void 0||g.focus())}),_.api.onWillFocus(()=>{var T;(T=m.window)===null||T===void 0||T.focus()}));let G;const $=S&&w&&this.getPanel(w.id),Z={window:m,popoutGroup:_,referenceGroup:$?w.id:void 0,disposable:{dispose:()=>(x.dispose(),G)}},V=Nt(m.window);return x.addDisposables(V,Ht(m.window,()=>{this._onDidPopoutGroupSizeChange.fire({width:m.window.innerWidth,height:m.window.innerHeight,group:_})}),V.event(()=>{this._onDidPopoutGroupPositionChange.fire({screenX:m.window.screenX,screenY:m.window.screenX,group:_})}),A(m.window,"resize",()=>{_.layout(m.window.innerWidth,m.window.innerHeight)}),P,R.from(()=>{if(!this.isDisposed){if(S&&this.getPanel(w.id))this.movingLock(()=>be({from:_,to:w})),w.api.isVisible||w.api.setVisible(!0),this.getPanel(_.id)&&this.doRemoveGroup(_,{skipPopoutAssociated:!0});else if(this.getPanel(_.id)){if(_.model.renderContainer=this.overlayRenderContainer,_.model.dropTargetContainer=this.rootDropTargetContainer,G=_,!this._popoutGroups.find(g=>g.popoutGroup===_))return;k?this.addFloatingGroup(_,{height:k.height,width:k.width,position:k}):(this.doRemoveGroup(_,{skipDispose:!0,skipActive:!0,skipPopoutReturn:!0}),_.model.location={type:"grid"},this.movingLock(()=>{this.doAddGroup(_,[0])})),this.doSetGroupAndPanelActive(_)}}})),this._popoutGroups.push(Z),this.updateWatermark(),!0}).catch(u=>(console.error("dockview: failed to create popout.",u),!1))}addFloatingGroup(e,t){var i,n,o,s,a;let d;if(e instanceof ce)d=this.createGroup(),this._onDidAddGroup.fire(d),this.movingLock(()=>this.removePanel(e,{removeEmptyGroup:!0,skipDispose:!0,skipSetActiveGroup:!0})),this.movingLock(()=>d.model.openPanel(e,{skipSetGroupActive:!0}));else{d=e;const u=(i=this._popoutGroups.find(y=>y.popoutGroup===d))===null||i===void 0?void 0:i.referenceGroup,f=u?this.getPanel(u):void 0;typeof t?.skipRemoveGroup=="boolean"&&t.skipRemoveGroup||(f?(this.movingLock(()=>be({from:e,to:f})),this.doRemoveGroup(e,{skipPopoutReturn:!0,skipPopoutAssociated:!0}),this.doRemoveGroup(f,{skipDispose:!0}),d=f):this.doRemoveGroup(e,{skipDispose:!0,skipPopoutReturn:!0,skipPopoutAssociated:!1}))}function l(){if(t?.position){const u={};return"left"in t.position?u.left=Math.max(t.position.left,0):"right"in t.position?u.right=Math.max(t.position.right,0):u.left=te.left,"top"in t.position?u.top=Math.max(t.position.top,0):"bottom"in t.position?u.bottom=Math.max(t.position.bottom,0):u.top=te.top,typeof t.width=="number"?u.width=Math.max(t.width,0):u.width=te.width,typeof t.height=="number"?u.height=Math.max(t.height,0):u.height=te.height,u}return{left:typeof t?.x=="number"?Math.max(t.x,0):te.left,top:typeof t?.y=="number"?Math.max(t.y,0):te.top,width:typeof t?.width=="number"?Math.max(t.width,0):te.width,height:typeof t?.height=="number"?Math.max(t.height,0):te.height}}const h=l(),c=new X(Object.assign(Object.assign({container:this.gridview.element,content:d.element},h),{minimumInViewportWidth:this.options.floatingGroupBounds==="boundedWithinViewport"?void 0:(o=(n=this.options.floatingGroupBounds)===null||n===void 0?void 0:n.minimumWidthWithinViewport)!==null&&o!==void 0?o:fe,minimumInViewportHeight:this.options.floatingGroupBounds==="boundedWithinViewport"?void 0:(a=(s=this.options.floatingGroupBounds)===null||s===void 0?void 0:s.minimumHeightWithinViewport)!==null&&a!==void 0?a:fe})),v=d.element.querySelector(".dv-void-container");if(!v)throw new Error("dockview: failed to find drag handle");c.setupDrag(v,{inDragMode:typeof t?.inDragMode=="boolean"?t.inDragMode:!1});const m=new Wi(d,c),x=new z(d.api.onDidActiveChange(u=>{u.isActive&&c.bringToFront()}),De(d.element,u=>{const{width:f,height:w}=u.contentRect;d.layout(f,w)}));m.addDisposables(c.onDidChange(()=>{d.layout(d.width,d.height)}),c.onDidChangeEnd(()=>{this._bufferOnDidLayoutChange.fire()}),d.onDidChange(u=>{c.setBounds({height:u?.height,width:u?.width})}),{dispose:()=>{x.dispose(),Pe(this._floatingGroups,m),d.model.location={type:"grid"},this.updateWatermark()}}),this._floatingGroups.push(m),d.model.location={type:"floating"},t?.skipActiveGroup||this.doSetGroupAndPanelActive(d),this.updateWatermark()}orthogonalize(e,t){switch(this.gridview.normalize(),e){case"top":case"bottom":this.gridview.orientation===C.HORIZONTAL&&this.gridview.insertOrthogonalSplitviewAtRoot();break;case"left":case"right":this.gridview.orientation===C.VERTICAL&&this.gridview.insertOrthogonalSplitviewAtRoot();break}switch(e){case"top":case"left":case"center":return this.createGroupAtLocation([0],void 0,t);case"bottom":case"right":return this.createGroupAtLocation([this.gridview.length],void 0,t);default:throw new Error(`dockview: unsupported position ${e}`)}}updateOptions(e){var t,i;if(super.updateOptions(e),"floatingGroupBounds"in e)for(const s of this._floatingGroups){switch(e.floatingGroupBounds){case"boundedWithinViewport":s.overlay.minimumInViewportHeight=void 0,s.overlay.minimumInViewportWidth=void 0;break;case void 0:s.overlay.minimumInViewportHeight=fe,s.overlay.minimumInViewportWidth=fe;break;default:s.overlay.minimumInViewportHeight=(t=e.floatingGroupBounds)===null||t===void 0?void 0:t.minimumHeightWithinViewport,s.overlay.minimumInViewportWidth=(i=e.floatingGroupBounds)===null||i===void 0?void 0:i.minimumWidthWithinViewport}s.overlay.setBounds()}this.updateDropTargetModel(e);const n=this.options.disableDnd;this._options=Object.assign(Object.assign({},this.options),e);const o=this.options.disableDnd;if(n!==o&&this.updateDragAndDropState(),"theme"in e&&this.updateTheme(),"createRightHeaderActionComponent"in e||"createLeftHeaderActionComponent"in e||"createPrefixHeaderActionComponent"in e)for(const s of this.groups)s.model.updateHeaderActions();this.layout(this.gridview.width,this.gridview.height,!0)}layout(e,t,i){if(super.layout(e,t,i),this._floatingGroups)for(const n of this._floatingGroups)n.overlay.setBounds()}updateDragAndDropState(){for(const e of this.groups)e.model.updateDragAndDropState()}focus(){var e;(e=this.activeGroup)===null||e===void 0||e.focus()}getGroupPanel(e){return this.panels.find(t=>t.id===e)}setActivePanel(e){e.group.model.openPanel(e),this.doSetGroupAndPanelActive(e.group)}moveToNext(e={}){var t;if(!e.group){if(!this.activeGroup)return;e.group=this.activeGroup}if(e.includePanel&&e.group&&e.group.activePanel!==e.group.panels[e.group.panels.length-1]){e.group.model.moveToNext({suppressRoll:!0});return}const i=F(e.group.element),n=(t=this.gridview.next(i))===null||t===void 0?void 0:t.view;this.doSetGroupAndPanelActive(n)}moveToPrevious(e={}){var t;if(!e.group){if(!this.activeGroup)return;e.group=this.activeGroup}if(e.includePanel&&e.group&&e.group.activePanel!==e.group.panels[0]){e.group.model.moveToPrevious({suppressRoll:!0});return}const i=F(e.group.element),n=(t=this.gridview.previous(i))===null||t===void 0?void 0:t.view;n&&this.doSetGroupAndPanelActive(n)}toJSON(){var e;const t=this.gridview.serialize(),i=this.panels.reduce((a,d)=>(a[d.id]=d.toJSON(),a),{}),n=this._floatingGroups.map(a=>({data:a.group.toJSON(),position:a.overlay.toJSON()})),o=this._popoutGroups.map(a=>({data:a.popoutGroup.toJSON(),gridReferenceGroup:a.referenceGroup,position:a.window.dimensions(),url:a.popoutGroup.api.location.type==="popout"?a.popoutGroup.api.location.popoutUrl:void 0})),s={grid:t,panels:i,activeGroup:(e=this.activeGroup)===null||e===void 0?void 0:e.id};return n.length>0&&(s.floatingGroups=n),o.length>0&&(s.popoutGroups=o),s}fromJSON(e,t){var i,n;const o=new Map;let s;if(t?.reuseExistingPanels){s=this.createGroup(),this._groups.delete(s.api.id);const h=Object.keys(e.panels);for(const c of this.panels)h.includes(c.api.id)&&o.set(c.api.id,c);this.movingLock(()=>{Array.from(o.values()).forEach(c=>{this.moveGroupOrPanel({from:{groupId:c.api.group.api.id,panelId:c.api.id},to:{group:s,position:"center"},keepEmptyGroups:!0})})})}if(this.clear(),typeof e!="object"||e===null)throw new Error("dockview: serialized layout must be a non-null object");const{grid:a,panels:d,activeGroup:l}=e;if(a.root.type!=="branch"||!Array.isArray(a.root.data))throw new Error("dockview: root must be of type branch");try{const h=this.width,c=this.height,v=f=>{const{id:w,locked:y,hideHeader:S,headerPosition:_,views:M,activeView:P}=f;if(typeof w!="string")throw new Error("dockview: group id must be of type string");const k=this.createGroup({id:w,locked:!!y,hideHeader:!!S,headerPosition:_});this._onDidAddGroup.fire(k);const I=[];for(const N of M){const G=o.get(N);if(s&&G)this.movingLock(()=>{s.model.removePanel(G)}),I.push(G),G.updateFromStateModel(d[N]);else{const $=this._deserializer.fromJSON(d[N],k);I.push($)}}for(let N=0;N<M.length;N++){const G=I[N],$=typeof P=="string"&&P===G.id;o.has(G.api.id)?this.movingLock(()=>{k.model.openPanel(G,{skipSetActive:!$,skipSetGroupActive:!0})}):k.model.openPanel(G,{skipSetActive:!$,skipSetGroupActive:!0})}return!k.activePanel&&k.panels.length>0&&k.model.openPanel(k.panels[k.panels.length-1],{skipSetGroupActive:!0}),k};this.gridview.deserialize(a,{fromJSON:f=>v(f.data)}),this.layout(h,c,!0);const m=(i=e.floatingGroups)!==null&&i!==void 0?i:[];for(const f of m){const{data:w,position:y}=f,S=v(w);this.addFloatingGroup(S,{position:y,width:y.width,height:y.height,skipRemoveGroup:!0,inDragMode:!1})}const x=(n=e.popoutGroups)!==null&&n!==void 0?n:[],u=[];x.forEach((f,w)=>{const{data:y,position:S,gridReferenceGroup:_,url:M}=f,P=v(y),k=new Promise(I=>{setTimeout(()=>{this.addPopoutGroup(P,{position:S??void 0,overridePopoutGroup:_?P:void 0,referenceGroup:_?this.getPanel(_):void 0,popoutUrl:M}),I()},w*Ri)});u.push(k)}),this._popoutRestorationPromise=Promise.all(u).then(()=>{});for(const f of this._floatingGroups)f.overlay.setBounds();if(typeof l=="string"){const f=this.getPanel(l);f&&this.doSetGroupAndPanelActive(f)}}catch(h){console.error("dockview: failed to deserialize layout. Reverting changes",h);for(const c of this.groups)for(const v of c.panels)this.removePanel(v,{removeEmptyGroup:!1,skipDispose:!1});for(const c of this.groups)c.dispose(),this._groups.delete(c.id),this._onDidRemoveGroup.fire(c);for(const c of[...this._floatingGroups])c.dispose();throw this.clear(),h}this.updateWatermark(),this.debouncedUpdateAllPositions(),this._onDidLayoutFromJSON.fire()}clear(){const e=Array.from(this._groups.values()).map(i=>i.value),t=!!this.activeGroup;for(const i of e)this.removeGroup(i,{skipActive:!0});t&&this.doSetGroupAndPanelActive(void 0),this.gridview.clear()}closeAllGroups(){for(const e of this._groups.entries()){const[t,i]=e;i.value.model.closeAllPanels()}}addPanel(e){var t,i;if(this.panels.find(d=>d.id===e.id))throw new Error(`dockview: panel with id ${e.id} already exists`);let n;if(e.position&&e.floating)throw new Error("dockview: you can only provide one of: position, floating as arguments to .addPanel(...)");const o={width:e.initialWidth,height:e.initialHeight};let s;if(e.position)if(Ci(e.position)){const d=typeof e.position.referencePanel=="string"?this.getGroupPanel(e.position.referencePanel):e.position.referencePanel;if(s=e.position.index,!d)throw new Error(`dockview: referencePanel '${e.position.referencePanel}' does not exist`);n=this.findGroup(d)}else if(Ai(e.position)){if(n=typeof e.position.referenceGroup=="string"?(t=this._groups.get(e.position.referenceGroup))===null||t===void 0?void 0:t.value:e.position.referenceGroup,s=e.position.index,!n)throw new Error(`dockview: referenceGroup '${e.position.referenceGroup}' does not exist`)}else{const d=this.orthogonalize($e(e.position.direction)),l=this.createPanel(e,d);return d.model.openPanel(l,{skipSetActive:e.inactive,skipSetGroupActive:e.inactive,index:s}),e.inactive||this.doSetGroupAndPanelActive(d),d.api.setSize({height:o?.height,width:o?.width}),l}else n=this.activeGroup;let a;if(n){const d=Be(((i=e.position)===null||i===void 0?void 0:i.direction)||"within");if(e.floating){const l=this.createGroup();this._onDidAddGroup.fire(l);const h=typeof e.floating=="object"&&e.floating!==null?e.floating:{};this.addFloatingGroup(l,Object.assign(Object.assign({},h),{inDragMode:!1,skipRemoveGroup:!0,skipActiveGroup:!0})),a=this.createPanel(e,l),l.model.openPanel(a,{skipSetActive:e.inactive,skipSetGroupActive:e.inactive,index:s})}else if(n.api.location.type==="floating"||d==="center")a=this.createPanel(e,n),n.model.openPanel(a,{skipSetActive:e.inactive,skipSetGroupActive:e.inactive,index:s}),n.api.setSize({width:o?.width,height:o?.height}),e.inactive||this.doSetGroupAndPanelActive(n);else{const l=F(n.element),h=le(this.gridview.orientation,l,d),c=this.createGroupAtLocation(h,this.orientationAtLocation(h)===C.VERTICAL?o?.height:o?.width);a=this.createPanel(e,c),c.model.openPanel(a,{skipSetActive:e.inactive,skipSetGroupActive:e.inactive,index:s}),e.inactive||this.doSetGroupAndPanelActive(c)}}else if(e.floating){const d=this.createGroup();this._onDidAddGroup.fire(d);const l=typeof e.floating=="object"&&e.floating!==null?e.floating:{};this.addFloatingGroup(d,Object.assign(Object.assign({},l),{inDragMode:!1,skipRemoveGroup:!0,skipActiveGroup:!0})),a=this.createPanel(e,d),d.model.openPanel(a,{skipSetActive:e.inactive,skipSetGroupActive:e.inactive,index:s})}else{const d=this.createGroupAtLocation([0],this.gridview.orientation===C.VERTICAL?o?.height:o?.width);a=this.createPanel(e,d),d.model.openPanel(a,{skipSetActive:e.inactive,skipSetGroupActive:e.inactive,index:s}),e.inactive||this.doSetGroupAndPanelActive(d)}return a}removePanel(e,t={removeEmptyGroup:!0}){const i=e.group;if(!i)throw new Error(`dockview: cannot remove panel ${e.id}. it's missing a group.`);i.model.removePanel(e,{skipSetActiveGroup:t.skipSetActiveGroup}),t.skipDispose||(e.group.model.renderContainer.detatch(e),e.dispose()),i.size===0&&t.removeEmptyGroup&&this.removeGroup(i,{skipActive:t.skipSetActiveGroup})}createWatermarkComponent(){return this.options.createWatermarkComponent?this.options.createWatermarkComponent():new Vi}updateWatermark(){var e,t;if(this.groups.filter(i=>i.api.location.type==="grid"&&i.api.isVisible).length===0){if(!this._watermark){this._watermark=this.createWatermarkComponent(),this._watermark.init({containerApi:new xe(this)});const i=document.createElement("div");i.className="dv-watermark-container",Vt(i,"watermark-component"),i.appendChild(this._watermark.element),this.gridview.element.appendChild(i)}}else this._watermark&&(this._watermark.element.parentElement.remove(),(t=(e=this._watermark).dispose)===null||t===void 0||t.call(e),this._watermark=null)}addGroup(e){var t;if(e){let i;if(zi(e)){const l=typeof e.referencePanel=="string"?this.panels.find(h=>h.id===e.referencePanel):e.referencePanel;if(!l)throw new Error(`dockview: reference panel ${e.referencePanel} does not exist`);if(i=this.findGroup(l),!i)throw new Error(`dockview: reference group for reference panel ${e.referencePanel} does not exist`)}else if(Pi(e)){if(i=typeof e.referenceGroup=="string"?(t=this._groups.get(e.referenceGroup))===null||t===void 0?void 0:t.value:e.referenceGroup,!i)throw new Error(`dockview: reference group ${e.referenceGroup} does not exist`)}else{const l=this.orthogonalize($e(e.direction),e);return e.skipSetActive||this.doSetGroupAndPanelActive(l),l}const n=Be(e.direction||"within"),o=F(i.element),s=le(this.gridview.orientation,o,n),a=this.createGroup(e),d=this.getLocationOrientation(s)===C.VERTICAL?e.initialHeight:e.initialWidth;return this.doAddGroup(a,s,d),e.skipSetActive||this.doSetGroupAndPanelActive(a),a}else{const i=this.createGroup(e);return this.doAddGroup(i),this.doSetGroupAndPanelActive(i),i}}getLocationOrientation(e){return e.length%2==0&&this.gridview.orientation===C.HORIZONTAL?C.HORIZONTAL:C.VERTICAL}removeGroup(e,t){this.doRemoveGroup(e,t)}doRemoveGroup(e,t){var i;const n=[...e.panels];if(!t?.skipDispose)for(const a of n)this.removePanel(a,{removeEmptyGroup:!1,skipDispose:(i=t?.skipDispose)!==null&&i!==void 0?i:!1});const o=this.activePanel;if(e.api.location.type==="floating"){const a=this._floatingGroups.find(d=>d.group===e);if(a){if(t?.skipDispose||(a.group.dispose(),this._groups.delete(e.id),this._onDidRemoveGroup.fire(e)),Pe(this._floatingGroups,a),a.dispose(),!t?.skipActive&&this._activeGroup===e){const d=Array.from(this._groups.values());this.doSetGroupAndPanelActive(d.length>0?d[0].value:void 0)}return a.group}throw new Error("dockview: failed to find floating group")}if(e.api.location.type==="popout"){const a=this._popoutGroups.find(d=>d.popoutGroup===e);if(a){if(!t?.skipDispose){if(!t?.skipPopoutAssociated){const l=a.referenceGroup?this.getPanel(a.referenceGroup):void 0;l&&l.panels.length===0&&this.removeGroup(l)}a.popoutGroup.dispose(),this._groups.delete(e.id),this._onDidRemoveGroup.fire(e)}Pe(this._popoutGroups,a);const d=a.disposable.dispose();if(!t?.skipPopoutReturn&&d&&(this.doAddGroup(d,[0]),this.doSetGroupAndPanelActive(d)),!t?.skipActive&&this._activeGroup===e){const l=Array.from(this._groups.values());this.doSetGroupAndPanelActive(l.length>0?l[0].value:void 0)}return this.updateWatermark(),a.popoutGroup}throw new Error("dockview: failed to find popout group")}const s=super.doRemoveGroup(e,t);return t?.skipActive||this.activePanel!==o&&this._onDidActivePanelChange.fire(this.activePanel),s}debouncedUpdateAllPositions(){this._updatePositionsFrameId!==void 0&&cancelAnimationFrame(this._updatePositionsFrameId),this._updatePositionsFrameId=requestAnimationFrame(()=>{this._updatePositionsFrameId=void 0,this.overlayRenderContainer.updateAllPositions()})}movingLock(e){const t=this._moving;try{return this._moving=!0,e()}finally{this._moving=t}}moveGroupOrPanel(e){var t;const i=e.to.group,n=e.from.groupId,o=e.from.panelId,s=e.to.position,a=e.to.index,d=n?(t=this._groups.get(n))===null||t===void 0?void 0:t.value:void 0;if(!d)throw new Error(`dockview: Failed to find group id ${n}`);if(o===void 0){this.moveGroup({from:{group:d},to:{group:i,position:s},skipSetActive:e.skipSetActive});return}if(!s||s==="center"){const l=this.movingLock(()=>d.model.removePanel(o,{skipSetActive:!1,skipSetActiveGroup:!0}));if(!l)throw new Error(`dockview: No panel with id ${o}`);!e.keepEmptyGroups&&d.model.size===0&&this.doRemoveGroup(d,{skipActive:!0});const h=i.model.size===0;this.movingLock(()=>{var c;return i.model.openPanel(l,{index:a,skipSetActive:((c=e.skipSetActive)!==null&&c!==void 0?c:!1)&&!h,skipSetGroupActive:!0})}),e.skipSetActive||this.doSetGroupAndPanelActive(i),this._onDidMovePanel.fire({panel:l,from:d})}else{const l=F(i.element),h=le(this.gridview.orientation,l,s);if(d.size<2){const[c,v]=re(h);if(d.api.location.type==="grid"){const f=F(d.element),[w,y]=re(f);if($t(w,c)){this.gridview.moveView(w,y,v),this._onDidMovePanel.fire({panel:this.getGroupPanel(o),from:d});return}}if(d.api.location.type==="popout"){const f=this._popoutGroups.find(S=>S.popoutGroup===d),w=this.movingLock(()=>f.popoutGroup.model.removePanel(f.popoutGroup.panels[0],{skipSetActive:!0,skipSetActiveGroup:!0}));this.doRemoveGroup(d,{skipActive:!0});const y=this.createGroupAtLocation(h);this.movingLock(()=>y.model.openPanel(w,{skipSetActive:!0})),this.doSetGroupAndPanelActive(y),this._onDidMovePanel.fire({panel:this.getGroupPanel(o),from:d});return}const m=this.movingLock(()=>this.doRemoveGroup(d,{skipActive:!0,skipDispose:!0})),x=F(i.element),u=le(this.gridview.orientation,x,s);this.movingLock(()=>this.doAddGroup(m,u)),this.doSetGroupAndPanelActive(m),this._onDidMovePanel.fire({panel:this.getGroupPanel(o),from:d})}else{const c=this.movingLock(()=>d.model.removePanel(o,{skipSetActive:!1,skipSetActiveGroup:!0}));if(!c)throw new Error(`dockview: No panel with id ${o}`);const v=le(this.gridview.orientation,l,s),m=this.createGroupAtLocation(v);this.movingLock(()=>m.model.openPanel(c,{skipSetGroupActive:!0})),this.doSetGroupAndPanelActive(m),this._onDidMovePanel.fire({panel:c,from:d})}}}moveGroup(e){const t=e.from.group,i=e.to.group,n=e.to.position;if(n==="center"){const o=t.activePanel,s=this.movingLock(()=>[...t.panels].map(a=>t.model.removePanel(a.id,{skipSetActive:!0})));t?.model.size===0&&this.doRemoveGroup(t,{skipActive:!0}),this.movingLock(()=>{for(const a of s)i.model.openPanel(a,{skipSetActive:a!==o,skipSetGroupActive:!0})}),e.skipSetActive!==!0?this.doSetGroupAndPanelActive(i):this.activePanel||this.doSetGroupAndPanelActive(i)}else{switch(t.api.location.type){case"grid":this.gridview.removeView(F(t.element));break;case"floating":{const o=this._floatingGroups.find(s=>s.group===t);if(!o)throw new Error("dockview: failed to find floating group");o.dispose();break}case"popout":{const o=this._popoutGroups.find(a=>a.popoutGroup===t);if(!o)throw new Error("dockview: failed to find popout group");const s=this._popoutGroups.indexOf(o);if(s>=0&&this._popoutGroups.splice(s,1),o.referenceGroup){const a=this.getPanel(o.referenceGroup);a&&!a.api.isVisible&&this.doRemoveGroup(a,{skipActive:!0})}o.window.dispose(),i.api.location.type==="grid"?(t.model.renderContainer=this.overlayRenderContainer,t.model.dropTargetContainer=this.rootDropTargetContainer,t.model.location={type:"grid"}):i.api.location.type==="floating"&&(t.model.renderContainer=this.overlayRenderContainer,t.model.dropTargetContainer=this.rootDropTargetContainer,t.model.location={type:"floating"});break}}if(i.api.location.type==="grid"){const o=F(i.element),s=le(this.gridview.orientation,o,n);let a;switch(this.gridview.orientation){case C.VERTICAL:a=o.length%2==0?t.api.width:t.api.height;break;case C.HORIZONTAL:a=o.length%2==0?t.api.height:t.api.width;break}this.gridview.addView(t,a,s)}else if(i.api.location.type==="floating"){const o=this._floatingGroups.find(s=>s.group===i);if(o){const s=o.overlay.toJSON();let a,d;"left"in s?a=s.left+50:"right"in s?a=Math.max(0,s.right-s.width-50):a=50,"top"in s?d=s.top+50:"bottom"in s?d=Math.max(0,s.bottom-s.height-50):d=50,this.addFloatingGroup(t,{height:s.height,width:s.width,position:{left:a,top:d}})}}}if(t.panels.forEach(o=>{this._onDidMovePanel.fire({panel:o,from:t})}),this.debouncedUpdateAllPositions(),e.skipSetActive===!1){const o=i??t;this.doSetGroupAndPanelActive(o)}}doSetGroupActive(e){super.doSetGroupActive(e);const t=this.activePanel;!this._moving&&t!==this._onDidActivePanelChange.value&&this._onDidActivePanelChange.fire(t)}doSetGroupAndPanelActive(e){super.doSetGroupActive(e);const t=this.activePanel;e&&this.hasMaximizedGroup()&&!this.isMaximizedGroup(e)&&this.exitMaximizedGroup(),!this._moving&&t!==this._onDidActivePanelChange.value&&this._onDidActivePanelChange.fire(t)}getNextGroupId(){let e=this.nextGroupId.next();for(;this._groups.has(e);)e=this.nextGroupId.next();return e}createGroup(e){e||(e={});let t=e?.id;if(t&&this._groups.has(e.id)&&(console.warn(`dockview: Duplicate group id ${e?.id}. reassigning group id to avoid errors`),t=void 0),!t)for(t=this.nextGroupId.next();this._groups.has(t);)t=this.nextGroupId.next();const i=new je(this,t,e);if(i.init({params:{},accessor:this}),!this._groups.has(i.id)){const n=new z(i.model.onTabDragStart(o=>{this._onWillDragPanel.fire(o)}),i.model.onGroupDragStart(o=>{this._onWillDragGroup.fire(o)}),i.model.onMove(o=>{const{groupId:s,itemId:a,target:d,index:l}=o;this.moveGroupOrPanel({from:{groupId:s,panelId:a},to:{group:i,position:d,index:l}})}),i.model.onDidDrop(o=>{this._onDidDrop.fire(o)}),i.model.onWillDrop(o=>{this._onWillDrop.fire(o)}),i.model.onWillShowOverlay(o=>{if(this.options.disableDnd){o.preventDefault();return}this._onWillShowOverlay.fire(o)}),i.model.onUnhandledDragOverEvent(o=>{this._onUnhandledDragOverEvent.fire(o)}),i.model.onDidAddPanel(o=>{this._moving||this._onDidAddPanel.fire(o.panel)}),i.model.onDidRemovePanel(o=>{this._moving||this._onDidRemovePanel.fire(o.panel)}),i.model.onDidActivePanelChange(o=>{this._moving||o.panel===this.activePanel&&this._onDidActivePanelChange.value!==o.panel&&this._onDidActivePanelChange.fire(o.panel)}),ae.any(i.model.onDidPanelTitleChange,i.model.onDidPanelParametersChange)(()=>{this._bufferOnDidLayoutChange.fire()}));this._groups.set(i.id,{value:i,disposable:n})}return i.initialize(),i}createPanel(e,t){var i,n,o;const s=e.component,a=(i=e.tabComponent)!==null&&i!==void 0?i:this.options.defaultTabComponent,d=new pt(this,e.id,s,a),l=new ce(e.id,s,a,this,this._api,t,d,{renderer:e.renderer,minimumWidth:e.minimumWidth,minimumHeight:e.minimumHeight,maximumWidth:e.maximumWidth,maximumHeight:e.maximumHeight});return l.init({title:(n=e.title)!==null&&n!==void 0?n:e.id,params:(o=e?.params)!==null&&o!==void 0?o:{}}),l}createGroupAtLocation(e,t,i){const n=this.createGroup(i);return this.doAddGroup(n,e,t),n}findGroup(e){var t;return(t=Array.from(this._groups.values()).find(i=>i.value.model.containsPanel(e)))===null||t===void 0?void 0:t.value}orientationAtLocation(e){const t=this.gridview.orientation;return e.length%2==1?t:J(t)}updateDropTargetModel(e){"dndEdges"in e&&(this._rootDropTarget.disabled=typeof e.dndEdges=="boolean"&&e.dndEdges===!1,typeof e.dndEdges=="object"&&e.dndEdges!==null?this._rootDropTarget.setOverlayModel(e.dndEdges):this._rootDropTarget.setOverlayModel(Je)),"rootOverlayModel"in e&&this.updateDropTargetModel({dndEdges:e.dndEdges})}updateTheme(){var e,t;const i=(e=this._options.theme)!==null&&e!==void 0?e:Ti;this._themeClassnames.setClassNames(i.className),this.gridview.margin=(t=i.gap)!==null&&t!==void 0?t:0,i.dndOverlayMounting==="absolute"?this.rootDropTargetContainer.disabled=!1:this.rootDropTargetContainer.disabled=!0}}function Zi(r,e){return new ji(r,e).api}var Yi=Object.defineProperty,Xi=(r,e,t)=>e in r?Yi(r,e,{enumerable:!0,configurable:!0,writable:!0,value:t}):r[e]=t,ne=(r,e,t)=>(Xi(r,typeof e!="symbol"?e+"":e,t),t);function se(r,e){var t,i;let n=r,o=null;for(;!o&&n;)o=(t=n.components)==null?void 0:t[e],n=n.parent;if(o||(o=(i=r.appContext.components)==null?void 0:i[e]),!o)throw new Error(`Failed to find Vue Component '${e}'`);return o}function Le(r,e,t,i){let n=Ke(r,Object.freeze(t));n.appContext=e.appContext,n.appContext.provides={...n.appContext.provides?n.appContext.provides:{},...e.provides?e.provides:{}},Ae(n,i);let o=t;return{update:s=>{o={...t,...s},n=wt(n,o),Ae(n,i)},dispose:()=>{Ae(null,i)}}}class We{constructor(e,t){ne(this,"_element"),this.component=e,this.parent=t,this._element=document.createElement("div"),this.element.className="dv-vue-part",this.element.style.height="100%",this.element.style.width="100%"}get element(){return this._element}}class qe extends We{constructor(){super(...arguments),ne(this,"_renderDisposable"),ne(this,"_api"),ne(this,"_containerApi")}init(e){var t;this._api=e.api,this._containerApi=e.containerApi;const i={params:e.params,api:e.api,containerApi:e.containerApi,tabLocation:e.tabLocation};(t=this._renderDisposable)==null||t.dispose(),this._renderDisposable=Le(this.component,this.parent,{params:i},this.element)}update(e){var t;if(!this._api||!this._containerApi)return;const i=e.params;(t=this._renderDisposable)==null||t.update({params:{params:i,api:this._api,containerApi:this._containerApi}})}dispose(){var e;(e=this._renderDisposable)==null||e.dispose()}}class Ji extends We{constructor(){super(...arguments),ne(this,"_renderDisposable")}get element(){return this._element}init(e){var t;const i={group:e.group,containerApi:e.containerApi};(t=this._renderDisposable)==null||t.dispose(),this._renderDisposable=Le(this.component,this.parent,{params:i},this.element)}update(e){}dispose(){var e;(e=this._renderDisposable)==null||e.dispose()}}class ke extends We{constructor(e,t,i){super(e,t),ne(this,"_renderDisposable"),ne(this,"_mutableDisposable",new U),ne(this,"_baseProps"),this.group=i}get element(){return this._element}init(e){var t;this._baseProps=e,this._mutableDisposable.value=new z(this.group.model.onDidAddPanel(()=>{this.updateProps()}),this.group.model.onDidRemovePanel(()=>{this.updateProps()}),this.group.model.onDidActivePanelChange(()=>{this.updateProps()}),e.api.onDidActiveChange(()=>{this.updateProps()})),(t=this._renderDisposable)==null||t.dispose(),this._renderDisposable=Le(this.component,this.parent,{params:this.buildEnrichedProps()},this.element)}dispose(){var e;this._mutableDisposable.dispose(),(e=this._renderDisposable)==null||e.dispose()}buildEnrichedProps(){return{...this._baseProps,panels:this.group.model.panels,activePanel:this.group.model.activePanel,isGroupActive:this.group.api.isActive,group:this.group,headerPosition:this.group.model.headerPosition}}updateProps(){var e;(e=this._renderDisposable)==null||e.update({params:this.buildEnrichedProps()})}}const qi=ut({__name:"dockview",props:{disableAutoResizing:{type:Boolean},hideBorders:{type:Boolean},singleTabMode:{},disableFloatingGroups:{type:Boolean},floatingGroupBounds:{},popoutUrl:{},defaultRenderer:{},defaultHeaderPosition:{},debug:{type:Boolean},dndEdges:{type:[Boolean,Object]},rootOverlayModel:{},disableDnd:{type:Boolean},locked:{type:Boolean},className:{},noPanelsOverlay:{},theme:{},disableTabsOverflowList:{type:Boolean},scrollbars:{},tabAnimation:{},watermarkComponent:{},defaultTabComponent:{},rightHeaderActionsComponent:{},leftHeaderActionsComponent:{},prefixHeaderActionsComponent:{}},emits:["ready"],setup(r,{emit:e}){function t(a){return Ue.reduce((l,h)=>(l[h]=a[h],l),{})}const i=e,n=r,o=Re(null),s=Re(null);return Ue.forEach(a=>{vt(()=>n[a],(d,l)=>{s.value&&s.value.updateOptions({[a]:d})})}),mt(()=>{if(!o.value)throw new Error("dockview-vue: element is not mounted");const a=bt();if(!a)throw new Error("dockview-vue: getCurrentInstance() returned null");const d={createComponent(v){const m=se(a,v.name);return new qe(m,a)},createTabComponent(v){let m=se(a,v.name);if(!m&&n.defaultTabComponent&&(m=se(a,n.defaultTabComponent)),m)return new qe(m,a)},createWatermarkComponent:n.watermarkComponent?()=>{const v=se(a,n.watermarkComponent);return new Ji(v,a)}:void 0,createLeftHeaderActionComponent:n.leftHeaderActionsComponent?v=>{const m=se(a,n.leftHeaderActionsComponent);return new ke(m,a,v)}:void 0,createPrefixHeaderActionComponent:n.prefixHeaderActionsComponent?v=>{const m=se(a,n.prefixHeaderActionsComponent);return new ke(m,a,v)}:void 0,createRightHeaderActionComponent:n.rightHeaderActionsComponent?v=>{const m=se(a,n.rightHeaderActionsComponent);return new ke(m,a,v)}:void 0},l=Zi(o.value,{...t(n),...d}),{clientWidth:h,clientHeight:c}=o.value;l.layout(h,c),s.value=gt(l),i("ready",{api:l})}),ft(()=>{s.value&&s.value.dispose()}),(a,d)=>(pe(),ue("div",{ref_key:"el",ref:o},null,512))}}),Ki={class:"h-full px-1 flex items-center gap-1"},Qi=["title"],en={key:0,class:"fa-solid fa-compress text-sm"},tn={key:1,class:"fa-solid fa-expand text-sm"},nn={props:{params:{type:Object,required:!0}},data(){return{isMaximized:!1}},mounted(){this.updateMaximized();const r=this.params.api.onDidConstraintsChange(()=>{setTimeout(()=>this.updateMaximized(),200)});return()=>{r.dispose()}},methods:{getMaximized(){return this.params.group.panels.find(r=>r.api.isMaximized())},getPanelApi(){return this.getMaximized()?.api||this.params.group.panels[0]?.api},toggleFullscreen(){this.getMaximized()?this.getPanelApi()?.exitMaximized():this.getPanelApi()?.maximize(),this.updateMaximized()},updateMaximized(){this.isMaximized=this.getMaximized()}}},on=Object.assign(nn,{__name:"GroupHeaderActions",setup(r){return(e,t)=>(pe(),ue("div",Ki,[he("button",{onClick:t[0]||(t[0]=(...i)=>e.toggleFullscreen&&e.toggleFullscreen(...i)),class:"btn btn-ghost btn-xs gap-1 text-base-content hover:bg-base-300",title:e.isMaximized?"Exit fullscreen":"Enter fullscreen"},[e.isMaximized?(pe(),ue("i",en)):(pe(),ue("i",tn))],8,Qi)]))}}),sn=Ct(on,[["__scopeId","data-v-58be19cc"]]),rn={class:"w-full h-full relative"},an={key:0,class:"alert alert-error shadow-lg fixed bottom-4 right-4 max-w-md z-50"},dn={name:"Desktop",components:{...yt,groupHeaderActions:sn},data(){return{failedPanels:[],panelErrorTimeout:null,panelRetries:{}}},computed:{apps(){const{openApps:r}=this.$ui;return Object.values(r)},failedPanelsMessage(){const r=this.failedPanels.length;return r===1?`Failed to load panel: ${this.failedPanels[0]}`:`Failed to load ${r} panels`}},watch:{apps(){this.syncPanelsWithApps()},"$storex.api.user"(){this.onApiReady()},"$storex.projects.activeProject"(){this.$views.onActiveProjectChanged()}},methods:{syncPanelsWithApps(){this.$storex.views.syncPanelsWithApps(this.$storex.views._desktopApi)},onReady(r){this.$storex.views.setDesktopApi(r.api),this.onApiReady()},onApiReady(){this.$storex.api.user&&this.$views.onActiveProjectChanged()},onPanelError(r){const e=r?.panelId||r?.id,t=this.getPanelTitle(e);console.error(`Panel error (${e}):`,r);const i=e?this.$ui.openApps?.[e]:null,n=e&&this.panelRetries[e]||0;if(e&&i&&n<1){this.panelRetries[e]=n+1,this.$storex.views.removePanelFromDesktop(e),this.$nextTick(()=>this.syncPanelsWithApps());return}this.handlePanelError(t||e),this.$storex.views.removePanelFromDesktop(e)},handlePanelError(r){this.failedPanels.includes(r)||this.failedPanels.push(r),this.resetErrorTimeout()},resetErrorTimeout(){this.panelErrorTimeout&&clearTimeout(this.panelErrorTimeout),this.panelErrorTimeout=setTimeout(()=>{this.clearFailedPanels()},5e3)},clearFailedPanels(){this.failedPanels=[],this.panelErrorTimeout&&(clearTimeout(this.panelErrorTimeout),this.panelErrorTimeout=null)},getPanelTitle(r){try{return this.$storex.views._desktopApi?.getPanel(r)?.title||r}catch{return r}}}},vn=Object.assign(dn,{setup(r){return(e,t)=>(pe(),ue("div",rn,[Ke(_t(qi),{class:"w-full h-full",onReady:e.onReady,onPanelError:e.onPanelError,rightHeaderActionsComponent:"groupHeaderActions"},null,8,["onReady","onPanelError"]),e.failedPanels.length?(pe(),ue("div",an,[he("div",null,[t[1]||(t[1]=he("svg",{xmlns:"http://www.w3.org/2000/svg",class:"stroke-current flex-shrink-0 h-6 w-6",fill:"none",viewBox:"0 0 24 24"},[he("path",{"stroke-linecap":"round","stroke-linejoin":"round","stroke-width":"2",d:"M10 14l-2-2m0 0l-2-2m2 2l2-2m-2 2l-2 2m2-2l2 2m7-2a9 9 0 11-18 0 9 9 0 0118 0z"})],-1)),he("span",null,xt(e.failedPanelsMessage),1)]),he("button",{class:"btn btn-sm",onClick:t[0]||(t[0]=(...i)=>e.clearFailedPanels&&e.clearFailedPanels(...i))},"Dismiss")])):Dt("",!0)]))}});export{vn as default};
