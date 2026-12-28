"use strict";
(() => {
  const form = el("birth"), sample = el("sample"), zone = el("zone");
  const popular = {
    "Asia/Shanghai":"中國大陸", "Asia/Taipei":"台灣", "Asia/Hong_Kong":"香港",
    "Asia/Macau":"澳門", "Asia/Singapore":"新加坡", "Asia/Kuala_Lumpur":"馬來西亞（西馬）",
    "Asia/Tokyo":"日本", "Australia/Sydney":"雪梨", "America/Los_Angeles":"洛杉磯",
    "America/New_York":"紐約", "America/Vancouver":"溫哥華", "Europe/London":"倫敦"
  };
  const local = Intl.DateTimeFormat().resolvedOptions().timeZone;
  zone.add(new Option("請選擇時區", ""));
  for (const id of [...Object.keys(popular), ...DATA.zones.filter(z => !popular[z])]) {
    const label = popular[id] ? popular[id] + " · " + id : id;
    zone.add(new Option(label, id, id === local, id === local));
  }
  const intake = setupIntake();
  const placeholder = new Option("切換至合成範例", "");
  placeholder.hidden = true;
  sample.add(placeholder);
  let worker, custom = false, birth = null;
  let reader = null, turns = [];
  const question = el("question"), status = el("qaStatus");
  function resetChat() {
    reader?.terminate();
    reader = null;
    turns = [];
    question.value = "";
    status.textContent = "";
    el("answers").replaceChildren();
    el("ask").disabled = false;
  }
  function node(tag, text) {
    const child = document.createElement(tag);
    child.textContent = text;
    return child;
  }
  function renderAnswer(body, turn) {
    if (!turn.sections) { body.textContent = turn.answer; return; }
    body.append(node("strong", turn.headline));
    for (const note of turn.notes) body.append(node("p", note));
    for (const item of turn.sections) {
      for (const row of item.rows) body.append(node("p", row));
      for (const limit of item.limits) body.append(node("small", item.title+" · "+limit));
    }
    for (const [key,label] of [["evidence","命盤依據"],["counter","反證與分歧"]]) {
      const items = turn.sections.filter(item => item[key].length);
      if (!items.length) continue;
      const panel = document.createElement("details");
      panel.append(node("summary",label));
      for (const item of items) {
        panel.append(node("b",item.title+" · "+item.conclusion));
        const list = document.createElement("ul");
        for (const row of item[key]) list.append(node("li",row));
        panel.append(list);
      }
      body.append(panel);
    }
  }
  function askChart(text) {
    if (!text.trim() || reader || worker) return;
    const taskDone = () => {
      reader?.terminate();
      reader = null;
      el("ask").disabled = false;
    };
    const fail = () => {
      taskDone();
      status.textContent = "問答引擎未能完成分析，請重試。";
    };
    el("ask").disabled = true;
    status.textContent = "正在本機啟動問答工具，首次下載約 12 MB…";
    try {
      const task = reader = new Worker("worker.js");
      task.onerror = () => { if (task === reader) fail(); };
      task.onmessage = ({data}) => {
        if (task !== reader) return;
        if (data.busy) { status.textContent = "正在核對命盤依據…"; return; }
        if (!data.answer) return fail();
        taskDone();
        turns.push(data);
        turns = turns.slice(-12);
        const list = el("answers");
        list.replaceChildren();
        for (const turn of [...turns].reverse()) {
          const block = document.createElement("details");
          const title = document.createElement("summary");
          const body = document.createElement("div");
          title.textContent = turn.question;
          renderAnswer(body, turn);
          block.open = turn === data;
          block.append(title, body);
          list.append(block);
        }
        if (question.value.trim() === text) question.value = "";
        status.textContent = "依目前命盤作答 · 保留最近 12 輪，換盤時清除";
      };
      const input = birth || {sample:DATA.samples[Number(sample.value)]};
      const history = turns.map(({chart,topics,segments,year,years,state}) =>
        ({chart,topics,segments,year,years,state}));
      task.postMessage({...input, question:text, history});
    } catch { fail(); }
  }
  el("forget").onclick = resetChat;
  el("askForm").onsubmit = e => { e.preventDefault(); askChart(question.value.trim()); };
  el("prompts").onclick = event => {
    const target = event.target.closest("button");
    if (!target) return;
    if (target.id === "askPeriod") {
      const period = yi === null ? "第" + (di+1) + "步大運" : active.cycles[di].years[yi].year +
        "年流年（按 " + active.cycles[di].years[yi].start + " 所在分段）";
      askChart(period + "如何影響用神？");
    } else askChart(target.textContent);
  };
  const errors = {
    lunar:"農曆日期無效，請核對年份、閏月及該月天數。",
    gap:"當地時鐘曾向前撥，這個時間不存在。請核對時間與時區。",
    ambiguous:"請選擇回撥前或回撥後，再按開始排盤。",
    future:"出生時刻晚於現在，請核對日期與出生地時區。",
    invalid:"請核對公曆日期（1900 年起）、時間、時區及經度。",
    runtime:"無法完成排盤。請確認網路連線並使用支援 WebAssembly 的新版瀏覽器重試。"
  };
  function message(text, error=false) {
    el("progress").textContent = text;
    el("progress").className = error ? "error" : "";
  }
  function stop() {
    worker?.terminate();
    worker = null;
    el("ask").disabled = Boolean(reader);
    el("compute").disabled = false;
    el("compute").textContent = "開始排盤";
  }
  function showSample(index) {
    resetChat();
    birth = null;
    custom = false;
    sample.value = String(index);
    el("source").textContent = "目前顯示合成範例";
    changeCase(index);
  }
  function clear(index) {
    stop();
    form.reset();
    intake.reset();
    el("advanced").open = false;
    el("repeat").hidden = true;
    el("fold").required = false;
    message("");
    showSample(index);
  }
  function complete(result, input) {
    stop();
    if (result.error) {
      message(errors[result.error], true);
      if (result.error === "ambiguous") {
        el("repeat").hidden = false;
        el("fold").required = true;
        el("fold").focus();
      }
      return;
    }
    resetChat();
    birth = input;
    custom = true;
    sample.value = "";
    showChart(result);
    const info = ["自行排盤", result.direction === "forward" ? "大運順行" : "大運逆行", result.start + " 起運"];
    if (input.lunar) info.push("換算公曆 " + input.date);
    if (result.dst) info.push("已計入夏令時間");
    if (result.solar) {
      info.push("近似真太陽時 " + result.solar.solar_time);
      if (result.solar.near_boundary) info.push("接近時辰或換日交界，請覆核經度與時刻");
    }
    if (result.note) info.push(result.note);
    el("source").textContent = info.join(" · ");
    message("排盤完成。修改資料後請重新排盤。");
    el("source").focus();
  }
  form.oninput = ({target}) => {
    stop();
    intake.change(target.id);
    if (["birthdate","birthtime","zone","city","matches","calendar","ly","lm","ld"].includes(target.id)) {
      el("fold").value = "";
      el("fold").required = false;
      el("repeat").hidden = true;
    }
    if (custom) showSample(0);
    message("資料填妥後，按「開始排盤」查看命盤。");
  };
  form.onsubmit = event => {
    event.preventDefault();
    if (worker) return;
    resetChat();
    el("ask").disabled = true;
    el("compute").disabled = true;
    el("compute").textContent = "排盤中…";
    message("正在載入排盤引擎，首次約需下載 12 MB。");
    try {
      const task = worker = new Worker("worker.js");
      task.onerror = () => { if (worker === task) complete({error:"runtime"}); };
      task.onmessage = ({data}) => {
        if (worker !== task) return;
        if (data.busy) message("正在本機計算四柱、大運與流年…");
        else complete(data, input);
      };
      const input = {
        ...intake.birthDate(), time:el("birthtime").value, zone:zone.value,
        gender:el("gender").value, sect:Number(el("sect").value),
        longitude:el("longitude").value === "" ? null : el("longitude").valueAsNumber,
        fold:el("fold").value === "" ? null : Number(el("fold").value)
      };
      task.postMessage(input);
    } catch { complete({error:"runtime"}); }
  };
  form.addEventListener("invalid", e => {
    if (e.target.id === "longitude") el("advanced").open = true;
  }, true);
  el("clear").onclick = () => clear(0);
  sample.onchange = () => clear(Number(sample.value));
  window.addEventListener("pagehide", () => clear(0));
  clear(0);
})();
