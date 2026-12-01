import{I as r}from"./Iframe-CDxv70A2.js";import{o as a,a as d}from"./syntax-highlight-BFVFTKvs.js";import"./index-satXJR1d.js";import"./monaco-aRoxVQQP.js";const c={data(){return{loaded:!1}},computed:{url(){return"https://docs.codx-junior.com/"}},methods:{onLoaded(e){const o=document.createElement("style"),t=document.body,{backgroundColor:n}=getComputedStyle(t);o.innerHTML=`
        body, .VPSidebar, .curtain, .content-body, .VPLocalNav, .VPNavBar {
          background-color: ${n} !important;
        }
      `,e.contentDocument.body.appendChild(o),this.loaded=!0}}},p=Object.assign(c,{__name:"DocsView",setup(e){return(o,t)=>(a(),d(r,{class:"w-full h-full",url:o.url,onLoaded:o.onLoaded},null,8,["url","onLoaded"]))}});export{p as default};
