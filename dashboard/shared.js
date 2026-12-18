const el = id => document.getElementById(id);
const tierNames = ["Thấp", "Trung bình", "Cao"];
const {firstYear, lastYear, marketStartYear, minGenreGames} = steamData.settings;
const years = [];
for (let year = firstYear; year <= lastYear; year++) years.push(year);
const number = value => value == null ? "—" : value.toLocaleString("vi-VN");
const price = value => value == null ? "—" : value.toLocaleString("vi-VN", {maximumFractionDigits: 2}) + " USD";
const percent = value => value == null ? "—" : (100 * value).toLocaleString("vi-VN", {maximumFractionDigits: 1}) + "%";
const score = value => value.toLocaleString("vi-VN", {minimumFractionDigits: 3, maximumFractionDigits: 3});

function median(values) {
  if (!values.length) return null;
  const sorted = values.slice().sort((a, b) => a - b);
  const mid = Math.floor(sorted.length / 2);
  return sorted.length % 2 ? sorted[mid] : (sorted[mid - 1] + sorted[mid]) / 2;
}

function highShare(games) {
  return games.length ? games.filter(game => game.tier === 2).length / games.length : null;
}

function text(tag, value) {
  const node = document.createElement(tag);
  node.textContent = value;
  return node;
}

function table(id, headers, rows) {
  const target = el(id);
  if (!rows.length) {
    target.replaceChildren(text("p", "Không có game đạt điều kiện trong bộ lọc này."));
    return;
  }
  const wrapper = document.createElement("div");
  wrapper.className = "table-scroll";
  const grid = document.createElement("table");
  const heading = grid.createTHead().insertRow();
  for (const label of headers) {
    const cell = text("th", label);
    cell.scope = "col";
    heading.append(cell);
  }
  const body = grid.createTBody();
  for (const values of rows) {
    const row = body.insertRow();
    for (const value of values) row.append(text("td", value));
  }
  wrapper.append(grid);
  target.replaceChildren(wrapper);
}

const games = steamData.games;
