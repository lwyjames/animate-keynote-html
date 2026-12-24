// Unit test the bundled player logic against a tiny in-memory DOM. Never evaluate imported HTML.
const fs=require('node:fs'),assert=require('node:assert/strict'),path=require('node:path');
const template=fs.readFileSync(path.join(__dirname,'../assets/player.html'),'utf8')
const file=fs.readFileSync(process.argv[2],'utf8')
const color=['#000000','#FFFFFF'].find(c=>file.startsWith(template.split('__SCORE__')[0].replace('__STAGE_COLOR__',c)))
assert(color,'Use the matching player template and a confirmed stage color')
const [head,tail]=template.replace('__STAGE_COLOR__',color).split('__SCORE__')
assert(file.startsWith(head)&&file.endsWith(tail),'Use the matching player template')
const json=file.slice(head.length,-tail.length), data=JSON.parse(json)
assert.equal(data.background,color)
assert(['fixed','motion'].includes(data.cameraMode))
for(const v of Object.values(data.assets))assert(/^data:image\/.+;base64,/.test(v))
class Elem{
 constructor(){this.style={};this.children=[]}
 getContext(){return {clearRect:()=>{this.ops=[]},drawImage:(_, ...args)=>this.ops.push(args),fillRect:(...args)=>this.ops.push(args)}}
 appendChild(node){this.children.push(node)}
}
const stage=new Elem(),document={querySelector:q=>q==='#stage'?stage:{textContent:json},createElement:()=>new Elem(),fonts:{ready:Promise.resolve()}}
let frame=()=>{},now=0
const env={document,innerWidth:1280,innerHeight:720,location:{search:'?t=0'},Image:class{decode(){return Promise.resolve()}},
 requestAnimationFrame:f=>(frame=f,1),cancelAnimationFrame:()=>{},performance:{now:()=>now},URLSearchParams,console}
env.window=env
require('node:vm').runInNewContext('var onkeydown,onresize;'+template.split('<script>')[1].split('</script>')[0],env)
function snapshot(e){
 const {transform,opacity,visibility,clipPath,boxShadow}=e.style
 assert(!/NaN|Infinity/.test(transform))
 return {ops:e.ops,id:e.id,transform,opacity,visibility,clipPath,boxShadow,text:e.textContent,children:e.children.map(snapshot)}
}
setImmediate(()=>{
 const d=env.demo;assert(d.ready)
 d.replay()
 let positions=[]
 for(let i=0;i<=Math.ceil(d.duration*d.fps);i++){
  now=i*1000/d.fps;frame(now)
  assert(Math.abs(d.time-Math.min(d.duration,now/1000))<1e-5)
  if(i%5===0)positions.push([d.time,JSON.stringify(snapshot(stage))])
 }
 assert(!d.playing)
 for(const [t,s] of positions.reverse()){d.seek(t);assert.equal(JSON.stringify(snapshot(stage)),s)}
 const key=(code,shiftKey=false)=>env.onkeydown({code,shiftKey,preventDefault(){}})
 key('KeyR');assert(d.playing);key('Space');assert(!d.playing)
 key('ArrowRight',true);assert.equal(d.time,1/d.fps)
 key('ArrowLeft');assert.equal(d.time,0)
 console.log('PASS clock, seek, controls. Logic only, no browser or pixel validation.',d.duration,d.fps)
 if(process.argv[3]==='--touch') return require('./touch-check.cjs')(d,stage,data,process.argv.slice(4))
 if(process.argv[3]==='--motion'){
  require('./motion-trace.cjs')(d,stage,process.argv.slice(4))
  return
 }
 for(const t of process.argv.slice(3)){d.seek(+t);fs.writeFileSync('frame-'+Number(t)+'.json',JSON.stringify(snapshot(stage)))}
})
