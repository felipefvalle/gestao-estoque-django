"""Cria grupos de acesso prontos para o administrador liberar usuários novos.

- Estoquista: cadastra/edita produtos, categorias, tags e fornecedores e
  registra movimentações. Não pode alterar nem apagar o histórico.
- Consulta: apenas visualiza.

Para liberar um usuário: Admin > Usuários > (usuário) > Grupos.
"""
from django.contrib.auth.management import create_permissions
from django.db import migrations

MODELOS = ['produto', 'categoria', 'tag', 'fornecedor', 'movimentacao']

GRUPOS = {
    'Estoquista': (
        [f'{acao}_{modelo}' for modelo in ['produto', 'categoria', 'tag', 'fornecedor']
         for acao in ('view', 'add', 'change', 'delete')]
        + ['view_movimentacao', 'add_movimentacao']
    ),
    'Consulta': [f'view_{modelo}' for modelo in MODELOS],
}


def criar_grupos(apps, schema_editor):
    # As permissões normalmente só são criadas no fim do migrate; garante que já existam.
    for app_config in apps.get_app_configs():
        app_config.models_module = True
        create_permissions(app_config, apps=apps, verbosity=0)
        app_config.models_module = None

    Group = apps.get_model('auth', 'Group')
    Permission = apps.get_model('auth', 'Permission')
    for nome, codenames in GRUPOS.items():
        grupo, _ = Group.objects.get_or_create(name=nome)
        grupo.permissions.set(
            Permission.objects.filter(content_type__app_label='estoque', codename__in=codenames)
        )


def remover_grupos(apps, schema_editor):
    Group = apps.get_model('auth', 'Group')
    Group.objects.filter(name__in=GRUPOS).delete()


class Migration(migrations.Migration):

    dependencies = [
        ('auth', '0012_alter_user_first_name_max_length'),
        ('contenttypes', '0002_remove_content_type_name'),
        ('estoque', '0008_saldo_inicial_movimentacoes'),
    ]

    operations = [
        migrations.RunPython(criar_grupos, remover_grupos),
    ]
