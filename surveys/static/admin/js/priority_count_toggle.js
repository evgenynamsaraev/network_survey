document.addEventListener('DOMContentLoaded', function() {
    const questionTypeField = document.querySelector('#id_question_type');
    const priorityCountField = document.querySelector('.field-priority_count');

    function togglePriorityCountField() {
        if (!priorityCountField) return;

        const selectedType = questionTypeField ? questionTypeField.value : '';

        if (selectedType === 'priority') {
            priorityCountField.style.display = '';
            const priorityCountInput = document.querySelector('#id_priority_count');
            if (priorityCountInput) {
                priorityCountInput.required = true;
                const label = document.querySelector('label[for="id_priority_count"]');
                if (label && !label.querySelector('.asterisk')) {
                    label.innerHTML += '<span class="asterisk" style="color: red;"> *</span>';
                }
            }
        } else {
            priorityCountField.style.display = 'none';
            const priorityCountInput = document.querySelector('#id_priority_count');
            if (priorityCountInput) {
                priorityCountInput.required = false;
                if (selectedType !== 'priority') {
                    priorityCountInput.value = '';
                }
            }
        }
    }

    if (questionTypeField) {
        questionTypeField.addEventListener('change', togglePriorityCountField);
        togglePriorityCountField();
    }

    // Для формы ответов - показываем соответствующие поля в зависимости от типа вопроса
    const questionSelect = document.querySelector('#id_question');
    if (questionSelect) {
        function toggleAnswerFields() {
            // Здесь можно динамически менять поля ответов
            console.log('Question changed, update answer fields');
        }
        questionSelect.addEventListener('change', toggleAnswerFields);
    }
});