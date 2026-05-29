from django.db import models
from django.core.exceptions import ValidationError
from django.contrib.auth import get_user_model

User = get_user_model()


class Survey(models.Model):
    """Модель опросника"""
    name = models.CharField('Название', max_length=255)
    users = models.ManyToManyField(
        User,
        verbose_name='Пользователи',
        related_name='surveys',
        help_text='Пользователи, которым относится этот опросник'
    )
    created_at = models.DateTimeField('Дата создания', auto_now_add=True)

    class Meta:
        verbose_name = 'Опросник'
        verbose_name_plural = 'Опросники'
        ordering = ['-created_at']

    def __str__(self):
        return self.name


class Question(models.Model):
    """Модель вопроса"""

    class QuestionType(models.TextChoices):
        SINGLE = 'single', 'Одиночный ответ'
        MULTIPLE = 'multiple', 'Множественный ответ'
        PRIORITY = 'priority', 'Приоритеты'

    survey = models.ForeignKey(
        Survey,
        on_delete=models.CASCADE,
        verbose_name='Опросник',
        related_name='questions'
    )
    text = models.TextField('Текст вопроса')
    question_type = models.CharField(
        'Тип вопроса',
        max_length=10,
        choices=QuestionType.choices,
        default=QuestionType.SINGLE
    )
    priority_count = models.PositiveIntegerField(
        'Количество пользователей для приоритетов',
        blank=True,
        null=True,
        help_text='Обязательно только для типа вопроса "Приоритеты"'
    )
    created_at = models.DateTimeField('Дата создания', auto_now_add=True)

    class Meta:
        verbose_name = 'Вопрос'
        verbose_name_plural = 'Вопросы'
        ordering = ['created_at']

    def clean(self):
        """Валидация на уровне модели"""
        if self.question_type == self.QuestionType.PRIORITY:
            if not self.priority_count:
                raise ValidationError({
                    'priority_count': 'Для вопроса типа "Приоритеты" обязательно указать количество пользователей.'
                })
            if self.priority_count < 1:
                raise ValidationError({
                    'priority_count': 'Количество пользователей должно быть не менее 1.'
                })
            if self.survey_id and self.priority_count > self.survey.users.count():
                raise ValidationError({
                    'priority_count': f'Количество пользователей для приоритетов ({self.priority_count}) не может превышать общее количество пользователей в опроснике ({self.survey.users.count()}).'
                })
        else:
            if self.priority_count:
                raise ValidationError({
                    'priority_count': f'Поле "Количество пользователей для приоритетов" заполняется только для вопроса типа "Приоритеты". Текущий тип вопроса: {self.get_question_type_display()}'
                })

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.survey.name} - {self.text[:50]}"


class Answer(models.Model):
    """Модель ответа пользователя"""
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        verbose_name='Пользователь',
        related_name='answers'
    )
    survey = models.ForeignKey(
        Survey,
        on_delete=models.CASCADE,
        verbose_name='Опросник',
        related_name='answers'
    )
    question = models.ForeignKey(
        Question,
        on_delete=models.CASCADE,
        verbose_name='Вопрос',
        related_name='answers'
    )

    # Для SINGLE и PRIORITY - один пользователь
    answer_single = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        verbose_name='Ответ (одиночный)',
        related_name='single_answers'
    )

    # Для MULTIPLE - множество пользователей
    answer_multiple = models.ManyToManyField(
        User,
        verbose_name='Ответ (множественный)',
        related_name='multiple_answers',
        blank=True
    )

    # Для PRIORITY - упорядоченный список пользователей (храним в JSON)
    answer_priority = models.JSONField(
        'Ответ (приоритеты)',
        blank=True,
        null=True,
        help_text='Список ID пользователей в порядке приоритета'
    )

    created_at = models.DateTimeField('Дата ответа', auto_now_add=True)
    updated_at = models.DateTimeField('Дата обновления', auto_now=True)

    class Meta:
        verbose_name = 'Ответ'
        verbose_name_plural = 'Ответы'
        ordering = ['-created_at']
        unique_together = ['user', 'question']  # Один пользователь - один ответ на вопрос

    def clean(self):
        """Валидация ответа в зависимости от типа вопроса"""
        if not self.question_id:
            return

        q_type = self.question.question_type

        if q_type == self.question.QuestionType.SINGLE:
            if self.answer_single is None:
                raise ValidationError({
                    'answer_single': 'Для вопроса с одиночным ответом необходимо выбрать пользователя.'
                })

        elif q_type == self.question.QuestionType.MULTIPLE:
            # Для нового объекта (еще нет pk) пропускаем проверку
            # Потому что связи ManyToMany добавятся после сохранения
            if self.pk and not self.answer_multiple.exists():
                raise ValidationError({
                    'answer_multiple': 'Для вопроса с множественным ответом необходимо выбрать хотя бы одного пользователя.'
                })

        elif q_type == self.question.QuestionType.PRIORITY:
            if not self.answer_priority:
                raise ValidationError({
                    'answer_priority': 'Для вопроса с приоритетами необходимо указать список пользователей.'
                })

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        try:
            user_str = str(self.user) if self.user else "Unknown"
            question_str = self.question.text[:30] if self.question and self.question.text else "No question"
            date_str = self.created_at.strftime('%Y-%m-%d') if self.created_at else "No date"
            return f"{user_str} - {question_str} - {date_str}"
        except Exception:
            return f"Answer {self.id if self.id else 'new'}"


# Добавь в конец файла models.py

class SurveyGraph(models.Model):
    """Модель для хранения графа связей опросника"""
    survey = models.OneToOneField(
        Survey,
        on_delete=models.CASCADE,
        verbose_name='Опросник',
        related_name='graph'
    )
    graph_image = models.ImageField(
        'Изображение графа',
        upload_to='survey_graphs/',
        blank=True,
        null=True
    )
    graph_data = models.JSONField(
        'Данные графа',
        help_text='JSON с узлами и ребрами графа',
        blank=True,
        null=True
    )
    created_at = models.DateTimeField('Дата создания', auto_now_add=True)
    updated_at = models.DateTimeField('Дата обновления', auto_now=True)

    class Meta:
        verbose_name = 'Граф опросника'
        verbose_name_plural = 'Графы опросников'

    def __str__(self):
        return f"Graph for {self.survey.name}"