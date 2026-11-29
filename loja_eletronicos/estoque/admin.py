from django.contrib import admin

from .models import Categoria, Tag, Produto

admin.site.register(Categoria)

admin.site.register(Tag)

admin.site.register(Produto)