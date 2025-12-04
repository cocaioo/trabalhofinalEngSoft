from datetime import datetime
from enum import Enum
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Enum as SqlEnum,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.sqlite import JSON
from sqlalchemy.orm import relationship

from app.db import Base


class Role(str, Enum):
    ADMIN = "admin"
    TITULAR = "titular"
    PROCURADOR = "procurador"


class VotacaoTipo(str, Enum):
    SINCRONA = "sincrona"
    ASSINCRONA = "assincrona"


class VotacaoModo(str, Enum):
    SECRETA = "secreta"
    ABERTA = "aberta"


class VotacaoStatus(str, Enum):
    RASCUNHO = "rascunho"
    AGENDADA = "agendada"
    ATIVA = "ativa"
    ENCERRADA = "encerrada"
    EMPATE = "empate"


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String, unique=True, index=True, nullable=False)
    name = Column(String, nullable=False)
    password_hash = Column(String, nullable=False)
    role = Column(SqlEnum(Role), nullable=False)
    first_access = Column(Boolean, default=True)
    is_active = Column(Boolean, default=True)

    titular_profile = relationship("TitularProfile", back_populates="user", uselist=False)


class TitularProfile(Base):
    __tablename__ = "titulares"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True)
    doc_id = Column(String, unique=True, nullable=False)  # CPF/CNPJ
    tipo = Column(String, nullable=False)  # proprietario ou morador
    adimplente = Column(Boolean, default=True)

    user = relationship("User", back_populates="titular_profile")
    procuradores = relationship("ProcuradorLink", back_populates="titular", cascade="all, delete-orphan")
    lots = relationship("Lot", back_populates="titular")
    houses = relationship("House", back_populates="titular")


class ProcuradorLink(Base):
    __tablename__ = "procuradores"

    id = Column(Integer, primary_key=True)
    titular_id = Column(Integer, ForeignKey("titulares.id", ondelete="CASCADE"))
    procurador_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"))
    enabled = Column(Boolean, default=True)

    titular = relationship("TitularProfile", back_populates="procuradores")
    procurador = relationship("User")

    __table_args__ = (UniqueConstraint("titular_id", "procurador_id", name="uq_procurador_por_titular"),)


class Lot(Base):
    __tablename__ = "lotes"

    id = Column(Integer, primary_key=True)
    code = Column(String, unique=True, nullable=False)
    titular_id = Column(Integer, ForeignKey("titulares.id", ondelete="SET NULL"))
    house_id = Column(Integer, ForeignKey("casas.id", ondelete="SET NULL"))

    titular = relationship("TitularProfile", back_populates="lots")
    house = relationship("House", back_populates="lots")


class House(Base):
    __tablename__ = "casas"

    id = Column(Integer, primary_key=True)
    code = Column(String, unique=True, nullable=False)
    titular_id = Column(Integer, ForeignKey("titulares.id", ondelete="SET NULL"))
    weight = Column(Integer, default=2)

    titular = relationship("TitularProfile", back_populates="houses")
    lots = relationship("Lot", back_populates="house")


class Votacao(Base):
    __tablename__ = "votacoes"

    id = Column(Integer, primary_key=True)
    titulo = Column(String, nullable=False)
    descricao = Column(Text, nullable=True)
    tipo = Column(SqlEnum(VotacaoTipo), nullable=False)
    modo = Column(SqlEnum(VotacaoModo), nullable=False)
    status = Column(SqlEnum(VotacaoStatus), default=VotacaoStatus.RASCUNHO)
    inicio = Column(DateTime, nullable=True)
    fim = Column(DateTime, nullable=True)
    duracao_minutos = Column(Integer, nullable=True)  # util em síncrona

    opcoes = relationship("Opcao", back_populates="votacao", cascade="all, delete-orphan")
    votos = relationship("Voto", back_populates="votacao", cascade="all, delete-orphan")
    mensagens = relationship("DiscussionMessage", back_populates="votacao", cascade="all, delete-orphan")


class Opcao(Base):
    __tablename__ = "opcoes"

    id = Column(Integer, primary_key=True)
    votacao_id = Column(Integer, ForeignKey("votacoes.id", ondelete="CASCADE"))
    texto = Column(String, nullable=False)

    votacao = relationship("Votacao", back_populates="opcoes")


class Voto(Base):
    __tablename__ = "votos"

    id = Column(Integer, primary_key=True)
    votacao_id = Column(Integer, ForeignKey("votacoes.id", ondelete="CASCADE"))
    titular_id = Column(Integer, ForeignKey("titulares.id", ondelete="CASCADE"))
    opcao_id = Column(Integer, ForeignKey("opcoes.id", ondelete="CASCADE"))
    cast_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    acting_as = Column(String, nullable=False)  # titular ou procurador
    peso_total = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    votacao = relationship("Votacao", back_populates="votos")
    titular = relationship("TitularProfile")
    opcao = relationship("Opcao")
    cast_by = relationship("User")
    unidades = relationship("VotoUnidade", back_populates="voto", cascade="all, delete-orphan")

    __table_args__ = (UniqueConstraint("votacao_id", "titular_id", name="uq_voto_por_titular"),)


class VotoUnidade(Base):
    __tablename__ = "votos_unidades"

    id = Column(Integer, primary_key=True)
    voto_id = Column(Integer, ForeignKey("votos.id", ondelete="CASCADE"))
    unidade_tipo = Column(String, nullable=False)  # lote ou casa
    unidade_codigo = Column(String, nullable=False)
    peso = Column(Integer, nullable=False)

    voto = relationship("Voto", back_populates="unidades")


class DiscussionMessage(Base):
    __tablename__ = "mensagens"

    id = Column(Integer, primary_key=True)
    votacao_id = Column(Integer, ForeignKey("votacoes.id", ondelete="CASCADE"))
    autor_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"))
    parent_id = Column(Integer, ForeignKey("mensagens.id", ondelete="CASCADE"), nullable=True)
    conteudo = Column(Text, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    votacao = relationship("Votacao", back_populates="mensagens")
    autor = relationship("User")
    parent = relationship("DiscussionMessage", remote_side=[id])
    replies = relationship("DiscussionMessage")


class NotificationLog(Base):
    __tablename__ = "notificacoes"

    id = Column(Integer, primary_key=True)
    votacao_id = Column(Integer, ForeignKey("votacoes.id", ondelete="CASCADE"))
    message = Column(Text, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    meta = Column(JSON, nullable=True)

    votacao = relationship("Votacao")
