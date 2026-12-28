// Synthetic inputs only. Compare every returned period with native Python.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {readFileSync} from "node:fs";
import {fileURLToPath} from "node:url";
import vm from "node:vm";
import {loadPyodide} from "pyodide";

const dir = new URL(process.env.BAZI_DEMO_URL || "../tmp/bazi-demo/dist/",import.meta.url);
const load = path => readFileSync(new URL(path,dir));
const base = {date:"1980-08-06",time:"02:32",zone:"Asia/Shanghai",gender:"Male",sect:2};
const ny = {zone:"America/New_York",date:"2021-11-07",time:"01:30"};
const inputs = [
  {}, {date:"1989-02-02",time:"23:34",sect:1}, {date:"1989-02-02",time:"23:34"},
  {date:"2000-02-29",zone:"Australia/Sydney",time:"00:20",longitude:151.2,gender:"Female"},
  {date:"1900-01-01",zone:"Asia/Taipei"}, {date:"1992-10-05",zone:"Asia/Hong_Kong"},
  {date:"2019-02-04",time:"11:15",zone:"Europe/London",gender:"Female"},
  {...ny,fold:0}, {...ny,fold:1}, ny, {...ny,date:"2021-03-14",time:"02:30"},
  {date:"2001-02-29"}, {date:"2099-01-01"}, {zone:"Mars/Olympus"}, {longitude:181}
].map(values => ({...base,...values}));
const expected = JSON.parse(execFileSync(process.env.PYTHON || "python", ["-c",[
  "import sys, json, zoneinfo",
  "zoneinfo.reset_tzpath([])",
  "from web_chart import cast",
  "print(json.dumps([json.loads(cast(json.dumps(x))) for x in json.load(sys.stdin)], ensure_ascii=False))"
].join("\n")], {cwd:fileURLToPath(new URL("../",import.meta.url)),input:JSON.stringify(inputs),maxBuffer:1e7}));
const runtime = new URL("runtime/",dir);
const py = await loadPyodide({indexURL:fileURLToPath(runtime)});
let result;
const scope = vm.createContext({
  self:{location:new URL("worker.js",dir),postMessage:message=>{result=message}},
  URL, importScripts:url=>assert.equal(url,new URL("pyodide.js",runtime).href),
  loadPyodide:({indexURL})=>{assert.equal(indexURL,runtime.href);return py;},
  fetch:async url=>{
    assert.equal(url,new URL("engine.zip",runtime).href);
    return new Response(load("runtime/engine.zip"));
  }
});
vm.runInContext(load("worker.js").toString(),scope);
for(const [index,data] of inputs.entries()){
  await scope.self.onmessage({data});
  const actual=JSON.parse(JSON.stringify(result));
  if(index<9) {
    assert.equal(actual.cycles?.length,8,"missing cycles for case "+index);
    assert.equal(actual.pillars.length,4);
  } else assert.equal(actual.error,["ambiguous","gap","invalid","future","invalid","invalid"][index-9]);
  assert.deepEqual(actual,expected[index],"WebAssembly mismatch at case "+index);
}
assert.notEqual(expected[1].pillars[2][0],expected[2].pillars[2][0]);
assert.notEqual(expected[7].dst,expected[8].dst);
assert.ok(expected[3].solar.solar_time.startsWith("2000-02-28"));
assert.equal(expected[4].default[0],7);
console.log(inputs.length,"WebAssembly / native Python comparisons passed");
const chats = [
  {sample:2,question:"為什麼這樣取用神？"},
  {sample:2,question:"2002年呢？"},
  {sample:2,question:"有哪些反證？"},
  {...base,question:"綜合報告"},
  {...base,question:"未來9999999999999999999年呢？"},
  {sample:32,question:"原局四法比較"},
  {sample:13,question:"多流派有分歧嗎？"},
  {sample:22,question:"哪一法優先？"},
  {sample:1,question:"2014 年四法哪一法優先？"},
  {sample:2,question:"丙戌大運"},
  {sample:2,question:"用神呢？"},
  {sample:2,question:"九十九歲呢？"},
  {sample:2,question:"2001年流年"},
  {date:"1999-03-06",time:"09:02",zone:"Asia/Shanghai",gender:"Male",sect:2,question:"用神"}
];
let history=[];
for (const [n,input] of chats.entries()){
  if (n===3) history=[];
  const data={...input,history};
  const reference = JSON.parse(execFileSync(process.env.PYTHON || "python", ["-c",
    "import sys,zoneinfo;zoneinfo.reset_tzpath([]);from web_chart import cast; print(cast(sys.stdin.read()))"],
    {cwd:fileURLToPath(new URL("../",import.meta.url)),input:JSON.stringify(data)}));
  await scope.self.onmessage({data});
  const turn=JSON.parse(JSON.stringify(result));
  assert.deepEqual(turn,reference,"Agent mismatch "+n);
  assert.ok(turn.answer && turn.tools.length && !turn.citations.length);
  if(n===2) assert.ok(turn.tools.includes("audit") && turn.year===2002);
  if(n===4) assert.equal(turn.years.length,10);
  if(n===9||n===10) assert.deepEqual(turn.segments,[[2,null]]);
  if(n===11) assert.deepEqual(turn.segments,[]);
  if(n===12) assert.ok(turn.headline.includes("各段判斷不同"));
  if(n===13) assert.equal(turn.conclusion.reason,"jie_edge");
  if(n===8) {
    assert.equal(turn.period_schools.length,2);
    assert.equal(turn.period_schools[0].end,turn.period_schools[1].start);
    assert.equal(turn.sections[0].title,"歲運分段");
  }
  if(n===7) {
    assert.equal(turn.sections[0].title,"分歧裁決");
    assert.equal(turn.arbitration.engine.relation,"different");
    assert.equal(turn.conclusion.primary,null);
  }
  if(n===5||n===6) {
    assert.equal(turn.schools.status,n===5?"divergent":"partial");
    assert.ok(turn.schools.conflicts.length && turn.sections[0].counter.length);
  }
  history.push(turn);
}
console.log("Browser worker agent and Python agree for",chats.length,"turns");

const leapDate = { ...base, date:"2023-03-22", zone:"Australia/Sydney", time:"00:10" };
const lunarDate = {...leapDate, lunar:[2023,2,1,true]};
for (const [input,error] of [
  [lunarDate,null], [{...lunarDate, lunar:[2023,2,1,false]},"lunar"],
  [{...lunarDate, lunar:[2023,2,30,true]},"lunar"],
  [{...lunarDate, lunar:[2024,2,1,true]},"lunar"],
  [{...ny, gender:"Male", sect:2, lunar:[2021,10,3,false]},"ambiguous"],
  [{...lunarDate, question:"四法比較"},null]
]) {
  await scope.self.onmessage({data:input});
  if (error) assert.equal(result.error,error);
  else {
    const {lunar, ...gregorian}=input;
    const reference = JSON.parse(execFileSync(process.env.PYTHON || "python", ["-c",
      "import sys,zoneinfo;zoneinfo.reset_tzpath([]);from web_chart import cast; print(cast(sys.stdin.read()))"],
      {cwd:fileURLToPath(new URL("../",import.meta.url)),input:JSON.stringify(gregorian),maxBuffer:1e7}));
    assert.ok(reference.pillars || reference.answer);
    assert.deepEqual(JSON.parse(JSON.stringify(result)),reference);
  }
}
console.log("Lunar conversion, invalid inputs, repeated clock and lunar follow-up passed");
