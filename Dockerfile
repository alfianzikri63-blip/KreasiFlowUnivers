FROM python:3.11-slim
WORKDIR /app
COPY KFU-PWA-v0.1.zip /tmp/kfu-base.zip
COPY KFU-PWA-v0.3-Connection.zip /tmp/kfu-update.zip
RUN python -m zipfile -e /tmp/kfu-update.zip /app && python /app/bootstrap.py /tmp/kfu-base.zip && python -m unittest discover -s tests -v && rm /tmp/kfu-base.zip /tmp/kfu-update.zip
ENV PORT=8080 KFU_DATA=/data
VOLUME /data
EXPOSE 8080
CMD ["python","server.py"]
