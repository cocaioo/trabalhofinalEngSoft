from datetime import datetime, timedelta
from typing import List, Union

from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from jose import JWTError, jwt
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import create_access_token, hash_password, verify_password
from app.db import Base, engine, get_db
from app.models import (
    DiscussionMessage,
    House,
    Lot,
    NotificationLog,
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
)
from app.schemas import (
    MensagemCreate,
    MensagemOut,
    OpcaoOut,
    ResultadoOpcao,
    ResultadoVotacao,
    TitularCreate,
    TitularOut,
    Token,
    UserOut,
    VotacaoCreate,
    VotacaoOut,
    VotoOut,
    VotoRequest,
    ProcuradorCreate,
    ProcuradorLinkOut,
    LotCreate,
    HouseCreate,
    VotoQueued,
)
from app.services.messaging import publish_vote_intent
from app.services.processor import compute_unidades, ensure_titular_adimplente, process_vote_intent

settings = get_settings()
app = FastAPI(title="Votação Condomínio", version="0.2.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")
Base.metadata.create_all(bind=engine)


# --- helpers --------------------------------------------------------------

def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)) -> User:
    try:
        payload = jwt.decode(token, settings.secret_key, algorithms=[settings.algorithm])
        user_id: int = int(payload.get("user_id"))
    except (JWTError, ValueError) as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token inválido") from exc
    user = db.get(User, user_id)
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Usuário inativo")
    return user


def require_admin(user: User):
    if user.role != Role.ADMIN:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Acesso restrito a administradores")


# --- auth -----------------------------------------------------------------

