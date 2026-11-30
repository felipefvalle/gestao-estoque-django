"""Limpeza das imagens de produto que ficam sem uso no disco.

Quando a foto de um produto é trocada ou o produto é excluído, o arquivo
antigo é apagado, desde que:
- nenhum outro produto use o mesmo arquivo; e
- não seja uma das imagens dos dados de demonstração (versionadas no git
  e usadas pelo comando popular_demo).
"""
from django.core.files.storage import default_storage
from django.db import transaction

TAMANHO_MAXIMO_MB = 5


def imagens_protegidas():
    from .management.commands.popular_demo import PRODUTOS
    # Mesma ordem de colunas do popular_demo: sku, nome, categoria, preço, custo, imagem, ...
    return {imagem for _, _, _, _, _, imagem, *_ in PRODUTOS if imagem}


def imagens_em_uso():
    from .models import Produto
    return set(Produto.objects.exclude(imagem='').exclude(imagem__isnull=True).values_list('imagem', flat=True))


def apagar_se_sem_uso(nome):
    """Apaga o arquivo se nenhum produto o usa e ele não é imagem de demonstração."""
    if not nome or nome in imagens_protegidas() or nome in imagens_em_uso():
        return False
    if default_storage.exists(nome):
        default_storage.delete(nome)
        return True
    return False


def apagar_depois_do_commit(nome):
    """Só apaga se a transação der certo: um rollback não pode deixar o produto sem a foto."""
    if nome:
        transaction.on_commit(lambda: apagar_se_sem_uso(nome))


def arquivos_sem_uso(pasta='produtos'):
    """Arquivos da pasta de imagens que nenhum produto usa (sem contar os de demonstração)."""
    try:
        _, arquivos = default_storage.listdir(pasta)
    except FileNotFoundError:
        return []
    usados = imagens_em_uso() | imagens_protegidas()
    return sorted(f'{pasta}/{nome}' for nome in arquivos if f'{pasta}/{nome}' not in usados)
