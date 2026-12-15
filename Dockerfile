# Python 3.13 の入った土台（CI と同じバージョン）
FROM python:3.13-slim

# コンテナ内の作業フォルダ
WORKDIR /app

# 先に requirements.txt だけをコピーして、ライブラリをインストール
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# アプリのコードをコピー
COPY lesson_reservation/ ./lesson_reservation/

# 以降のコマンドは lesson_reservation/ の中で実行
WORKDIR /app/lesson_reservation

# コンテナ外からアクセスするポート
EXPOSE 8000

# コンテナ起動時に実行するコマンド(0.0.0.0　で待ち受けないと外から見えない)
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8000"]