from django.contrib import admin
from django.urls import path, include
from dashboard.views import login_view  # <-- adicionado

urlpatterns = [
    path('', login_view, name='raiz_para_login'),  # <-- redireciona raiz
    path('login/', login_view, name='login'),
    path('admin/', admin.site.urls),
    path('dashboard/', include('dashboard.urls')),
]
