from django.db.models.signals import post_delete, post_save, pre_save
from django.dispatch import receiver

from .imagens import apagar_depois_do_commit
from .models import Produto


@receiver(pre_save, sender=Produto)
def guardar_imagem_anterior(sender, instance, **kwargs):
    instance._imagem_anterior = None
    if instance.pk:
        instance._imagem_anterior = (
            Produto.objects.filter(pk=instance.pk).values_list('imagem', flat=True).first()
        )


@receiver(post_save, sender=Produto)
def apagar_imagem_trocada(sender, instance, **kwargs):
    anterior = getattr(instance, '_imagem_anterior', None)
    if anterior and anterior != (instance.imagem.name or None):
        apagar_depois_do_commit(anterior)


@receiver(post_delete, sender=Produto)
def apagar_imagem_do_produto_excluido(sender, instance, **kwargs):
    apagar_depois_do_commit(instance.imagem.name)
