'use strict';
// The drawing of the landing page, taken from LifeDrop. journey.js calls it.
//   studio()          draws the drop, the bag and the heart in 3D with WebGL. Each one is a
//                     picture on a curved surface, with moving light and rising blood.
//   studioFallback()  draws the same pictures flat, for devices without WebGL
//   spaceRenderer()   draws the dust, the blood cells and the heartbeat line behind them

// Waits until the graphics card has translated a program, without freezing the page
function programReady(gl,program){
 const helper=gl.getExtension('KHR_parallel_shader_compile');
 return new Promise(done=>{
   (function check(){
     if(!helper||gl.getProgramParameter(program,helper.COMPLETION_STATUS_KHR))done();
     else setTimeout(check,4);
   })();
 });
}

async function studio(canvas,assets) {
 const gl=canvas.getContext('webgl',{alpha:false,antialias:true,preserveDrawingBuffer:true});
 if(!gl)return studioFallback(canvas,assets);  // no WebGL here
 canvas.dataset.renderer="webgl";
 const vs=`
 attribute vec3 point;
 uniform vec2 viewport;
 uniform vec4 size; // object width, height and camera centre in clip space
 uniform vec4 state; // spin, roll, heartbeat strength, model id
 varying vec2 tex, local;
 varying float shine;
 void main(){
   tex=point.xy;
   float a=state.x, b=state.y;
   vec3 p=vec3((point.x-.5)*size.x,(point.y-.5)*size.y,point.z*size.x);
   if(state.w>1.5){
     // Contract the ventricles around their long axis, keeping the vessels anchored.
     float k=smoothstep(.15,.65,point.y)*state.z;
     float t=.045*k;
     p.xz=mat2(cos(t),sin(t),-sin(t),cos(t))*p.xz;
     p.xz*=1.-.075*k;
     p.y-=(point.y-.34)*size.y*.06*k;
   }
   p.xz=mat2(cos(a),-sin(a),sin(a),cos(a))*p.xz;
   p.xy=mat2(cos(b),sin(b),-sin(b),cos(b))*p.xy;
   local=p.xy/size.y;
   float w=1.-p.z/size.y*.42;
   gl_Position=vec4((p.x+size.z*w)*2./viewport.x,-(p.y+size.w*w)*2./viewport.y,-p.z/size.y,w);
   shine=point.z;
 }`;
 const fs=`
 precision highp float;
 uniform sampler2D studioTex;
 uniform vec4 state;
 uniform float level, time;
 varying vec2 tex,local;
 varying float shine;
 void main(){
   vec3 c=texture2D(studioTex,tex).rgb;
   float lum=max(max(c.r,c.g),c.b);
   c=max(c-.009,0.)*1.01;
   float highlight=0.;
   if(state.w<.5){
     float x=tex.x-.49;
     float path=x+.18+.075*sin(time*.75)-.42*state.x+.21*sin((tex.y-.32)*4.);
     highlight=exp(-800.*path*path)*.18*smoothstep(.1,.35,shine);
   }else if(state.w<1.5){
     // Horizontal cut in world space, not the printed bag's UV coordinates
     float l=mix(.446,-.284,level);
     float edge=local.y-l+.0035*sin(local.x*24.+time*2.)+.002*sin(local.x*40.-time*2.5);
     float blood=smoothstep(.05,.2,c.r-max(c.g,c.b));
     float inside=smoothstep(.227,.25,tex.y)*(1.-smoothstep(.90,.93,tex.y))
        *smoothstep(.119,.157,tex.x)*(1.-smoothstep(.80,.837,tex.x));
     float label=step(.196,tex.x)*step(tex.x,.744)*step(.411,tex.y)*step(tex.y,.707);
     float mask=blood*inside*(1.-label);
     float glint=max(c.b,c.g);
     vec3 clearPVC=vec3(.65,.68,.78)*(.16*c.r+glint*.99+.064);
     float meniscus=exp(-450.*abs(edge));
     c=mix(c,clearPVC,mask*(1.-smoothstep(-.002,.001,edge)));
     c+=mask*meniscus*vec3(.59,.13,.13);
     float path=tex.x-.51+state.x*.65+.08*sin(time*.55+tex.y*2.);
     highlight=exp(-55.*path*path)*(.08+.08*blood);
   }else{
     highlight=.065*exp(-85.*pow(abs(tex.x-.60+.09*sin(time)+tex.y*.13),2.));
   }
   c+=highlight*vec3(1.,.72,.65)*smoothstep(.08,.48,lum);
   gl_FragColor=vec4(c,1.);
 }`;
 function shader(type,src){
   const id=gl.createShader(type);gl.shaderSource(id,src);gl.compileShader(id);return id;
 }
 const program=gl.createProgram();
 gl.attachShader(program,shader(gl.VERTEX_SHADER,vs));gl.attachShader(program,shader(gl.FRAGMENT_SHADER,fs));
 gl.linkProgram(program);
 await programReady(gl,program);
 if(!gl.getProgramParameter(program,gl.LINK_STATUS))throw new Error(gl.getProgramInfoLog(program));
 gl.useProgram(program);gl.enable(gl.DEPTH_TEST);
 const pos=gl.getAttribLocation(program,'point');gl.enableVertexAttribArray(pos);
 const [size,state,viewport,level,time]=['size','state','viewport','level','time'].map(k=>gl.getUniformLocation(program,k));
 const sx=124,sy=164,indices=[];
 for(let j=0;j<sy;j++)for(let i=0;i<sx;i++){
   const a=j*(sx+1)+i,b=a+sx+1;indices.push(a,a+1,b,b,a+1,b+1);
 }
 gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,gl.createBuffer());
 gl.bufferData(gl.ELEMENT_ARRAY_BUFFER,new Uint16Array(indices),gl.STATIC_DRAW);
 const models=[];
 function init(id){
  const image=assets[id],v=[];
  // Reconstruct the drop as a solid of revolution, and model the gently inflated pouch.
  let data;  // only the drop needs its outline
  if(id===0){
    const sample=document.createElement('canvas');sample.width=512;sample.height=sy+1;
    const ctx=sample.getContext('2d',{willReadFrequently:true});ctx.drawImage(image,0,0,512,sy+1);
    data=ctx.getImageData(0,0,512,sy+1).data;
  }
  for(let j=0;j<=sy;j++){
    let left=0,right=511;
    while(data&&left<510&&data[(j*512+left)*4]<30)left++;
    while(data&&right>left&&data[(j*512+right)*4]<30)right--;
    let radius=(right-left)/1024,mid=(left+right)/1024;
    for(let i=0;i<=sx;i++){
      let x=i/sx,y=j/sy,z=0;
      if(id===0)z=Math.sqrt(Math.max(0,radius**2-(x-mid)**2));
      if(id===1){
        let dx=Math.abs((x-.47)/.357),dy=Math.abs((y-.572)/.36);
        z=.145*Math.sqrt(Math.max(0,1-dx**4)*Math.max(0,1-dy**6))-.065*Math.max(0,1-y*5);
      }
      if(id===2){
        let dx=(x-.5-.09*(y-.56))/.325,dy=(y-.512)/.49;
        z=.235*Math.sqrt(Math.max(0,1-dx*dx-dy*dy));
      }
      v.push(x,y,z);
    }
  }
  const mesh=gl.createBuffer();gl.bindBuffer(gl.ARRAY_BUFFER,mesh);gl.bufferData(gl.ARRAY_BUFFER,new Float32Array(v),gl.STATIC_DRAW);
  const texture=gl.createTexture();gl.bindTexture(gl.TEXTURE_2D,texture);gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,gl.RGBA,gl.UNSIGNED_BYTE,image);
  for(let p of [gl.TEXTURE_WRAP_S,gl.TEXTURE_WRAP_T])gl.texParameteri(gl.TEXTURE_2D,p,gl.CLAMP_TO_EDGE);
  gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR);
  return {mesh,texture};
 }
 canvas.addEventListener('webglcontextlost',e=>e.preventDefault());
 canvas.addEventListener('webglcontextrestored',()=>{location.reload()});
 const model=id=>models[id]||(models[id]=init(id));
 const draw=(id,W,H,x,y,h,spin,roll,pulse,fill,t)=>{
   const {mesh,texture}=model(id);
   gl.viewport(0,0,canvas.width,canvas.height);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);
   gl.bindTexture(gl.TEXTURE_2D,texture);gl.bindBuffer(gl.ARRAY_BUFFER,mesh);gl.vertexAttribPointer(pos,3,gl.FLOAT,false,0,0);
   gl.uniform4f(size,h*assets[id].width/assets[id].height,h,x-W/2,y-H/2);
   gl.uniform2f(viewport,W,H);gl.uniform4f(state,spin,roll,pulse,id);gl.uniform1f(level,fill);gl.uniform1f(time,t);
   gl.drawElements(gl.TRIANGLES,indices.length,gl.UNSIGNED_SHORT,0);
 };
 draw.prepare=model;  // journey.js calls it before the bag and the heart are needed
 return draw;
}

