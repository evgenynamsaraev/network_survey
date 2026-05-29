from rest_framework import serializers
from django.contrib.auth import get_user_model
from django.db import transaction

from .models import Survey, Question, Answer

User = get_user_model()


class UserBasicSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ['id', 'username', 'email', 'uuid']


class QuestionSerializer(serializers.ModelSerializer):
    question_type_display = serializers.CharField(source='get_question_type_display', read_only=True)

    class Meta:
        model = Question
        fields = [
            'id',
            'text',
            'question_type',
            'question_type_display',
            'priority_count',
            'created_at'
        ]


class SurveyDetailSerializer(serializers.ModelSerializer):
    questions = QuestionSerializer(many=True, read_only=True)
    users_ids = serializers.SerializerMethodField()
    user_has_access = serializers.SerializerMethodField()

    class Meta:
        model = Survey
        fields = [
            'id',
            'name',
            'questions',
            'users_ids',
            'user_has_access',
            'created_at',
        ]

    def get_users_ids(self, obj):
        return list(obj.users.values_list('id', flat=True))

    def get_user_has_access(self, obj):
        request = self.context.get('request')
        if not request:
            return False

        user_uuid = request.query_params.get('uuid')
        if not user_uuid:
            return False

        try:
            user = User.objects.get(uuid=user_uuid)
            return obj.users.filter(id=user.id).exists()
        except User.DoesNotExist:
            return False


# Сериализатор для одного ответа
class SingleAnswerSerializer(serializers.Serializer):
    question_id = serializers.IntegerField()
    answer = serializers.JSONField()  # Для разных типов будет разная структура

    def validate_question_id(self, value):
        try:
            question = Question.objects.get(id=value)
            return value
        except Question.DoesNotExist:
            raise serializers.ValidationError(f"Question with id {value} does not exist")


