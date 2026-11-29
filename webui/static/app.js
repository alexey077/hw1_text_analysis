"use strict";

const $ = (id) => document.getElementById(id);
const state = { meta: null, analysis: null, view: "table", request: 0, controller: null,
  evaluation: null, runningSuite: null, filter: "all", page: 0, activeCase: null };
const PAGE_SIZE = 15;
const examples = [
  { name: "Несколько законов", text: "В документе указаны пп. «а», «б» п. 2 ст. 10 НК РФ. Также приведены ст. 30 ГК РФ и п. 3 ст. 20 Федерального закона «О полиции»." },
  { name: "Перечисления", text: "См. пп. 1, 2 и 4 п. 3 ст. 374 НК РФ, а также ст. 12.1–12.3 НК РФ." },
  { name: "Предыдущий контекст", text: "См. ст. 10 АПК РФ. В пункте 2 той же статьи указано дополнительное условие. Также см. ст. 14 Федерального закона «О персональных данных» (далее — Закон). И ст. 15 Закона." },
  { name: "Без ссылок", text: "Встреча начнётся в 10 ч. 30 мин. Мы обсудим результаты работы и планы на следующую неделю." },
];

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}
function icon(name) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  node.classList.add("icon"); node.setAttribute("aria-hidden", "true");
  const use = document.createElementNS("http://www.w3.org/2000/svg", "use");
  use.setAttribute("href", `/ui/icons.svg#${name}`); node.append(use); return node;
}
function plural(n, forms) { const last = n % 100; return forms[last > 10 && last < 20 ? 2 : n % 10 === 1 ? 0 : n % 10 >= 2 && n % 10 <= 4 ? 1 : 2]; }
function number(n) { return new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 2 }).format(n); }
function time(ms) { return ms >= 1000 ? `${number(ms / 1000)} с` : `${number(ms)} мс`; }
let toastTimer;
function toast(message, error = false) {
  clearTimeout(toastTimer); $("toast").textContent = message;
  $("toast").classList.toggle("error", error); $("toast").hidden = false;
  toastTimer = setTimeout(() => { $("toast").hidden = true; }, 4200);
}
function service(ready) {
  $("service-status").className = `service-status ${ready ? "ready" : "error"}`;
  $("service-status").lastElementChild.textContent = ready ? "Сервис готов" : "Нет подключения";
}
async function api(path, options = {}) {
  const response = await fetch(path, { cache: "no-store", ...options });
  if (!response.ok) throw new Error(`Сервис вернул ошибку ${response.status}. Попробуйте ещё раз.`);
  return response.json();
}

function selectTab(name) {
  document.querySelectorAll("[data-tab]").forEach((button) => {
    const active = button.dataset.tab === name;
    button.classList.toggle("active", active); button.setAttribute("aria-selected", String(active));
    button.tabIndex = active ? 0 : -1;
  });
  $("panel-editor").hidden = name !== "editor"; $("panel-tests").hidden = name !== "tests";
}
document.querySelectorAll("[data-tab]").forEach((button) => button.addEventListener("click", () => selectTab(button.dataset.tab)));
document.querySelectorAll('[role="tablist"]').forEach((list) => list.addEventListener("keydown", (event) => {
  if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) return;
  const buttons = [...list.querySelectorAll('[role="tab"]')];
  const current = buttons.indexOf(document.activeElement); if (current < 0) return;
  event.preventDefault();
  const index = event.key === "Home" ? 0 : event.key === "End" ? buttons.length - 1 : (current + (event.key === "ArrowRight" ? 1 : -1) + buttons.length) % buttons.length;
  buttons[index].click(); buttons[index].focus();
}));

