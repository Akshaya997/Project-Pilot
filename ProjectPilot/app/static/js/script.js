const startProjectBtn = document.getElementById("startProjectBtn");
const projectSection = document.getElementById("projectSection");

startProjectBtn.addEventListener("click", function () {
    projectSection.style.display = "block";

    projectSection.scrollIntoView({
        behavior: "smooth"
    });
});