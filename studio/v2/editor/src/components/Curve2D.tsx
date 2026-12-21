import React, { useEffect, useRef } from 'react';

interface Curve2DProps {
  light?:boolean;
  values: number[];
  compareValues?: number[] | null;
  labels: number[];
  xLabel: string;
  yUnit: string;
  trail?:{i:number;a:number}[];
  liveIndex?:number;
  highlightIndex?: number;
  title?: string;
}

export const Curve2D: React.FC<Curve2DProps> = ({
  values,light=false,
  compareValues,
  labels,
  xLabel,
  yUnit,
  highlightIndex,trail=[],liveIndex=-1,
  title,
}) => {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const rect = canvas.getBoundingClientRect();
    const dpr = window.devicePixelRatio || 1;
    const w = Math.max(200, Math.floor(rect.width));
    const h = Math.max(120, Math.floor(rect.height));
    if (canvas.width !== w * dpr || canvas.height !== h * dpr) {
      canvas.width = w * dpr;
      canvas.height = h * dpr;
    }
    const ctx = canvas.getContext('2d');
    if (!ctx) return;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.fillStyle = light?'#fbfdff':'#0a0f17';
    ctx.fillRect(0, 0, w, h);

    if (!values.length) return;
    const pad = { l: 42, r: 14, t: 20, b: 24 };
    const pw = w - pad.l - pad.r;
    const ph = h - pad.t - pad.b;

    const all = compareValues && compareValues.length === values.length ? [...values, ...compareValues] : values;
    let mn = Math.min(...all);
    let mx = Math.max(...all);
    if (mx - mn < 1e-6) {
      mn -= 1;
      mx += 1;
    }
    const span = mx - mn;
    const xOf = (i: number) => pad.l + (values.length <= 1 ? pw / 2 : (i / (values.length - 1)) * pw);
    const yOf = (v: number) => pad.t + ph - ((v - mn) / span) * ph;

    // Grid lines
    ctx.strokeStyle = light?'#c9d7e4':'#172030';
    ctx.lineWidth = 1;
    ctx.font = '10px "JetBrains Mono", Consolas, monospace';
    ctx.fillStyle = light?'#334a66':'#94a3b8';
    for (let i = 0; i <= 4; i++) {
      const y = pad.t + (i / 4) * ph;
      const val = mx - (i / 4) * span;
      ctx.beginPath();
      ctx.moveTo(pad.l, y);
      ctx.lineTo(w - pad.r, y);
      ctx.stroke();
      ctx.fillText(val.toFixed(Math.abs(val) < 10 ? 1 : 0), 4, y + 3);
    }

    // X labels
    const step = Math.max(1, Math.floor(values.length / 6));
    for (let i = 0; i < values.length; i += step) {
      const x = xOf(i);
      const lbl = labels[i] ?? i;
      ctx.fillText(String(Math.round(lbl * 10) / 10), x - 10, h - 7);
    }
    ctx.fillStyle = light?'#193a59':'#94a3b8';
    ctx.fillText(`${title ?? ''} (${xLabel} → ${yUnit})`, pad.l, 12);

    // Compare line (dashed amber)
    if (compareValues && compareValues.length === values.length) {
      ctx.save();
      ctx.setLineDash([4, 3]);
      ctx.strokeStyle = '#f59e0b';
      ctx.lineWidth = 1.6;
      ctx.beginPath();
      compareValues.forEach((v, i) => {
        const x = xOf(i);
        const y = yOf(v);
        if (i === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      });
      ctx.stroke();
      ctx.restore();
    }

    // Main area fill
    const grad = ctx.createLinearGradient(0, pad.t, 0, pad.t + ph);
    grad.addColorStop(0, 'rgba(34,211,238,0.25)');
    grad.addColorStop(1, 'rgba(34,211,238,0.01)');
    ctx.beginPath();
    values.forEach((v, i) => {
      const x = xOf(i);
      const y = yOf(v);
      if (i === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    });
    ctx.lineTo(xOf(values.length - 1), pad.t + ph);
    ctx.lineTo(xOf(0), pad.t + ph);
    ctx.closePath();
    ctx.fillStyle = grad;
    ctx.fill();

    // Main line
    ctx.beginPath();
    values.forEach((v, i) => {
      const x = xOf(i);
      const y = yOf(v);
      if (i === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    });
    ctx.strokeStyle = light?'#005aaa':'#22d3ee';
    ctx.lineWidth = 2;
    ctx.stroke();

    // Points
    values.forEach((v, i) => {
      const x = xOf(i);
      const y = yOf(v);
      const active = i === highlightIndex;
      ctx.fillStyle = active ? (light?'#893db4':'#ffffff') : (light?'#085da5':'#22d3ee');
      ctx.beginPath();
      ctx.arc(x, y, active ? 4.5 : 2.5, 0, Math.PI * 2);
      ctx.fill();
    });
    const mark=(i:number,live:boolean,alpha:number)=>{
      if(!Number.isFinite(values[i]))return;
      const x=xOf(i),y=yOf(values[i])
      ctx.save();
      ctx.shadowColor=live?'#d9ff39':'#00f4ff';ctx.shadowBlur=live?11:4;
      ctx.fillStyle=live?'#dbff36':'#15eaff';ctx.globalAlpha=alpha;
      ctx.beginPath();ctx.arc(x,y,live?7:3+alpha*3,0,Math.PI*2);ctx.fill();
      ctx.lineWidth=live?2:1;ctx.strokeStyle='#081921';ctx.stroke();
      if(live){
        ctx.shadowBlur=0;ctx.strokeStyle='#f6ffba';ctx.beginPath();ctx.arc(x,y,10,0,Math.PI*2);ctx.stroke();
        ctx.fillStyle='#142605';ctx.beginPath();ctx.arc(x,y,2.2,0,Math.PI*2);ctx.fill();
      }
      ctx.restore();
    }
    for(const p of trail)mark(p.i,false,p.a)
    if(liveIndex>=0)mark(liveIndex,true,1)
  }, [values, light,trail,liveIndex,compareValues, labels, xLabel, yUnit, highlightIndex, title]);

  return <canvas ref={canvasRef} className="w-full h-full rounded-md" />;
};
