
from django.urls import path

# Tentamos usar as views do app inquilinos (se existirem). Caso não existam,
# fazemos fallback para placeholders em dashboard.views (sem criar include recursivo).
try:
    from . import views as _v
except Exception:
    _v = None

try:
    from dashboard import views as _dv
except Exception:
    _dv = None

def _pick(name):
    if _v and hasattr(_v, name):
        return getattr(_v, name)
    if _dv and hasattr(_dv, name):
        return getattr(_dv, name)
    # fallback ultra-simples para evitar falhas de import
    from django.http import HttpResponse
    def _fallback(*args, **kwargs):
        return HttpResponse(f"Rota '{name}' em construção.")
    return _fallback

lista_inquilinos    = _pick('lista_inquilinos')
detalhes_inquilino  = _pick('detalhes_inquilino')
adicionar_inquilino = _pick('adicionar_inquilino')
editar_inquilino    = _pick('editar_inquilino')
excluir_inquilino   = _pick('excluir_inquilino')

app_name = 'inquilinos'

urlpatterns = [
    path('', lista_inquilinos, name='lista_inquilinos'),
    path('lista/', lista_inquilinos, name='lista_inquilinos'),  # alias p/ links antigos
    path('novo/', adicionar_inquilino, name='adicionar_inquilino'),
    path('<int:inquilino_id>/', detalhes_inquilino, name='detalhes_inquilino'),
    path('<int:inquilino_id>/editar/', editar_inquilino, name='editar_inquilino'),
    path('<int:inquilino_id>/excluir/', excluir_inquilino, name='excluir_inquilino'),
]