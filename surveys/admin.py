from django.contrib import admin
from django import forms
from django.contrib import messages
from django.shortcuts import redirect
from django.urls import path
from django.urls import reverse
from django.utils.safestring import mark_safe
from django.contrib.auth import get_user_model

from .models import Survey, Question, Answer, SurveyGraph
from .graph_builder import GraphBuilder

User = get_user_model()


class SurveyForm(forms.ModelForm):
    class Meta:
        model = Survey
        fields = '__all__'
        widgets = {
            'users': admin.widgets.FilteredSelectMultiple('Пользователи', False),
        }


@admin.register(Survey)
class SurveyAdmin(admin.ModelAdmin):
    form = SurveyForm
    list_display = ['id', 'name', 'created_at', 'users_count', 'questions_count', 'answers_count', 'has_graph',
                    'graph_preview']
    list_filter = ['created_at']
    search_fields = ['name']
    filter_horizontal = ['users']

    def users_count(self, obj):
        return obj.users.count()

    users_count.short_description = 'Кол-во пользователей'

    def questions_count(self, obj):
        return obj.questions.count()

    questions_count.short_description = 'Кол-во вопросов'

    def answers_count(self, obj):
        return obj.answers.count()

    answers_count.short_description = 'Кол-во ответов'

    def has_graph(self, obj):
        return hasattr(obj, 'graph') and bool(obj.graph.graph_image)

    has_graph.boolean = True
    has_graph.short_description = 'Граф построен'

    def graph_preview(self, obj):
        if hasattr(obj, 'graph') and obj.graph.graph_image:
            return mark_safe(
                f'<a href="{obj.graph.graph_image.url}" target="_blank"><img src="{obj.graph.graph_image.url}" width="80" height="80" style="object-fit: cover;" /></a>')
        return '-'

    graph_preview.short_description = 'Превью графа'

    def get_urls(self):
        urls = super().get_urls()
        custom_urls = [
            path('<path:object_id>/build-graph/', self.admin_site.admin_view(self.build_graph_view),
                 name='surveys_survey_build_graph'),
        ]
        return custom_urls + urls

    def build_graph_view(self, request, object_id):
        try:
            survey = self.get_object(request, object_id)
            if not survey:
                messages.error(request, f'Опросник с id {object_id} не найден')
                return redirect('admin:surveys_survey_changelist')

            builder = GraphBuilder(survey.id)
            graph_obj, stats = builder.build_and_save_graph()

            messages.success(request, f'Граф для опросника "{graph_obj.survey.name}" успешно построен!')
            messages.info(request,
                          f'Статистика: {stats["nodes_count"]} узлов, {stats["edges_count"]} связей, общий вес: {stats["total_weight"]}')

        except Exception as e:
            messages.error(request, f'Ошибка при построении графа: {str(e)}')

        return redirect('admin:surveys_survey_changelist')

    def build_graph_action(self, request, queryset):
        for survey in queryset:
            try:
                builder = GraphBuilder(survey.id)
                graph_obj, stats = builder.build_and_save_graph()
                self.message_user(request,
                                  f'Граф для "{survey.name}" построен: {stats["nodes_count"]} узлов, {stats["edges_count"]} ребер')
            except Exception as e:
                self.message_user(request, f'Ошибка для "{survey.name}": {str(e)}', level='ERROR')

    build_graph_action.short_description = 'Построить граф для выбранных опросников'
    actions = ['build_graph_action']

    def change_view(self, request, object_id, form_url='', extra_context=None):
        extra_context = extra_context or {}
        extra_context['show_build_graph_button'] = True
        extra_context['survey_id'] = object_id
        return super().change_view(request, object_id, form_url, extra_context=extra_context)


