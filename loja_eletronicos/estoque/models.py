from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator, RegexValidator
from django.db import models

somente_digitos = RegexValidator(r'^\d+$', 'Use apenas números.')


##
# Categoria
##
class Categoria(models.Model):
    identificacao = models.CharField(max_length=100, 
        verbose_name="Identificação", 
        help_text="Informe a identificação da categoria",
        unique=True,
    )
    
    descricao = models.TextField (
        verbose_name="Descrição",
        help_text="Informe a descrição da categoria",
        default="N/A",
    )
    
    def __str__(self):
        return self.identificacao
    
    class Meta:
        verbose_name = "Categoria"
        verbose_name_plural = "Categorias"

##
# Tag
##
class Tag(models.Model):
    identificacao = models.CharField(max_length=100, 
        verbose_name="Identificação", 
        help_text="Informe a identificação da tag",
        unique=True)
    
    descricao = models.TextField (
        verbose_name="Descrição",
        help_text="Informe a descrição da tag",
        default="N/A",
    )
    
    def __str__(self):
        return self.identificacao
    
    class Meta:
        verbose_name = "Tag"
        verbose_name_plural = "Tags"
##
# Fornecedor
##
class Fornecedor(models.Model):
    nome = models.CharField(max_length=150, unique=True, verbose_name="Nome / Razão social")
    cnpj = models.CharField(
        max_length=14, unique=True, null=True, blank=True, verbose_name="CNPJ",
        validators=[somente_digitos, RegexValidator(r'^\d{14}$', 'O CNPJ deve ter 14 dígitos.')],
        help_text="Somente números (14 dígitos)",
    )
    contato = models.CharField(max_length=100, blank=True, verbose_name="Pessoa de contato")
    email = models.EmailField(blank=True, verbose_name="E-mail")
    telefone = models.CharField(max_length=20, blank=True, verbose_name="Telefone")
    observacoes = models.TextField(blank=True, verbose_name="Observações")
    ativo = models.BooleanField(default=True, verbose_name="Ativo")
    data_criacao = models.DateTimeField(auto_now_add=True, verbose_name="Data de criação")

    def save(self, *args, **kwargs):
        # CNPJ vazio vira NULL para não violar a restrição de unicidade.
        self.cnpj = self.cnpj or None
        super().save(*args, **kwargs)

    def __str__(self):
        return self.nome

    class Meta:
        verbose_name = "Fornecedor"
        verbose_name_plural = "Fornecedores"
        ordering = ['nome']


##
# Produto
##
class ProdutoQuerySet(models.QuerySet):
    def em_alerta(self):
        """Produtos com saldo menor ou igual ao estoque mínimo (precisam de reposição)."""
        return self.filter(estoque__lte=models.F('estoque_minimo'))

    def valor_total(self):
        """Soma de saldo × preço de venda, calculada no banco."""
        return self._soma_saldo_vezes('preco')

    def custo_total(self):
        """Soma de saldo × preço de custo: quanto está investido no estoque."""
        return self._soma_saldo_vezes('custo')

    def sem_custo(self):
        return self.filter(custo=0)

    # Fração mínima do valor do estoque (a preço de venda) que precisa ter custo
    # para o total a preço de custo ser destacado. Abaixo disso ele seria enganoso.
    COBERTURA_MINIMA_CUSTO = Decimal('0.9')

    def valores_em_estoque(self):
        """Valores do estoque e se o total a preço de custo é confiável o bastante para destaque.

        cobertura = valor de venda dos produtos COM custo ÷ valor de venda total.
        Mede pelo valor, não pela contagem: um único produto caro sem custo
        deixa o total de custo incompleto mesmo que todos os outros tenham custo.
        """
        venda = self.valor_total()
        venda_com_custo = self.exclude(custo=0)._soma_saldo_vezes('preco')
        cobertura = (Decimal(venda_com_custo) / Decimal(venda)) if venda else Decimal('0')
        return {
            'venda': venda,
            'custo': self.custo_total(),
            'sem_custo': self.sem_custo().count(),
            'cobertura': cobertura,
            'destacar_custo': cobertura >= self.COBERTURA_MINIMA_CUSTO,
        }

    def _soma_saldo_vezes(self, campo):
        total = self.aggregate(
            total=models.Sum(models.F('estoque') * models.F(campo), output_field=models.DecimalField())
        )['total']
        return total or 0


