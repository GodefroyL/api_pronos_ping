from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("api", "0003_alter_match_tour"),
    ]

    operations = [
        migrations.AlterField(
            model_name="utilisateur",
            name="pays",
            field=models.CharField(max_length=20),
        ),
    ]
