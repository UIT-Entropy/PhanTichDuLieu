function showClustering() {
  const best = steamData.silhouettes.reduce((a,b) => a.silhouette > b.silhouette ? a : b);
  el("cluster-heading").textContent = "K-Means · " + best.k + " cụm game · Silhouette " + score(best.silhouette);
  table("clusters", ["Cụm", "Số game", "Giá trung vị", "Co-op", "Multiplayer", "Số ngôn ngữ trung vị", "Owners cao"],
    steamData.clusters.map(row => [row.cluster, number(row.games), price(row.median_price),
      percent(row.coop_share), percent(row.multiplayer_share), number(row.median_languages), percent(row.high_share)]));
  el("sensitivity").textContent = "Số cụm khi dùng log(1 + số ngôn ngữ) · " + steamData.log_clusters.length;
  el("cluster-scores").textContent = "Silhouette trên mẫu 3.000 game · " +
    steamData.silhouettes.map(row => row.k + " cụm " + score(row.silhouette)).join(" / ");
}

function showModels() {
  showClustering();
  const ranked = steamData.cv;
  const studio = steamData.studio;
  const yearsCV = [2020, 2021, 2022, 2023];
  el("winner-test").textContent = ranked[0].model;
  el("score-test").textContent = score(ranked[0].mean_f1) + " · Độ lệch chuẩn " + score(ranked[0].sd);
  el("winner-val").textContent = ranked[1].model;
  el("score-val").textContent = score(ranked[1].mean_f1) + " · Độ lệch chuẩn " + score(ranked[1].sd);
  el("studio-test").textContent = score(studio.test_macro_f1) + " F1-macro";
  el("studio-recall").textContent = "Recall nhóm cao · " + percent(studio.recall_high);
  el("model-limit").textContent = studio.model + " học lại trên " + number(studio.train) +
    " game (2016–2023) · Test trên " + number(studio.test) + " game";
  table("cv-details", ["Mô hình", "F1 trung bình", "Độ lệch chuẩn", "F1 thấp nhất", "Recall cao TB"],
    ranked.map(m => [m.model, score(m.mean_f1), score(m.sd), score(m.worst_f1), percent(m.recall_high)]));
  for (const model of ranked) {
    const row = text("div", "");
    row.className = "f1-row";
    row.append(text("strong", model.model));
    const pair = text("div", "");
    pair.className = "f1-pair";
    for (const [label, field] of [["Trung bình","mean_f1"],["Thấp nhất","worst_f1"]]) {
      const bar = text("div", "");
      bar.style.width = (100 * model[field]) + "%";
      bar.append(text("span", score(model[field])));
      bar.setAttribute("aria-label", label + " " + score(model[field]));
      pair.append(bar);
    }
    row.append(pair);
    el("f1-chart").append(row);
  }
  const matrix = ranked.map(model => yearsCV.map(year =>
    steamData.folds.find(f => f.model === model.model && f.year === year).macro_f1
  ));
  table("recall-grid", ["Mô hình", ...yearsCV], matrix.map((values, i) =>
    [ranked[i].model, ...values.map(value => score(value))]
  ));
  const rows = el("recall-grid").querySelectorAll("tbody tr");
  yearsCV.forEach((year, column) => {
    const best = Math.max(...matrix.map(row => row[column]));
    matrix.forEach((row, i) => {
      const cell = rows[i].cells[column + 1];
      cell.style.backgroundColor = "rgba(83,111,224," + Math.max(0, (row[column] - 0.4) * 2.8) + ")";
      if (row[column] === best) cell.style.fontWeight = "bold";
    });
  });
}

showModels();
for (const link of document.querySelectorAll(".app-inner nav a")) {
  const target = new URL(link.href);
  target.search = location.search;
  link.href = target.href;
}
