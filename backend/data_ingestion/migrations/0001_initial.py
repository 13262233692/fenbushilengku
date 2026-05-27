from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = []

    operations = [
        migrations.CreateModel(
            name='ColdRoom',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('room_id', models.CharField(max_length=50, unique=True)),
                ('name', models.CharField(max_length=100)),
                ('rows', models.IntegerField(default=5)),
                ('cols', models.IntegerField(default=8)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
            ],
        ),
        migrations.CreateModel(
            name='SensorData',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('sensor_id', models.CharField(max_length=50)),
                ('temperature', models.FloatField()),
                ('humidity', models.FloatField()),
                ('row_position', models.IntegerField()),
                ('col_position', models.IntegerField()),
                ('timestamp', models.DateTimeField(db_index=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('room', models.ForeignKey(on_delete=models.deletion.CASCADE, related_name='sensor_data', to='data_ingestion.coldroom')),
            ],
        ),
        migrations.CreateModel(
            name='TemperatureAnomaly',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('sensor_id', models.CharField(max_length=50)),
                ('anomaly_type', models.CharField(choices=[('SPIKE', '温度突变'), ('GRADUAL', '渐变异常'), ('THRESHOLD', '阈值超限')], max_length=20)),
                ('previous_temp', models.FloatField()),
                ('current_temp', models.FloatField()),
                ('temp_change', models.FloatField()),
                ('threshold', models.FloatField()),
                ('window_size', models.IntegerField()),
                ('timestamp', models.DateTimeField(db_index=True)),
                ('resolved', models.BooleanField(default=False)),
                ('resolved_at', models.DateTimeField(blank=True, null=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('room', models.ForeignKey(on_delete=models.deletion.CASCADE, related_name='anomalies', to='data_ingestion.coldroom')),
            ],
        ),
        migrations.AddIndex(
            model_name='sensordata',
            index=models.Index(fields=['room', 'timestamp'], name='data_ingest_room_id_a9e052_idx'),
        ),
        migrations.AddIndex(
            model_name='sensordata',
            index=models.Index(fields=['sensor_id', 'timestamp'], name='data_ingest_sensor__16f09b_idx'),
        ),
        migrations.AddIndex(
            model_name='temperatureanomaly',
            index=models.Index(fields=['room', 'timestamp', 'resolved'], name='data_ingest_room_id_9f520f_idx'),
        ),
    ]
