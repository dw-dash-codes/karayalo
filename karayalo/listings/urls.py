from django.urls import path

from . import views

app_name = "listings"

urlpatterns = [
    path("items/", views.results, name="results"),
    path("items/near/", views.set_near, name="set_near"),
    path("items/<uuid:public_id>/", views.detail, name="detail"),
    path("searches/", views.saved_searches, name="saved_searches"),
    path("searches/<int:pk>/delete/", views.delete_saved_search, name="delete_saved_search"),
    path("lend/", views.my_items, name="my_items"),
    path("lend/new/", views.new_item, name="new"),
    path("lend/<uuid:public_id>/details/", views.edit_details, name="details"),
    path("lend/<uuid:public_id>/category/", views.edit_category, name="category"),
    path("lend/<uuid:public_id>/photos/", views.edit_photos, name="photos"),
    path("lend/<uuid:public_id>/dates/", views.edit_dates, name="dates"),
    path("lend/<uuid:public_id>/dates/<int:pk>/", views.unblock_dates, name="unblock_dates"),
    path("lend/<uuid:public_id>/status/", views.change_status, name="status"),
    path("lend/<uuid:public_id>/delete/", views.delete_item, name="delete"),
]
