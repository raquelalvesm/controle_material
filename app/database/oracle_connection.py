
import os

import oracledb
from dotenv import load_dotenv

load_dotenv()


def obter_conexao_oracle():
    return oracledb.connect(
        user=os.getenv("ORACLE_USER"),
        password=os.getenv("ORACLE_PASSWORD"),
        dsn=os.getenv("ORACLE_DSN")
    )
