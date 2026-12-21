// Inspect the bundled player's nested translation/scale only. No image or browser claims.
const assert = require('node:assert/strict')

module.exports = function trace(demo, stage, args) {
  const [id, start, end, x = 0, y = 0] = args
  const a = +start, b = +end
  assert([3,5].includes(args.length) && a >= 0 && b > a && b <= demo.duration &&
    Number.isFinite(+x) && Number.isFinite(+y), '--motion layer start end [x y]')
  function pathTo(node) {
    if (node.id === id) return [node]
    for (const child of node.children) {
      const path = pathTo(child)
      if (path) return path.concat(node)
    }
  }
  const path = pathTo(stage)
  assert(path && path.length > 1, 'Unknown layer: ' + id)
  path.pop() // Exclude viewport fit. Units are logical stage pixels.
  function sample(t) {
    demo.seek(t)
    let px = +x, py = +y, scale = 1, visible = true
    for (const {style} of path) {
      const m = /^translate\(([^,]+)px,([^)]+)px\) scale\(([^)]+)\)$/.exec(style.transform)
      assert(m, 'Rotation or perspective requires rendered-frame measurement')
      px = +m[1] + px * m[3]
      py = +m[2] + py * m[3]
      scale *= m[3]
      visible = visible && style.visibility !== 'hidden'
    }
    return {t, px, py, scale, visible}
  }
  for (const hz of [demo.fps, demo.fps * 4]) {
    const points = [sample(a)]
    for (let i = Math.floor(a*hz)+1; i/hz < b-1e-9; i++) {
      if (i/hz > a+1e-9) points.push(sample(i/hz))
    }
    points.push(sample(b))
    const speeds = points.slice(1).map((p,i) => {
      const q = points[i]
      return Math.hypot(p.px-q.px,p.py-q.py)/(p.t-q.t)
    })
    // Flag prominent troughs, not raw noise. A real spring or pause can be intentional.
    let peak = 0, low = 0
    const review = []
    for (let i = 1; i < speeds.length; i++) {
      if (speeds[i] < speeds[low]) low = i
      if (speeds[peak] > 0 && speeds[low] < speeds[peak]*.4 &&
          speeds[i] > Math.max(speeds[low]*1.6, speeds[low]+.04*speeds[peak])) {
        review.push(points[low].t)
        peak = low = i
      } else if (speeds[i] > speeds[peak]) peak = low = i
    }
    const round = v => +v.toFixed(6)
    console.log(JSON.stringify({id,hz,review:review.map(round),
      columns:['seconds','x','y','scale','visibleByLayer','pxPerSecond'],
      samples:points.map((p,i)=>[round(p.t),round(p.px),round(p.py),round(p.scale),
        p.visible,i ? round(speeds[i-1]) : null])}))
  }
}
