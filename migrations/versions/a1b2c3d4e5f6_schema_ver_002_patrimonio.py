"""expande schema para Ver_002 preservando usuarios existentes

Revision ID: a1b2c3d4e5f6
Revises: 84249cfc54cb
Create Date: 2026-12-28 16:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a1b2c3d4e5f6'
down_revision: Union[str, Sequence[str], None] = '84249cfc54cb'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Adiciona colunas novas em usuarios (sem alterar registros existentes) e cria tabelas da Ver_002."""
    bind = op.get_bind()
    insp = sa.inspect(bind)

    # 1. Estende a tabela usuarios ja existente no controle_material_permanente
    if insp.has_table('usuarios'):
        u_cols = {c['name'] for c in insp.get_columns('usuarios')}
        if 'token_version' not in u_cols:
            op.add_column(
                'usuarios',
                sa.Column('token_version', sa.Integer(), nullable=False, server_default=sa.text('1')),
            )
        if 'codigo_ativacao_hash' not in u_cols:
            op.add_column(
                'usuarios',
                sa.Column('codigo_ativacao_hash', sa.String(length=128), nullable=False, server_default=sa.text("''")),
            )
        if 'codigo_ativacao_expira_em' not in u_cols:
            op.add_column(
                'usuarios',
                sa.Column('codigo_ativacao_expira_em', sa.DateTime(timezone=True), nullable=True),
            )
        if 'mfa_habilitado' not in u_cols:
            op.add_column(
                'usuarios',
                sa.Column('mfa_habilitado', sa.Boolean(), nullable=False, server_default=sa.false()),
            )
        if 'mfa_secret' not in u_cols:
            op.add_column(
                'usuarios',
                sa.Column('mfa_secret', sa.String(length=128), nullable=False, server_default=sa.text("''")),
            )
        if 'mfa_secret_pendente' not in u_cols:
            op.add_column(
                'usuarios',
                sa.Column('mfa_secret_pendente', sa.String(length=128), nullable=False, server_default=sa.text("''")),
            )

        u_indexes = {idx['name'] for idx in insp.get_indexes('usuarios')}
        if 'ix_usuarios_email' not in u_indexes:
            op.create_index('ix_usuarios_email', 'usuarios', ['email'], unique=False)

    # 2. Cria tabelas novas da Ver_002
    if not insp.has_table('locais_fisicos'):
        op.create_table(
            'locais_fisicos',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('codigo', sa.String(length=40), nullable=False),
            sa.Column('nome', sa.String(length=180), nullable=False),
            sa.Column('andar', sa.String(length=120), nullable=False),
            sa.Column('secretaria', sa.String(length=180), nullable=False, server_default=sa.text("''")),
            sa.Column('tipo', sa.String(length=80), nullable=False, server_default=sa.text("'Outro'")),
            sa.Column('responsavel', sa.String(length=150), nullable=False),
            sa.Column('criado_em', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column('atualizado_em', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.PrimaryKeyConstraint('id'),
        )
        op.create_index('ix_locais_fisicos_id', 'locais_fisicos', ['id'], unique=False)
        op.create_index('ix_locais_fisicos_codigo', 'locais_fisicos', ['codigo'], unique=True)
        op.create_index('ix_locais_fisicos_tipo', 'locais_fisicos', ['tipo'], unique=False)

    if not insp.has_table('bens'):
        op.create_table(
            'bens',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('tombo', sa.String(length=60), nullable=False),
            sa.Column('descricao', sa.String(length=255), nullable=False),
            sa.Column('categoria', sa.String(length=100), nullable=False),
            sa.Column('serie', sa.String(length=120), nullable=False, server_default=sa.text("''")),
            sa.Column('valor', sa.Numeric(precision=14, scale=2), nullable=False, server_default=sa.text('0.00')),
            sa.Column('local_esperado_id', sa.Integer(), nullable=False),
            sa.Column('responsavel', sa.String(length=150), nullable=False, server_default=sa.text("''")),
            sa.Column('conferido', sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column('situacao', sa.String(length=100), nullable=False, server_default=sa.text("''")),
            sa.Column('local_encontrado_id', sa.Integer(), nullable=True),
            sa.Column('andar_secretaria_inspecionada', sa.String(length=255), nullable=False, server_default=sa.text("''")),
            sa.Column('observacao', sa.Text(), nullable=False, server_default=sa.text("''")),
            sa.Column('data_conferencia', sa.DateTime(timezone=True), nullable=True),
            sa.Column('inspetor', sa.String(length=150), nullable=False, server_default=sa.text("''")),
            sa.Column('versao', sa.Integer(), nullable=False, server_default=sa.text('1')),
            sa.Column('ativo', sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column('excluido_em', sa.DateTime(timezone=True), nullable=True),
            sa.Column('criado_em', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column('atualizado_em', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.ForeignKeyConstraint(['local_esperado_id'], ['locais_fisicos.id'], ondelete='RESTRICT'),
            sa.ForeignKeyConstraint(['local_encontrado_id'], ['locais_fisicos.id'], ondelete='RESTRICT'),
            sa.PrimaryKeyConstraint('id'),
        )
        op.create_index('ix_bens_id', 'bens', ['id'], unique=False)
        op.create_index('ix_bens_tombo', 'bens', ['tombo'], unique=True)
        op.create_index('ix_bens_local_esperado_id', 'bens', ['local_esperado_id'], unique=False)
        op.create_index('ix_bens_conferido', 'bens', ['conferido'], unique=False)
        op.create_index('ix_bens_situacao', 'bens', ['situacao'], unique=False)
        op.create_index('ix_bens_local_encontrado_id', 'bens', ['local_encontrado_id'], unique=False)
        op.create_index('ix_bens_data_conferencia', 'bens', ['data_conferencia'], unique=False)
        op.create_index('ix_bens_ativo', 'bens', ['ativo'], unique=False)

    if not insp.has_table('historico_conferencias'):
        op.create_table(
            'historico_conferencias',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('bem_id', sa.Integer(), nullable=False),
            sa.Column('exercicio', sa.Integer(), nullable=False),
            sa.Column('situacao', sa.String(length=100), nullable=False),
            sa.Column('local_esperado_id', sa.Integer(), nullable=False),
            sa.Column('local_encontrado_id', sa.Integer(), nullable=False),
            sa.Column('local_encontrado_label', sa.String(length=220), nullable=False, server_default=sa.text("''")),
            sa.Column('divergente', sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column('observacao', sa.Text(), nullable=False, server_default=sa.text("''")),
            sa.Column('inspetor', sa.String(length=150), nullable=False),
            sa.Column('data_conferencia', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.ForeignKeyConstraint(['bem_id'], ['bens.id'], ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id'),
        )
        op.create_index('ix_historico_conferencias_id', 'historico_conferencias', ['id'], unique=False)
        op.create_index('ix_historico_conferencias_bem_id', 'historico_conferencias', ['bem_id'], unique=False)
        op.create_index('ix_historico_conferencias_exercicio', 'historico_conferencias', ['exercicio'], unique=False)
        op.create_index('ix_historico_conferencias_data_conferencia', 'historico_conferencias', ['data_conferencia'], unique=False)

    if not insp.has_table('auditoria'):
        op.create_table(
            'auditoria',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('timestamp', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column('autor', sa.String(length=150), nullable=False),
            sa.Column('acao', sa.String(length=120), nullable=False),
            sa.Column('detalhe', sa.Text(), nullable=False),
            sa.Column('ip_origem', sa.String(length=64), nullable=False, server_default=sa.text("''")),
            sa.Column('user_agent', sa.String(length=255), nullable=False, server_default=sa.text("''")),
            sa.Column('hash_anterior', sa.String(length=64), nullable=False, server_default=sa.text("''")),
            sa.Column('hash_registro', sa.String(length=64), nullable=False, server_default=sa.text("''")),
            sa.PrimaryKeyConstraint('id'),
        )
        op.create_index('ix_auditoria_id', 'auditoria', ['id'], unique=False)
        op.create_index('ix_auditoria_timestamp', 'auditoria', ['timestamp'], unique=False)
        op.create_index('ix_auditoria_acao', 'auditoria', ['acao'], unique=False)
        op.create_index('ix_auditoria_hash_registro', 'auditoria', ['hash_registro'], unique=False)

    if not insp.has_table('tentativas_acesso'):
        op.create_table(
            'tentativas_acesso',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('escopo', sa.String(length=30), nullable=False),
            sa.Column('ip', sa.String(length=64), nullable=False),
            sa.Column('chave', sa.String(length=220), nullable=False),
            sa.Column('criado_em', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.PrimaryKeyConstraint('id'),
        )
        op.create_index('ix_tentativas_acesso_escopo', 'tentativas_acesso', ['escopo'], unique=False)
        op.create_index('ix_tentativas_acesso_ip', 'tentativas_acesso', ['ip'], unique=False)
        op.create_index('ix_tentativas_acesso_chave', 'tentativas_acesso', ['chave'], unique=False)
        op.create_index('ix_tentativas_acesso_criado_em', 'tentativas_acesso', ['criado_em'], unique=False)

    if not insp.has_table('tokens_revogados'):
        op.create_table(
            'tokens_revogados',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('jti', sa.String(length=64), nullable=False),
            sa.Column('expira_em', sa.DateTime(timezone=True), nullable=False),
            sa.Column('revogado_em', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.PrimaryKeyConstraint('id'),
        )
        op.create_index('ix_tokens_revogados_jti', 'tokens_revogados', ['jti'], unique=True)
        op.create_index('ix_tokens_revogados_expira_em', 'tokens_revogados', ['expira_em'], unique=False)


def downgrade() -> None:
    """Remove apenas o que foi adicionado pela Ver_002, preservando a tabela usuarios original."""
    op.drop_table('tokens_revogados')
    op.drop_table('tentativas_acesso')
    op.drop_table('auditoria')
    op.drop_table('historico_conferencias')
    op.drop_table('bens')
    op.drop_table('locais_fisicos')

    op.drop_index('ix_usuarios_email', table_name='usuarios')
    op.drop_column('usuarios', 'mfa_secret_pendente')
    op.drop_column('usuarios', 'mfa_secret')
    op.drop_column('usuarios', 'mfa_habilitado')
    op.drop_column('usuarios', 'codigo_ativacao_expira_em')
    op.drop_column('usuarios', 'codigo_ativacao_hash')
    op.drop_column('usuarios', 'token_version')
