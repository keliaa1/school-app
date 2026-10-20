from django.urls import path

from . import views

app_name = "accounts"

urlpatterns = [
    path("", views.home, name="home"),
    path("register/", views.register, name="register"),
    path("login/", views.PrincipalLoginView.as_view(), name="login"),
    path("logout/", views.PrincipalLogoutView.as_view(), name="logout"),
    path("api/password-strength/", views.password_strength, name="password_strength"),
]
