from django.urls import path

from . import views

app_name = "student"

urlpatterns = [
    path("", views.index, name="index"),
    path("class/", views.my_class, name="my_class"),
]
