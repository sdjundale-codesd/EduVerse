from django.db import migrations


def backfill_mcq_results(apps, schema_editor):
    ExamAttempt = apps.get_model('testing', 'ExamAttempt')
    StudentAnswer = apps.get_model('testing', 'StudentAnswer')
    Question = apps.get_model('exams', 'Question')
    Option = apps.get_model('exams', 'Option')
    database = schema_editor.connection.alias

    for attempt in ExamAttempt.objects.using(database).filter(is_submitted=True).iterator():
        score = 0
        questions = Question.objects.using(database).filter(exam_id=attempt.exam_id)
        has_descriptive = False
        for question in questions.iterator():
            answer = StudentAnswer.objects.using(database).filter(
                attempt_id=attempt.pk,
                question_id=question.pk,
            ).first()
            if question.q_type != 'mcq':
                has_descriptive = True
                continue

            correct_option = Option.objects.using(database).filter(
                question_id=question.pk,
                is_correct=True,
            ).first()
            is_correct = bool(
                answer
                and answer.selected_option_id
                and correct_option
                and answer.selected_option_id == correct_option.pk
            )
            marks = question.marks if is_correct else 0
            score += marks
            if answer is None:
                answer = StudentAnswer(
                    attempt_id=attempt.pk,
                    question_id=question.pk,
                )
            answer.is_correct = is_correct
            answer.awarded_marks = marks
            answer.correct_answer_text = correct_option.text if correct_option else ''
            answer.save(using=database)

        attempt.score = score
        attempt.is_graded = not has_descriptive
        attempt.save(using=database, update_fields=('score', 'is_graded'))


class Migration(migrations.Migration):

    dependencies = [
        ('exams', '0003_exam_delivery_mode_exam_max_attempts_and_more'),
        ('testing', '0004_studentanswer_correct_answer_text_and_more'),
    ]

    operations = [
        migrations.RunPython(backfill_mcq_results, migrations.RunPython.noop),
    ]