class QuestionForm(forms.ModelForm):
    class Meta:
        model = Question
        fields = '__all__'
        widgets = {
            'priority_count': forms.NumberInput(attrs={'min': 1}),
        }

    def clean(self):
        cleaned_data = super().clean()
        question_type = cleaned_data.get('question_type')
        priority_count = cleaned_data.get('priority_count')
        survey = cleaned_data.get('survey')

        if question_type == Question.QuestionType.PRIORITY:
            if not priority_count:
                self.add_error('priority_count',
                               'Для вопроса типа "Приоритеты" обязательно указать количество пользователей.')
            elif priority_count < 1:
                self.add_error('priority_count', 'Количество пользователей должно быть не менее 1.')
            elif survey and priority_count > survey.users.count():
                self.add_error('priority_count',
                               f'Количество пользователей для приоритетов ({priority_count}) не может превышать общее количество пользователей в опроснике ({survey.users.count()}).')
        else:
            if priority_count:
                self.add_error('priority_count',
                               f'Поле "Количество пользователей для приоритетов" заполняется только для вопроса типа "Приоритеты". Текущий тип вопроса: {dict(Question.QuestionType.choices).get(question_type)}')


@admin.register(Question)
class QuestionAdmin(admin.ModelAdmin):
    form = QuestionForm
    list_display = ['id', 'survey_link', 'text_short', 'question_type', 'priority_count_display', 'created_at',
                    'answers_count']
    list_filter = ['survey', 'question_type', 'created_at']  # survey уже есть
    search_fields = ['text', 'survey__name']  # поиск по тексту вопроса и названию опросника
    fieldsets = (
        ('Основная информация', {
            'fields': ('survey', 'text', 'question_type')
        }),
        ('Настройки для приоритетов', {
            'fields': ('priority_count',),
            'classes': ('collapse',),
            'description': 'Заполняется только для вопроса типа "Приоритеты"'
        }),
    )
    autocomplete_fields = ['survey']  # удобный поиск по опросникам

    def survey_link(self, obj):
        url = reverse('admin:surveys_survey_change', args=[obj.survey.id])
        return mark_safe(f'<a href="{url}">{obj.survey.name}</a>')

    survey_link.short_description = 'Опросник'

    def text_short(self, obj):
        return obj.text[:50] + '...' if len(obj.text) > 50 else obj.text

    text_short.short_description = 'Вопрос'

    def priority_count_display(self, obj):
        if obj.question_type == Question.QuestionType.PRIORITY:
            return obj.priority_count
        return '-'

    priority_count_display.short_description = 'Кол-во пользователей (приоритеты)'

    def answers_count(self, obj):
        return obj.answers.count()

    answers_count.short_description = 'Кол-во ответов'

    class Media:
        js = ('admin/js/priority_count_toggle.js',)


class AnswerForm(forms.ModelForm):
    class Meta:
        model = Answer
        fields = '__all__'

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Делаем все поля только для чтения
        for field in self.fields:
            self.fields[field].disabled = True
            self.fields[field].widget.attrs['readonly'] = True