function inputChanged() {
  const size = $("text-input").value.length;
  $("character-count").textContent = `${number(size)} ${plural(size, ["символ", "символа", "символов"])}`;
  $("analyze-button").disabled = !$("text-input").value.trim() || Boolean(state.controller);
  const stale = state.analysis && state.analysis.source !== $("text-input").value;
  $("result-content").classList.toggle("stale-view", Boolean(stale));
  $("copy-button").disabled = !state.analysis || stale;
  $("download-button").disabled = !state.analysis || stale;
  if (stale) { $("result-state").textContent = "Текст изменён"; $("result-state").className = "result-state stale"; }
  else if (state.analysis && !state.controller) { $("result-state").textContent = "Проверено"; $("result-state").className = "result-state success"; }
  document.querySelectorAll(".chip").forEach((button, index) => button.classList.toggle("active", examples[index].text === $("text-input").value));
}
function cancelAnalysis() {
  if (state.controller) { state.request++; state.controller.abort(); state.controller = null; }
  $("result-content").setAttribute("aria-busy", "false");
  const button = $("analyze-button"); button.replaceChildren(el("span", "", "Проверить текст"), icon("arrow"));
}
function setText(text, filename = "") {
  cancelAnalysis(); $("text-input").value = text; $("file-name").textContent = filename;
  $("file-name").title = filename; renderResults(); inputChanged();
}
$("text-input").addEventListener("input", () => { $("file-name").textContent = ""; inputChanged(); });
$("text-input").addEventListener("keydown", (event) => {
  if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) { event.preventDefault(); analyze(); }
});
$("clear-button").addEventListener("click", () => {
  setText(""); state.analysis = null; $("result-count").textContent = "0";
  $("result-state").textContent = "Ожидание"; $("result-state").className = "result-state";
  $("result-summary").textContent = "Результат появится после проверки"; $("result-time").textContent = "";
  renderResults(); inputChanged(); $("text-input").focus();
});
examples.forEach((example) => {
  const button = el("button", "chip", example.name);
  button.addEventListener("click", () => { setText(example.text); analyze(); }); $("example-chips").append(button);
});

function emptyResult(title, description, mark = "§") {
  const box = el("div", "empty-state");
  box.append(el("span", "empty-icon", mark), el("h3", "", title), el("p", "", description));
  return box;
}
function renderResults() {
  const container = $("result-content"); container.replaceChildren();
  if (!state.analysis) { container.append(emptyResult("Каждая ссылка — на своём месте", "Проверьте текст, чтобы увидеть его структуру.")); return; }
  const links = state.analysis.data.links;
  if (state.view === "json") { const pre = el("pre", "json-output", JSON.stringify(state.analysis.data, null, 2)); pre.tabIndex = 0; container.append(pre); return; }
  if (!links.length) { container.append(emptyResult("Ссылки не найдены", "В этом тексте нет распознанных юридических ссылок.", "✓")); return; }
  const table = el("table", "result-table"); table.setAttribute("aria-label", "Распознанные юридические ссылки");
  const head = el("thead"), row = el("tr");
  ["ЗАКОН / ДОКУМЕНТ", "СТАТЬЯ", "ПУНКТ / ЧАСТЬ", "ПОДПУНКТ"].forEach((text) => { const th = el("th", "", text); th.scope = "col"; row.append(th); });
  head.append(row); table.append(head); const body = el("tbody");
  links.forEach((link) => {
    const tr = el("tr"), nameCell = el("td");
    const known = link.law_id !== null && link.law_id !== undefined;
    const law = known ? state.meta?.laws?.[String(link.law_id)] : null;
    const label = known ? (law?.short_name || law?.display_name || law?.name || `Закон ${link.law_id}`) : "Закон не определён";
    const name = el("div", `law-name${known ? "" : " unknown"}`, label);
    name.title = known ? (law?.name || label) : "Не удалось однозначно сопоставить закон со справочником";
    const meta = el("div", "law-meta");
    if (known) meta.append(el("span", "", `ID ${link.law_id}`), el("div", "", law?.short_name ? "Кодекс" : law?.number ? `№${law.number}` : "Документ"));
    else meta.textContent = "Номера сохранены";
    nameCell.append(name, meta); tr.append(nameCell);
    ["article", "point_article", "subpoint_article"].forEach((field) => {
      const td = el("td"), value = link[field];
      td.append(value === null || value === undefined ? el("span", "norm-missing", "—") : el("span", "norm-value", String(value)));
      tr.append(td);
    }); body.append(tr);
  }); table.append(body); container.append(table);
}
document.querySelectorAll("[data-view]").forEach((button) => button.addEventListener("click", () => {
  state.view = button.dataset.view;
  document.querySelectorAll("[data-view]").forEach((node) => { const active = node === button; node.classList.toggle("active", active); node.setAttribute("aria-selected", String(active)); node.tabIndex = active ? 0 : -1; });
  renderResults();
}));

