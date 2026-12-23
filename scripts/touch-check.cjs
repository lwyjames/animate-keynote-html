// Check screen-space geometry in the bundled player. One ID per contact.
const assert = require('node:assert/strict')
module.exports = function checkTouches(demo, stage, data, ids) {
  assert(ids.length && new Set(ids).size === ids.length, 'Supply a unique ID per contact')
  const paths = new Map(), times = new Set([0, demo.duration])
  function visit(parent, layers, ancestors) {
    for (const layer of layers) {
      const el = parent.children.find(e => e.id === layer.id)
      assert(el, 'Missing layer '+layer.id)
      const path = [el,...ancestors]
      if (ids.includes(layer.id)) paths.set(layer.id,path)
      for (const k of layer.keys) if(k[0]>=0 && k[0]<=demo.duration) times.add(k[0])
      visit(el,layer.children||[],path)
    }
  }
  visit(stage,data.layers,[])
  for (const id of ids) assert(paths.has(id),'Missing touch '+id)
  const hz = demo.fps*4, seen = new Set()
  for(let i=0;i/hz<demo.duration;i++) times.add(i/hz)
  const extent = el => [parseFloat(el.style.width)/2,parseFloat(el.style.height)/2]
  for (const t of [...times].sort((a,b)=>a-b)) {
    demo.seek(t)
    for (const [id,path] of paths) {
      const where = id+' at '+t.toFixed(6)+'s'
      if (path[0].style.visibility==='hidden') continue
      let [rx,ry]=extent(path[0]), x=0,y=0
      for (const el of path) {
        const s=el.style
        assert(s.visibility!=='hidden',where+' hidden by '+el.id)
        assert(s.clipPath==='none',where+' nontrivial mask needs rendered review')
        if (el!==path[0] && ['hidden','clip'].includes(s.overflow)) {
          const [w,h]=extent(el)
          assert(Math.abs(x)+rx<=w && Math.abs(y)+ry<=h,where+' clipped by '+el.id)
        }
        const m=/^translate\(([^,]+)px,([^)]+)px\) scale\(([^)]+)\)$/.exec(s.transform)
        assert(m && +m[3]>0,where+' unsupported transform, inspect rendered frames')
        x=+m[1]+x*m[3]; y=+m[2]+y*m[3]; rx*=m[3]; ry*=m[3]
      }
      assert(Math.abs(x)+rx<=data.width/2 && Math.abs(y)+ry<=data.height/2,where+' cropped by camera')
      if (t<demo.duration && Math.abs(t*demo.fps-Math.round(t*demo.fps))<1e-7) seen.add(id)
    }
  }
  for(const id of ids) assert(seen.has(id),'No visible output frame for '+id)
  console.log('PASS sampled touch bounds (geometry only)',ids)
}
