from django.urls import path

from . import views

app_name = "rentals"

urlpatterns = [
    path("items/<uuid:public_id>/request/", views.request_item, name="request"),
    path("rentals/", views.my_rentals, name="list"),
    path("rentals/<uuid:public_id>/", views.detail, name="detail"),
    path("rentals/<uuid:public_id>/approve/", views.approve, name="approve"),
    path("rentals/<uuid:public_id>/decline/", views.decline, name="decline"),
    path("rentals/<uuid:public_id>/cancel/", views.cancel, name="cancel"),
    path("rentals/<uuid:public_id>/handover/", views.step, {"stage": "handover"}, name="handover"),
    path("rentals/<uuid:public_id>/return/", views.step, {"stage": "return"}, name="return"),
    path("rentals/<uuid:public_id>/problem/", views.problem, name="problem"),
    path("rentals/<uuid:public_id>/photos/<int:pk>/", views.photo, name="photo"),
    path("moderation/<uuid:public_id>/", views.moderate, name="moderate"),
]
