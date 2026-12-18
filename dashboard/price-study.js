function readStudyPrices(value) {
  const parts = value.trim().split(/[,\s;]+/).filter(Boolean);
  if (parts.some(part => !/^\d+(\.\d{1,2})?$/.test(part))) return [];
  const prices = [...new Set(parts.map(Number))].sort((a, b) => a - b);
  if (prices.length < 2 || prices.length > 12 || prices.some(usd => usd < 0.01 || usd > 10000)) return [];
  return prices;
}

function drawPriceChart(canvas, prices, lines) {
  const ctx = canvas.getContext("2d");
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  const left = 66, top = 20, right = canvas.width - 48, bottom = canvas.height - 58;
  const lowest = prices[0], highest = prices.at(-1);
  const x = usd => left + ((usd - lowest) / (highest - lowest)) * (right - left);
  const y = probability => bottom - probability * (bottom - top);

  ctx.font = "18px Segoe UI, sans-serif";
  ctx.textBaseline = "middle";
  ctx.fillStyle = "#45566d";
  ctx.textAlign = "right";
  for (let i = 0; i <= 4; i++) {
    const lineY = y(i / 4);
    ctx.strokeStyle = "#dfe5ed";
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(left, lineY);
    ctx.lineTo(right, lineY);
    ctx.stroke();
    ctx.fillText(i * 25 + "%", left - 10, lineY);
  }

  ctx.textAlign = "center";
  const axesPrices = [lowest, (lowest + highest) / 2, highest];
  for (const usd of axesPrices) {
    ctx.fillText(number(Math.round(usd * 100) / 100), x(usd), bottom + 15);
  }
  ctx.fillText("Giá niêm yết (USD)", (left + right) / 2, bottom + 42);

  for (const line of lines) {
    ctx.strokeStyle = line.color;
    ctx.fillStyle = line.color;
    ctx.lineWidth = 3;
    ctx.setLineDash(line.dashed ? [7, 5] : []);
    ctx.beginPath();
    for (const [index, point] of line.points.entries()) {
      if (index === 0) ctx.moveTo(x(point.usd), y(point.value));
      else ctx.lineTo(x(point.usd), y(point.value));
    }
    ctx.stroke();
    for (const point of line.points) {
      ctx.beginPath();
      ctx.arc(x(point.usd), y(point.value), 4, 0, 2 * Math.PI);
      ctx.fill();
    }
  }
  ctx.setLineDash([]);
}

function showPriceStudy(prices, draft, model) {
  const rows = prices.map(usd => ({
    usd, shares: roundedShares(predictOwnerProbabilities({...draft, log_price: Math.log1p(usd)}, model)),
  }));
  const ranked = rows.slice().sort((a, b) => b.shares[2] - a.shares[2] || a.usd - b.usd);
  const first = ranked[0];
  const closeLower = rows.find(row => row.usd < first.usd && first.shares[2] - row.shares[2] <= 30);
  const second = closeLower || ranked[1];

  const lines = ["#526b98", "#9e7a39", "#2e8f77"].map((color, tier) => ({
    color, points: rows.map(row => ({usd: row.usd, value: row.shares[tier] / 1000})),
  }));
  drawPriceChart(el("price-chart"), prices, lines);
  table("price-study-table", ["Giá (USD)", ...tierNames, "Đề xuất"], rows.map(row => [
    number(row.usd), ...row.shares.map(share => percent(share / 1000)),
    row === first ? "Thử 1" : row === second ? "Thử 2" : "—",
  ]));
  for (const [index, row] of el("price-study-table").querySelectorAll("tbody tr").entries()) {
    if (rows[index] === first || rows[index] === second) row.dataset.selected = "";
  }

  el("price-study-pair").textContent = "Đem test " + price(first.usd) + " và " + price(second.usd);
  el("price-study-reason").textContent = price(first.usd) + " có tỷ lệ nhóm cao lớn nhất trong các mức đã nhập (" +
    percent(first.shares[2] / 1000) + "). " + price(second.usd) + (closeLower
      ? " là mức rẻ nhất còn cách mức dẫn đầu tối đa 3 điểm phần trăm."
      : " có tỷ lệ nhóm cao đứng kế tiếp trong danh sách.");
}
function showPriceCoopStudy(prices, draft, model) {
  const soloCategories = setCoopLabels(draft.categories, false);
  const coopCategories = setCoopLabels(draft.categories, true);

  const rows = [];
  for (const usd of prices) {
    for (const coop of [false, true]) {
      const categories = coop ? coopCategories : soloCategories;
      const scenario = {...draft, categories, log_price: Math.log1p(usd)};
      rows.push({usd, coop, shares: roundedShares(predictOwnerProbabilities(scenario, model))});
    }
  }
  const branches = [rows.filter(row => !row.coop), rows.filter(row => row.coop)];
  const compareHigh = (a, b) => b.shares[2] - a.shares[2] || a.usd - b.usd || Number(a.coop) - Number(b.coop);
  const picks = branches.map(branch => branch.slice().sort(compareHigh)[0]).sort(compareHigh);

  for (const [tier, id] of ["low", "medium", "high"].entries()) {
    const lines = branches.map((branch, index) => ({
      color: index ? "#2e8f77" : "#526b98", dashed: index === 0,
      points: branch.map(row => ({usd: row.usd, value: row.shares[tier] / 1000})),
    }));
    drawPriceChart(el("combo-chart-" + id), prices, lines);
  }

  const coopLabel = row => row.coop ? "Có Co-op" : "Không Co-op";
  table("combo-study-table", ["Giá (USD)", "Phiên bản", ...tierNames, "Đề xuất"], rows.map(row => [
    number(row.usd), coopLabel(row), ...row.shares.map(value => percent(value / 1000)),
    picks.includes(row) ? "Đem test" : "—",
  ]));
  for (const [index, row] of el("combo-study-table").querySelectorAll("tbody tr").entries()) {
    if (picks.includes(rows[index])) row.dataset.selected = "";
  }
  el("combo-study-picks").replaceChildren(...picks.map(row => text(
    "li", price(row.usd) + " · " + coopLabel(row) + " · " + percent(row.shares[2] / 1000) + " nhóm cao"
  )));
  el("combo-study-reason").textContent =
    "Mỗi combo có tỷ lệ nhóm cao lớn nhất trong phiên bản Co-op của mình. Khi bằng điểm, chọn mức rẻ hơn.";
  el("combo-study-design").textContent = picks[0].usd === picks[1].usd
    ? "Hai combo cùng giá. Cho hai nhóm người chơi thử cùng một màn với hai chế độ, rồi so tỷ lệ hoàn thành và muốn chơi tiếp."
    : "Hai combo khác cả giá lẫn Co-op, nên dùng để so cả gói. Nếu muốn đo riêng Co-op, giữ cùng giá " +
      price(picks[0].usd) + " và đối chiếu hai phiên bản trên biểu đồ.";
}
