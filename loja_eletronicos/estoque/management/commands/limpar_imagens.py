"""Lista (ou apaga, com --apagar) imagens de produto que nenhum produto usa.

Uso:  python manage.py limpar_imagens            → só lista
      python manage.py limpar_imagens --apagar   → apaga os arquivos listados
As imagens dos dados de demonstração nunca são apagadas.
"""
from django.core.files.storage import default_storage
from django.core.management.base import BaseCommand

from estoque.imagens import arquivos_sem_uso


class Command(BaseCommand):
    help = 'Lista ou apaga imagens de produto sem uso em media/produtos/.'

    def add_arguments(self, parser):
        parser.add_argument('--apagar', action='store_true', help='Apaga os arquivos em vez de só listar.')

    def handle(self, *args, apagar=False, **options):
        arquivos = arquivos_sem_uso()
        if not arquivos:
            self.stdout.write(self.style.SUCCESS('Nenhuma imagem sem uso.'))
            return
        for nome in arquivos:
            if apagar:
                default_storage.delete(nome)
            self.stdout.write(f'{"apagada" if apagar else "sem uso"}: {nome}')
        if apagar:
            self.stdout.write(self.style.SUCCESS(f'{len(arquivos)} imagem(ns) apagada(s).'))
        else:
            self.stdout.write(f'{len(arquivos)} imagem(ns) sem uso. Rode com --apagar para remover.')