class Produto(models.Model):
    objects = ProdutoQuerySet.as_manager()

    sku = models.CharField(
        max_length=30,
        unique=True,
        verbose_name="SKU",
        help_text="Código interno único do produto (ex.: NOTE-ACER-001)",
    )

    codigo_barras = models.CharField(
        max_length=14,
        unique=True,
        null=True,
        blank=True,
        validators=[somente_digitos, RegexValidator(r'^(\d{8}|\d{12,14})$', 'Código de barras deve ter 8, 12, 13 ou 14 dígitos.')],
        verbose_name="Código de barras",
        help_text="EAN/GTIN (opcional, somente números)",
    )

    nome = models.CharField(
        max_length=100,
        verbose_name="Nome do produto",
        help_text="Nome do produto"
        )
    
    descricao = models.TextField(
        verbose_name="Descrição",
        help_text="Descrição detalhada do produto",
        default="N/A"
        )
    
    preco = models.DecimalField(
        max_digits=10, 
        decimal_places=2, 
        verbose_name="Preço",
        help_text="Preço de venda do produto",
        default=0,
        validators=[MinValueValidator(0)],
    )

    custo = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        verbose_name="Preço de custo",
        help_text="Quanto a loja paga por unidade (deixe 0 se ainda não souber)",
        default=0,
        validators=[MinValueValidator(0)],
    )
    
    estoque = models.PositiveIntegerField(
        default=0, 
        verbose_name="Saldo em estoque",
        help_text="Quantidade em estoque. Alterada apenas por movimentações.",
        editable=False,
    )

    estoque_minimo = models.PositiveIntegerField(
        default=0,
        verbose_name="Estoque mínimo",
        help_text="Abaixo ou igual a este saldo o produto entra em alerta de reposição",
    )

    disponivel = models.BooleanField(        
        default=True, 
        verbose_name="Produto disponível",
        help_text="Indica se o produto está disponível para venda"
    )
    
    imagem = models.ImageField(
        upload_to='produtos/', 
        blank=True, 
        null=True, 
        verbose_name="Imagem",
        help_text="Imagem de exibição do produto"
    )

    # Campos de data
    data_criacao = models.DateTimeField(
        verbose_name="Data de criação",
        auto_now_add=True
    )
    
    data_atualizacao = models.DateTimeField(
        verbose_name="Data de atualização",
        auto_now=True
    )
   

    categoria = models.ForeignKey(
        Categoria,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="produtos",
        verbose_name="Categoria",
    )

    fornecedor = models.ForeignKey(
        Fornecedor,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="produtos",
        verbose_name="Fornecedor principal",
        help_text="Sugerido nas entradas e usado na página de reposição",
    )
    
    tag = models.ManyToManyField(
        Tag,
        related_name="produtos",
        blank=True,
        verbose_name="Tags",
    )
    
    def save(self, *args, **kwargs):
        self.codigo_barras = self.codigo_barras or None
        super().save(*args, **kwargs)

    @property
    def em_alerta(self):
        """True quando o saldo atingiu (ou ficou abaixo de) o estoque mínimo."""
        return self.estoque <= self.estoque_minimo

    @property
    def valor_em_estoque(self):
        """Saldo × preço de venda."""
        return self.estoque * self.preco

    @property
    def custo_em_estoque(self):
        """Saldo × preço de custo."""
        return self.estoque * self.custo

    @property
    def margem(self):
        """Lucro por unidade (venda − custo), ou None sem custo ou sem preço de venda."""
        return self.preco - self.custo if self.custo and self.preco else None

    @property
    def margem_percentual(self):
        """Margem sobre o preço de venda, em %, ou None sem custo ou sem preço."""
        if not self.custo or not self.preco:
            return None
        return (self.preco - self.custo) / self.preco * 100

    @property
    def sugestao_reposicao(self):
        """Quantidade para voltar ao dobro do estoque mínimo (pelo menos 1 unidade)."""
        return max(2 * self.estoque_minimo - self.estoque, 1)

    @property
    def custo_reposicao(self):
        """Custo estimado da quantidade sugerida (None sem preço de custo)."""
        return self.sugestao_reposicao * self.custo if self.custo else None

    def __str__(self):
        return f"{self.nome} ({self.sku})"

    class Meta:
        verbose_name = "Produto"
        verbose_name_plural = "Produtos"
        ordering = ['nome']
        permissions = [
            ('ver_preco_custo', 'Pode ver o preço de custo, a margem e o valor a preço de custo'),
        ]
        constraints = [
            models.CheckConstraint(condition=models.Q(estoque__gte=0), name='produto_estoque_nao_negativo'),
            models.CheckConstraint(condition=models.Q(preco__gte=0), name='produto_preco_nao_negativo'),
            models.CheckConstraint(condition=models.Q(custo__gte=0), name='produto_custo_nao_negativo'),
        ]