@app.post("/auth/login", response_model=Token)
def login(form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user = db.query(User).filter(User.username == form_data.username).first()
    if not user or not verify_password(form_data.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Credenciais inválidas")
    token = create_access_token({"user_id": user.id, "role": user.role})
    return Token(access_token=token)


# --- bootstrap admin ------------------------------------------------------

@app.post("/admin/seed", response_model=UserOut)
def seed_admin(db: Session = Depends(get_db)):
    admin = db.query(User).filter(User.role == Role.ADMIN).first()
    if admin:
        return admin
    admin = User(username="admin", name="Administrador", role=Role.ADMIN, password_hash=hash_password("admin123"), first_access=False)
    db.add(admin)
    db.commit()
    db.refresh(admin)
    return admin


# --- usuarios e perfis ----------------------------------------------------

@app.post("/admin/titulares", response_model=TitularOut)
def criar_titular(payload: TitularCreate, current: User = Depends(get_current_user), db: Session = Depends(get_db)):
    require_admin(current)
    user = User(username=payload.username, name=payload.name, role=Role.TITULAR, password_hash=hash_password(payload.password))
    titular = TitularProfile(user=user, doc_id=payload.doc_id, tipo=payload.tipo)
    db.add(titular)
    db.commit()
    db.refresh(titular)
    return titular


@app.patch("/titulares/{titular_id}/senha")
def trocar_senha(titular_id: int, nova_senha: str, current: User = Depends(get_current_user), db: Session = Depends(get_db)):
    titular = db.get(TitularProfile, titular_id)
    if not titular:
        raise HTTPException(404, "Titular não encontrado")
    if current.role != Role.ADMIN and current.id != titular.user_id:
        raise HTTPException(403, "Sem permissão")
    titular.user.password_hash = hash_password(nova_senha)
    titular.user.first_access = False
    db.commit()
    return {"ok": True}


@app.patch("/titulares/{titular_id}/adimplencia")
def atualizar_adimplencia(titular_id: int, adimplente: bool, current: User = Depends(get_current_user), db: Session = Depends(get_db)):
    require_admin(current)
    titular = db.get(TitularProfile, titular_id)
    if not titular:
        raise HTTPException(404, "Titular não encontrado")
    titular.adimplente = adimplente
    db.commit()
    return {"ok": True}


# --- procuradores ---------------------------------------------------------

@app.post("/titulares/{titular_id}/procuradores", response_model=ProcuradorLinkOut)
def adicionar_procurador(titular_id: int, payload: ProcuradorCreate, current: User = Depends(get_current_user), db: Session = Depends(get_db)):
    titular = db.get(TitularProfile, titular_id)
    if not titular:
        raise HTTPException(404, "Titular não encontrado")
    if current.role not in [Role.ADMIN, Role.TITULAR] or (current.role == Role.TITULAR and current.id != titular.user_id):
        raise HTTPException(403, "Sem permissão")
    user = db.query(User).filter(User.username == payload.username).first()
    if not user:
        user = User(username=payload.username, name=payload.name, role=Role.PROCURADOR, password_hash=hash_password(payload.password))
        db.add(user)
        db.flush()
    link = ProcuradorLink(titular_id=titular_id, procurador_id=user.id, enabled=True)
    db.add(link)
    db.commit()
    db.refresh(link)
    return link


@app.patch("/procuradores/{link_id}/status")
def habilitar_procurador(link_id: int, enabled: bool, current: User = Depends(get_current_user), db: Session = Depends(get_db)):
    link = db.get(ProcuradorLink, link_id)
    if not link:
        raise HTTPException(404, "Vínculo não encontrado")
    if current.role not in [Role.ADMIN, Role.TITULAR] or (current.role == Role.TITULAR and current.id != link.titular.user_id):
        raise HTTPException(403, "Sem permissão")
    link.enabled = enabled
    db.commit()
    return {"ok": True}


@app.get("/procuradores/me", response_model=List[ProcuradorLinkOut])
def listar_perfis_procurador(current: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if current.role != Role.PROCURADOR:
        raise HTTPException(403, "Apenas procuradores")
    links = db.query(ProcuradorLink).filter(ProcuradorLink.procurador_id == current.id, ProcuradorLink.enabled == True).all()  # noqa: E712
    return links


# --- unidades (lotes/casas) ----------------------------------------------

@app.post("/admin/lotes")
def criar_lote(payload: LotCreate, current: User = Depends(get_current_user), db: Session = Depends(get_db)):
    require_admin(current)
    lote = Lot(code=payload.code, titular_id=payload.titular_id)
    db.add(lote)
    db.commit()
    return {"id": lote.id}


@app.post("/admin/casas")
def criar_casa(payload: HouseCreate, current: User = Depends(get_current_user), db: Session = Depends(get_db)):
    require_admin(current)
    casa = House(code=payload.code, titular_id=payload.titular_id, weight=2)
    db.add(casa)
    db.flush()
    lotes = db.query(Lot).filter(Lot.id.in_(payload.lot_ids)).all()
    for lote in lotes:
        lote.house_id = casa.id
    db.commit()
    return {"id": casa.id}


# --- votações -------------------------------------------------------------

@app.post("/admin/votacoes", response_model=VotacaoOut)
def criar_votacao(payload: VotacaoCreate, current: User = Depends(get_current_user), db: Session = Depends(get_db)):
    require_admin(current)
    votacao = Votacao(
        titulo=payload.titulo,
        descricao=payload.descricao,
        tipo=payload.tipo,
        modo=payload.modo,
        status=VotacaoStatus.AGENDADA if payload.inicio else VotacaoStatus.RASCUNHO,
        inicio=payload.inicio,
        fim=payload.fim,
        duracao_minutos=payload.duracao_minutos,
    )
    db.add(votacao)
    db.flush()
    for opc in payload.opcoes:
        db.add(Opcao(votacao_id=votacao.id, texto=opc.texto))
    db.commit()
    db.refresh(votacao)
    return votacao


@app.post("/admin/votacoes/{votacao_id}/abrir")
def abrir_votacao(votacao_id: int, current: User = Depends(get_current_user), db: Session = Depends(get_db)):
    require_admin(current)
    votacao = db.get(Votacao, votacao_id)
    if not votacao:
        raise HTTPException(404, "Votação não encontrada")
    if votacao.status == VotacaoStatus.ATIVA:
        return {"status": votacao.status}
    if votacao.tipo == VotacaoTipo.SINCRONA:
        outra_ativa = db.query(Votacao).filter(Votacao.tipo == VotacaoTipo.SINCRONA, Votacao.status == VotacaoStatus.ATIVA, Votacao.id != votacao.id).first()
        if outra_ativa:
            raise HTTPException(400, "Já existe votação síncrona ativa")
    votacao.status = VotacaoStatus.ATIVA
    votacao.inicio = datetime.utcnow()
    if votacao.duracao_minutos:
        votacao.fim = votacao.inicio + timedelta(minutes=votacao.duracao_minutos)
    db.commit()
    if votacao.tipo == VotacaoTipo.ASSINCRONA:
        msg = f"Votação '{votacao.titulo}' aberta até {votacao.fim}"
        db.add(NotificationLog(votacao_id=votacao.id, message=msg))
        db.commit()
    return {"status": votacao.status}


@app.post("/admin/votacoes/{votacao_id}/encerrar")
def encerrar_votacao(votacao_id: int, current: User = Depends(get_current_user), db: Session = Depends(get_db)):
    require_admin(current)
    votacao = db.get(Votacao, votacao_id)
    if not votacao:
        raise HTTPException(404, "Votação não encontrada")
    votacao.status = VotacaoStatus.ENCERRADA
    votacao.fim = datetime.utcnow()
    db.commit()
    totais = aggregate_resultados(db, votacao)
    if len(totais) >= 2 and len({t.total_pesos for t in totais}) == 1:
        votacao.status = VotacaoStatus.EMPATE
        db.commit()
    return {"status": votacao.status}


@app.get("/votacoes", response_model=List[VotacaoOut])
def listar_votacoes(db: Session = Depends(get_db)):
    return db.query(Votacao).all()


# --- votação (voto) -------------------------------------------------------

@app.post("/votacoes/{votacao_id}/votar", response_model=Union[VotoOut, VotoQueued])
def registrar_voto(votacao_id: int, payload: VotoRequest, current: User = Depends(get_current_user), db: Session = Depends(get_db)):
    votacao = db.get(Votacao, votacao_id)
    if not votacao or votacao.status != VotacaoStatus.ATIVA:
        raise HTTPException(400, "Votação não está ativa")
    now = datetime.utcnow()
    if votacao.inicio and now < votacao.inicio:
        raise HTTPException(400, "Ainda não iniciou")
    if votacao.fim and now > votacao.fim:
        raise HTTPException(400, "Prazo encerrado")

    if current.role == Role.TITULAR:
        titular = current.titular_profile
        acting_as = "titular"
    elif current.role == Role.PROCURADOR:
        if not payload.titular_contexto_id:
            raise HTTPException(400, "Informe titular_contexto_id")
        link = db.query(ProcuradorLink).filter(
            ProcuradorLink.procurador_id == current.id,
            ProcuradorLink.titular_id == payload.titular_contexto_id,
            ProcuradorLink.enabled == True,
        ).first()  # noqa: E712
        if not link:
            raise HTTPException(403, "Não habilitado para esse titular")
        titular = link.titular
        acting_as = "procurador"
    else:
        raise HTTPException(403, "Apenas titulares ou procuradores votam")

    if not titular:
        raise HTTPException(400, "Titular inválido")
    ensure_titular_adimplente(titular)

    opcao = db.get(Opcao, payload.opcao_id)
    if not opcao or opcao.votacao_id != votacao.id:
        raise HTTPException(400, "Opção inválida para esta votação")

    unidades = compute_unidades(db, titular.id)
    if not unidades:
        raise HTTPException(400, "Titular sem unidades cadastradas")

    message = {
        "votacao_id": votacao.id,
        "opcao_id": opcao.id,
        "titular_id": titular.id,
        "acting_as": acting_as,
        "cast_by_user_id": current.id,
        "unidades": unidades,
    }

    if settings.rabbitmq_url:
        publish_vote_intent(message)
        return {"queued": True}
    voto = process_vote_intent(db, message)
    return voto


# --- resultados -----------------------------------------------------------

def aggregate_resultados(db: Session, votacao: Votacao) -> List[ResultadoOpcao]:
    totais = []
    for opc in votacao.opcoes:
        total_pesos = sum(v.peso_total for v in votacao.votos if v.opcao_id == opc.id)
        totais.append(ResultadoOpcao(opcao_id=opc.id, texto=opc.texto, total_pesos=total_pesos))
    return totais


@app.get("/votacoes/{votacao_id}/resultado", response_model=ResultadoVotacao)
def ver_resultado(votacao_id: int, db: Session = Depends(get_db)):
    votacao = db.get(Votacao, votacao_id)
    if not votacao or votacao.status not in [VotacaoStatus.ENCERRADA, VotacaoStatus.EMPATE]:
        raise HTTPException(400, "Resultado disponível apenas após encerramento")
    totais = aggregate_resultados(db, votacao)
    aberto_por_unidade = None
    if votacao.modo == VotacaoModo.ABERTA:
        aberto_por_unidade = []
        for voto in votacao.votos:
            for unidade in voto.unidades:
                aberto_por_unidade.append(
                    {
                        "lote_ou_casa": unidade.unidade_codigo,
                        "tipo": unidade.unidade_tipo,
                        "opcao_id": voto.opcao_id,
                        "peso": unidade.peso,
                    }
                )
    return ResultadoVotacao(
        votacao_id=votacao.id,
        titulo=votacao.titulo,
        modo=votacao.modo,
        status=votacao.status,
        totais=totais,
        aberto_por_unidade=aberto_por_unidade,
    )


# --- discussão (apenas assíncronas) --------------------------------------

@app.post("/votacoes/{votacao_id}/mensagens", response_model=MensagemOut)
def postar_mensagem(votacao_id: int, payload: MensagemCreate, current: User = Depends(get_current_user), db: Session = Depends(get_db)):
    votacao = db.get(Votacao, votacao_id)
    if not votacao or votacao.tipo != VotacaoTipo.ASSINCRONA:
        raise HTTPException(400, "Discussão apenas em votações assíncronas")
    if votacao.status != VotacaoStatus.ATIVA:
        raise HTTPException(400, "Votação não está ativa")
    msg = DiscussionMessage(
        votacao_id=votacao.id,
        autor_id=current.id,
        parent_id=payload.parent_id,
        conteudo=payload.conteudo,
    )
    db.add(msg)
    db.commit()
    db.refresh(msg)
    return msg


def build_threads(messages: List[DiscussionMessage]):
    by_id = {}
    for m in messages:
        m.replies = []  # reset to avoid duplicating when called multiple vezes
        by_id[m.id] = m
    roots = []
    for m in messages:
        if m.parent_id and m.parent_id in by_id:
            by_id[m.parent_id].replies.append(m)
        else:
            roots.append(m)
    return roots


@app.get("/votacoes/{votacao_id}/mensagens", response_model=List[MensagemOut])
def listar_mensagens(votacao_id: int, db: Session = Depends(get_db)):
    msgs = db.query(DiscussionMessage).filter(DiscussionMessage.votacao_id == votacao_id).order_by(DiscussionMessage.created_at).all()
    return build_threads(msgs)
