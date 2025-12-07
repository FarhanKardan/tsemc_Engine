web: uvicorn main:app --host 0.0.0.0 --port $PORT
worker: celery -A workers.celery_worker.celery_app worker --loglevel=INFO
beat: celery -A workers.celery_worker.celery_app beat --loglevel=INFO
#flower: celery -A celery_worker.celery_app flower --port=5555
#https://github.com/viktor2097/celery-flower-dokku
