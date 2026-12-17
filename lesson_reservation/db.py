import os

import psycopg
from psycopg.rows import dict_row

# 接続先は環境変数で切り替える(本番は Render、 テストは reservations_test)
DATABASE_URL = os.environ.get(
    "DATABASE_URL",
"postgresql://postgres:postgres@localhost:5432/reservations",
)


def get_conn():
    return psycopg.connect(DATABASE_URL, row_factory=dict_row)