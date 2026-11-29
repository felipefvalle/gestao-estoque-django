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
