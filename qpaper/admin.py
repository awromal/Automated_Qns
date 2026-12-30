from django.contrib import admin

from .models import GeneratedPaper, GeneratedPaperQuestion, OldQuestionPaper, Question


class GeneratedPaperQuestionInline(admin.TabularInline):
    model = GeneratedPaperQuestion
    extra = 0
    fields = ("section_name", "question_order", "marks", "question")


@admin.register(OldQuestionPaper)
class OldQuestionPaperAdmin(admin.ModelAdmin):
    list_display = ("subject", "exam_year", "uploaded_by", "uploaded_at")
    list_filter = ("subject", "exam_year")
    search_fields = ("subject__code", "subject__name", "notes")


@admin.register(Question)
class QuestionAdmin(admin.ModelAdmin):
    list_display = ("subject", "unit_number", "marks", "difficulty", "frequency_count", "is_similar_flag")
    list_filter = ("subject", "difficulty", "marks", "is_similar_flag")
    search_fields = ("question_text", "detected_keywords")


@admin.register(GeneratedPaper)
class GeneratedPaperAdmin(admin.ModelAdmin):
    list_display = ("title", "subject", "total_marks", "duration_minutes", "generated_by", "generated_at")
    list_filter = ("subject",)
    search_fields = ("title", "subject__code")
    inlines = [GeneratedPaperQuestionInline]
