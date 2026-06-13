FROM python:3.12.3

ENV TZ=Asia/Tehran
RUN ln -snf /usr/share/zoneinfo/$TZ /etc/localtime && echo $TZ > /etc/timezone

ENV PYTHONUNBUFFERED=1

WORKDIR /app
COPY requirements-docker.txt requirements.txt
COPY solon_strategy_framework ./solon_strategy_framework
COPY solon_observability ./solon_observability
RUN pip install --upgrade pip && pip install -r requirements.txt

COPY . .

# rest of your config...
