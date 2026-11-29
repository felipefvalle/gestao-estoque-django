from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from .models import Categoria


class LoggedInTestCase(TestCase):
    """Base para testes de views: cria e loga um usuário com acesso total."""

    def setUp(self):
        self.user = User.objects.create_superuser('admin', 'admin@example.com', 'senha-forte-123')
        self.client.force_login(self.user)


class CategoriaViewsTests(LoggedInTestCase):
    def test_editar_categoria_redireciona_para_lista(self):
        # Bug: o success_url apontava para 'categoria_list' (inexistente) e gerava erro 500.
        categoria = Categoria.objects.create(identificacao='Mouses')
        response = self.client.post(
            reverse('estoque:categoria-update', args=[categoria.pk]),
            {'identificacao': 'Mouses e Teclados', 'descricao': 'Periféricos'},
        )
        self.assertRedirects(response, reverse('estoque:categoria-list'))
        categoria.refresh_from_db()
        self.assertEqual(categoria.identificacao, 'Mouses e Teclados')
