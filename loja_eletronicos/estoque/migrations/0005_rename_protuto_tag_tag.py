from django.db import migrations

PERMISSOES = ('add', 'change', 'delete', 'view')


def renomear_permissoes(apps, schema_editor, de, para):
    """Mantém as permissões já concedidas a usuários/grupos após o rename."""
    ContentType = apps.get_model('contenttypes', 'ContentType')
    Permission = apps.get_model('auth', 'Permission')
    ct = ContentType.objects.filter(app_label='estoque', model=para).first()
    if ct is None:
        return
    for acao in PERMISSOES:
        Permission.objects.filter(content_type=ct, codename=f'{acao}_{de}').update(codename=f'{acao}_{para}')


def para_frente(apps, schema_editor):
    renomear_permissoes(apps, schema_editor, 'protuto_tag', 'tag')


def para_tras(apps, schema_editor):
    renomear_permissoes(apps, schema_editor, 'tag', 'protuto_tag')


class Migration(migrations.Migration):

    dependencies = [
        ('auth', '0012_alter_user_first_name_max_length'),
        ('contenttypes', '0002_remove_content_type_name'),
        ('estoque', '0004_alter_produto_tag'),
    ]

    operations = [
        migrations.RenameModel(old_name='Protuto_Tag', new_name='Tag'),
        migrations.RunPython(para_frente, para_tras),
    ]