async function analyze() {
  const source = $("text-input").value; if (!source.trim()) { $("text-input").focus(); return; }
  cancelAnalysis(); const request = ++state.request; const controller = new AbortController(); state.controller = controller;
  $("analyze-button").disabled = true;
  $("analyze-button").replaceChildren(el("span", "", "Проверяем текст…"), el("span", "spinner"));
  $("result-state").textContent = "Обработка"; $("result-state").className = "result-state";
  const loading = el("div", "loading-state"); loading.append(el("span", "spinner"), el("span", "", "Ищем и разбираем ссылки…"));
  $("result-content").replaceChildren(loading); $("result-content").setAttribute("aria-busy", "true");
  const started = performance.now();
  try {
    const data = await api("/detect", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text: source }), signal: controller.signal });
    if (request !== state.request) return;
    service(true);
    if (source !== $("text-input").value) {
      renderResults(); $("result-state").textContent = "Текст изменён"; $("result-state").className = "result-state stale";
      toast("Текст изменился во время проверки. Проверьте его ещё раз."); return;
    }
    state.analysis = { source, data, duration: performance.now() - started };
    $("result-count").textContent = String(data.links.length);
    const laws = new Set(data.links.filter((link) => link.law_id !== null).map((link) => link.law_id));
    $("result-summary").textContent = `${data.links.length} ${plural(data.links.length, ["ссылка", "ссылки", "ссылок"])} · ${laws.size} ${plural(laws.size, ["закон", "закона", "законов"])}`;
    $("result-time").textContent = time(state.analysis.duration);
    $("result-time").title = "Время от отправки запроса до получения ответа";
    $("result-state").textContent = "Проверено"; $("result-state").className = "result-state success";
    renderResults();
  } catch (error) {
    if (error.name === "AbortError" || request !== state.request) return;
    state.analysis = null; $("result-count").textContent = "0";
    $("result-summary").textContent = "Проверка не выполнена"; $("result-time").textContent = "";
    service(false); $("result-state").textContent = "Ошибка проверки"; $("result-state").className = "result-state stale";
    $("result-content").replaceChildren(emptyResult("Не удалось выполнить проверку", "Проверьте, что сервис запущен, и нажмите кнопку ещё раз.", "!"));
    toast("Не удалось получить ответ от сервиса. Повторите проверку.", true);
  } finally {
    if (request === state.request) {
      state.controller = null; $("result-content").setAttribute("aria-busy", "false");
      $("analyze-button").replaceChildren(el("span", "", "Проверить текст"), icon("arrow")); inputChanged();
    }
  }
}
$("analyze-button").addEventListener("click", analyze);

function download(data, filename) {
  const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: "application/json;charset=utf-8" }));
  const link = el("a"); link.href = url; link.download = filename; document.body.append(link); link.click(); link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
$("download-button").addEventListener("click", () => { if (state.analysis) download(state.analysis.data, "law-links.json"); });
$("copy-button").addEventListener("click", async () => {
  if (!state.analysis) return;
  const text = JSON.stringify(state.analysis.data, null, 2);
  try { await navigator.clipboard.writeText(text); toast("JSON скопирован"); }
  catch { toast("Откройте вкладку JSON, чтобы выделить и скопировать ответ.", true); }
});

async function loadFile(file) {
  if (!file) return;
  if (!/\.(txt|md)$/i.test(file.name)) { toast("Выберите текстовый файл .txt или .md.", true); return; }
  if (file.size > 2 * 1024 * 1024) { toast("Файл должен быть не больше 2 МБ.", true); return; }
  try {
    const text = new TextDecoder("utf-8", { fatal: true }).decode(await file.arrayBuffer());
    setText(text, file.name); toast("Файл загружен. Нажмите «Проверить текст».");
  } catch { toast("Не удалось прочитать файл. Используйте кодировку UTF-8.", true); }
}
$("upload-button").addEventListener("click", () => $("file-input").click());
$("file-input").addEventListener("change", () => { loadFile($("file-input").files[0]); $("file-input").value = ""; });
let dragDepth = 0;
$("drop-target").addEventListener("dragenter", (event) => { if (!event.dataTransfer.types.includes("Files")) return; event.preventDefault(); dragDepth++; $("drop-target").classList.add("dragging"); });
$("drop-target").addEventListener("dragover", (event) => { if (event.dataTransfer.types.includes("Files")) { event.preventDefault(); event.dataTransfer.dropEffect = "copy"; } });
$("drop-target").addEventListener("dragleave", () => { dragDepth = Math.max(0, dragDepth - 1); if (!dragDepth) $("drop-target").classList.remove("dragging"); });
$("drop-target").addEventListener("drop", (event) => { if (!event.dataTransfer.types.includes("Files")) return; event.preventDefault(); dragDepth = 0; $("drop-target").classList.remove("dragging"); loadFile(event.dataTransfer.files[0]); });

