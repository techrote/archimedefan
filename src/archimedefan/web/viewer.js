/* Orthographic mesh inspection. No animation loop or external dependencies. */
export class MeshViewer{
 constructor(canvas){
  this.canvas=canvas;this.yaw=-.55;this.pitch=-.32;this.zoom=1;this.housing=true;this.mesh=null;this.pending=false;
  this.gl=canvas.getContext("webgl",{antialias:true,alpha:false,preserveDrawingBuffer:true});
  if(!this.gl){this.error="WebGL is unavailable. Geometry reports and exports remain usable.";return;}
  this.init();
  canvas.addEventListener("webglcontextlost",e=>{e.preventDefault();this.lost=true;});
  canvas.addEventListener("webglcontextrestored",()=>{this.lost=false;this.init();if(this.mesh)this.setMesh(this.mesh);});
  let dragging=false,last=[0,0];
  canvas.addEventListener("pointerdown",e=>{dragging=true;last=[e.clientX,e.clientY];canvas.setPointerCapture(e.pointerId);});
  canvas.addEventListener("pointerup",()=>dragging=false);canvas.addEventListener("pointercancel",()=>dragging=false);
  canvas.addEventListener("pointermove",e=>{if(!dragging)return;this.yaw+=(e.clientX-last[0])*.008;this.pitch+=(e.clientY-last[1])*.008;this.pitch=Math.max(-1.5,Math.min(1.5,this.pitch));last=[e.clientX,e.clientY];this.draw();});
  canvas.addEventListener("wheel",e=>{e.preventDefault();this.zoom=Math.max(.35,Math.min(5,this.zoom*Math.exp(-e.deltaY*.001)));this.draw();},{passive:false});
  canvas.addEventListener("keydown",e=>{let handled=true;if(e.key==="ArrowLeft")this.yaw-=.1;else if(e.key==="ArrowRight")this.yaw+=.1;else if(e.key==="ArrowUp")this.pitch-=.1;else if(e.key==="ArrowDown")this.pitch+=.1;else if(e.key==="+")this.zoom*=1.1;else if(e.key==="-")this.zoom/=1.1;else if(e.key==="Home")this.view("iso");else handled=false;if(handled){e.preventDefault();this.draw();}});
  this.resize=new ResizeObserver(()=>this.draw());this.resize.observe(canvas);
 }
 init(){
  const gl=this.gl;
  const vertex="attribute vec3 aPos;attribute vec3 aNormal;attribute vec3 aColor;uniform vec3 uCenter;uniform float uYaw,uPitch,uScale,uAspect;varying vec3 vNormal,vColor;vec3 rot(vec3 p){float cy=cos(uYaw),sy=sin(uYaw),cp=cos(uPitch),sp=sin(uPitch);vec3 q=vec3(cy*p.x+sy*p.z,p.y,-sy*p.x+cy*p.z);return vec3(q.x,cp*q.y-sp*q.z,sp*q.y+cp*q.z);}void main(){vec3 p=rot(aPos-uCenter);gl_Position=vec4(p.x*uScale/uAspect,p.y*uScale,-p.z*uScale*.25,1.0);vNormal=rot(aNormal);vColor=aColor;}";
  const fragment="precision mediump float;varying vec3 vNormal,vColor;uniform bool uLines;void main(){vec3 n=normalize(vNormal);if(!gl_FrontFacing)n=-n;float lit=uLines?1.0:(.32+.60*max(dot(n,normalize(vec3(-.5,.8,1.))),0.)+.12*abs(n.z));gl_FragColor=vec4(vColor*lit,1.0);}";
  const compile=(type,source)=>{const s=gl.createShader(type);gl.shaderSource(s,source);gl.compileShader(s);if(!gl.getShaderParameter(s,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(s));return s;};
  const vs=compile(gl.VERTEX_SHADER,vertex),fs=compile(gl.FRAGMENT_SHADER,fragment);this.program=gl.createProgram();gl.attachShader(this.program,vs);gl.attachShader(this.program,fs);gl.linkProgram(this.program);gl.deleteShader(vs);gl.deleteShader(fs);
  if(!gl.getProgramParameter(this.program,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(this.program));
  this.attrs=["aPos","aNormal","aColor"].map(n=>gl.getAttribLocation(this.program,n));this.u={};
  for(const n of ["uCenter","uYaw","uPitch","uScale","uAspect","uLines"])this.u[n]=gl.getUniformLocation(this.program,n);
  gl.enable(gl.DEPTH_TEST);gl.disable(gl.CULL_FACE);
 }
 setMesh(mesh){
  this.mesh=mesh;if(!this.gl||this.lost)return;
  const gl=this.gl,rotor=[],housing=[],v=mesh.vertices,faces=mesh.faces;
  let low=[Infinity,Infinity,Infinity],high=[-Infinity,-Infinity,-Infinity];
  v.forEach(p=>{for(let k=0;k<3;k++){low[k]=Math.min(low[k],p[k]);high[k]=Math.max(high[k],p[k]);}});
  this.center=low.map((x,i)=>(x+high[i])/2);this.size=Math.max(...high.map((x,i)=>x-low[i]));
  const add=(dest,p,n,c)=>dest.push(...p,...n,...c);
  for(const part of mesh.parts){
   const color=part.name.includes("splitter")?[.94,.70,.37]:part.name.includes("band")?[.27,.72,.65]:part.name.includes("hub")?[.40,.53,.65]:[.73,.82,.84];
   for(let j=part.face_start;j<part.face_start+part.face_count;j++){
    const f=faces[j],a=v[f[0]],b=v[f[1]],c=v[f[2]],ab=b.map((x,i)=>x-a[i]),ac=c.map((x,i)=>x-a[i]);
    const n=[ab[1]*ac[2]-ab[2]*ac[1],ab[2]*ac[0]-ab[0]*ac[2],ab[0]*ac[1]-ab[1]*ac[0]],len=Math.hypot(...n)||1,normal=n.map(x=>x/len);
    if(part.role==="stationary"){for(const pair of [[a,b],[b,c],[c,a]])for(const p of pair)add(housing,p,[0,0,1],[.26,.38,.47]);}
    else for(const p of [a,b,c])add(rotor,p,normal,color);
   }
  }
  const buffer=(data,old)=>{if(old)gl.deleteBuffer(old);const b=gl.createBuffer();gl.bindBuffer(gl.ARRAY_BUFFER,b);gl.bufferData(gl.ARRAY_BUFFER,new Float32Array(data),gl.STATIC_DRAW);return b;};
  this.rotor=buffer(rotor,this.rotor);this.lines=buffer(housing,this.lines);this.rotorCount=rotor.length/9;this.lineCount=housing.length/9;this.draw();
 }
 view(kind){this.yaw=kind==="axial"?0:kind==="side"?Math.PI/2:-.55;this.pitch=kind==="iso"?-.32:0;this.zoom=1;this.draw();}
 draw(){
  if(this.pending||!this.gl||this.lost)return;this.pending=true;
  requestAnimationFrame(()=>{this.pending=false;const gl=this.gl,c=this.canvas;if(!c.clientWidth||!c.clientHeight)return;
   const ratio=Math.min(window.devicePixelRatio||1,2);c.width=Math.round(c.clientWidth*ratio);c.height=Math.round(c.clientHeight*ratio);gl.viewport(0,0,c.width,c.height);gl.clearColor(.047,.090,.141,1);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);
   if(!this.mesh)return;gl.useProgram(this.program);gl.uniform3fv(this.u.uCenter,this.center);gl.uniform1f(this.u.uYaw,this.yaw);gl.uniform1f(this.u.uPitch,this.pitch);gl.uniform1f(this.u.uScale,1.55*this.zoom/this.size);gl.uniform1f(this.u.uAspect,c.width/c.height);
   const render=(buf,count,lines)=>{gl.bindBuffer(gl.ARRAY_BUFFER,buf);this.attrs.forEach((a,i)=>{gl.enableVertexAttribArray(a);gl.vertexAttribPointer(a,3,gl.FLOAT,false,36,i*12);});gl.uniform1i(this.u.uLines,lines?1:0);gl.drawArrays(lines?gl.LINES:gl.TRIANGLES,0,count);};
   render(this.rotor,this.rotorCount,false);if(this.housing)render(this.lines,this.lineCount,true);
  });
 }
}
