const observer = new IntersectionObserver((entries) => {
  entries.forEach(entry => {
    if (entry.isIntersecting) {
      entry.target.classList.add("is-visible");
      observer.unobserve(entry.target);
    }
  });
}, { threshold: 0.12 });
document.querySelectorAll(".reveal").forEach(el => observer.observe(el));

const menu = document.querySelector(".menu-toggle");
const nav = document.querySelector(".nav-links");
if (menu && nav) menu.addEventListener("click", () => nav.classList.toggle("nav-open"));

document.querySelectorAll(".flash").forEach(el => {
  setTimeout(() => { el.classList.add("flash-hide"); }, 4200);
});