##
# Movimentação de estoque (histórico imutável)
##
class Movimentacao(models.Model):
    ENTRADA = 'ENTRADA'
    SAIDA = 'SAIDA'
    AJUSTE = 'AJUSTE'
    TIPOS = [
        (ENTRADA, 'Entrada'),
        (SAIDA, 'Saída'),
        (AJUSTE, 'Ajuste de inventário'),
    ]

    produto = models.ForeignKey(
        Produto, on_delete=models.PROTECT, related_name='movimentacoes', verbose_name="Produto",
    )
    tipo = models.CharField(max_length=10, choices=TIPOS, verbose_name="Tipo")
    quantidade = models.PositiveIntegerField(
        verbose_name="Quantidade",
        help_text="Quantidade movimentada (sempre positiva; o tipo define o sentido)",
    )
    saldo_anterior = models.PositiveIntegerField(verbose_name="Saldo anterior")
    saldo_posterior = models.PositiveIntegerField(verbose_name="Saldo posterior")
    fornecedor = models.ForeignKey(
        Fornecedor, on_delete=models.PROTECT, null=True, blank=True,
        related_name='movimentacoes', verbose_name="Fornecedor",
    )
    custo_unitario = models.DecimalField(
        max_digits=10, decimal_places=2, null=True, blank=True, verbose_name="Custo unitário",
        help_text="Só em entradas: quanto custou cada unidade. Atualiza o custo médio do produto.",
    )
    motivo = models.CharField(max_length=255, blank=True, verbose_name="Motivo / observação")
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='movimentacoes_estoque', verbose_name="Usuário",
    )
    data = models.DateTimeField(auto_now_add=True, verbose_name="Data")

    @property
    def variacao(self):
        """Diferença com sinal: positiva para acréscimo, negativa para baixa."""
        return self.saldo_posterior - self.saldo_anterior

    def __str__(self):
        return f"{self.get_tipo_display()} de {self.quantidade} - {self.produto.nome}"

    class Meta:
        verbose_name = "Movimentação"
        verbose_name_plural = "Movimentações"
        ordering = ['-data', '-id']
        indexes = [models.Index(fields=['produto', '-data'])]
        constraints = [
            models.CheckConstraint(condition=models.Q(quantidade__gt=0), name='movimentacao_quantidade_positiva'),
            models.CheckConstraint(
                condition=models.Q(custo_unitario__isnull=True) | models.Q(custo_unitario__gt=0),
                name='movimentacao_custo_unitario_positivo',
            ),
            models.CheckConstraint(
                condition=models.Q(custo_unitario__isnull=True) | models.Q(tipo='ENTRADA'),
                name='movimentacao_custo_so_em_entrada',
            ),
        ]
