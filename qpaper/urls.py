from django.urls import path

from . import views

app_name = "qpaper"

urlpatterns = [
    path("bank/", views.question_bank_view, name="bank"),
    path("upload/", views.upload_old_paper_view, name="upload_paper"),
    path("upload/review/", views.review_extracted_view, name="review_extracted"),
    path("upload/<int:pk>/delete/", views.delete_old_paper_view, name="delete_old_paper"),
    path("questions/add/", views.question_create_view, name="question_add"),
    path("questions/<int:pk>/edit/", views.question_edit_view, name="question_edit"),
    path("questions/<int:pk>/delete/", views.question_delete_view, name="question_delete"),
    path("questions/<int:pk>/increment/", views.increment_question_frequency_view, name="question_increment"),
    path("analytics/", views.analytics_view, name="analytics"),
    path("templates/", views.template_list_view, name="template_list"),
    path("templates/add/", views.template_create_view, name="template_add"),
    path("templates/<int:pk>/edit/", views.template_edit_view, name="template_edit"),
    path("templates/<int:pk>/delete/", views.template_delete_view, name="template_delete"),
    path("generate/", views.generate_paper_view, name="generate_paper"),
    path("papers/", views.paper_list_view, name="paper_list"),
    path("papers/<int:pk>/", views.paper_preview_view, name="paper_preview"),
    path("papers/<int:pk>/regenerate/", views.paper_regenerate_view, name="paper_regenerate"),
    path("papers/<int:pk>/pdf/", views.paper_download_pdf_view, name="paper_pdf"),
    path("papers/<int:pk>/delete/", views.paper_delete_view, name="paper_delete"),
]
