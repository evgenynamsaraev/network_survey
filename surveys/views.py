from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from django.contrib.auth import get_user_model
from django.shortcuts import get_object_or_404
from drf_yasg.utils import swagger_auto_schema
from drf_yasg import openapi

from .models import Survey, SurveyGraph
from .serializers import SurveyDetailSerializer, SubmitAnswersSerializer

User = get_user_model()


class SurveyDetailView(APIView):
    """
    Эндпоинт для получения опросника по id и проверки доступа пользователя
    GET /api/surveys/<survey_id>/?uuid=<user_uuid>
    """

    @swagger_auto_schema(
        manual_parameters=[
            openapi.Parameter(
                'survey_id',
                openapi.IN_PATH,
                description="ID опросника",
                type=openapi.TYPE_INTEGER,
                required=True
            ),
            openapi.Parameter(
                'uuid',
                openapi.IN_QUERY,
                description="UUID пользователя",
                type=openapi.TYPE_STRING,
                required=True
            ),
        ],
        responses={
            200: openapi.Response(
                description="Успешный ответ",
                schema=SurveyDetailSerializer
            ),
            400: 'Отсутствует параметр uuid',
            403: 'Пользователь не имеет доступа к опроснику',
            404: 'Пользователь или опросник не найдены'
        },
        tags=['Опросники']
    )
    def get(self, request, survey_id):
        user_uuid = request.query_params.get('uuid')

        if not user_uuid:
            return Response(
                {'error': 'Parameter "uuid" is required'},
                status=status.HTTP_400_BAD_REQUEST
            )

        try:
            user = User.objects.get(uuid=user_uuid)
        except User.DoesNotExist:
            return Response(
                {'error': f'User with uuid "{user_uuid}" not found'},
                status=status.HTTP_404_NOT_FOUND
            )

        survey = get_object_or_404(Survey, id=survey_id)

        if not survey.users.filter(id=user.id).exists():
            return Response(
                {'error': f'User with uuid "{user_uuid}" does not have access to this survey'},
                status=status.HTTP_403_FORBIDDEN
            )

        serializer = SurveyDetailSerializer(
            survey,
            context={'request': request}
        )

        return Response(serializer.data)


class SubmitAnswersView(APIView):
    """
    Эндпоинт для сохранения ответов пользователя
    POST /api/surveys/submit_answers/
    """

    @swagger_auto_schema(
        request_body=SubmitAnswersSerializer,
        responses={
            201: openapi.Response(
                description="Ответы успешно сохранены",
                examples={
                    "application/json": {
                        "status": "success",
                        "message": "3 answers saved successfully",
                        "answers_count": 3
                    }
                }
            ),
            400: 'Ошибка валидации',
            403: 'Нет доступа',
            404: 'Опросник или пользователь не найден'
        },
        tags=['Ответы']
    )
    def post(self, request):
        serializer = SubmitAnswersSerializer(data=request.data)

        if serializer.is_valid():
            answers = serializer.save()
            return Response({
                'status': 'success',
                'message': f'{len(answers)} answers saved successfully',
                'answers_count': len(answers)
            }, status=status.HTTP_201_CREATED)

        return Response({
            'status': 'error',
            'errors': serializer.errors
        }, status=status.HTTP_400_BAD_REQUEST)


class SurveyGraphView(APIView):
    """
    Эндпоинт для получения данных графа опросника
    GET /api/surveys/<survey_id>/graph/
    """

    @swagger_auto_schema(
        manual_parameters=[
            openapi.Parameter(
                'survey_id',
                openapi.IN_PATH,
                description="ID опросника",
                type=openapi.TYPE_INTEGER,
                required=True
            ),
        ],
        responses={
            200: openapi.Response(
                description="Данные графа",
                examples={
                    "application/json": {
                        "status": "success",
                        "survey_id": 1,
                        "survey_name": "Опросник",
                        "graph_data": {},
                        "image_url": "http://localhost:8000/media/graph.png"
                    }
                }
            ),
            404: 'Опросник или граф не найден'
        },
        tags=['Графы']
    )
    def get(self, request, survey_id):
        survey = get_object_or_404(Survey, id=survey_id)

        # Проверяем, есть ли граф для этого опросника
        try:
            graph_obj = SurveyGraph.objects.get(survey=survey)
        except SurveyGraph.DoesNotExist:
            return Response({
                'status': 'error',
                'message': f'Graph for survey {survey_id} does not exist. Please build it first.'
            }, status=status.HTTP_404_NOT_FOUND)

        # Возвращаем данные графа
        return Response({
            'status': 'success',
            'survey_id': survey.id,
            'survey_name': survey.name,
            'graph_data': graph_obj.graph_data,
            'image_url': request.build_absolute_uri(graph_obj.graph_image.url) if graph_obj.graph_image else None
        })