// For devices without WebGL. The blood still rises while you scroll.
function studioFallback(canvas,assets){
 canvas.dataset.renderer="canvas";
 const ctx=canvas.getContext('2d');
 let empty;
 function makeEmpty(img){
   const c=document.createElement('canvas');c.width=img.width;c.height=img.height;
   const g=c.getContext('2d');g.drawImage(img,0,0);
   const d=g.getImageData(0,0,c.width,c.height),v=d.data;
   for(let y=Math.floor(.245*c.height);y<c.height*.918;y++)for(let x=Math.floor(.139*c.width);x<.817*c.width;x++){
     const k=(y*c.width+x)*4,m=Math.max(v[k+1],v[k+2]);
     if(x>.196*c.width&&x<.744*c.width&&y>.411*c.height&&y<.707*c.height)continue;
     if(v[k]-m>24){let l=.16*v[k]+m+16;v[k]=l*.65;v[k+1]=l*.68;v[k+2]=l*.78}
   }
   g.putImageData(d,0,0);return c;
 }
 return (id,W,H,x,y,h,spin,roll,pulse,fill,t)=>{
   const img=assets[id],w=h*img.width/img.height;
   ctx.setTransform(canvas.width/W,0,0,canvas.height/H,0,0);ctx.clearRect(0,0,W,H);
   function paint(source){
     ctx.save();ctx.translate(x,y);ctx.rotate(roll);ctx.scale(Math.cos(spin)*(1-pulse*.055),1-pulse*.045);
     ctx.drawImage(source,-w/2,-h/2,w,h);ctx.restore();
   }
   paint(img);
   if(id===1){
     if(!empty)empty=makeEmpty(img);
     ctx.save();ctx.beginPath();ctx.moveTo(0,0);ctx.lineTo(W,0);
     for(let j=W;j>=-5;j-=4)ctx.lineTo(j,y+h*(.446-.73*fill+.004*Math.sin(j*.05+t*2)));
     ctx.closePath();ctx.clip();paint(empty);ctx.restore();
   }
 };
}

