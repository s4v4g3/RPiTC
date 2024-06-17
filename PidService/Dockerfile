FROM python:3.12-slim-bullseye

WORKDIR /usr/src/app
RUN apt update && apt install -y gcc g++ && pip install pyzmq

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . ./

CMD [ "python", "server_main.py" ]

