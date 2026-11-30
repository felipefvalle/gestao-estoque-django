// Botão de mostrar/ocultar senha nas telas de login e cadastro.
document.addEventListener('click', function (evento) {
    const botao = evento.target.closest('.conta-senha-alternar');
    if (!botao) return;
    const campo = botao.parentNode.querySelector('input');
    const mostrar = campo.type === 'password';
    campo.type = mostrar ? 'text' : 'password';
    botao.querySelector('i').className = mostrar ? 'bi bi-eye-slash' : 'bi bi-eye';
    botao.setAttribute('aria-label', mostrar ? 'Ocultar senha' : 'Mostrar senha');
});
