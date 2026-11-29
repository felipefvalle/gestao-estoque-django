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


class AcessoTests(TestCase):
    """Login obrigatório e permissões por modelo."""

    def setUp(self):
        self.categoria = Categoria.objects.create(identificacao='Notebooks')

    def test_raiz_redireciona_para_estoque(self):
        response = self.client.get('/')
        self.assertRedirects(response, reverse('estoque:index'), fetch_redirect_response=False)

    def test_anonimo_e_redirecionado_para_login(self):
        for url in [reverse('estoque:index'), reverse('estoque:produto_list'), reverse('estoque:categoria-list')]:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 302)
                self.assertTrue(response['Location'].startswith(reverse('login')))

    def test_usuario_sem_permissao_recebe_403(self):
        user = User.objects.create_user('novato', password='senha-forte-123')
        self.client.force_login(user)
        self.assertEqual(self.client.get(reverse('estoque:produto_list')).status_code, 403)
        response = self.client.post(
            reverse('estoque:categoria-delete', args=[self.categoria.pk])
        )
        self.assertEqual(response.status_code, 403)
        self.assertTrue(Categoria.objects.filter(pk=self.categoria.pk).exists())

    def test_permissao_de_leitura_nao_permite_excluir(self):
        from django.contrib.auth.models import Permission
        user = User.objects.create_user('leitor', password='senha-forte-123')
        user.user_permissions.add(Permission.objects.get(codename='view_categoria'))
        self.client.force_login(user)
        self.assertEqual(self.client.get(reverse('estoque:categoria-list')).status_code, 200)
        response = self.client.post(reverse('estoque:categoria-delete', args=[self.categoria.pk]))
        self.assertEqual(response.status_code, 403)
