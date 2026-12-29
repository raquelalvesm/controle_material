from __future__ import annotations

import hashlib
import re
import sqlite3
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.orm import Session

from app.core.config import DATA_DIR, settings
from app.core.logging_config import log_siem_event
from app.core.timezone_utils import TZ_LOCAL, format_dt_br, now_utc
from app.models.auditoria import Auditoria
from app.models.bem import Bem
from app.models.local_fisico import LocalFisico
from app.schemas.patrimonio import DashboardStats
from app.database.oracle_connection import obter_conexao_oracle

SITUACOES_AVARIA = (
    "Danificado",
    "Antieconômico / Inservível",
    "Não localizado",
)


def parse_br_or_iso_datetime(raw: str | None) -> datetime | None:
    text = (raw or "").strip()
    if not text:
        return None
    for fmt in ("%d/%m/%Y %H:%M", "%d/%m/%Y %H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S"):
        try:
            dt = datetime.strptime(text, fmt).replace(tzinfo=TZ_LOCAL)
            return dt.astimezone(timezone.utc)
        except ValueError:
            continue
    try:
        dt = datetime.fromisoformat(text)
        return dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=TZ_LOCAL).astimezone(timezone.utc)
    except ValueError:
        return None


def normalizar_tombo(raw: str) -> str:
    clean = re.sub(r"\s+", "", (raw or "").strip().upper())
    if not clean:
        return ""
    if clean.isdigit():
        return f"PAT-{clean.zfill(5)}"
    return clean


def format_local_display(local: LocalFisico | None) -> str:
    if not local:
        return ""
    tipo = (local.tipo or "").strip()
    nome = (local.nome or "").strip()
    if not tipo or tipo.lower() == "outro":
        return nome
    if not nome:
        return tipo
    if nome.lower().startswith(tipo.lower()):
        return nome
    return f"{tipo} {nome}"


def format_andar_secretaria(local: LocalFisico | None) -> str:
    if not local:
        return ""
    if local.secretaria and local.secretaria.strip():
        return f"{local.andar} — {local.secretaria}"
    return local.andar


def is_divergent(bem: Bem) -> bool:
    return bool(
        bem.conferido
        and bem.local_encontrado_id is not None
        and bem.local_encontrado_id != bem.local_esperado_id
    )


def _compute_audit_hash(
    hash_anterior: str,
    timestamp_iso: str,
    autor: str,
    ip_origem: str,
    acao: str,
    detalhe: str,
) -> str:
    material = f"{hash_anterior}|{timestamp_iso}|{autor}|{ip_origem}|{acao}|{detalhe}".encode("utf-8")
    return hashlib.sha256(material).hexdigest()


def registrar_auditoria(
    db: Session,
    autor: str,
    acao: str,
    detalhe: str,
    ip_origem: str = "",
    user_agent: str = "",
) -> None:
    last_hash = (
        db.scalar(
            select(Auditoria.hash_registro)
            .where(Auditoria.hash_registro != "")
            .order_by(Auditoria.id.desc())
            .limit(1)
        )
        or "GENESIS"
    )
    now = now_utc()
    ts_iso = now.replace(microsecond=0).isoformat()
    ip_clean = (ip_origem or "")[:64]
    ua_clean = (user_agent or "")[:255]
    reg_hash = _compute_audit_hash(last_hash, ts_iso, autor, ip_clean, acao, detalhe)

    db.add(
        Auditoria(
            timestamp=now.replace(microsecond=0),
            autor=autor,
            acao=acao,
            detalhe=detalhe,
            ip_origem=ip_clean,
            user_agent=ua_clean,
            hash_anterior=last_hash,
            hash_registro=reg_hash,
        )
    )
    log_siem_event(
        {
            "timestamp": ts_iso,
            "autor": autor,
            "acao": acao,
            "detalhe": detalhe,
            "ip_origem": ip_clean,
            "hash": reg_hash[:16],
        }
    )


