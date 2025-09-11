from django.contrib import admin
from django.urls import path, include
from dashboard import views


urlpatterns = [
    path('', views.login_view, name='raiz_para_login'),
    path('login/', views.login_view, name='login'),
    path('admin/', admin.site.urls),
    path('dashboard/', include('dashboard.urls')),
    path('dashboard/gerar-contas-pagar/', views.gerar_contas_pagar_global, name='gerar_contas_pagar_global'),
]
