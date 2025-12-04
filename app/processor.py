from datetime import datetime
from typing import List

from fastapi import HTTPException
from sqlalchemy.orm import Session

from .models import (
    DiscussionMessage,
    House,
    Lot,
    Opcao,
    ProcuradorLink,
    Role,
    TitularProfile,
    User,
    Votacao,
    VotacaoModo,
    VotacaoStatus,
    VotacaoTipo,
    Voto,
    VotoUnidade,
)


def compute_unidades(db: Session, titular_id: int):
    casas = db.query(House).filter(House.titular_id == titular_id).all()
    lotes_sem_casa = db.query(Lot).filter(Lot.titular_id == titular_id, Lot.house_id == None).all()  # noqa: E711
    unidades = []
    for casa in casas:
        unidades.append({"tipo": "casa", "codigo": casa.code, "peso": casa.weight or 2})
    for lote in lotes_sem_casa:
        unidades.append({"tipo": "lote", "codigo": lote.code, "peso": 1})
    return unidades


def ensure_titular_adimplente(titular: TitularProfile):
    if not titular.adimplente:
        raise HTTPException(status_code=400, detail="Titular inadimplente")


def process_vote_intent(db: Session, message: dict) -> Voto:
    """Persiste o voto a partir da intenção processada por consumer/worker."""
    votacao_id = message["votacao_id"]
    opcao_id = message["opcao_id"]
    titular_id = message["titular_id"]
    acting_as = message["acting_as"]
    cast_by_user_id = message["cast_by_user_id"]

    votacao = db.get(Votacao, votacao_id)
    if not votacao or votacao.status != VotacaoStatus.ATIVA:
        raise HTTPException(400, "Votação não está ativa ou não existe")
    now = datetime.utcnow()
    if votacao.inicio and now < votacao.inicio:
        raise HTTPException(400, "Ainda não iniciou")
    if votacao.fim and now > votacao.fim:
        raise HTTPException(400, "Prazo encerrado")

    opcao = db.get(Opcao, opcao_id)
    if not opcao or opcao.votacao_id != votacao.id:
        raise HTTPException(400, "Opção inválida para esta votação")

    titular = db.get(TitularProfile, titular_id)
    if not titular:
        raise HTTPException(400, "Titular inválido")
    ensure_titular_adimplente(titular)

    unidades_msg = message.get("unidades") or compute_unidades(db, titular_id)
    if not unidades_msg:
        raise HTTPException(400, "Titular sem unidades cadastradas")
    peso_total = sum(u["peso"] for u in unidades_msg)

    voto = db.query(Voto).filter(Voto.votacao_id == votacao.id, Voto.titular_id == titular.id).first()
    if not voto:
        voto = Voto(votacao_id=votacao.id, titular_id=titular.id)
        db.add(voto)
        db.flush()
    voto.opcao_id = opcao.id
    voto.cast_by_user_id = cast_by_user_id
    voto.acting_as = acting_as
    voto.peso_total = peso_total
    voto.unidades.clear()
    for u in unidades_msg:
        voto.unidades.append(VotoUnidade(unidade_tipo=u["tipo"], unidade_codigo=u["codigo"], peso=u["peso"]))
    db.commit()
    db.refresh(voto)
    return voto
