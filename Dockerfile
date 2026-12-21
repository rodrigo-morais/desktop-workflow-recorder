FROM python:3.12-slim
WORKDIR /app
COPY workflow.py playback.py test_workflow.py ./
COPY examples/session.json examples/labels.json examples/orders.csv examples/next_batch.csv examples/
ENTRYPOINT ["python", "-B", "workflow.py"]
CMD ["demo"]
