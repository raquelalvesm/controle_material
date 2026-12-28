from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_serializer

from app.core.timezone_utils import format_dt_br

SituacaoBem = Literal[
    "Bom estado — Em uso",
    "Bom estado — Ocioso",
    "Recuperável / Necessita manutenção",
    "Danificado",
    "Antieconômico / Inservível",
    "Não localizado",
]

PerfilUsuario = Literal["admin", "operador", "leitor"]


class LocalFisicoBase(BaseModel):
    codigo: str = Field(..., min_length=1, max_length=40)
    nome: str = Field(..., min_length=1, max_length=180)
    andar: str = Field(..., min_length=1, max_length=120)
    secretaria: str = Field(default="", max_length=180)
    tipo: str = Field(default="Outro", max_length=80)
    responsavel: str = Field(..., min_length=1, max_length=150)


class LocalFisicoCreate(LocalFisicoBase):
    pass


class LocalFisicoUpdate(LocalFisicoBase):
    pass


class LocalFisicoOut(LocalFisicoBase):
    model_config = ConfigDict(from_attributes=True)
    id: int


class LocalFisicoPage(BaseModel):
    items: list[LocalFisicoOut]
    total: int
    page: int
    page_size: int
    pages: int


class BemBase(BaseModel):
    tombo: str = Field(..., min_length=1, max_length=60)
    descricao: str = Field(..., min_length=1, max_length=255)
    categoria: str = Field(..., min_length=1, max_length=100)
    serie: str = Field(default="", max_length=120)
    valor: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0.00"), max_digits=14, decimal_places=2)
    local_esperado_id: int
    responsavel: str = Field(default="", max_length=150)


class BemCreate(BemBase):
    pass


class BemUpdate(BemBase):
    versao_esperada: int | None = None


class ConferenciaPayload(BaseModel):
    situacao: SituacaoBem
    local_encontrado_id: int
    observacao: str = Field(default="", max_length=2000)
    versao_esperada: int | None = None


class BemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    tombo: str
    descricao: str
    categoria: str
    serie: str
    valor: Decimal
    local_esperado_id: int
    responsavel: str
    conferido: bool
    situacao: str
    local_encontrado_id: int | None
    andar_secretaria_inspecionada: str
    observacao: str
    data_conferencia: datetime | None
    inspetor: str
    versao: int = 1

    @field_serializer("valor")
    def serialize_valor(self, v: Decimal) -> float:
        return float(v)

    @field_serializer("data_conferencia")
    def serialize_data_conferencia(self, v: datetime | None) -> str:
        return format_dt_br(v)


class BemPage(BaseModel):
    items: list[BemOut]
    total: int
    page: int
    page_size: int
    pages: int


class BemLoteItem(BaseModel):
    tombo: str = Field(..., min_length=1, max_length=60)
    descricao: str = Field(..., min_length=1, max_length=255)
    categoria: str = Field(default="Outros", max_length=100)
    local_codigo: str = Field(..., min_length=1, max_length=40)
    serie: str = Field(default="", max_length=120)
    valor: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0.00"))
    responsavel: str = Field(default="", max_length=150)


class BemLotePayload(BaseModel):
    bens: list[BemLoteItem] = Field(..., min_length=1, max_length=10000)


class BemLoteResult(BaseModel):
    criados: int
    ignorados: int
    erros: list[str] = Field(default_factory=list)


class HistoricoConferenciaOut(BaseModel):
    id: int
    exercicio: int
    situacao: str
    local_encontrado_label: str
    divergente: bool
    observacao: str
    inspetor: str
    data_conferencia: str


class AuditoriaOut(BaseModel):
    id: int
    timestamp: str
    autor: str
    acao: str
    detalhe: str
    ip_origem: str = ""
    hash_curto: str = ""


class AuditoriaIntegridadeOut(BaseModel):
    integro: bool
    total_verificados: int
    encadeados: int
    primeiro_erro_id: int | None = None
    mensagem: str


class AuditoriaPage(BaseModel):
    items: list[AuditoriaOut]
    total: int
    page: int
    page_size: int
    pages: int


class DashboardStats(BaseModel):
    total: int
    locais_total: int
    conferidos: int
    pendentes: int
    divergencias: int
    avarias: int
    pct: int


class UsuarioOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    nome: str
    login: str
    email: str | None
    perfil: str
    ativo: bool
    senha_definida: bool = False
    pin_ativo: bool = False
    mfa_habilitado: bool = False
    codigo_ativacao: str | None = None
    data_criacao: datetime

    @field_serializer("data_criacao")
    def serialize_data_criacao(self, v: datetime) -> str:
        return format_dt_br(v)


class UsuarioPage(BaseModel):
    items: list[UsuarioOut]
    total: int
    page: int
    page_size: int
    pages: int


class UsuarioMe(BaseModel):
    id: int
    nome: str
    login: str
    email: str | None
    perfil: str
    perfil_label: str
    mfa_habilitado: bool = False


class MfaSetupOut(BaseModel):
    secret: str
    otpauth_uri: str


class MfaAtivarPayload(BaseModel):
    codigo: str = Field(..., min_length=6, max_length=10)


class MfaDesativarPayload(BaseModel):
    senha_atual: str = Field(..., min_length=1, max_length=128)
    codigo: str = Field(..., min_length=6, max_length=10)


class UsuarioCreate(BaseModel):
    nome: str = Field(..., min_length=2, max_length=150)
    email: str = Field(..., min_length=5, max_length=150)
    login: str | None = Field(default=None, max_length=100)
    perfil: PerfilUsuario = "leitor"
    senha: str | None = Field(default=None, max_length=128)


class UsuarioUpdate(BaseModel):
    nome: str = Field(..., min_length=2, max_length=150)
    email: str | None = Field(default=None, max_length=150)
    perfil: PerfilUsuario
    ativo: bool = True
    nova_senha: str | None = Field(default=None, max_length=128)
    limpar_senha: bool = False


class UsuarioLoteItem(BaseModel):
    nome: str = Field(..., min_length=2, max_length=150)
    email: str = Field(..., min_length=5, max_length=150)
    perfil: PerfilUsuario = "leitor"


class UsuarioLotePayload(BaseModel):
    usuarios: list[UsuarioLoteItem] = Field(..., min_length=1, max_length=2000)


class UsuarioLoteCriado(BaseModel):
    nome: str
    email: str
    perfil: str
    codigo_ativacao: str


class UsuarioLoteResult(BaseModel):
    criados: int
    ignorados: int
    codigos: list[UsuarioLoteCriado] = Field(default_factory=list)
    erros: list[str] = Field(default_factory=list)


class AlterarSenhaPayload(BaseModel):
    senha_atual: str = Field(..., min_length=1, max_length=128)
    nova_senha: str = Field(..., min_length=8, max_length=128)


class BackupLocalItem(BaseModel):
    codigo: str = Field(..., min_length=1, max_length=40)
    nome: str = Field(..., min_length=1, max_length=180)
    andar: str = Field(..., min_length=1, max_length=120)
    secretaria: str = Field(default="", max_length=180)
    tipo: str = Field(default="Outro", max_length=80)
    responsavel: str = Field(default="", max_length=150)
    id: int | str | None = None


class BackupBemItem(BaseModel):
    tombo: str = Field(..., min_length=1, max_length=60)
    descricao: str = Field(..., min_length=1, max_length=255)
    categoria: str = Field(default="Outros", max_length=100)
    serie: str = Field(default="", max_length=120)
    valor: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0.00"))
    local_esperado_codigo: str | None = None
    localEsperadoId: int | str | None = None
    local_esperado_id: int | str | None = None
    responsavel: str = Field(default="", max_length=150)
    conferido: bool = False
    situacao: str = ""
    local_encontrado_codigo: str | None = None
    localEncontradoId: int | str | None = None
    local_encontrado_id: int | str | None = None
    andar_secretaria_inspecionada: str = ""
    andarSecretariaInspecionada: str = ""
    observacao: str = ""
    data_conferencia: str = ""
    dataConferencia: str = ""
    inspetor: str = ""


class BackupPayload(BaseModel):
    locais: list[BackupLocalItem] = Field(default_factory=list, max_length=10000)
    bens: list[BackupBemItem] = Field(default_factory=list, max_length=50000)


class BackupImportResult(BaseModel):
    locais_importados: int
    locais_ignorados: int
    bens_importados: int
    bens_ignorados: int
    avisos: list[str] = Field(default_factory=list)
