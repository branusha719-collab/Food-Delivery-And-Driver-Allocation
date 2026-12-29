# Spark with Java, for people who don't want to install Java (Windows especially).
#   docker build -t food-delivery-spark data-engineering/spark
FROM apache/spark:4.0.1-python3

USER root
RUN pip install --no-cache-dir "pandas>=2.2,<3.0" "pyarrow>=17.0"
ENV PYTHONPATH=/opt/spark/python:/opt/spark/python/lib/py4j-0.10.9.9-src.zip \
    PYTHONUNBUFFERED=1
COPY *.py /app/
WORKDIR /app
ENTRYPOINT ["python3"]
# Stays root so it can write to a mounted data folder. It is a local, one-shot tool.
