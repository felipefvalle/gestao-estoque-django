from django.contrib import messages
from django.contrib.auth.forms import UserCreationForm
from django.shortcuts import redirect, render


def registrar(request):
    """Cadastro de usuário. Os erros aparecem embaixo de cada campo do formulário."""
    form = UserCreationForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(
            request,
            'Usuário criado com sucesso! Um administrador precisa liberar seu acesso ao estoque antes do primeiro uso.',
        )
        return redirect('login')
    return render(request, 'registration/registrar.html', {'form': form})
