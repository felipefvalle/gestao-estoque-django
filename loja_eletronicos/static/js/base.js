// Botão "voltar ao topo"
const btnTopo = document.getElementById("btnTopo");
window.addEventListener("scroll", function () {
    const rolou = document.body.scrollTop > 100 || document.documentElement.scrollTop > 100;
    btnTopo.style.display = rolou ? "block" : "none";
});
function topFunction() {
    window.scrollTo({ top: 0, behavior: "smooth" });
}

// Mensagens de sucesso/informação somem sozinhas; erros ficam até o usuário fechar.
document.addEventListener("DOMContentLoaded", function () {
    document.querySelectorAll(".mensagens .alert-success, .mensagens .alert-info").forEach(function (el) {
        setTimeout(function () {
            bootstrap.Alert.getOrCreateInstance(el).close();
        }, 5000);
    });
});
