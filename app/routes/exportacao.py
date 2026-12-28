from __future__ import annotations

import math
from datetime import date
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import JSONResponse, Response
from sqlalchemy import delete, func, or_, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.dependencies import get_current_user, require_csrf, require_roles
from app.core.logging_config import logger
from app.core.timezone_utils import format_dt_br
from app.database.connection import get_db
from app.models.auditoria import Auditoria
from app.models.bem import Bem
from app.models.local_fisico import LocalFisico
from app.models.usuario import Usuario
from app.schemas.patrimonio import (
    AuditoriaIntegridadeOut,
    AuditoriaOut,
    AuditoriaPage,
    BackupImportResult,
    BackupPayload,
    DashboardStats,
)
from app.services.patrimonio_service import (
    build_export_rows,
    build_locais_export_rows,
    calcular_estatisticas,
    criar_backup_sqlite,
    filtrar_bens_exportacao,
    normalizar_tombo,
    parse_br_or_iso_datetime,
    registrar_auditoria,
    verificar_integridade_auditoria,
)
from app.services.xlsx_builder import build_xlsx_bytes, sanitize_spreadsheet_text

router = APIRouter(prefix="/api", tags=["Relatórios e Backup"])


@router.get("/stats", response_model=DashboardStats)
def obter_estatisticas(
    db: Session = Depends(get_db),
    _user: Usuario = Depends(get_current_user),
) -> DashboardStats:
    return calcular_estatisticas(db)


