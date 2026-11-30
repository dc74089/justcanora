from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('aitutor', '0009_agent_language_ftc'),
    ]

    operations = [
        migrations.AlterField(
            model_name='agent',
            name='language',
            field=models.CharField(choices=[('python', 'Python'), ('java', 'Java'), ('html', 'HTML/CSS'), ('ftc', 'FTC Robotics'), ('final_project', 'Final Project'), ('na', 'N/A')], max_length=100),
        ),
    ]
