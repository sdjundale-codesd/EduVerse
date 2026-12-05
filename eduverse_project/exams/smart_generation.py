import json
import os
from dataclasses import dataclass

from google import genai
from google.genai import types


MAX_UPLOAD_BYTES = 8 * 1024 * 1024
MAX_TEXT_LENGTH = 100_000
MAX_GENERATED_QUESTIONS = 20
MAX_OPTION_LENGTH = 200


class QuestionImportError(Exception):
    pass


@dataclass(frozen=True)
class ParsedQuestion:
    text: str
    q_type: str
    options: dict[str, str]
    correct_option: str | None
    source_type: str
    marks: int = 1


def generate_questions(
    exam_type: str,
    source_type: str,
    question_count: int,
    source_text: str = '',
    file_content: bytes | None = None,
    mime_type: str = '',
) -> list[ParsedQuestion]:
    if source_type not in {'text', 'pdf', 'image'}:
        raise QuestionImportError('Choose a supported question source.')
    if not 1 <= question_count <= MAX_GENERATED_QUESTIONS:
        raise QuestionImportError('Generate between 1 and 20 questions.')
    if source_type == 'text' and (not source_text or not source_text.strip()):
        raise QuestionImportError('Paste source text to generate questions.')
    if source_type == 'text' and len(source_text) > MAX_TEXT_LENGTH:
        raise QuestionImportError('Source text exceeds the 100,000 character limit.')
    if source_type in {'pdf', 'image'} and not file_content:
        raise QuestionImportError('Choose a file to generate questions.')

    api_key = os.environ.get('GEMINI_API_KEY', '')
    if not api_key:
        raise QuestionImportError('Gemini is not configured. Set GEMINI_API_KEY and try again.')

    primary_model = os.environ.get('GEMINI_MODEL', 'gemini-3.5-flash-lite')
    fallback_model = os.environ.get(
        'GEMINI_FALLBACK_MODEL',
        'gemini-3.1-flash-lite',
    )

    if exam_type == 'mcq':
        format_instruction = 'Return only MCQ objects.'
    elif exam_type == 'desc':
        format_instruction = 'Return only descriptive objects.'
    else:
        format_instruction = 'Return a mix of MCQ and descriptive objects.'

    prompt = (
        f'Generate exactly {question_count} exam questions. {format_instruction} '
        'Use the source material only. Each returned object must match this JSON shape: '
        '{"text":"question text","q_type":"mcq","options":["option 1","option 2",'
        '"option 3","option 4"],"correct_index":0}. For descriptive questions use '
        '{"text":"question text","q_type":"desc","options":[],"correct_index":null}. '
        f'Each MCQ needs exactly 4 non-empty options of at most {MAX_OPTION_LENGTH} '
        'characters, and correct_index must be an integer from 0 to 3. '
        'Return a JSON array and no other text.'
    )

    contents = [prompt]
    if source_type == 'text':
        contents.append(source_text)
    else:
        contents.append(types.Part.from_bytes(data=file_content, mime_type=mime_type))

    client = genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(timeout=30000),
    )

    def request_model(model_name: str):
        return client.models.generate_content(
            model=model_name,
            contents=contents,
            config=types.GenerateContentConfig(
                response_mime_type='application/json',
            ),
        )

    try:
        response = request_model(primary_model)
    except Exception as exc:
        error_text = str(exc).lower()
        status_code = getattr(exc, 'status_code', None)
        is_transient = (
            status_code == 503
            or '503' in error_text
            or 'unavailable' in error_text
            or 'service unavailable' in error_text
        )
        if not is_transient:
            if 'timeout' in error_text or 'timed out' in error_text:
                raise QuestionImportError(
                    'Gemini took too long to respond. Please try again.'
                ) from exc
            raise QuestionImportError(
                'Gemini could not generate questions. Please try again.'
            ) from exc
        try:
            response = request_model(fallback_model)
        except Exception as fallback_exc:
            fallback_text = str(fallback_exc).lower()
            if 'timeout' in fallback_text or 'timed out' in fallback_text:
                raise QuestionImportError(
                    'Gemini took too long to respond. Please try again.'
                ) from fallback_exc
            raise QuestionImportError(
                'Gemini is temporarily unavailable. Please try again shortly.'
            ) from fallback_exc

    try:
        data = json.loads(response.text)
    except (json.JSONDecodeError, TypeError, AttributeError) as exc:
        raise QuestionImportError(
            'Gemini returned invalid question data. Please try again.'
        ) from exc

    if not isinstance(data, list) or not data:
        raise QuestionImportError(
            'Gemini did not return any questions. Please try again.'
        )
    if len(data) > MAX_GENERATED_QUESTIONS:
        raise QuestionImportError('Gemini returned more than 20 questions.')
    if len(data) != question_count:
        raise QuestionImportError(
            'Gemini returned a different number of questions than requested.'
        )

    parsed = []
    for item in data:
        if not isinstance(item, dict):
            raise QuestionImportError('Gemini returned invalid question data. Please try again.')

        text = item.get('text')
        q_type = item.get('q_type')
        options = item.get('options')
        correct_index = item.get('correct_index')

        if not isinstance(text, str) or not text.strip():
            raise QuestionImportError('Gemini returned a question with missing text.')
        if exam_type == 'mcq' and q_type != 'mcq':
            raise QuestionImportError('Gemini returned a question not allowed for this MCQ exam.')
        if exam_type == 'desc' and q_type != 'desc':
            raise QuestionImportError('Gemini returned a question not allowed for this descriptive exam.')

        if q_type == 'mcq':
            if not isinstance(options, list) or len(options) != 4:
                raise QuestionImportError('Gemini returned an MCQ without four options.')
            if any(
                not isinstance(option, str)
                or not option.strip()
                or len(option) > MAX_OPTION_LENGTH
                for option in options
            ):
                raise QuestionImportError('Gemini returned an invalid MCQ option.')
            if isinstance(correct_index, bool) or not isinstance(correct_index, int) or not 0 <= correct_index <= 3:
                raise QuestionImportError('Gemini returned an invalid correct option index.')
            option_dict = {
                'ABCD'[index]: options[index].strip()
                for index in range(4)
            }
            parsed.append(ParsedQuestion(
                text=text.strip(),
                q_type='mcq',
                options=option_dict,
                correct_option='ABCD'[correct_index],
                source_type=source_type,
            ))
        elif q_type == 'desc':
            if options not in (None, []):
                raise QuestionImportError('Gemini returned options for a descriptive question.')
            if correct_index is not None:
                raise QuestionImportError('Gemini returned an invalid descriptive answer index.')
            parsed.append(ParsedQuestion(
                text=text.strip(),
                q_type='desc',
                options={},
                correct_option=None,
                source_type=source_type,
            ))
        else:
            raise QuestionImportError('Gemini returned an unsupported question type.')

    validate_exam_question_types(exam_type, {item.q_type for item in parsed})
    return parsed


def read_uploaded_file(uploaded_file) -> bytes:
    try:
        content = uploaded_file.read(MAX_UPLOAD_BYTES + 1)
    except OSError as exc:
        raise QuestionImportError('The uploaded file could not be read.') from exc
    finally:
        uploaded_file.close()

    if len(content) > MAX_UPLOAD_BYTES:
        raise QuestionImportError('Uploaded files must be 8 MB or smaller.')
    return content



def validate_exam_question_types(exam_type: str, question_types: set[str]) -> None:
    if exam_type == 'mcq' and question_types != {'mcq'}:
        raise QuestionImportError('This MCQ-only exam accepts MCQ questions only.')
    if exam_type == 'desc' and question_types != {'desc'}:
        raise QuestionImportError('This descriptive exam accepts descriptive questions only.')
