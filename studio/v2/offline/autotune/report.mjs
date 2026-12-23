import {readFileSync} from "node:fs";
import {proposeOffline} from "./offline-autotune.mjs";
import {scenario} from "./demo-input.mjs";

function html(report) {
  const esc=x=>String(x).replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;").replaceAll('"',"&quot;");
  const notes={
    INSUFFICIENT_DATA:"мало данных",INCONSISTENT_DATA:"несогласованные данные",PROPOSAL_ONLY:"только предложение",
    NONE:"нет",HIGH_REPEATABILITY:"повторяемая выборка",PRELIMINARY:"предварительно",
    UNKNOWN_STATE:"неизвестное состояние",START_OR_STOP:"стартер или останов",WARMUP:"прогрев",TRANSIENT:"переход",
    FUEL_CUT:"отсечка",MISFIRE:"пропуск зажигания",ACTIVE_FUEL_FEEDBACK:"активная коррекция ЭБУ",UNSUPPORTED_SENSOR:"не широкополосный источник",
    UNKNOWN_UNIT:"неизвестные единицы",MEASUREMENT_INVALID:"нет достоверного измерения",OUT_OF_RANGE:"значение вне поддерживаемого диапазона",
    NO_SINGLE_ALIGNED_WINDOW:"нет единого окна после сдвига",SETTLING:"стабилизация",NO_TARGET_CELL:"нет целевой ячейки",CORRELATED_SAMPLE:"слишком частые отсчёты"
  };
  const rows=report.cells.map(c=>[c.cell,c.targetLambda,c.samples,c.coverageMs,
    c.correctionPct===null?"нет":(c.correctionPct>0?"+":"")+c.correctionPct.toFixed(2)+"%",
    (notes[c.status]??c.status)+(c.limited?" (ограничено)":""),notes[c.confidence]??c.confidence,c.sources.join(", ")||"нет"]
    .map(x=>"<td>"+esc(x)+"</td>").join("")).map(s=>"<tr>"+s+"</tr>").join("");
  const skips=Object.entries(report.exclusionCounts).map(([reason,n])=>"<li>"+esc(notes[reason]??reason)+": "+n+"</li>").join("");
  return '<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>AutoTune · отчёт</title><style>body{background:#101822;color:#edf3f9;font:16px/1.5 system-ui,sans-serif;max-width:1120px;margin:2rem auto;padding:1rem}h1{margin:.4em 0}.scroll{overflow-x:auto}table{border-collapse:collapse;width:100%}td,th{text-align:left;border-bottom:1px solid #506071;padding:.5em}th{color:#71dacb}small{color:#c0ccd7}</style><main><small>Motronic Studio · офлайн · виртуальный стенд</small><h1>Предложения по топливу</h1><p>Сеанс: '+esc(report.runId)+'. Принято '+report.accepted+', исключено '+report.excluded+'. Изменения не применялись.</p><div class="scroll"><table><thead><tr>'+["Ячейка","Цель λ","Отсчёты","Покрытие, мс","Предложение","Решение","Доверие","Источник"].map(s=>"<th>"+s+"</th>").join("")+"</tr></thead><tbody>"+rows+"</tbody></table></div><h2>Причины исключения</h2><ul>"+skips+"</ul><p>Процент относится к подаче топлива при неизменном воздухе, а не к байту карты. Повторяемость выборки не доказывает физическую точность.</p></main></html>\n";
}
try {
  const args=process.argv.slice(2), h=args[0]==="--html", example=args[0]==="--example-input";
  if(h||example)args.shift();
  if(args.length>1 || (example&&args.length) || (args[0]?.startsWith("--")))
    throw new Error("usage: node report.mjs [--html] [archive.json | -]  |  --example-input");
  const data=args.length?JSON.parse(readFileSync(args[0]==="-"?0:args[0],"utf8")):scenario();
  const out=example?data:proposeOffline(data);
  process.stdout.write(h?html(out):JSON.stringify(out,null,2)+"\n");
} catch(e) {console.error("AutoTune refused the input:",e.message);process.exitCode=2;}
