def is_exam_ready(exam, questions=None):
    if questions is None:
        questions = list(
            exam.questions.filter(in_paper=True).prefetch_related('options').all()
        )
    else:
        questions = [
            question
            for question in questions
            if question.in_paper
        ]
    if not questions:
        return False

    has_mcq = any(question.q_type == 'mcq' for question in questions)
    has_descriptive = any(question.q_type == 'desc' for question in questions)
    if any(question.q_type not in ('mcq', 'desc') for question in questions):
        return False
    if exam.exam_type == 'mcq' and has_descriptive:
        return False
    if exam.exam_type == 'desc' and has_mcq:
        return False
    if exam.exam_type == 'mix' and not (has_mcq and has_descriptive):
        return False

    # Scores are displayed against Exam.total_marks, so the paper's available
    # marks must match that denominator before students can take the exam.
    if sum(question.marks for question in questions) != exam.total_marks:
        return False

    return all(
        question.q_type != 'mcq'
        or (
            len(question.options.all()) >= 2
            and sum(option.is_correct for option in question.options.all()) == 1
        )
        for question in questions
    )
