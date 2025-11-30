
#release: python manage.py migrate --noinput
#web: gunicorn --bind :$PORT --workers 4 --worker-class uvicorn.workers.UvicornWorker dtb.asgi:application
#worker: celery -A dtb worker -P prefork --loglevel=INFO
#beat: celery -A dtb beat --loglevel=INFO --scheduler django_celery_beat.schedulers:DatabaseScheduler

web: uvicorn main:app --host 0.0.0.0 --port $PORT
worker: celery -A celery_worker.celery worker --loglevel=INFO
#flower: celery -A celery_worker.celery flower --port=5555
#https://github.com/viktor2097/celery-flower-dokku
