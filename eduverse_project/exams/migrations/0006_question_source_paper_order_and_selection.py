from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('exams', '0005_exam_is_published'),
    ]

    operations = [
        migrations.AddField(
            model_name='question',
            name='source_type',
            field=models.CharField(
                choices=[
                    ('manual', 'Manual'),
                    ('pdf', 'PDF'),
                    ('text', 'Text'),
                    ('image', 'Image OCR'),
                ],
                default='manual',
                max_length=10,
            ),
        ),
        migrations.AddField(
            model_name='question',
            name='in_paper',
            field=models.BooleanField(
                default=True,
                help_text='Whether this question is part of the final exam paper.',
            ),
        ),
        migrations.AddField(
            model_name='question',
            name='paper_order',
            field=models.PositiveIntegerField(blank=True, null=True),
        ),
    ]