@admin.register(Answer)
class AnswerAdmin(admin.ModelAdmin):
    form = AnswerForm
    list_display = ['id', 'user', 'survey_link', 'question_link', 'answer_preview', 'created_at']
    list_filter = ['survey', 'question', 'created_at']  # survey уже есть
    search_fields = ['user__username', 'user__email', 'question__text', 'survey__name']  # добавил поиск по опроснику
    raw_id_fields = ['user', 'answer_single']
    filter_horizontal = ['answer_multiple']
    autocomplete_fields = ['survey', 'question']  # удобный поиск по опросникам и вопросам

    # Запрещаем добавление и изменение
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    # Скрываем кнопки добавления и изменения
    def get_actions(self, request):
        actions = super().get_actions(request)
        if 'delete_selected' in actions:
            del actions['delete_selected']
        return actions

    def get_readonly_fields(self, request, obj=None):
        return [f.name for f in self.model._meta.fields] + ['answer_multiple']

    def change_view(self, request, object_id, form_url='', extra_context=None):
        extra_context = extra_context or {}
        extra_context['show_save'] = False
        extra_context['show_save_and_continue'] = False
        extra_context['show_save_and_add_another'] = False
        extra_context['show_delete'] = False
        return super().change_view(request, object_id, form_url, extra_context=extra_context)

    def changelist_view(self, request, extra_context=None):
        extra_context = extra_context or {}
        extra_context['show_add_button'] = False
        return super().changelist_view(request, extra_context=extra_context)

    def survey_link(self, obj):
        url = reverse('admin:surveys_survey_change', args=[obj.survey.id])
        return mark_safe(f'<a href="{url}">{obj.survey.name}</a>')

    survey_link.short_description = 'Опросник'

    def question_link(self, obj):
        url = reverse('admin:surveys_question_change', args=[obj.question.id])
        return mark_safe(f'<a href="{url}">{obj.question.text[:50]}</a>')

    question_link.short_description = 'Вопрос'

    def answer_preview(self, obj):
        q_type = obj.question.question_type if obj.question_id else None

        if q_type == Question.QuestionType.SINGLE:
            return str(obj.answer_single) if obj.answer_single else '-'
        elif q_type == Question.QuestionType.MULTIPLE:
            users = obj.answer_multiple.all()
            return ', '.join([str(u) for u in users][:3]) + ('...' if len(users) > 3 else '')
        elif q_type == Question.QuestionType.PRIORITY:
            if obj.answer_priority:
                users = User.objects.filter(id__in=obj.answer_priority)
                ordered_users = []
                for uid in obj.answer_priority:
                    user = next((u for u in users if u.id == uid), None)
                    if user:
                        ordered_users.append(str(user))
                return ' > '.join(ordered_users) if ordered_users else str(obj.answer_priority)
            return '-'
        return '-'

    answer_preview.short_description = 'Ответ'


@admin.register(SurveyGraph)
class SurveyGraphAdmin(admin.ModelAdmin):
    list_display = ['survey', 'created_at', 'updated_at', 'has_graph', 'image_preview']
    list_filter = ['created_at', 'survey']
    readonly_fields = ['survey', 'image_preview_large', 'graph_data_display', 'stats_display']

    def has_graph(self, obj):
        return bool(obj.graph_image)

    has_graph.boolean = True
    has_graph.short_description = 'Граф'

    def image_preview(self, obj):
        if obj.graph_image:
            return mark_safe(
                f'<a href="{obj.graph_image.url}" target="_blank"><img src="{obj.graph_image.url}" width="100" height="100" style="object-fit: cover;" /></a>')
        return 'Нет изображения'

    image_preview.short_description = 'Превью'

    def image_preview_large(self, obj):
        if obj.graph_image:
            return mark_safe(
                f'<a href="{obj.graph_image.url}" target="_blank"><img src="{obj.graph_image.url}" width="600" style="max-width: 100%; border: 1px solid #ccc;" /></a>')
        return 'Нет изображения'

    image_preview_large.short_description = 'Изображение графа'

    def graph_data_display(self, obj):
        if obj.graph_data and 'stats' in obj.graph_data:
            return mark_safe(f'<pre style="max-height: 400px; overflow: auto;">{str(obj.graph_data)[:2000]}...</pre>')
        return 'Нет данных'

    graph_data_display.short_description = 'Данные графа (JSON)'

    def stats_display(self, obj):
        if obj.graph_data and 'stats' in obj.graph_data:
            stats = obj.graph_data['stats']
            return mark_safe(f"""
                <ul style="list-style: none; padding-left: 0;">
                    <li><strong>Узлов:</strong> {stats.get('nodes_count', 0)}</li>
                    <li><strong>Связей:</strong> {stats.get('edges_count', 0)}</li>
                    <li><strong>Плотность:</strong> {stats.get('density', 0):.3f}</li>
                    <li><strong>Общий вес:</strong> {stats.get('total_weight', 0)}</li>
                </ul>
            """)
        return 'Нет данных'

    stats_display.short_description = 'Статистика'

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False