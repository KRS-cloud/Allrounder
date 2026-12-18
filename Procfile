web: flask --app run db upgrade && gunicorn run:app --workers 1 --threads 4 --timeout 120 --bind 0.0.0.0:$PORT
