import React, { useEffect, useRef, useState } from 'react';
import { heatColor,mapPaint,MapPalette } from '../../shared/math';

interface Surface3DProps {
  grid: number[][];
  xLabels: number[];
  yLabels: number[];
  xName: string;
  yName: string;
  zUnit: string;
  light?:boolean;
  scheme?:MapPalette;
  palette?: 'turbo' | 'ocean' | 'heat';
  trail?:{x:number;y:number;a:number}[];
  livePoint?: { x: number; y: number } | null;
  selectedCell?: { r: number; c: number } | null;
}

export const Surface3D: React.FC<Surface3DProps> = ({
  grid,
  xLabels,
  yLabels,
  xName,
  yName,
  zUnit,
  palette = 'turbo',scheme,light=false,
  trail=[],livePoint,
  selectedCell,
}) => {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const [rot, setRot] = useState({ yaw: -0.68, pitch: 0.56, zoom: 1.0 });
  const dragRef = useRef<{ active: boolean; x: number; y: number; yaw: number; pitch: number }>({
    active: false,
    x: 0,
    y: 0,
    yaw: 0,
    pitch: 0,
  });

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const rect = canvas.getBoundingClientRect();
    const dpr = window.devicePixelRatio || 1;
    const w = Math.max(200, Math.floor(rect.width));
    const h = Math.max(160, Math.floor(rect.height));
    if (canvas.width !== w * dpr || canvas.height !== h * dpr) {
      canvas.width = w * dpr;
      canvas.height = h * dpr;
    }
    const ctx = canvas.getContext('2d');
    if (!ctx) return;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);

    const paint=(v:number)=>scheme?mapPaint(v,scheme,light,true):heatColor(v,palette)
    const bg = ctx.createLinearGradient(0, 0, 0, h);
    bg.addColorStop(0, light?'#ffffff':'#0a0f17');
    bg.addColorStop(1, light?'#e7eff8':'#0d131d');
    ctx.fillStyle = bg;
    ctx.fillRect(0, 0, w, h);

    const rows = grid.length;
    const cols = grid[0]?.length ?? 0;
    if (rows === 0 || cols === 0) return;

    let zMin = Infinity;
    let zMax = -Infinity;
    for (let r = 0; r < rows; r++) {
      for (let c = 0; c < cols; c++) {
        const v = grid[r][c];
        if (v < zMin) zMin = v;
        if (v > zMax) zMax = v;
      }
    }
    const zSpan = Math.max(1e-6, zMax - zMin);

    const cosY = Math.cos(rot.yaw);
    const sinY = Math.sin(rot.yaw);
    const cosP = Math.cos(rot.pitch);
    const sinP = Math.sin(rot.pitch);
    const scale = Math.min(w, h) * 0.287 * rot.zoom;
    const cx = w * 0.5;
    const cy = h * 0.51;

    const project = (nx: number, ny: number, nz: number) => {
      // nx, ny in [-1, 1], nz in [0, 1]
      const x1 = nx * cosY - ny * sinY;
      const y1 = nx * sinY + ny * cosY;
      const z1 = nz * 1.15 - 0.35;
      const y2 = y1 * cosP - z1 * sinP;
      const z2 = y1 * sinP + z1 * cosP;
      const persp = 3.2 / (3.2 + y2 * 0.55);
      return {
        sx: cx + x1 * scale * persp,
        sy: cy - z2 * scale * persp,
        depth: y2,
      };
    };

    const normX = (c: number) => (cols <= 1 ? 0 : (c / (cols - 1)) * 2 - 1);
    const normY = (r: number) => (rows <= 1 ? 0 : (r / (rows - 1)) * 2 - 1);
    const normZ = (v: number) => (v - zMin) / zSpan;

    // Base grid box
    ctx.strokeStyle = light?'#9eb4cc':'#1d2738';
    ctx.lineWidth = 1;
    const corners = [
      project(-1, -1, 0),
      project(1, -1, 0),
      project(1, 1, 0),
      project(-1, 1, 0),
    ];
    ctx.beginPath();
    ctx.moveTo(corners[0].sx, corners[0].sy);
    for (let i = 1; i < 4; i++) ctx.lineTo(corners[i].sx, corners[i].sy);
    ctx.closePath();
    ctx.stroke();

    // 1D curve rendered as sleek ribbon
    if (rows === 1 || cols === 1) {
      const vals = rows === 1 ? grid[0] : grid.map((r) => r[0]);
      ctx.beginPath();
      vals.forEach((v, i) => {
        const u = vals.length <= 1 ? 0 : (i / (vals.length - 1)) * 2 - 1;
        const p = project(u, 0, normZ(v));
        if (i === 0) ctx.moveTo(p.sx, p.sy);
        else ctx.lineTo(p.sx, p.sy);
      });
      ctx.strokeStyle = '#22d3ee';
      ctx.lineWidth = 2.5;
      ctx.stroke();
      vals.forEach((v, i) => {
        const u = vals.length <= 1 ? 0 : (i / (vals.length - 1)) * 2 - 1;
        const p = project(u, 0, normZ(v));
        ctx.fillStyle = paint(normZ(v));
        ctx.beginPath();
        ctx.arc(p.sx, p.sy, 3.2, 0, Math.PI * 2);
        ctx.fill();
      });
      return;
    }

    // Collect quads & sort back-to-front (painter's algorithm)
    interface Quad {
      pts: { sx: number; sy: number }[];
      depth: number;
      zNorm: number;
      selected: boolean;
    }
    const quads: Quad[] = [];
    for (let r = 0; r < rows - 1; r++) {
      for (let c = 0; c < cols - 1; c++) {
        const z00 = normZ(grid[r][c]);
        const z01 = normZ(grid[r][c + 1]);
        const z10 = normZ(grid[r + 1][c]);
        const z11 = normZ(grid[r + 1][c + 1]);
        const p00 = project(normX(c), normY(r), z00);
        const p01 = project(normX(c + 1), normY(r), z01);
        const p11 = project(normX(c + 1), normY(r + 1), z11);
        const p10 = project(normX(c), normY(r + 1), z10);
        const selected =
          !!selectedCell &&
          (selectedCell.r === r || selectedCell.r === r + 1) &&
          (selectedCell.c === c || selectedCell.c === c + 1);
        quads.push({
          pts: [p00, p01, p11, p10],
          depth: (p00.depth + p01.depth + p11.depth + p10.depth) / 4,
          zNorm: (z00 + z01 + z10 + z11) / 4,
          selected,
        });
      }
    }
    quads.sort((a, b) => b.depth - a.depth);

    for (const q of quads) {
      ctx.beginPath();
      ctx.moveTo(q.pts[0].sx, q.pts[0].sy);
      ctx.lineTo(q.pts[1].sx, q.pts[1].sy);
      ctx.lineTo(q.pts[2].sx, q.pts[2].sy);
      ctx.lineTo(q.pts[3].sx, q.pts[3].sy);
      ctx.closePath();
      ctx.fillStyle = paint(q.zNorm);
      ctx.globalAlpha = q.selected ? 0.98 : 0.84;
      ctx.fill();
      ctx.globalAlpha = 1;
      ctx.strokeStyle = q.selected ? (light?'#462184':'#ffffff') : 'rgba(8,11,16,0.55)';
      ctx.lineWidth = q.selected ? 1.4 : 0.7;
      ctx.stroke();
    }

    // Selected cell dot
    if (selectedCell && selectedCell.r < rows && selectedCell.c < cols) {
      const sv = grid[selectedCell.r][selectedCell.c];
      const sp = project(normX(selectedCell.c), normY(selectedCell.r), normZ(sv));
      ctx.fillStyle = '#ffffff';
      ctx.beginPath();
      ctx.arc(sp.sx, sp.sy, 4.5, 0, Math.PI * 2);
      ctx.fill();
      ctx.strokeStyle = '#080b10';
      ctx.lineWidth = 1.5;
      ctx.stroke();
    }

    // Live operating point marker
    const mark=(col:number,row:number,live:boolean,alpha:number)=>{
      if(!Number.isFinite(grid[row]?.[col]))return;
      const {sx:x,sy:y}=project(normX(col),normY(row),normZ(grid[row][col]));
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
    for(const p of trail)mark(p.x,p.y,false,p.a)
    if(livePoint)mark(livePoint.x,livePoint.y,true,1)
    // Axis labels
    ctx.font = '10px "JetBrains Mono", Consolas, monospace';
    ctx.fillStyle = light?'#244566':'#b8c8dc';
    // Stable edge labels stay readable as the surface rotates underneath.
    ctx.font='11px "Segoe UI", Arial, sans-serif';
    const tag=(s:string,x:number,y:number,max:number,right=false)=>{
      const len=Math.min(max,ctx.measureText(s).width)
      const start=right?x-len:x
      ctx.fillStyle=light?'rgba(249,252,255,.93)':'rgba(11,19,31,.90)'
      ctx.fillRect(start-4,y-12,len+8,16)
      ctx.fillStyle=light?'#28496c':'#c1d3e8'
      ctx.fillText(s,start,y,max)
    }
    tag('X · '+xName,9,h-9,w*.46)
    tag('Y · '+yName,w-9,h-9,w*.46,true)
    tag('Z · '+Number(zMin.toFixed(2))+' … '+Number(zMax.toFixed(2))+' '+zUnit,w-9,w<330?36:17,w*.5,true)
  }, [grid, rot, scheme,light,palette, trail, livePoint, selectedCell, xLabels, yLabels, xName, yName, zUnit]);

  return (
    <div className="relative w-full h-full select-none">
      <canvas
        ref={canvasRef}
        className="w-full h-full cursor-grab active:cursor-grabbing rounded-md"
        onMouseDown={(e) => {
          dragRef.current = { active: true, x: e.clientX, y: e.clientY, yaw: rot.yaw, pitch: rot.pitch };
        }}
        onMouseMove={(e) => {
          if (!dragRef.current.active) return;
          const dx = e.clientX - dragRef.current.x;
          const dy = e.clientY - dragRef.current.y;
          setRot((prev) => ({
            ...prev,
            yaw: dragRef.current.yaw + dx * 0.008,
            pitch: Math.max(0.12, Math.min(1.45, dragRef.current.pitch + dy * 0.007)),
          }));
        }}
        onMouseUp={() => { dragRef.current.active = false; }}
        onMouseLeave={() => { dragRef.current.active = false; }}
        onWheel={(e) => {
          
          setRot((prev) => ({ ...prev, zoom: Math.max(0.6, Math.min(2.1, prev.zoom - e.deltaY * 0.0008)) }));
        }}
      />
      <div className="absolute top-2 right-2 flex items-center gap-1 text-[10px] text-slate-400 bg-carbon-950/75 px-2 py-0.5 rounded border border-carbon-750 pointer-events-none">
        Мышь · вращение    Колесо · масштаб
      </div>
    </div>
  );
};
