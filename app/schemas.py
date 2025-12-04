from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, Field
from .models import Role, VotacaoModo, VotacaoStatus, VotacaoTipo


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class TokenData(BaseModel):
    user_id: int
    role: Role


class UserBase(BaseModel):
    username: str
    name: str


class UserOut(UserBase):
    id: int
    role: Role
    first_access: bool

    class Config:
        orm_mode = True


class UserCreate(UserBase):
    password: str = Field(min_length=6)
    role: Role


class TitularCreate(BaseModel):
    username: str
    name: str
    doc_id: str
    tipo: str
    password: str = Field(min_length=6)


class TitularOut(BaseModel):
    id: int
    user: UserOut
    doc_id: str
    tipo: str
    adimplente: bool

    class Config:
        orm_mode = True


class ProcuradorCreate(BaseModel):
    username: str
    name: str
    password: str = Field(min_length=6)


class ProcuradorLinkOut(BaseModel):
    id: int
    procurador: UserOut
    enabled: bool

    class Config:
        orm_mode = True


class LotCreate(BaseModel):
    code: str
    titular_id: int


class HouseCreate(BaseModel):
    code: str
    titular_id: int
    lot_ids: List[int]


class UnitOut(BaseModel):
    id: int
    code: str
    tipo: str
    titular_id: int | None
    lot_ids: List[int] | None = None


class OpcaoCreate(BaseModel):
    texto: str


class OpcaoOut(BaseModel):
    id: int
    texto: str

    class Config:
        orm_mode = True


class VotacaoCreate(BaseModel):
    titulo: str
    descricao: Optional[str] = None
    tipo: VotacaoTipo
    modo: VotacaoModo
    inicio: Optional[datetime] = None
    fim: Optional[datetime] = None
    duracao_minutos: Optional[int] = None
    opcoes: List[OpcaoCreate]


class VotacaoOut(BaseModel):
    id: int
    titulo: str
    descricao: Optional[str]
    tipo: VotacaoTipo
    modo: VotacaoModo
    status: VotacaoStatus
    inicio: Optional[datetime]
    fim: Optional[datetime]
    duracao_minutos: Optional[int]
    opcoes: List[OpcaoOut]

    class Config:
        orm_mode = True


class VotoRequest(BaseModel):
    opcao_id: int
    titular_contexto_id: Optional[int] = None  # para procurador múltiplo


class VotoUnidadeOut(BaseModel):
    unidade_tipo: str
    unidade_codigo: str
    peso: int

    class Config:
        orm_mode = True


class VotoOut(BaseModel):
    id: int
    opcao_id: int
    acting_as: str
    peso_total: int
    unidades: List[VotoUnidadeOut]
    updated_at: datetime

    class Config:
        orm_mode = True


class VotoQueued(BaseModel):
    queued: bool = True


class ResultadoOpcao(BaseModel):
    opcao_id: int
    texto: str
    total_pesos: int


class ResultadoVotacao(BaseModel):
    votacao_id: int
    titulo: str
    modo: VotacaoModo
    status: VotacaoStatus
    totais: List[ResultadoOpcao]
    aberto_por_unidade: Optional[list] = None


class MensagemCreate(BaseModel):
    conteudo: str
    parent_id: Optional[int] = None


class MensagemOut(BaseModel):
    id: int
    autor_id: int
    conteudo: str
    created_at: datetime
    replies: List["MensagemOut"] = []

    class Config:
        orm_mode = True


MensagemOut.update_forward_refs()
