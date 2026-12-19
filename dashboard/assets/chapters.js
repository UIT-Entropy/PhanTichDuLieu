const chapters = Array.from(document.querySelectorAll("#chapters a"));
const questions = [
  "Mẫu game phát hành từ 2016 đến 2025 phân bố thế nào theo năm và số người sở hữu ước lượng?",
  "Giá niêm yết và tính năng chơi phối hợp liên hệ thế nào với số người sở hữu?",
  "Trong mẫu 2022–2025, thể loại nào có tỷ lệ game đạt nhóm owners cao nhất?",
  "Game nào có ít người sở hữu nhưng được đánh giá tốt hơn các game cùng thể loại và năm?",
  "Từ thông tin trên trang Store, mô hình nào phân loại tốt ba nhóm owners?"
];

function showChapter() {
  const index = Math.max(0, chapters.findIndex(link => link.hash === location.hash));
  for (const [i, link] of chapters.entries()) {
    document.querySelector(link.hash).hidden = i !== index;
    if (i === index) link.setAttribute("aria-current", "step");
    else link.removeAttribute("aria-current");
  }
  const active = chapters[index];
  document.querySelector("#scope").hidden = index === chapters.length - 1;
  document.querySelector("#stage").textContent = active.firstElementChild.textContent + "  /  STEAM";
  document.querySelector("#heading").textContent = active.lastChild.textContent;
  document.querySelector("#question").textContent = questions[index];
  document.querySelector("#position").textContent = (index + 1) + " / " + chapters.length;
  const back = document.querySelector("#back");
  back.hidden = index === 0;
  back.href = chapters[Math.max(index - 1, 0)].hash;
  const next = document.querySelector("#next");
  next.href = chapters[(index + 1) % chapters.length].hash;
  next.textContent = index === chapters.length - 1 ? "Về EDA ↑" : chapters[index + 1].lastChild.textContent + " →";
  window.scrollTo(0, 0);
}
window.addEventListener("hashchange", showChapter);
showChapter();

window.addEventListener("load", () => {
  document.querySelector("#data-error").hidden = typeof steamData !== "undefined";
});