// drawCells comes from journey-cells.js. Without it, the cells are drawn here, less smoothly.
function spaceRenderer(canvas,atlas,drawCells){
 const ctx=canvas.getContext('2d'),pi=Math.PI;
 let seed=157;
 const random=()=>((seed=seed*16807%2147483647)/2147483647);
 const dust=Array.from({length:370},()=>[random(),random(),random(),random()]);
 const stream=Array.from({length:154},(_,i)=>[random()*pi*2,.16+random()*.85,i/154,random()*pi,random(),.065+random()*.12]);
 // x, y, diameter, roll, tilt frame, opacity, focus
 const near=[
   [-.018,.28,.25,-.78,12,.68,5],[.22,.212,.105,.48,15,.8,1.2],
   [.705,.19,.062,-.63,14,.56,2.6],[.94,.295,.235,-.57,13,.94,.65],
   [.054,.733,.305,.63,16,.94,1.75],[.30,.757,.064,-.38,7,.64,1],
   [.81,.725,.146,.60,18,.78,2.45],[1.03,.87,.30,-.4,17,.46,6],
   [.585,.30,.03,.4,10,.69,1.3],[.39,.68,.022,.25,14,.67,1]
 ];
 // The atlas has 48 pictures of a cell, each turned a little further. Near and far cells
 // are blurred. That is slow, so every blurred picture is made once and kept.
 const TURNS=48,blurCache=new Map();
 function blurred(idx,blur){
   const key=idx+'-'+blur;
   if(!blurCache.has(key)){
     const w=blur>2.4?128:256,k=w/256;  // a very blurred picture needs fewer pixels
     const tmp=document.createElement('canvas');tmp.width=tmp.height=w;
     const g=tmp.getContext('2d');g.filter='blur('+blur*1.7*k+'px)';
     g.drawImage(atlas,idx%8*320,(idx>>3)*320,320,320,24*k,24*k,208*k,208*k);
     blurCache.set(key,tmp);
   }
   return blurCache.get(key);
 }
 function picture(frame,D,alpha,blur){
   const idx=(frame%TURNS+TURNS)%TURNS;
   ctx.globalAlpha=alpha;
   if(blur>0){
     D*=256/208;
     ctx.drawImage(blurred(idx,blur),-D/2,-D/2,D,D);
   }else ctx.drawImage(atlas,idx%8*320,(idx>>3)*320,320,320,-D/2,-D/2,D,D);
 }
 let list=[];
 function cell(x,y,D,roll,frame,alpha,blur=0){
   if(alpha<.008||D<1)return;
   if(drawCells){list.push([x,y,D,roll,frame,Math.min(1,alpha),blur]);return}
   ctx.save();ctx.translate(x,y);ctx.rotate(roll);
   // Between two pictures, the next one fades in over the last one. Without this, cells
   // turn in jumps. The first alpha is chosen so that both together are as strong as one.
   const a=Math.min(1,alpha),first=Math.floor(frame),part=D<20?0:frame-first;
   if(part<.98)picture(first,D,a*(1-part)/(1-a*part),blur);
   if(part>.02)picture(first+1,D,part<.98?a*part:a,blur);
   ctx.restore();
 }
 function ecg(W,H,t,a,portrait){
   const size=Math.min(H*.41,W*.37),center=portrait?.5:.73,mid=portrait?H*.33:H*.52;
   const pattern=[[0,0],[.14,0],[.18,-.08],[.21,0],[.27,0],[.3,.14],[.34,-.42],[.39,.29],[.42,0],[.56,0],[.62,-.11],[.68,0],[1,0]];
   ctx.save();ctx.beginPath();
   const ink=ctx.createLinearGradient(0,0,W,0);
   ink.addColorStop(portrait?0:.41,portrait?'#f52333':'transparent');
   ink.addColorStop(portrait?.23:.55,'#f52333');
   ink.addColorStop(center,'#ef213244');ink.addColorStop(portrait?.77:.90,'#f52333');
   ctx.globalAlpha=a*.62;ctx.strokeStyle=ink;ctx.lineWidth=1.5;
   for(let i=-4;i<5;i++)for(const [x,y] of pattern)ctx.lineTo(center*W+(x+i-t%1)*size,mid+y*size);
   ctx.shadowColor='red';ctx.shadowBlur=9;ctx.stroke();ctx.restore();
 }
 return (w,h,p,t,mx,my,red,ecgOpacity)=>{
   const vert=w/h<=.9,short=Math.min(w,h),S=Math.min(h,w*.76);
   ctx.setTransform(canvas.width/w,0,0,canvas.height/h,0,0);
   ctx.clearRect(0,0,w,h);
   for(const [x,y,d,n] of dust){
     const X=((x+1+.018*Math.sin(y*144+t*.25)-p*.04*d)%1)*w+mx*d*9;
     const Y=((y+1-t*.003*d%1+p*.09*d)%1)*h;
     ctx.fillStyle='rgba(255,'+(35+n*86)+','+(47+35*n)+','+(.14+.55*d*d)*(.72+.25*Math.sin(t+n*51))+')';
     ctx.beginPath();ctx.arc(X,Y,Math.max(.4,(.4+1.7*d**5)*short/810),0,2*pi);ctx.fill();
   }
   if(p<.92){
    near.forEach(([x,y,d,r,f,op,blur],i)=>{
      const z=1+(d*6+.45)*p*p*5;
      if(vert&&i>7)return;
      if(vert&&w/h<.75){y*=.89;if(i===5)y=.57;if(i===6)y=.55}
      let X=w*(.5+(x-.5)*z)+d*(mx*80+Math.sin(i*8+t*.36)*35);
      let Y=h*(.46+(y-.46)*z)+d*(my*70+Math.cos(i*6+t*.37)*42);
      if(w/h<.75&&i===4)Y-=h*.11;
      cell(X,Y,(vert?w*1.2:S)*d*z,r+.08*Math.sin(i+t*.41)+p*(i%2?1:-1),f+p*12,op*(1-ease(.24,.9,p)),blur);
    });
   }
   if(red>.001){
     let voyage=(p-.57)*.57+t*.012;
     const queue=[];
     for(const [az,r,z,roll,rot,scale] of stream){
       let depth=1-((z+voyage+1)%1),angle=az+depth*1.1+t*.04+p*.35;
       let f=.29/(depth+.022),D=scale*f*short*1.46;
       const cx=vert?.5:.675;
       let X=w*cx+Math.cos(angle)*r*f*short+mx*19*f;
       let Y=h*(vert?.46:.49)+Math.sin(angle)*r*f*short+my*16*f;
       if(X<-D||Y<-D||X>w+D||Y>h+D)continue;
       let shade=vert?.18+.82*ease(.11,.33,Math.abs(Y/h-.5)):.12+.88*ease(.36,.65,X/w);
       let alpha=red*shade*ease(0,.07,depth)*ease(1,.38,depth);
       if(alpha>.01)queue.push([depth,X,Y,D,roll+angle*.33+p*.69,rot*48+p*26+t*1.78,alpha]);
     }
     queue.sort((a,b)=>b[0]-a[0]);
     for(const [depth,X,Y,D,r,f,a] of queue)cell(X,Y,D,r,f,a,depth<.09?1.55:0);
   }
   if(drawCells){drawCells(list,w,h);list=[]}
   if(ecgOpacity>.01)ecg(w,h,t,ecgOpacity,vert);
 };
}
