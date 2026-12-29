
import os
import oracledb
from dotenv import load_dotenv

load_dotenv()

ORACLE_CLIENT_DIR = os.getenv("ORACLE_CLIENT_DIR")

if ORACLE_CLIENT_DIR:
    oracledb.init_oracle_client(lib_dir=ORACLE_CLIENT_DIR)


def obter_conexao_oracle():
    return oracledb.connect(
        user=os.getenv("ORACLE_USER"),
        password=os.getenv("ORACLE_PASSWORD"),
        dsn=os.getenv("ORACLE_DSN")
    )
