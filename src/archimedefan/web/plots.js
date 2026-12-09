export const COLORS=["#68ddca","#f4c277","#87b9ff","#ee99d8","#c6dc85","#c8b5ff","#f59f87","#9cb6c5"];
const NS="http://www.w3.org/2000/svg";
const el=(name,attrs={},text=null)=>{const n=document.createElementNS(NS,name);for(const[k,v]of Object.entries(attrs))n.setAttribute(k,String(v));if(text!==null)n.textContent=text;return n;};
export function number(value,digits=4){
 if(value===null||value===undefined||!Number.isFinite(Number(value)))return "—";
 const n=Number(value);if(n===0)return "0";
 if(Math.abs(n)<.0001||Math.abs(n)>=1e6)return n.toExponential(2);
 return Number(n.toPrecision(digits)).toLocaleString("en-GB",{maximumFractionDigits:8});
}
export function download(name,content,type="application/json"){
 const blob=content instanceof Blob?content:new Blob([content],{type});const url=URL.createObjectURL(blob);
 const a=document.createElement("a");a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
export function plot(container,{title,xLabel,yLabel,series,logX=false,logY=false,zeroY=false,yDomain=null,note="",record=null}){
 container.replaceChildren();container.classList.add("plot");
 const top=document.createElement("div");top.className="plot-title";const h=document.createElement("h3");h.textContent=title;top.append(h);container.append(top);
 const valid=(p)=>p&&p.length>=2&&Number.isFinite(p[0])&&Number.isFinite(p[1])&&(!logX||p[0]>0)&&(!logY||p[1]>0);
 const points=series.flatMap(s=>s.points.filter(valid));
 if(!points.length){const n=document.createElement("div");n.className="empty";n.textContent="No supported finite points for this plot. Inspect the model validity messages.";container.append(n);return;}
 const tx=(v)=>logX?Math.log10(v):v,ty=(v)=>logY?Math.log10(v):v;
 let xmin=Math.min(...points.map(p=>tx(p[0]))),xmax=Math.max(...points.map(p=>tx(p[0]))),ymin=Math.min(...points.map(p=>ty(p[1]))),ymax=Math.max(...points.map(p=>ty(p[1])));
 if(zeroY&&!logY){ymin=Math.min(0,ymin);ymax=Math.max(0,ymax);}
 if(xmax===xmin){const d=Math.max(Math.abs(xmin)*.1,1);xmin-=d;xmax+=d;}
 if(ymax===ymin){const d=Math.max(Math.abs(ymin)*.1,1);ymin-=d;ymax+=d;}
 const nonnegative=points.every(p=>p[1]>=0);
 const yp=(ymax-ymin)*.08;ymin-=yp;ymax+=yp;if(zeroY&&!logY&&nonnegative)ymin=0;
 if(yDomain!==null){if(logY||yDomain.length!==2||!yDomain.every(Number.isFinite)||yDomain[0]>=yDomain[1]||points.some(p=>p[1]<yDomain[0]||p[1]>yDomain[1]))throw Error("Invalid plot limits or data outside the declared axis domain");[ymin,ymax]=yDomain;}
 const W=960,H=350,L=88,R=24,T=18,B=60;
 const sx=v=>L+(tx(v)-xmin)/(xmax-xmin)*(W-L-R),sy=v=>H-B-(ty(v)-ymin)/(ymax-ymin)*(H-T-B);
 const svg=el("svg",{viewBox:"0 0 "+W+" "+H,role:"img","aria-label":title,xmlns:NS});
 svg.append(el("rect",{x:0,y:0,width:W,height:H,fill:"#121d2b"}));
 for(let i=0;i<=5;i++){
  const x=xmin+(xmax-xmin)*i/5,px=L+(W-L-R)*i/5;
  svg.append(el("line",{x1:px,x2:px,y1:T,y2:H-B,stroke:"#2b3a4d","stroke-width":1}));
  svg.append(el("text",{x:px,y:H-B+25,"text-anchor":"middle",fill:"#abbccc","font-size":12,"font-family":"system-ui"},number(logX?10**x:x,3)));
  const y=ymin+(ymax-ymin)*i/5,py=H-B-(H-T-B)*i/5;
  svg.append(el("line",{x1:L,x2:W-R,y1:py,y2:py,stroke:"#2b3a4d","stroke-width":1}));
  svg.append(el("text",{x:L-10,y:py+4,"text-anchor":"end",fill:"#abbccc","font-size":12,"font-family":"system-ui"},number(logY?10**y:y,3)));
 }
 svg.append(el("text",{x:(W+L-R)/2,y:H-10,"text-anchor":"middle",fill:"#cfdae5","font-size":13,"font-family":"system-ui"},xLabel+(logX?" (log scale)":"")));
 svg.append(el("text",{transform:"translate(17 "+(H-B+T)/2+") rotate(-90)","text-anchor":"middle",fill:"#cfdae5","font-size":13,"font-family":"system-ui"},yLabel+(logY?" (log scale)":"")));
 const legend=document.createElement("div");legend.className="legend";
 series.forEach((s,i)=>{
  const color=s.color||COLORS[i%COLORS.length];let d="",open=false;
  for(const p of s.points){if(!valid(p)){open=false;continue;}d+=(open?" L":" M")+sx(p[0]).toFixed(2)+" "+sy(p[1]).toFixed(2);open=true;}
  const path=el("path",{d,fill:"none",stroke:color,"stroke-width":s.dashed?1.8:2.5});if(s.dashed)path.setAttribute("stroke-dasharray","7 5");if(!s.scatter)svg.append(path);
  const filtered=s.points.filter(valid),stride=s.scatter?1:Math.max(1,Math.ceil(filtered.length/55));
  filtered.forEach((p,j)=>{if(j%stride)return;const dot=el("circle",{cx:sx(p[0]),cy:sy(p[1]),r:2.4,fill:color});dot.append(el("title",{},s.name+": "+number(p[0],7)+", "+number(p[1],7)));svg.append(dot);});
  const item=document.createElement("span"),swatch=el("svg",{viewBox:"0 0 22 12"});swatch.append(el("line",{x1:1,x2:21,y1:6,y2:6,stroke:color,"stroke-width":3}));item.append(swatch,document.createTextNode(s.name));legend.append(item);
 });
 container.append(svg,legend);
 if(note){const n=document.createElement("p");n.className="small";n.textContent=note;container.append(n);}
 const save=document.createElement("button");save.textContent="Save SVG";save.addEventListener("click",()=>{
  const scope=note||record?.notice||(typeof record?.interpretation==="string"?record.interpretation:"Calculated numerical scenario; physical rotor performance and safety are not validated.");
  const wrap=(text,width)=>{const lines=[];let line="";for(const word of text.split(/\s+/)){if(line.length+word.length>width){lines.push(line);line="";}line+=(line?" ":"")+word;}if(line)lines.push(line);return lines;};
  const lines=wrap(scope,117),rows=Math.ceil(series.length/2),height=H+85+rows*22+lines.length*18;
  const out=el("svg",{viewBox:"0 0 "+W+" "+height,width:W,height,xmlns:NS,role:"img","aria-label":title});
  out.append(el("rect",{width:W,height,fill:"#121d2b"}),el("title",{},title),el("desc",{},scope));
  out.append(el("metadata",{},JSON.stringify({title,xLabel,yLabel,logX,logY,zeroY,yDomain,series,scope,calculation:record})));
  out.append(el("text",{x:24,y:28,fill:"#e7edf3","font-size":20,"font-family":"system-ui"},title));
  const group=el("g",{transform:"translate(0 43)"});for(const child of svg.childNodes)group.append(child.cloneNode(true));out.append(group);
  series.forEach((s,i)=>{const x=30+(i%2)*455,y=H+67+Math.floor(i/2)*22,color=s.color||COLORS[i%COLORS.length];out.append(el("line",{x1:x,x2:x+24,y1:y-4,y2:y-4,stroke:color,"stroke-width":3}));out.append(el("text",{x:x+33,y,fill:"#c5d3df","font-size":12,"font-family":"system-ui"},s.name));});
  lines.forEach((line,i)=>out.append(el("text",{x:30,y:H+81+rows*22+i*18,fill:"#b5c3d0","font-size":12,"font-family":"system-ui"},line)));
  download(title.toLowerCase().replace(/[^a-z0-9]+/g,"-")+".svg",new XMLSerializer().serializeToString(out),"image/svg+xml");
 });top.append(save);
}