function renderSuites() {
  $("suite-grid").replaceChildren();
  state.meta.suites.forEach((suite, index) => {
    const card = el("article", "suite-card"); card.dataset.suite = suite.id;
    const top = el("div", "suite-card-top"), mark = el("span", "suite-card-icon"); mark.append(icon(index === 0 ? "flask" : index === 1 ? "file" : "book"));
    top.append(mark, el("span", "suite-card-count", `${number(suite.count)} ${plural(suite.count, ["пример", "примера", "примеров"])}`));
    const button = el("button", "button button-quiet"); button.dataset.runSuite = suite.id;
    button.append(icon("play"), el("span", "", "Запустить проверку")); button.addEventListener("click", () => runSuite(suite.id));
    card.append(top, el("h2", "", suite.name), el("p", "", suite.description), button); $("suite-grid").append(card);
  });
}
async function runSuite(suite) {
  if (state.runningSuite) return;
  state.runningSuite = suite;
  document.querySelectorAll("[data-run-suite]").forEach((button) => {
    button.disabled = true;
    if (button.dataset.runSuite === suite) { button.closest(".suite-card").classList.add("running"); button.replaceChildren(el("span", "spinner"), el("span", "", "Проверяем примеры…")); }
  });
  $("tests-placeholder").hidden = false;
  $("tests-placeholder").replaceChildren(el("span", "spinner"), el("p", "", "Сравниваем ответы с разметкой…"), el("span", "", "Набор обрабатывается целиком. Это займёт несколько секунд."));
  $("test-results").hidden = true;
  try {
    const report = await api("/api/ui/evaluate", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ suite }) });
    state.evaluation = report; state.filter = "all"; state.page = 0; service(true);
    $("test-search").value = ""; $("test-group").replaceChildren(new Option("Все группы", ""));
    report.groups.forEach((group) => $("test-group").append(new Option(`${group.name} (${group.total})`, group.id)));
    const name = state.meta.suites.find((item) => item.id === suite)?.name || "Проверка";
    $("test-result-title").textContent = name.toUpperCase();
    $("test-score").textContent = `${number(report.passed)} / ${number(report.total)}`;
    $("test-score-caption").textContent = "ответов совпали";
    $("test-exact").textContent = `${number(report.passed / report.total * 100)} %`;
    $("test-f1").textContent = report.f1 === null ? "—" : report.f1.toLocaleString("ru-RU", { minimumFractionDigits: 3, maximumFractionDigits: 4 });
    $("test-time").textContent = time(report.duration_ms);
    $("test-time").title = "Время проверки и сравнения примеров на сервере";
    $("failed-count").textContent = String(report.failed);
    document.querySelectorAll("[data-filter]").forEach((button) => button.classList.toggle("active", button.dataset.filter === "all"));
    document.querySelectorAll("[data-suite]").forEach((card) => card.classList.toggle("selected", card.dataset.suite === suite));
    $("test-results").hidden = false; $("tests-placeholder").hidden = true; renderCases();
  } catch {
    $("tests-placeholder").replaceChildren(icon("flask"), el("p", "", "Проверка не завершилась"), el("span", "", "Нажмите «Запустить проверку», чтобы повторить."));
    toast("Не удалось проверить набор. Повторите попытку.", true);
  } finally {
    state.runningSuite = null;
    document.querySelectorAll("[data-run-suite]").forEach((button) => { button.disabled = false; button.closest(".suite-card").classList.remove("running"); button.replaceChildren(icon("play"), el("span", "", "Запустить проверку")); });
  }
}
function badge(passed) { const node = el("span", passed ? "pass-badge" : "fail-badge"); node.append(icon(passed ? "check" : "close"), el("span", "", passed ? "Совпало" : "Различия")); return node; }
function renderCases() {
  if (!state.evaluation) return;
  const search = $("test-search").value.trim().toLocaleLowerCase("ru"), group = $("test-group").value;
  const cases = state.evaluation.cases.filter((item) => (state.filter !== "failed" || !item.passed) && (!group || item.group === group) && (!search || `${item.text} ${item.group_name}`.toLocaleLowerCase("ru").includes(search)));
  const pages = Math.max(1, Math.ceil(cases.length / PAGE_SIZE)); state.page = Math.min(state.page, pages - 1);
  $("test-rows").replaceChildren();
  if (!cases.length) {
    const row = el("tr", "empty-row"), cell = el("td", "", state.filter === "failed" && !state.evaluation.failed ? "Ошибок не найдено. Все ответы совпали с ожидаемыми." : "По этим фильтрам примеров не найдено.");
    cell.colSpan = 5; row.append(cell); $("test-rows").append(row);
  }
  cases.slice(state.page * PAGE_SIZE, (state.page + 1) * PAGE_SIZE).forEach((item, index) => {
    const row = el("tr"), source = el("td"), status = el("td"), action = el("td");
    source.append(el("div", "case-snippet", item.text)); status.append(badge(item.passed));
    const button = el("button", "icon-button"); button.setAttribute("aria-label", `Открыть пример ${state.page * PAGE_SIZE + index + 1}`); button.append(icon("chevron"));
    button.addEventListener("click", (event) => { event.stopPropagation(); openCase(item); }); action.append(button);
    row.append(el("td", "", String(state.page * PAGE_SIZE + index + 1).padStart(2, "0")), source, el("td", "", item.group_name), status, action);
    row.addEventListener("click", () => openCase(item)); $("test-rows").append(row);
  });
  $("pagination-label").textContent = cases.length ? `${number(state.page * PAGE_SIZE + 1)}–${number(Math.min(cases.length, (state.page + 1) * PAGE_SIZE))} из ${number(cases.length)}` : "0 примеров";
  $("previous-page").disabled = state.page === 0; $("next-page").disabled = state.page >= pages - 1;
}
document.querySelectorAll("[data-filter]").forEach((button) => button.addEventListener("click", () => { state.filter = button.dataset.filter; state.page = 0; document.querySelectorAll("[data-filter]").forEach((item) => item.classList.toggle("active", item === button)); renderCases(); }));
$("test-search").addEventListener("input", () => { state.page = 0; renderCases(); });
$("test-group").addEventListener("change", () => { state.page = 0; renderCases(); });
$("previous-page").addEventListener("click", () => { state.page--; renderCases(); });
$("next-page").addEventListener("click", () => { state.page++; renderCases(); });
$("export-tests").addEventListener("click", () => { if (state.evaluation) download(state.evaluation, `law-check-${state.evaluation.suite}.json`); });
function openCase(item) {
  state.activeCase = item; $("case-group").textContent = item.group_name.toUpperCase();
  $("case-text").textContent = item.text;
  $("case-expected").textContent = JSON.stringify({ links: item.expected }, null, 2);
  $("case-actual").textContent = JSON.stringify({ links: item.actual }, null, 2);
  $("case-verdict").replaceChildren(badge(item.passed));
  if (item.source_url?.startsWith("https://sudact.ru/")) {
    const source = el("a", "button button-quiet", "Источник решения ↗");
    source.href = item.source_url; source.target = "_blank"; source.rel = "noopener noreferrer";
    $("case-verdict").append(source);
  }
  $("case-dialog").showModal();
}
$("close-dialog").addEventListener("click", () => $("case-dialog").close());
$("case-dialog").addEventListener("click", (event) => { if (event.target === $("case-dialog")) { const box = event.target.getBoundingClientRect(); if (event.clientX < box.left || event.clientX > box.right || event.clientY < box.top || event.clientY > box.bottom) event.target.close(); } });
$("case-open-editor").addEventListener("click", () => { if (!state.activeCase) return; $("case-dialog").close(); selectTab("editor"); setText(state.activeCase.text); window.scrollTo({ top: 0, behavior: "smooth" }); analyze(); });

async function initialize() {
  setText(examples[0].text);
  try {
    const meta = await api("/api/ui/meta"); state.meta = meta;
    $("law-count").textContent = `${number(meta.law_count)} ${plural(meta.law_count, ["закон", "закона", "законов"])}`;
    $("alias-count").textContent = `${number(meta.alias_count)} ${plural(meta.alias_count, ["вариант", "варианта", "вариантов"])} написания`;
    renderSuites(); service(true);
  } catch { service(false); toast("Не удалось загрузить справочник. Попробуйте обновить страницу.", true); }
  await analyze();
}
initialize();
