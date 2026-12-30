from django.urls import path

from . import views

app_name = "accounts"

urlpatterns = [
    path("account/", views.account_home, name="home"),
    path("account/profile/", views.edit_profile, name="edit_profile"),
    path("account/emails/", views.email_choices, name="emails"),
    path("account/blocked/", views.blocked, name="blocked"),
    path("account/data/", views.download_data, name="data"),
    path("account/delete/", views.delete_account, name="delete"),
    path("account/keep/", views.keep_account, name="keep"),
    path("people/<uuid:public_id>/", views.profile, name="profile"),
    path("people/<uuid:public_id>/block/", views.block, name="block"),
    path("people/<uuid:public_id>/unblock/", views.unblock, name="unblock"),
]
