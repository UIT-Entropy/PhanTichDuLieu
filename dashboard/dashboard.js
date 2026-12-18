const tierColors = ["#526b98", "#9e7a39", "#2e8f77"];

function drawYearChart(yearCounts) {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", "0 0 620 250");
  svg.setAttribute("role", "img");
  svg.setAttribute("aria-label", "Số game theo năm và nhóm owners");
  function shape(tag, attributes, label) {
    const node = document.createElementNS(ns, tag);
    for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value);
    if (label !== undefined) node.textContent = label;
    svg.append(node);
    return node;
  }
  const max = Math.max(1, ...yearCounts.map(counts => counts.reduce((a, b) => a + b, 0)));
  const step = Math.ceil(max / 4);
  for (let i = 0; i <= 4; i++) {
    const y = 213 - i * 46;
    shape("line", {x1: 52, x2: 612, y1: y, y2: y, stroke:"#e4e8ee"});
    shape("text", {x: 44, y: y+4, "text-anchor": "end"}, number(step*i));
  }
  for (const [index, counts] of yearCounts.entries()) {
    let top = 213;
    const x = 70 + index * 55;
    for (const [tier, count] of counts.entries()) {
      const height = count / (step*4) * 184;
      top -= height;
      const bar = shape("rect", {x, y:top, width:30, height, fill:tierColors[tier]});
      const label = document.createElementNS(ns,"title");
      label.textContent = years[index] + " · " + tierNames[tier] + ": " + number(count);
      bar.append(label);
    }
    shape("text", {x:x+15, y:235, "text-anchor":"middle"}, years[index]);
  }
  el("years").replaceChildren(svg);
}

function drawOwnerMix(counts, total) {
  const shares = counts.map(value => total ? value / total : 0);
  const first = shares[0] * 100;
  const second = first + shares[1] * 100;
  el("owner-ring").style.background = total
    ? "conic-gradient(" + tierColors[0] + " 0 " + first + "%, " + tierColors[1] + " " +
      first + "% " + second + "%, " + tierColors[2] + " " + second + "% 100%)"
    : "#e4e8ee";
  el("ring-count").textContent = number(total);
  el("tiers").replaceChildren();
  for (const [index, name] of tierNames.entries()) {
    const item = text("li", "");
    const dot = text("span", "");
    dot.className = "legend-dot";
    dot.style.background = tierColors[index];
    item.append(dot, text("span", name), text("strong", percent(shares[index])),
      text("small", number(counts[index]) + " game"));
    el("tiers").append(item);
  }
}

function drawRanking(rows) {
  const chart = el("market-chart");
  chart.replaceChildren();
  const max = Math.max(0.01, ...rows.map(row => row.high / row.total));
  for (const row of rows) {
    const container = text("li", "");
    const track = text("span", "");
    track.className = "track";
    const fill = text("span", "");
    fill.className = "fill";
    fill.style.width = (100 * (row.high / row.total) / max) + "%";
    track.append(fill);
    container.append(text("span", row.label), track, text("strong", percent(row.high / row.total)));
    chart.append(container);
  }
}