@router.get("/auditoria", response_model=AuditoriaPage)
def listar_auditoria(
    q: str = Query(default="", max_length=120),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
    db: Session = Depends(get_db),
    _user: Usuario = Depends(get_current_user),
) -> AuditoriaPage:
    stmt = select(Auditoria)
    if q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Auditoria.autor.ilike(like),
                Auditoria.acao.ilike(like),
                Auditoria.detalhe.ilike(like),
            )
        )

    total = int(db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    pages = max(math.ceil(total / page_size), 1)
    safe_page = min(page, pages)

    rows = list(
        db.scalars(stmt.order_by(Auditoria.id.desc()).offset((safe_page - 1) * page_size).limit(page_size)).all()
    )
    return AuditoriaPage(
        items=[
            AuditoriaOut(
                id=r.id,
                timestamp=format_dt_br(r.timestamp),
                autor=r.autor,
                acao=r.acao,
                detalhe=r.detalhe,
                ip_origem=r.ip_origem or "",
                hash_curto=(r.hash_registro or "")[:12],
            )
            for r in rows
        ],
        total=total,
        page=safe_page,
        page_size=page_size,
        pages=pages,
    )


@router.get("/auditoria/verificar-integridade", response_model=AuditoriaIntegridadeOut)
def checar_integridade_auditoria(
    db: Session = Depends(get_db),
    _admin: Usuario = Depends(require_roles("admin")),
) -> AuditoriaIntegridadeOut:
    return AuditoriaIntegridadeOut(**verificar_integridade_auditoria(db))


@router.get("/exportar/xlsx")
def exportar_xlsx(
    scope: str = Query(default="todos"),
    local_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
    user: Usuario = Depends(get_current_user),
) -> Response:
    bens = filtrar_bens_exportacao(db, scope=scope, local_id=local_id)
    bens_rows = build_export_rows(bens)
    locais_rows = build_locais_export_rows(db)

    xlsx_bytes = build_xlsx_bytes(
        [
            ("Inventario_Bens", bens_rows),
            ("Locais_Fisicos", locais_rows),
        ]
    )
    registrar_auditoria(
        db,
        user.nome,
        "Relatório exportado",
        f"Exportação Excel (.xlsx) com {len(bens)} bem(ns) e {len(locais_rows) - 1} local(is).",
    )
    db.commit()

    filename = f"relatorio_inventario_{date.today().isoformat()}.xlsx"
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/exportar/csv")
def exportar_csv(
    scope: str = Query(default="todos"),
    local_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
    user: Usuario = Depends(get_current_user),
) -> Response:
    bens = filtrar_bens_exportacao(db, scope=scope, local_id=local_id)
    rows = build_export_rows(bens)

    def _csv_cell(v: Any) -> str:
        safe = sanitize_spreadsheet_text(v) if not isinstance(v, (int, float, Decimal)) else str(v)
        return f'"{safe.replace(chr(34), chr(34) * 2)}"'

    csv_text = "\ufeff" + "\r\n".join(";".join(_csv_cell(c) for c in row) for row in rows)
    registrar_auditoria(db, user.nome, "Relatório exportado", f"Exportação CSV com {len(bens)} bem(ns).")
    db.commit()

    filename = f"relatorio_inventario_{date.today().isoformat()}.csv"
    return Response(
        content=csv_text.encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/backup/exportar")
def exportar_backup_json(
    db: Session = Depends(get_db),
    user: Usuario = Depends(get_current_user),
) -> JSONResponse:
    locais = list(db.scalars(select(LocalFisico).order_by(LocalFisico.codigo.asc())).all())
    bens = list(db.scalars(select(Bem).where(Bem.ativo.is_(True)).order_by(Bem.tombo.asc())).all())
    local_code_by_id = {l.id: l.codigo for l in locais}

    payload = {
        "versao": "2.0",
        "exportado_em": date.today().isoformat(),
        "locais": [
            {
                "id": l.id,
                "codigo": l.codigo,
                "nome": l.nome,
                "andar": l.andar,
                "secretaria": l.secretaria,
                "tipo": l.tipo,
                "responsavel": l.responsavel,
            }
            for l in locais
        ],
        "bens": [
            {
                "tombo": b.tombo,
                "descricao": b.descricao,
                "categoria": b.categoria,
                "serie": b.serie,
                "valor": float(b.valor or 0),
                "local_esperado_codigo": local_code_by_id.get(b.local_esperado_id),
                "responsavel": b.responsavel,
                "conferido": b.conferido,
                "situacao": b.situacao,
                "local_encontrado_codigo": local_code_by_id.get(b.local_encontrado_id)
                if b.local_encontrado_id
                else None,
                "andar_secretaria_inspecionada": b.andar_secretaria_inspecionada,
                "observacao": b.observacao,
                "data_conferencia": format_dt_br(b.data_conferencia),
                "inspetor": b.inspetor,
            }
            for b in bens
        ],
    }

    registrar_auditoria(db, user.nome, "Backup exportado", f"Backup JSON com {len(locais)} locais e {len(bens)} bens.")
    db.commit()

    filename = f"backup_patrimonio_os_{date.today().isoformat()}.json"
    return JSONResponse(
        content=payload,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post(
    "/backup/importar",
    response_model=BackupImportResult,
    dependencies=[Depends(require_csrf)],
)
def importar_backup_json(
    request: Request,
    payload: BackupPayload,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_roles("admin")),
) -> BackupImportResult:
    """Importa backup JSON em transação atômica com validação prévia e relatório transparente."""
    content_length = request.headers.get("content-length")
    max_bytes = settings.MAX_BACKUP_MB * 1024 * 1024
    if content_length and int(content_length) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Arquivo de backup excede o limite máximo de {settings.MAX_BACKUP_MB} MB.",
        )

    avisos: list[str] = []
    locais_ignorados = 0
    bens_ignorados = 0

    try:
        db.execute(delete(Bem))
        db.execute(delete(LocalFisico))
        db.flush()

        id_map_by_old_id: dict[str, int] = {}
        id_map_by_code: dict[str, int] = {}

        for item in payload.locais:
            codigo = item.codigo.strip().upper()
            if codigo in id_map_by_code:
                locais_ignorados += 1
                avisos.append(f"Local duplicado ignorado: {codigo}")
                continue
            loc = LocalFisico(
                codigo=codigo,
                nome=item.nome.strip(),
                andar=item.andar.strip(),
                secretaria=(item.secretaria or item.nome).strip(),
                tipo=(item.tipo or "Outro").strip(),
                responsavel=(item.responsavel or "Não informado").strip(),
            )
            db.add(loc)
            db.flush()
            id_map_by_code[codigo] = loc.id
            if item.id is not None:
                id_map_by_old_id[str(item.id)] = loc.id

        imported_bens = 0
        seen_tombos: set[str] = set()
        for b in payload.bens:
            tombo = normalizar_tombo(b.tombo)
            if not tombo or tombo in seen_tombos:
                bens_ignorados += 1
                avisos.append(f"Bem duplicado ou sem tombo ignorado: {b.tombo}")
                continue

            exp_id: int | None = None
            if b.local_esperado_codigo and b.local_esperado_codigo.strip().upper() in id_map_by_code:
                exp_id = id_map_by_code[b.local_esperado_codigo.strip().upper()]
            elif b.local_esperado_id is not None and str(b.local_esperado_id) in id_map_by_old_id:
                exp_id = id_map_by_old_id[str(b.local_esperado_id)]
            elif b.localEsperadoId is not None and str(b.localEsperadoId) in id_map_by_old_id:
                exp_id = id_map_by_old_id[str(b.localEsperadoId)]

            if exp_id is None:
                bens_ignorados += 1
                avisos.append(f"Bem {tombo} ignorado: local esperado não encontrado no backup.")
                continue

            found_id: int | None = None
            if b.local_encontrado_codigo and b.local_encontrado_codigo.strip().upper() in id_map_by_code:
                found_id = id_map_by_code[b.local_encontrado_codigo.strip().upper()]
            elif b.local_encontrado_id is not None and str(b.local_encontrado_id) in id_map_by_old_id:
                found_id = id_map_by_old_id[str(b.local_encontrado_id)]
            elif b.localEncontradoId is not None and str(b.localEncontradoId) in id_map_by_old_id:
                found_id = id_map_by_old_id[str(b.localEncontradoId)]

            dt_conf = parse_br_or_iso_datetime(b.data_conferencia or b.dataConferencia)

            db.add(
                Bem(
                    tombo=tombo,
                    descricao=b.descricao.strip(),
                    categoria=b.categoria.strip(),
                    serie=b.serie.strip(),
                    valor=Decimal(b.valor).quantize(Decimal("0.01")),
                    local_esperado_id=exp_id,
                    responsavel=b.responsavel.strip(),
                    conferido=bool(b.conferido),
                    situacao=b.situacao.strip(),
                    local_encontrado_id=found_id,
                    andar_secretaria_inspecionada=(
                        b.andar_secretaria_inspecionada or b.andarSecretariaInspecionada
                    ).strip(),
                    observacao=b.observacao.strip(),
                    data_conferencia=dt_conf,
                    inspetor=b.inspetor.strip(),
                )
            )
            seen_tombos.add(tombo)
            imported_bens += 1

        registrar_auditoria(
            db,
            user.nome,
            "Backup importado",
            f"Importação JSON: {len(id_map_by_code)} local(is), {imported_bens} bem(ns) "
            f"({locais_ignorados} local(is) e {bens_ignorados} bem(ns) ignorados).",
        )
        db.commit()
        return BackupImportResult(
            locais_importados=len(id_map_by_code),
            locais_ignorados=locais_ignorados,
            bens_importados=imported_bens,
            bens_ignorados=bens_ignorados,
            avisos=avisos[:50],
        )
    except Exception:
        db.rollback()
        logger.exception("Erro ao importar backup JSON")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Não foi possível importar o arquivo de backup. Verifique o formato JSON e tente novamente.",
        )


@router.post("/backup/sqlite", dependencies=[Depends(require_csrf)])
def executar_backup_sqlite(
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_roles("admin")),
) -> dict[str, str]:
    """Cria cópia consistente do banco SQLite em data/backups/."""
    try:
        destino = criar_backup_sqlite(max_keep=10)
    except ValueError as err:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(err))
    except Exception:
        logger.exception("Erro ao gerar backup SQLite")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Falha ao gerar backup consistente do banco SQLite.",
        )

    registrar_auditoria(db, user.nome, "Backup SQLite", f"Snapshot salvo em data/backups/{destino.name}.")
    db.commit()
    return {"arquivo": destino.name, "mensagem": f"Backup salvo com sucesso em data/backups/{destino.name}."}
