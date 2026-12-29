
from app.services.patrimonio_service import consultar_patrimonio

resultado = consultar_patrimonio(20233)

if resultado:
    print("Patrimônio encontrado:")
    for campo, valor in resultado.items():
        print(f"{campo}: {valor}")
else:
    print("Tombamento não encontrado.")
