import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent

# Carrega variáveis do arquivo .env na raiz do repositório (se existir).
load_dotenv(BASE_DIR.parent / '.env')


# Configurações sensíveis vêm de variáveis de ambiente (veja .env.example).
DEBUG = os.environ.get('DJANGO_DEBUG', 'False').strip().lower() in ('1', 'true', 'yes', 'on')

SECRET_KEY = os.environ.get('DJANGO_SECRET_KEY', '')
if not SECRET_KEY:
    if not DEBUG:
        raise ImproperlyConfigured('Defina a variável de ambiente DJANGO_SECRET_KEY.')
    # Chave apenas para desenvolvimento local; nunca use em produção.
    SECRET_KEY = 'dev-only-insecure-key-nao-use-em-producao'

ALLOWED_HOSTS = [
    h.strip() for h in os.environ.get('DJANGO_ALLOWED_HOSTS', 'localhost,127.0.0.1').split(',') if h.strip()
]

# Application definition

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',

    'django.contrib.humanize',

    # Terceiros
    'widget_tweaks',

    # Apps do projeto
    'contas',
    'estoque',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'config.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / "templates"],  # pasta global
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]


WSGI_APPLICATION = 'config.wsgi.application'


# Database
# https://docs.djangoproject.com/en/6.1/ref/settings/#databases

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': BASE_DIR / 'db.sqlite3',
        'OPTIONS': {
            # IMMEDIATE: cada transação reserva a escrita logo no início, então
            # duas movimentações simultâneas são executadas uma após a outra
            # (o SQLite não suporta SELECT ... FOR UPDATE).
            'transaction_mode': 'IMMEDIATE',
            'timeout': 20,
        },
        # Banco de testes em arquivo (e não em memória) para permitir o teste
        # de concorrência com várias conexões simultâneas.
        'TEST': {'NAME': BASE_DIR / 'test_db.sqlite3'},
    }
}


# Password validation
# https://docs.djangoproject.com/en/6.1/ref/settings/#auth-password-validators

AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]



# Internationalization
# https://docs.djangoproject.com/en/6.1/topics/i18n/

#LANGUAGE_CODE = 'en-us'
#TIME_ZONE = 'UTC'

LANGUAGE_CODE = 'pt-br'
TIME_ZONE = 'America/Sao_Paulo'

USE_I18N = True
USE_TZ = True


# Static files (CSS, JavaScript, Images)
# https://docs.djangoproject.com/en/6.1/howto/static-files/

# Caminho onde o Django vai procurar por arquivos estáticos nas aplicações (aula 10)
STATIC_URL = '/static/'

# Diretórios adicionais onde o Django vai procurar por arquivos estáticos (aula 10)
# Apontamos diretamente para a pasta 'static' na raiz do projeto
STATICFILES_DIRS = [
    BASE_DIR / 'static', # Usando o operador de divisão (/) para unir caminhos
]

# O diretório onde os arquivos estáticos serão coletados para produção (aula 10)
STATIC_ROOT = BASE_DIR / 'staticfiles' # Mais uma vez, usando o operador /

# Configurações de Mídia (também serão atualizadas para pathlib) (aula 10)
MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'

# Default primary key field type
# https://docs.djangoproject.com/en/6.1/ref/settings/#default-auto-field

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# URL para o login
LOGIN_URL = '/contas/login/'

# Após login, para onde o usuário será redirecionado
LOGIN_REDIRECT_URL = '/estoque/'

# Após logout, para onde o usuário será redirecionado
LOGOUT_REDIRECT_URL = '/contas/login/'
