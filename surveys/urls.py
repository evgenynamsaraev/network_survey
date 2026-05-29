from django.urls import path
from .views import SurveyDetailView, SubmitAnswersView, SurveyGraphView

app_name = 'surveys'

urlpatterns = [
    path('api/surveys/<int:survey_id>/', SurveyDetailView.as_view(), name='survey-detail'),
    path('api/surveys/submit_answers/', SubmitAnswersView.as_view(), name='submit-answers'),
    path('api/surveys/<int:survey_id>/graph/', SurveyGraphView.as_view(), name='survey-graph'),
]