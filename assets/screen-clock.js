// One source clock per screen. The caller owns playback and draws the presentation layers.
(() => {
  'use strict';
  const m = JSON.parse(document.getElementById('screen-master').textContent);
  function point(path,t) {
    if (t<path[0][0] || t>path[path.length-1][0]) return null;
    const i=path.findIndex(row=>row[0]>=t);
    if(i===0)return path[0].slice(1);
    const a=path[i-1],b=path[i],k=(t-a[0])/(b[0]-a[0]);
    return [1,2].map(j=>a[j]+k*(b[j]-a[j]));
  }
  function locate(record,t,row) {
    if (!Number.isFinite(t) || ['project','version','device'].some(k=>record[k]!==m[k]))
      throw Error('核对媒体时间、设备和版本');
    const uses=record.uses.filter(u=>row===undefined || row===u.row);
    const active=uses.filter(u=>t>=u.mediaTime[0] && t<u.mediaTime[1]);
    if(!active.length && uses.length && t===uses[uses.length-1].mediaTime[1])active.push(uses[uses.length-1]);
    if(active.length>1) throw Error('重叠引用需指定独立行或设备');
    if(!active.length) return null;
    const u=active[0], [a,b]=u.mediaTime, [x,y]=u.sourceTime;
    // Floating point subtraction can land just before a hard cut. Snap only numerical noise,
    // not intentional subframe samples or a measured trajectory.
    const raw=x+(t-a)/(b-a)*(y-x), frame=Math.round(raw*m.fps)/m.fps;
    const tick=Math.round(raw*1e6)/1e6;
    const exact=Math.abs(raw-frame)<1e-10 ? frame : Math.abs(raw-tick)<1e-10 ? tick : raw;
    const source=Math.max(x,Math.min(y,exact));
    const pointers=[], input={};
    for(const e of m.events) {
      const measured=record.contacts?.[e.id];
      const paths=measured || e.paths || [];
      const xy=paths.map(path=>point(path,measured?t:source)).filter(Boolean);
      if (!xy.length) continue;
      pointers.push({id:e.id,xy});
      if(measured && m.positionInput?.includes(e.id))input[e.id]=paths.length===1?xy[0]:xy;
    }
    return {row:u.row,source,pointers,input};
  }
  function seek(record,t,row) {
    const mapped=locate(record,t,row);
    if(mapped) {
      if (!window.demo.ready) throw Error('屏内播放器未就绪');
      window.demo.pause();
      window.demo.seek(mapped.source,mapped.input);
    }
    return mapped;
  }
  window.screenTrack=Object.freeze({locate,seek});
})();