def verificar_integridade_auditoria(db: Session) -> dict[str, Any]:
    """Verifica a cadeia criptográfica SHA-256 de todos os registros encadeados da auditoria."""
    rows = list(db.scalars(select(Auditoria).order_by(Auditoria.id.asc())).all())
    total = len(rows)
    encadeados = 0
    expected_prev = "GENESIS"

    for r in rows:
        if not r.hash_registro:
            continue
        encadeados += 1
        dt = r.timestamp
        if dt and dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        ts_iso = dt.replace(microsecond=0).isoformat() if dt else ""
        recalc = _compute_audit_hash(r.hash_anterior, ts_iso, r.autor, r.ip_origem or "", r.acao, r.detalhe)
        if r.hash_anterior != expected_prev or recalc != r.hash_registro:
            return {
                "integro": False,
                "total_verificados": total,
                "encadeados": encadeados,
                "primeiro_erro_id": r.id,
                "mensagem": f"Quebra de integridade detectada no registro #{r.id}.",
            }
        expected_prev = r.hash_registro

    return {
        "integro": True,
        "total_verificados": total,
        "encadeados": encadeados,
        "primeiro_erro_id": None,
        "mensagem": f"Cadeia íntegra: {encadeados} registro(s) encadeado(s) validado(s) sem adulteração.",
    }


def calcular_estatisticas(db: Session) -> DashboardStats:
    """Calcula KPIs via agregação SQL considerando apenas bens ativos."""
    row = db.execute(
        select(
            func.count(Bem.id).label("total"),
            func.coalesce(func.sum(case((Bem.conferido.is_(True), 1), else_=0)), 0).label("conferidos"),
            func.coalesce(
                func.sum(
                    case(
                        (
                            and_(
                                Bem.conferido.is_(True),
                                Bem.local_encontrado_id.is_not(None),
                                Bem.local_encontrado_id != Bem.local_esperado_id,
                            ),
                            1,
                        ),
                        else_=0,
                    )
                ),
                0,
            ).label("divergencias"),
            func.coalesce(
                func.sum(
                    case(
                        (and_(Bem.conferido.is_(True), Bem.situacao.in_(SITUACOES_AVARIA)), 1),
                        else_=0,
                    )
                ),
                0,
            ).label("avarias"),
        ).where(Bem.ativo.is_(True))
    ).one()

    locais_total = db.scalar(select(func.count(LocalFisico.id))) or 0
    total = int(row.total or 0)
    conferidos = int(row.conferidos or 0)
    pendentes = total - conferidos
    divergencias = int(row.divergencias or 0)
    avarias = int(row.avarias or 0)
    pct = round((conferidos / total) * 100) if total else 0

    return DashboardStats(
        total=total,
        locais_total=int(locais_total),
        conferidos=conferidos,
        pendentes=pendentes,
        divergencias=divergencias,
        avarias=avarias,
        pct=pct,
    )


def filtrar_bens_exportacao(
    db: Session,
    scope: str = "todos",
    local_id: int | None = None,
) -> list[Bem]:
    stmt = select(Bem).where(Bem.ativo.is_(True)).order_by(Bem.tombo.asc())
    if local_id is not None:
        stmt = stmt.where(or_(Bem.local_esperado_id == local_id, Bem.local_encontrado_id == local_id))
    if scope == "conferidos":
        stmt = stmt.where(Bem.conferido.is_(True))
    elif scope == "pendentes":
        stmt = stmt.where(Bem.conferido.is_(False))
    elif scope == "divergencias":
        stmt = stmt.where(
            Bem.conferido.is_(True),
            Bem.local_encontrado_id.is_not(None),
            Bem.local_encontrado_id != Bem.local_esperado_id,
        )
    elif scope == "avarias":
        stmt = stmt.where(Bem.conferido.is_(True), Bem.situacao.in_(SITUACOES_AVARIA))
    return list(db.scalars(stmt).all())


