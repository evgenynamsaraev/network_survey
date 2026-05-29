import networkx as nx
import matplotlib

matplotlib.use('Agg')
import matplotlib.pyplot as plt
from io import BytesIO
from django.core.files.base import ContentFile
from django.contrib.auth import get_user_model
from .models import Survey, Question, Answer, SurveyGraph

User = get_user_model()


class GraphBuilder:
    """Класс для построения графа связей на основе ответов"""

    def __init__(self, survey_id):
        self.survey = Survey.objects.get(id=survey_id)
        self.users = {user.id: user for user in self.survey.users.all()}
        self.weights = {}  # Словарь для хранения весов связей (user_from, user_to) -> weight

    def calculate_weights(self):
        """Рассчитывает веса связей на основе всех ответов опросника"""
        # Инициализируем веса
        for user_from in self.users:
            for user_to in self.users:
                if user_from != user_to:
                    self.weights[(int(user_from), int(user_to))] = 0

        # Получаем все ответы на вопросы этого опросника
        answers = Answer.objects.filter(survey=self.survey).select_related('question')

        for answer in answers:
            question = answer.question
            user_from = int(answer.user.id)

            if question.question_type == Question.QuestionType.SINGLE:
                # Одиночный ответ: вес = 1
                if answer.answer_single:
                    user_to = int(answer.answer_single.id)
                    if user_from != user_to:
                        key = (user_from, user_to)
                        if key in self.weights:
                            self.weights[key] += 1
                        else:
                            self.weights[key] = 1

            elif question.question_type == Question.QuestionType.MULTIPLE:
                # Множественный ответ: каждый выбранный пользователь получает вес = 1
                for user_to_obj in answer.answer_multiple.all():
                    user_to = int(user_to_obj.id)
                    if user_from != user_to:
                        key = (user_from, user_to)
                        if key in self.weights:
                            self.weights[key] += 1
                        else:
                            self.weights[key] = 1

            elif question.question_type == Question.QuestionType.PRIORITY:
                # Приоритетный ответ
                if answer.answer_priority and isinstance(answer.answer_priority, dict):
                    max_weight = question.priority_count

                    for position_str, user_to in answer.answer_priority.items():
                        position = int(position_str)
                        # Вес = (max_weight - position + 1) * 2
                        weight = (max_weight - position + 1) * 2
                        user_to_int = int(user_to)
                        if user_from != user_to_int:
                            key = (user_from, user_to_int)
                            if key in self.weights:
                                self.weights[key] += weight
                            else:
                                self.weights[key] = weight

        return self.weights

    def build_graph(self):
        """Строит граф на основе рассчитанных весов"""
        if not self.weights:
            self.calculate_weights()

        G = nx.DiGraph()  # Ориентированный граф

        # Добавляем узлы (пользователей)
        for user_id, user in self.users.items():
            G.add_node(
                int(user_id),
                label=user.username or f"User {user_id}",
                name=user.get_full_name() or user.username
            )

        # Добавляем ребра с весами
        for (user_from, user_to), weight in self.weights.items():
            if weight > 0:  # Добавляем только связи с положительным весом
                G.add_edge(int(user_from), int(user_to), weight=float(weight))

        return G

    def get_graph_stats(self, G):
        """Получает статистику графа"""
        stats = {
            'nodes_count': G.number_of_nodes(),
            'edges_count': G.number_of_edges(),
            'density': nx.density(G),
            'total_weight': sum(self.weights.values()),
            'strongest_connection': None,
            'most_influential_user': None,
            'most_active_user': None,
        }

        if G.number_of_edges() > 0:
            # Самая сильная связь
            try:
                max_edge = max(G.edges(data=True), key=lambda x: x[2].get('weight', 0))
                stats['strongest_connection'] = {
                    'from': max_edge[0],
                    'to': max_edge[1],
                    'weight': max_edge[2].get('weight', 0)
                }
            except:
                pass

            # Самый влиятельный пользователь (наибольший входящий вес)
            try:
                in_weights = {}
                for node in G.nodes():
                    in_weight = sum(data.get('weight', 0) for _, _, data in G.in_edges(node, data=True))
                    in_weights[node] = in_weight
                if in_weights:
                    max_in = max(in_weights.items(), key=lambda x: x[1])
                    stats['most_influential_user'] = {
                        'user_id': max_in[0],
                        'weight': max_in[1]
                    }
            except:
                pass

            # Самый активный пользователь (наибольший исходящий вес)
            try:
                out_weights = {}
                for node in G.nodes():
                    out_weight = sum(data.get('weight', 0) for _, _, data in G.out_edges(node, data=True))
                    out_weights[node] = out_weight
                if out_weights:
                    max_out = max(out_weights.items(), key=lambda x: x[1])
                    stats['most_active_user'] = {
                        'user_id': max_out[0],
                        'weight': max_out[1]
                    }
            except:
                pass

        return stats

    def draw_graph(self, G):
        """Рисует граф и возвращает изображение в виде байтов"""
        plt.figure(figsize=(14, 10))

        # Позиционирование узлов
        pos = nx.spring_layout(G, k=2, iterations=50)

        # Рисуем узлы
        nx.draw_networkx_nodes(G, pos,
                               node_color='lightblue',
                               node_size=2000,
                               alpha=0.9)

        # Рисуем ребра с разной толщиной в зависимости от веса
        edges = list(G.edges(data=True))
        if edges:
            weights = [edge[2].get('weight', 1) for edge in edges]
            max_weight = max(weights) if weights else 1
            min_weight = min(weights) if weights else 1

            for edge in edges:
                weight = edge[2].get('weight', 1)
                if max_weight != min_weight:
                    width = 1 + (weight - min_weight) / (max_weight - min_weight) * 4
                else:
                    width = 2
                nx.draw_networkx_edges(G, pos,
                                       edgelist=[(edge[0], edge[1])],
                                       width=width,
                                       alpha=0.6,
                                       edge_color='gray',
                                       arrows=True,
                                       arrowsize=20,
                                       arrowstyle='->')

        # Рисуем метки
        labels = {node: G.nodes[node].get('label', str(node)) for node in G.nodes()}
        nx.draw_networkx_labels(G, pos, labels, font_size=10, font_weight='bold')

        # Добавляем веса на ребра
        if edges:
            edge_labels = {(edge[0], edge[1]): f"{edge[2].get('weight', 0)}" for edge in edges}
            nx.draw_networkx_edge_labels(G, pos, edge_labels, font_size=8)

        plt.title(f"Граф связей: {self.survey.name}", fontsize=16, fontweight='bold')
        plt.axis('off')
        plt.tight_layout()

        # Сохраняем в байтовый буфер
        buffer = BytesIO()
        plt.savefig(buffer, format='png', dpi=300, bbox_inches='tight')
        plt.close()

        return buffer.getvalue()

    def build_and_save_graph(self):
        """Строит граф и сохраняет его в базу данных"""
        # Строим граф
        G = self.build_graph()
        stats = self.get_graph_stats(G)

        # Рисуем граф
        image_data = self.draw_graph(G)

        # Подготавливаем данные для JSON
        graph_data = {
            'nodes': [],
            'edges': [],
            'stats': stats
        }

        # Добавляем узлы
        for node in G.nodes(data=True):
            graph_data['nodes'].append({
                'id': int(node[0]),
                'label': node[1].get('label', str(node[0])),
                'name': node[1].get('name', str(node[0]))
            })

        # Добавляем ребра
        for edge in G.edges(data=True):
            graph_data['edges'].append({
                'from': int(edge[0]),
                'to': int(edge[1]),
                'weight': edge[2].get('weight', 0)
            })

        # Сохраняем или обновляем запись в БД
        graph_obj, created = SurveyGraph.objects.get_or_create(survey=self.survey)
        graph_obj.graph_data = graph_data
        graph_obj.graph_image.save(
            f'survey_{self.survey.id}_graph.png',
            ContentFile(image_data),
            save=False
        )
        graph_obj.save()

        return graph_obj, stats