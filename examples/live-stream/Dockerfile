FROM python:3.12-slim
RUN pip install --no-cache-dir Pillow==12.3.0
WORKDIR /app
COPY server.py /app/server.py
USER 65532:65532
EXPOSE 8790
CMD ["python", "server.py", "--host", "0.0.0.0", "--port", "8790"]
