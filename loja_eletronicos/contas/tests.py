from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse


class RegistroTests(TestCase):
    def test_usuario_registrado_nao_tem_permissoes(self):
        response = self.client.post(reverse('registrar'), {
            'username': 'novo',
            'password1': 'SenhaForte!2026',
            'password2': 'SenhaForte!2026',
        })
        self.assertRedirects(response, reverse('login'))
        user = User.objects.get(username='novo')
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)
        self.assertEqual(user.get_all_permissions(), set())


class TelasDeContaTests(TestCase):
    def test_login_com_senha_errada_mostra_mensagem(self):
        User.objects.create_user('maria', password='SenhaForte!2026')
        response = self.client.post(reverse('login'), {'username': 'maria', 'password': 'errada'})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'alert-danger')
        self.assertContains(response, 'value="maria"')  # o usuário digitado continua no campo

    def test_cadastro_mostra_erro_no_campo_uma_vez_so(self):
        response = self.client.post(reverse('registrar'), {
            'username': 'novo', 'password1': 'SenhaForte!2026', 'password2': 'OutraSenha!2026',
        })
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username='novo').exists())
        self.assertContains(response, 'conta-erro', count=1)
        self.assertNotContains(response, 'Password2')

    def test_mensagem_de_sucesso_aparece_no_login(self):
        response = self.client.post(reverse('registrar'), {
            'username': 'novo', 'password1': 'SenhaForte!2026', 'password2': 'SenhaForte!2026',
        }, follow=True)
        self.assertContains(response, 'Usuário criado com sucesso')
