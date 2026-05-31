import sys
import codecs
import psycopg2

sys.stdout = codecs.getwriter("utf-8")(sys.stdout.detach())

try:
    conn = psycopg2.connect(
        dbname="domcore_db",
        user="admin",
        password="admin",
        host="localhost",
        port="5432",
        client_encoding='WIN1251'
    )
    print("Подключение успешно!")
    conn.close()
except Exception as e:
    print(f"Ошибка: {e}")
