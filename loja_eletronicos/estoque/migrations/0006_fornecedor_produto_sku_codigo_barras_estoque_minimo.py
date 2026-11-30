import django.core.validators
from django.db import migrations, models


def gerar_skus(apps, schema_editor):
    """Produtos já cadastrados recebem um SKU provisório (PRD-00001...)."""
    Produto = apps.get_model('estoque', 'Produto')
    for produto in Produto.objects.filter(sku__isnull=True):
        produto.sku = f'PRD-{produto.pk:05d}'
        produto.save(update_fields=['sku'])


def corrigir_precos_negativos(apps, schema_editor):
    """Preços negativos (aceitos pela versão antiga) passam a 0 antes da nova restrição."""
    Produto = apps.get_model('estoque', 'Produto')
    Produto.objects.filter(preco__lt=0).update(preco=0)


class Migration(migrations.Migration):

    dependencies = [
        ('estoque', '0005_rename_protuto_tag_tag'),
    ]

    operations = [
        migrations.CreateModel(
            name='Fornecedor',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('nome', models.CharField(max_length=150, unique=True, verbose_name='Nome / Razão social')),
                ('cnpj', models.CharField(blank=True, help_text='Somente números (14 dígitos)', max_length=14, null=True, unique=True, validators=[django.core.validators.RegexValidator(r'^\d+$', 'Use apenas números.'), django.core.validators.RegexValidator(r'^\d{14}$', 'O CNPJ deve ter 14 dígitos.')], verbose_name='CNPJ')),
                ('contato', models.CharField(blank=True, max_length=100, verbose_name='Pessoa de contato')),
                ('email', models.EmailField(blank=True, max_length=254, verbose_name='E-mail')),
                ('telefone', models.CharField(blank=True, max_length=20, verbose_name='Telefone')),
                ('observacoes', models.TextField(blank=True, verbose_name='Observações')),
                ('ativo', models.BooleanField(default=True, verbose_name='Ativo')),
                ('data_criacao', models.DateTimeField(auto_now_add=True, verbose_name='Data de criação')),
            ],
            options={
                'verbose_name': 'Fornecedor',
                'verbose_name_plural': 'Fornecedores',
                'ordering': ['nome'],
            },
        ),
        # SKU em três passos: cria nulo, preenche os existentes, torna obrigatório e único.
        migrations.AddField(
            model_name='produto',
            name='sku',
            field=models.CharField(max_length=30, null=True),
        ),
        migrations.RunPython(gerar_skus, migrations.RunPython.noop),
        migrations.AlterField(
            model_name='produto',
            name='sku',
            field=models.CharField(help_text='Código interno único do produto (ex.: NOTE-ACER-001)', max_length=30, unique=True, verbose_name='SKU'),
        ),
        migrations.AddField(
            model_name='produto',
            name='codigo_barras',
            field=models.CharField(blank=True, help_text='EAN/GTIN (opcional, somente números)', max_length=14, null=True, unique=True, validators=[django.core.validators.RegexValidator(r'^\d+$', 'Use apenas números.'), django.core.validators.RegexValidator(r'^(\d{8}|\d{12,14})$', 'Código de barras deve ter 8, 12, 13 ou 14 dígitos.')], verbose_name='Código de barras'),
        ),
        migrations.AddField(
            model_name='produto',
            name='estoque_minimo',
            field=models.PositiveIntegerField(default=0, help_text='Abaixo ou igual a este saldo o produto entra em alerta de reposição', verbose_name='Estoque mínimo'),
        ),
        migrations.AlterField(
            model_name='produto',
            name='estoque',
            field=models.PositiveIntegerField(default=0, editable=False, help_text='Quantidade em estoque. Alterada apenas por movimentações.', verbose_name='Saldo em estoque'),
        ),
        migrations.AlterField(
            model_name='produto',
            name='preco',
            field=models.DecimalField(decimal_places=2, default=0, help_text='Preço de venda do produto', max_digits=10, validators=[django.core.validators.MinValueValidator(0)], verbose_name='Preço'),
        ),
        migrations.AlterField(
            model_name='produto',
            name='tag',
            field=models.ManyToManyField(blank=True, related_name='produtos', to='estoque.tag', verbose_name='Tags'),
        ),
        migrations.RunPython(corrigir_precos_negativos, migrations.RunPython.noop),
        migrations.AddConstraint(
            model_name='produto',
            constraint=models.CheckConstraint(condition=models.Q(('estoque__gte', 0)), name='produto_estoque_nao_negativo'),
        ),
        migrations.AddConstraint(
            model_name='produto',
            constraint=models.CheckConstraint(condition=models.Q(('preco__gte', 0)), name='produto_preco_nao_negativo'),
        ),
    ]