# Сериализатор для всего запроса ответов
class SubmitAnswersSerializer(serializers.Serializer):
    survey_id = serializers.IntegerField()
    user_uuid = serializers.CharField()
    answers = serializers.ListField(
        child=SingleAnswerSerializer(),
        min_length=1
    )

    def validate_survey_id(self, value):
        try:
            survey = Survey.objects.get(id=value)
            return value
        except Survey.DoesNotExist:
            raise serializers.ValidationError(f"Survey with id {value} does not exist")

    def validate_user_uuid(self, value):
        try:
            user = User.objects.get(uuid=value)
            return value
        except User.DoesNotExist:
            raise serializers.ValidationError(f"User with uuid {value} does not exist")

    def validate(self, data):
        survey = Survey.objects.get(id=data['survey_id'])
        user = User.objects.get(uuid=data['user_uuid'])

        # Проверяем, принадлежит ли пользователь опроснику
        if not survey.users.filter(id=user.id).exists():
            raise serializers.ValidationError(
                f"User with uuid {data['user_uuid']} does not have access to survey {data['survey_id']}"
            )

        # Сохраняем объекты для использования в create
        self.context['survey'] = survey
        self.context['user'] = user

        # Валидируем каждый ответ
        survey_users_ids = set(survey.users.values_list('id', flat=True))

        for answer_data in data['answers']:
            question_id = answer_data['question_id']
            answer_value = answer_data['answer']

            try:
                question = Question.objects.get(id=question_id, survey=survey)
            except Question.DoesNotExist:
                raise serializers.ValidationError(
                    f"Question {question_id} does not belong to survey {survey.id}"
                )

            # Валидация в зависимости от типа вопроса
            if question.question_type == Question.QuestionType.SINGLE:
                if not isinstance(answer_value, int):
                    raise serializers.ValidationError(
                        f"For single choice question {question_id}, answer must be user ID (int)"
                    )
                if answer_value not in survey_users_ids:
                    raise serializers.ValidationError(
                        f"User {answer_value} is not in survey {survey.id}"
                    )
                # ЗАПРЕТ НА СЕБЯ
                if answer_value == user.id:
                    raise serializers.ValidationError(
                        f"For question {question_id}, user cannot select themselves"
                    )

            elif question.question_type == Question.QuestionType.MULTIPLE:
                if not isinstance(answer_value, list):
                    raise serializers.ValidationError(
                        f"For multiple choice question {question_id}, answer must be list of user IDs"
                    )
                if not answer_value:
                    raise serializers.ValidationError(
                        f"For multiple choice question {question_id}, at least one user must be selected"
                    )
                for user_id in answer_value:
                    if user_id not in survey_users_ids:
                        raise serializers.ValidationError(
                            f"User {user_id} is not in survey {survey.id}"
                        )
                    # ЗАПРЕТ НА СЕБЯ
                    if user_id == user.id:
                        raise serializers.ValidationError(
                            f"For question {question_id}, user cannot select themselves"
                        )

            elif question.question_type == Question.QuestionType.PRIORITY:
                if not isinstance(answer_value, dict):
                    raise serializers.ValidationError(
                        f"For priority question {question_id}, answer must be JSON object with priority positions"
                    )

                if len(answer_value) != question.priority_count:
                    raise serializers.ValidationError(
                        f"For priority question {question_id}, expected {question.priority_count} users, got {len(answer_value)}"
                    )

                expected_keys = set(str(i) for i in range(1, question.priority_count + 1))
                actual_keys = set(answer_value.keys())
                if actual_keys != expected_keys:
                    raise serializers.ValidationError(
                        f"For priority question {question_id}, keys must be from 1 to {question.priority_count}, got {sorted(actual_keys)}"
                    )

                priority_users_ids = []
                for i in range(1, question.priority_count + 1):
                    user_id = answer_value.get(str(i))
                    if not isinstance(user_id, int):
                        raise serializers.ValidationError(
                            f"For priority question {question_id}, position {i} must be user ID (int)"
                        )
                    if user_id not in survey_users_ids:
                        raise serializers.ValidationError(
                            f"User {user_id} is not in survey {survey.id}"
                        )
                    # ЗАПРЕТ НА СЕБЯ
                    if user_id == user.id:
                        raise serializers.ValidationError(
                            f"For question {question_id}, user cannot select themselves"
                        )
                    if user_id in priority_users_ids:
                        raise serializers.ValidationError(
                            f"For priority question {question_id}, user {user_id} appears multiple times"
                        )
                    priority_users_ids.append(user_id)

            # Сохраняем вопрос в контекст для использования в create
            if 'questions' not in self.context:
                self.context['questions'] = {}
            self.context['questions'][question_id] = question

        return data

    @transaction.atomic
    def create(self, validated_data):
        survey = self.context['survey']
        user = self.context['user']
        questions_map = self.context['questions']

        created_answers = []

        for answer_data in validated_data['answers']:
            question_id = answer_data['question_id']
            question = questions_map[question_id]
            answer_value = answer_data['answer']

            # Удаляем старый ответ если есть
            Answer.objects.filter(user=user, survey=survey, question=question).delete()

            # Для MULTIPLE вопроса создаем ответ с пустым answer_multiple, сохраняем, потом добавляем связи
            if question.question_type == Question.QuestionType.MULTIPLE:
                # Сначала создаем ответ без связей
                answer = Answer(
                    user=user,
                    survey=survey,
                    question=question,
                    answer_single=None,
                    answer_priority=None
                )
                answer.save()  # Сохраняем чтобы получить ID
                # Теперь добавляем связи ManyToMany
                answer.answer_multiple.set(answer_value)
            else:
                # Для SINGLE и PRIORITY создаем сразу с данными
                answer = Answer(
                    user=user,
                    survey=survey,
                    question=question
                )
                if question.question_type == Question.QuestionType.SINGLE:
                    answer.answer_single_id = answer_value
                    answer.answer_priority = None
                elif question.question_type == Question.QuestionType.PRIORITY:
                    answer.answer_priority = answer_value
                    answer.answer_single = None
                answer.save()

            created_answers.append(answer)

        return created_answers