function comparisonBars(id, rows, format) {
  const target = el(id);
  target.replaceChildren();
  const largest = id === "owner-bars" ? 1 : Math.max(0, ...rows.map(row => row.value ?? 0));
  for (const row of rows) {
    const item = text("div", "");
    item.className = "compare-row";
    const label = text("span", row.label);
    label.append(text("small", number(row.size) + " game"));
    const track = text("div", "");
    const fill = text("i", "");
    fill.style.width = (largest ? 100 * row.value / largest : 0) + "%";
    track.append(fill);
    item.append(label, track, text("strong", format(row.value)));
    target.append(item);
  }
}

function setupFilters(renderPage) {
  function render() {
    const start = Number(el("start").value);
    const end = Number(el("end").value);
    const genre = el("genre").value;
    const pricing = el("pricing").value;
    const params = new URLSearchParams({start, end, genre, pricing});
    for (const link of document.querySelectorAll(".app-inner nav a, .continue")) {
      const target = new URL(link.href);
      target.search = params.toString();
      link.href = target.href;
    }
    const filtered = games.filter(game =>
      game.year >= start && game.year <= end &&
      (genre === "" || game.genres.includes(Number(genre))) &&
      (pricing === "" || game.free === (pricing === "free"))
    );
    el("sample-scope").textContent = start + "–" + end + " · " + number(filtered.length) + " game";
    renderPage(filtered, start, end);
  }

  for (const id of ["start", "end"]) {
    for (const year of years) {
      const isDefault = year === (id === "start" ? firstYear : lastYear);
      const option = new Option(year, year, isDefault, isDefault);
      el(id).add(option);
    }
  }
  steamData.genres.forEach((genre, index) => el("genre").add(new Option(genre, index)));

  el("year-mode")?.addEventListener("change", render);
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
    if (el("min-reviews")) el("min-reviews").value = "20";
    if (el("year-mode")) el("year-mode").value = "count";
    render();
  });
  el("min-reviews")?.addEventListener("change", render);
  const search = new URLSearchParams(window.location.search);
  for (const id of ["start", "end", "genre", "pricing"]) {
    const value = search.get(id);
    if (value !== null && Array.from(el(id).options).some(option => option.value === value)) el(id).value = value;
  }
  if (Number(el("start").value) > Number(el("end").value)) el("start").value = el("end").value;
  render();
}
