# gestao_patrimonial/urls.py  (PROJETO)
# gestao_patrimonial/urls.py  (PROJETO)
from dashboard.views import login_view
from django.contrib import admin
from django.urls import path, include
from django.views.generic import RedirectView

urlpatterns = [
    path('admin/', admin.site.urls),
    path('login/', login_view, name='login'),
    path('', RedirectView.as_view(url='/dashboard/', permanent=False)),
    path('dashboard/', include('dashboard.urls')),
]