def build_export_rows(bens: list[Bem]) -> list[list[Any]]:
    header = [
        "Tombo",
        "Descrição",
        "Categoria",
        "Nº de Série",
        "Valor Contábil (R$)",
        "Responsável",
        "Local Esperado",
        "Local Encontrado",
        "Andar / Secretaria Inspecionada",
        "Divergência de Local",
        "Situação do Bem",
        "Status da Vistoria",
        "Data / Hora (UTC-3)",
        "Inspetor",
        "Observações",
    ]
    rows: list[list[Any]] = [header]
    for b in bens:
        exp = b.local_esperado
        found = b.local_encontrado
        if not b.conferido:
            status_txt = "Pendente"
        elif is_divergent(b):
            status_txt = "Conferido com Divergência"
        else:
            status_txt = "Conferido"

        valor_dec = b.valor if isinstance(b.valor, Decimal) else Decimal(str(b.valor or "0.00"))
        rows.append(
            [
                b.tombo,
                b.descricao,
                b.categoria,
                b.serie or "",
                round(valor_dec, 2),
                b.responsavel or "",
                f"{exp.codigo} - {format_local_display(exp)}" if exp else "",
                f"{found.codigo} - {format_local_display(found)}" if found else "",
                b.andar_secretaria_inspecionada or "",
                "SIM" if is_divergent(b) else "NÃO",
                b.situacao or "",
                status_txt,
                format_dt_br(b.data_conferencia),
                b.inspetor or "",
                b.observacao or "",
            ]
        )
    return rows


def build_locais_export_rows(db: Session) -> list[list[Any]]:
    counts_rows = db.execute(
        select(
            Bem.local_esperado_id,
            func.count(Bem.id).label("esperados"),
            func.coalesce(func.sum(case((Bem.conferido.is_(True), 1), else_=0)), 0).label("conferidos"),
        )
        .where(Bem.ativo.is_(True))
        .group_by(Bem.local_esperado_id)
    ).all()
    counts_map = {r.local_esperado_id: (int(r.esperados), int(r.conferidos)) for r in counts_rows}

    locais = list(db.scalars(select(LocalFisico).order_by(LocalFisico.codigo.asc())).all())
    header = [
        "Código",
        "Nome do Local Físico",
        "Bloco / Andar",
        "Secretaria / Unidade",
        "Tipo",
        "Responsável",
        "Bens Esperados",
        "Conferidos",
        "Progresso (%)",
    ]
    rows: list[list[Any]] = [header]
    for loc in locais:
        esp, done = counts_map.get(loc.id, (0, 0))
        pct = round((done / esp) * 100) if esp else 0
        rows.append(
            [
                loc.codigo,
                loc.nome,
                loc.andar,
                loc.secretaria,
                loc.tipo,
                loc.responsavel,
                esp,
                done,
                pct,
            ]
        )
    return rows


def criar_backup_sqlite(max_keep: int = 10) -> Path:
    """Executa cópia consistente do SQLite via sqlite3.backup() e mantém os últimos N arquivos."""
    if not settings.DATABASE_URL.startswith("sqlite:///"):
        raise ValueError("Backup SQLite disponível apenas quando o banco configurado é SQLite.")

    src_path = Path(settings.DATABASE_URL.replace("sqlite:///", "", 1))
    if not src_path.exists():
        raise FileNotFoundError("Arquivo de banco de dados SQLite não encontrado.")

    backups_dir = DATA_DIR / "backups"
    backups_dir.mkdir(parents=True, exist_ok=True)

    stamp = datetime.now(TZ_LOCAL).strftime("%Y%m%d_%H%M%S")
    dst_path = backups_dir / f"patrimonio_{stamp}.db"

    src_conn = sqlite3.connect(str(src_path))
    dst_conn = sqlite3.connect(str(dst_path))
    try:
        src_conn.backup(dst_conn)
    finally:
        dst_conn.close()
        src_conn.close()

    # Retenção dos últimos N backups
    existing = sorted(backups_dir.glob("patrimonio_*.db"), key=lambda p: p.stat().st_mtime, reverse=True)
    for old in existing[max_keep:]:
        try:
            old.unlink()
        except OSError:
            pass

    return dst_path



def consultar_patrimonio(nr_tombo: int):
    with obter_conexao_oracle() as conexao:
        with conexao.cursor() as cursor:
            cursor.execute(
                "SELECT * FROM tombo WHERE nu_tombo = :nr_tombo",
                {"nr_tombo": nr_tombo}
            )

            resultado = cursor.fetchone()

            if resultado is None:
                return None

            colunas = [col[0].lower() for col in cursor.description]
            return dict(zip(colunas, resultado))