function render() {
  const start = Number(el("start").value);
  const end = Number(el("end").value);
  const genre = el("genre").value;
  const pricing = el("pricing").value;
  const filtered = games.filter(game =>
    game.year >= start && game.year <= end &&
    (genre === "" || game.genres.includes(Number(genre))) &&
    (pricing === "" || game.free === (pricing === "free"))
  );
  const paid = filtered.filter(game => !game.free);
  el("count").textContent = number(filtered.length);
  el("high").textContent = percent(highShare(filtered));
  el("price").textContent = price(median(paid.map(game => game.usd)));
  el("reviews").textContent = number(median(filtered.map(game => game.reviews)));
  const yearCounts = years.map(year => tierNames.map((_, tier) =>
    filtered.filter(game => game.year === year && game.tier === tier).length
  ));
  drawYearChart(yearCounts);
  const totals = tierNames.map((_, tier) => filtered.filter(game => game.tier === tier).length);
  drawOwnerMix(totals, filtered.length);
  el("sample-scope").textContent = start + "–" + end + " · " + number(filtered.length) + " game";

  table("prices", ["Nhóm owners", "Số game", "Trung vị"], tierNames.map((label, index) => {
    const sample = paid.filter(game => game.tier === index);
    return [label, number(sample.length), price(median(sample.map(game => game.usd)))];
  }));
  table("coop", ["Co-op", "Số game", "Owners cao"], ["Không", "Có"].map((label, index) => {
    const sample = filtered.filter(game => game.coop === index);
    return [label, number(sample.length), percent(highShare(sample))];
  }));

  const recent = filtered.filter(game => game.year >= marketStartYear);
  const market = steamData.genres.map((label, index) => {
    const sample = recent.filter(game => game.genres.includes(index));
    return {label, total: sample.length, high: sample.filter(game => game.tier === 2).length};
  }).filter(row => row.total >= minGenreGames).sort((a, b) => b.high / b.total - a.high / a.total);
  drawRanking(market);
  table("market", ["Thể loại", "Số game", "Owners cao", "Tỷ lệ"], market.map(row =>
    [row.label, number(row.total), number(row.high), percent(row.high / row.total)]
  ));

  const ids = new Set(filtered.map(game => game.id));
  const gems = steamData.gems[el("min-reviews").value].filter(game => ids.has(game.appid));
  table("gems", ["Tựa game", "Năm", "Review", "Wilson", "Mốc", "Chênh lệch"], gems.slice(0, 10).map(game =>
    [game.name, game.release_year, number(game.total_reviews), score(game.wilson),
      score(game.peer_wilson), score(game.wilson_gap)]
  ));
}

for (const id of ["start", "end"]) {
  for (const year of years) {
    const isDefault = year === (id === "start" ? firstYear : lastYear);
    const option = new Option(year, year, isDefault, isDefault);
    el(id).add(option);
  }
}
steamData.genres.forEach((genre, index) => el("genre").add(new Option(genre, index)));

const welch = steamData.tests[0];
const odds = steamData.adjusted_coop;
el("anova").textContent = "Kiểm định trên mẫu đầy đủ, cố định khi lọc. Welch ANOVA: F = " +
  score(welch.statistic) + ", p " + (welch.p_value < 0.001 ? "< 0,001" : "= " + score(welch.p_value)) + ", n = " + number(welch.n) +
  " game trả phí. Odds ratio Co-op đã điều chỉnh = " + score(odds.odds_ratio) +
  ", khoảng tin cậy 95% [" + score(odds.ci_low) + " đến " + score(odds.ci_high) + "].";

table("models", ["Mô hình", "F1-macro validation", "F1-macro test", "Accuracy", "Recall thấp", "Recall TB", "Recall cao"],
  steamData.models.map(row => [row.model, score(row.validation_macro_f1), score(row.test_macro_f1),
    percent(row.test_accuracy), percent(row.recall_low), percent(row.recall_medium), percent(row.recall_high)])
);
const bestValidation = steamData.models.reduce((best, row) =>
  row.validation_macro_f1 > best.validation_macro_f1 ? row : best
);
el("model-note").textContent = bestValidation.model + " được chọn theo F1-macro validation.";

el("filters").addEventListener("change", event => {
  if (Number(el("start").value) > Number(el("end").value)) {
    if (event.target.id === "start") el("end").value = el("start").value;
    else el("start").value = el("end").value;
  }
  render();
});
el("filters").addEventListener("reset", event => {
  event.preventDefault();
  el("start").value = firstYear;
  el("end").value = lastYear;
  el("genre").value = "";
  el("pricing").value = "";
  el("min-reviews").value = "20";
  render();
});
el("min-reviews").addEventListener("change", render);
const search = new URLSearchParams(window.location.search);
for (const id of ["start", "end", "genre", "pricing"]) {
  const value = search.get(id);
  if (value !== null && Array.from(el(id).options).some(option => option.value === value)) el(id).value = value;
}
if (Number(el("start").value) > Number(el("end").value)) el("start").value = el("end").value;
render();
