from django.urls import path

from . import views

app_name = "trust"

urlpatterns = [
    path("rentals/<uuid:public_id>/review/", views.write_review, name="review"),
    path("items/<uuid:public_id>/report/", views.report_listing, name="report_listing"),
    path("people/<uuid:public_id>/report/", views.report_person, name="report_person"),
    path("messages/<int:pk>/report/", views.report_message, name="report_message"),
    path("reviews/<int:pk>/report/", views.report_review, name="report_review"),
    path("account/suspended/", views.suspended, name="suspended"),
    path("moderation/", views.moderation, name="moderation"),
    path("moderation/reports/<int:pk>/", views.report_detail, name="report_detail"),
    path("moderation/people/<uuid:public_id>/", views.person_detail, name="person_detail"),
    path("moderation/people/<uuid:public_id>/approve/", views.approve, name="approve"),
    path("moderation/people/<uuid:public_id>/show/", views.show_again, name="show_again"),
]
